import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from backend import core, main


class ChatGenerationTests(unittest.TestCase):
    def test_chat_prompt_uses_app_context_and_regeneration_instructions(self):
        messages = [
            {"role": "assistant", "char": "師範（無幻先生）", "content": "前の回答"},
            {"role": "user", "content": "前の質問"},
        ]
        research = {
            "papers": [{
                "title": "弓道動作研究",
                "authors": ["研究者"],
                "journal": "武道学研究",
                "year": "2024",
                "source_type": "J-STAGE",
                "url": "https://example.org/paper",
            }],
            "past_learned": [],
        }
        with (
            patch.object(core, "_build_memory_prompt_section", return_value="MEMORY_CONTEXT"),
            patch.object(core, "_build_custom_instructions_prompt", return_value="CUSTOM_CONTEXT"),
            patch.object(core, "_build_learning_feedback_hint", return_value="FEEDBACK_CONTEXT"),
        ):
            prompt = core._build_chat_prompt(
                "archer",
                "弓道部の先輩（葵先輩）",
                "今の質問",
                messages,
                research,
                True,
                "session-1",
            )

        self.assertIn("今回の質問に関連する学術論文", prompt)
        self.assertIn("【最重要ルール：ChatGPT風の自然な会話文", prompt)
        self.assertIn("【別の角度からの再生成】", prompt)
        self.assertIn("【キャラクター切替】", prompt)
        self.assertIn("MEMORY_CONTEXT", prompt)
        self.assertIn("CUSTOM_CONTEXT", prompt)
        self.assertIn("FEEDBACK_CONTEXT", prompt)
        self.assertIn("弓道動作研究", prompt)
        self.assertIn("user: 今の質問", prompt)

    def test_stream_uses_google_search_grounding_and_app_model_fallback_settings(self):
        grounding_source = SimpleNamespace(uri="https://example.org/source", title="確認済み資料")
        grounding = SimpleNamespace(
            web_search_queries=["弓道 早気 研究"],
            grounding_chunks=[SimpleNamespace(web=grounding_source)],
        )
        call_args = []

        class FakeModels:
            def generate_content_stream(self, **kwargs):
                call_args.append(kwargs)
                return iter([SimpleNamespace(
                    text="会では呼吸と伸び合いを確認しましょう。",
                    candidates=[SimpleNamespace(grounding_metadata=grounding)],
                )])

        research = {
            "papers": [{
                "title": "弓道動作研究",
                "authors": ["研究者"],
                "journal": "武道学研究",
                "year": "2024",
                "source_type": "J-STAGE",
                "url": "https://example.org/paper",
            }],
            "web_sources": [],
            "past_learned": [],
            "search_queries": [],
        }
        research_out = {}
        saved = Mock()
        fake_types = SimpleNamespace(
            Tool=lambda **kwargs: kwargs,
            GoogleSearch=lambda: object(),
            GenerateContentConfig=lambda **kwargs: kwargs,
        )
        fake_client = SimpleNamespace(models=FakeModels())
        with (
            patch.object(core, "genai", SimpleNamespace()),
            patch.object(core, "genai_types", fake_types),
            patch.object(core, "get_secret", return_value="test-key"),
            patch.object(core, "_create_gemini_client", return_value=fake_client),
            patch.object(core, "_research_kyudo_for_query", return_value=research),
            patch.object(core, "_build_chat_prompt", return_value="app-style prompt") as build_prompt,
            patch.object(core, "_save_learned_research", saved),
        ):
            tokens = list(core.stream_chat_response(
                "archer",
                "師範（無幻先生）",
                "早気の相談",
                [],
                is_regenerate=True,
                session_id="session-1",
                research_out=research_out,
            ))

        self.assertEqual(call_args[0]["model"], "gemini-3.5-flash-lite")
        self.assertEqual(call_args[0]["contents"], "app-style prompt")
        self.assertEqual(call_args[0]["config"]["temperature"], 0.88)
        self.assertTrue(call_args[0]["config"]["tools"])
        self.assertIn("https://example.org/paper", "".join(tokens))
        self.assertNotIn("https://example.org/source", "".join(tokens))
        self.assertEqual(research_out["search_queries"], ["弓道 早気 研究"])
        self.assertEqual(research_out["all_sources"][0]["title"], "弓道動作研究")
        self.assertEqual(saved.call_args.kwargs["mode"], "chat")
        build_prompt.assert_called_once()
        self.assertTrue(build_prompt.call_args.args[5])

    def test_client_initialization_error_does_not_fall_back_to_local_response(self):
        with (
            patch.object(core, "genai", SimpleNamespace()),
            patch.object(core, "genai_types", SimpleNamespace()),
            patch.object(core, "get_secret", return_value="test-key"),
            patch.object(core, "_research_kyudo_for_query", return_value={
                "papers": [{
                    "title": "弓道動作研究",
                    "authors": ["研究者"],
                    "journal": "武道学研究",
                    "year": "2024",
                    "source_type": "J-STAGE",
                    "url": "https://example.org/paper",
                }],
                "web_sources": [],
            }),
            patch.object(core, "_build_chat_prompt", return_value="prompt"),
            patch.object(core, "_create_gemini_client", side_effect=RuntimeError("init failed")),
        ):
            response = "".join(core.stream_chat_response(
                "archer",
                "師範（無幻先生）",
                "質問",
                [],
            ))

        self.assertIn("論文に基づく回答を生成できませんでした", response)
        self.assertNotIn("ローカル参考回答", response)

    def test_missing_api_key_does_not_generate_unsourced_local_answer(self):
        with (
            patch.object(core, "get_secret", return_value=""),
            patch.object(core, "_research_kyudo_for_query", return_value={
                "papers": [],
                "web_sources": [],
                "past_learned": [],
                "search_queries": [],
            }),
            patch.object(core, "_save_learned_research") as save_research,
        ):
            response = "".join(core.stream_chat_response(
                "guest_test",
                "師範（無幻先生）",
                "早気について",
                [],
            ))

        self.assertIn("関連する弓道・バイオメカニクスの学術論文を確認できませんでした", response)
        self.assertNotIn("内蔵知見", response)
        self.assertFalse(save_research.called)

    def test_google_sources_alone_do_not_satisfy_paper_requirement(self):
        research_out = {}
        with (
            patch.object(core, "get_secret", return_value="test-key"),
            patch.object(core, "_research_kyudo_for_query", return_value={
                "papers": [],
                "web_sources": [{"title": "一般ページ", "url": "https://example.org"}],
                "search_queries": ["弓道"],
            }),
            patch.object(core, "_create_gemini_client") as create_client,
        ):
            response = "".join(core.stream_chat_response(
                "archer",
                "師範（無幻先生）",
                "馬手の位置について",
                [],
                research_out=research_out,
            ))

        self.assertIn("研究に基づく回答は保留します", response)
        self.assertFalse(create_client.called)
        self.assertEqual(research_out["all_sources"], [])

    def test_no_paper_footer_reports_missing_evidence(self):
        citations = core._format_verified_sources_markdown([])

        self.assertIn("学術論文を確認できなかった", citations)
        self.assertNotIn("一般ページ", citations)

    def test_chat_api_forwards_regeneration_and_saves_streamed_answer(self):
        previous_override = main.app.dependency_overrides.get(main._resolve_user)
        main.app.dependency_overrides[main._resolve_user] = lambda: ("api_test_user", False)
        stream_kwargs = {}

        def fake_stream(*args, **kwargs):
            stream_kwargs.update(kwargs)
            yield "再生成した回答"

        try:
            with (
                patch.object(main.core, "get_secret", return_value=""),
                patch.object(main.core, "load_session_messages", return_value=[
                    {"role": "user", "content": "質問"},
                    {"role": "assistant", "content": "前の回答"},
                ]),
                patch.object(main.core, "stream_chat_response", side_effect=fake_stream),
                patch.object(main.core, "save_learning_log"),
                patch.object(main.core, "save_current_session", return_value={
                    "id": "session-1",
                    "title": "質問",
                    "updated_at": "now",
                }) as save_session,
            ):
                response = TestClient(main.app).post(
                    "/api/chat/stream",
                    json={
                        "session_id": "session-1",
                        "message": "質問",
                        "char_name": "師範（無幻先生）",
                        "is_regenerate": True,
                    },
                )
        finally:
            if previous_override is None:
                main.app.dependency_overrides.pop(main._resolve_user, None)
            else:
                main.app.dependency_overrides[main._resolve_user] = previous_override

        self.assertEqual(response.status_code, 200)
        self.assertTrue(stream_kwargs["is_regenerate"])
        self.assertEqual(stream_kwargs["session_id"], "session-1")
        self.assertIn("再生成した回答", response.text)
        saved_messages = save_session.call_args.args[2]
        self.assertEqual(saved_messages[-1]["content"], "再生成した回答")


if __name__ == "__main__":
    unittest.main()
