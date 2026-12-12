import base64
import unittest
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend import core, main
from fastapi.testclient import TestClient


def _research_context(*_args, **_kwargs):
    return {
        "papers": [{
            "title": "弓道動作研究",
            "authors": ["研究者"],
            "journal": "武道学研究",
            "year": "2024",
            "source_type": "J-STAGE",
            "url": "https://example.org/kyudo-study",
        }],
        "web_sources": [],
        "past_learned": [],
        "search_queries": ["弓道 動作"],
    }


class UserBiomechanicsProfileTests(unittest.TestCase):
    def test_build_plotly_charts_defaults_to_video_pose_only(self):
        radar = SimpleNamespace(to_json=lambda: "{}")
        skeleton = SimpleNamespace(update_layout=Mock(), to_json=lambda: "{}")
        chart_module = SimpleNamespace(
            create_muscle_radar_chart=Mock(return_value=radar),
            create_3d_kyudo_skeleton=Mock(return_value=skeleton),
        )
        with patch.object(core, "kv", chart_module):
            core.build_plotly_charts({}, {})

        chart_module.create_3d_kyudo_skeleton.assert_called_once_with(
            {},
            view_mode="front",
            show_ideal_reference=False,
        )

    def test_plotly_api_forwards_reference_visibility(self):
        req = main.PlotlyVizReq(
            muscle_data={},
            posture_data={},
            view_mode="left_side",
            show_ideal_reference=True,
        )
        with (
            patch.object(core, "kv", object()),
            patch.object(core, "build_plotly_charts", return_value={"skeleton": {}}) as build_charts,
        ):
            result = main.api_viz_plotly(req, user={})

        self.assertEqual(result, {"skeleton": {}})
        build_charts.assert_called_once_with(
            {},
            {},
            "left_side",
            show_ideal_reference=True,
        )

    def test_build_profile_uses_rank_memory_and_saved_calibration(self):
        with (
            patch.object(core, "load_user_settings", return_value={"rank": "五段", "title": "無指定"}),
            patch.object(core, "load_user_biomech_profile", return_value={"calibrated_height_scale": 1.08}),
            patch.object(core, "load_user_memory", return_value=["会が短く早気になりやすい"]),
        ):
            profile = core.build_user_biomech_profile("archer")

        self.assertEqual(profile["skill_tier"], "高段者")
        self.assertEqual(profile["hayake_threshold_sec"], 2.6)
        self.assertEqual(profile["calibrated_height_scale"], 1.08)

    def test_personal_delta_compares_with_recent_numeric_records(self):
        records = [
            {"muscle_scores": {"首肩の脱力(僧帽筋)": 70}, "kai_sway_cm": 1.0},
            {"muscle_scores": {"首肩の脱力(僧帽筋)": 74}, "kai_sway_cm": 2.0},
        ]
        with patch.object(core, "load_user_biomech_profile", return_value={"history_records": records}):
            delta = core._personal_biomech_delta(
                "archer",
                {"首肩の脱力(僧帽筋)": 80},
                {"kai_sway_cm": 1.5},
            )

        self.assertEqual(delta["sample_count"], 2)
        self.assertEqual(delta["relax_delta"], 8.0)
        self.assertEqual(delta["sway_delta_pct"], 0.0)

    def test_media_answer_includes_app_style_guidance_sections(self):
        scores = {
            "首肩の脱力(僧帽筋)": 82,
            "背中の引き込み(広背筋)": 78,
            "胸郭の広がり(深呼吸)": 76,
            "体幹・丹田の安定": 80,
            "手の内の柔らかさ": 74,
            "十文字の伸び合い": 79,
        }
        posture = {"camera_angle": "front", "trunk_tilt_pitch": 1.0}
        prompts = []
        observation_prompts = []
        configs = []

        class FakeModels:
            def generate_content(self, **kwargs):
                observation_prompts.append(kwargs["contents"][-1])
                return SimpleNamespace(text=json.dumps({
                    "muscle_scores": scores,
                    "posture_3d": posture,
                    "observed_strengths": ["肩線が安定"],
                    "observed_issues": ["会の保持を確認"],
                    "visual_facts": "正面から確認できる範囲の所見",
                }, ensure_ascii=False))

            def generate_content_stream(self, **kwargs):
                prompts.append(kwargs["contents"][-1])
                configs.append(kwargs["config"])
                source = SimpleNamespace(uri="https://example.org/kyudo-study", title="弓道動作研究")
                grounding = SimpleNamespace(
                    web_search_queries=["弓道 射形"],
                    grounding_chunks=[SimpleNamespace(web=source)],
                )
                return iter([SimpleNamespace(
                    text="分析結果",
                    candidates=[SimpleNamespace(grounding_metadata=grounding)],
                )])

        fake_client = SimpleNamespace(models=FakeModels())
        save_research = Mock()
        save_video = Mock()
        bio_result = {
            "available": True,
            "is_video": True,
            "kai_frame_jpeg": b"\xff\xd8kai-frame\xff\xd9",
            "kai_frame_t_sec": 3.25,
            "camera_angle": "front",
            "posture_3d": {
                "kai_deviations": {
                    "trunk_roll_cm": 2.0,
                    "findings": ["三重十文字の垂直軸は安定"],
                },
            },
            "physical_scores": {},
            "measured_metrics": {
                "hand_analysis": {
                    "available": True,
                    "kai_summary": {"wrist_flexion_extension_deg": 7.5},
                    "hanare_summary": {"thumb_index_opening_velocity_ratio_s": 1.2},
                },
            },
        }
        fake_biomechanics = SimpleNamespace(
            is_cv_pose_available=lambda: True,
            extract_media_biomechanics=lambda *args, **kwargs: bio_result,
            fuse_with_gemini_scores=lambda bio, obs, user_profile=None: (scores, posture),
        )
        fake_genai = SimpleNamespace(Client=lambda **kwargs: fake_client)
        with (
            patch.object(core, "genai", fake_genai),
            patch.object(core, "kb", fake_biomechanics),
            patch.object(core, "get_secret", return_value="test-key"),
            patch.object(core, "_research_kyudo_for_query", side_effect=_research_context),
            patch.object(core, "_video_user_context", return_value=""),
            patch.object(core, "_save_learned_research", save_research),
            patch.object(core, "_save_video_learning_record", save_video),
        ):
            events = list(core.analyze_media_stream(
                "guest_biomech_test",
                "射技動作分析AI（KYUDO-ANALYST）",
                "会の安定を見てください",
                b"fake image data",
                "practice.jpg",
            ))

        prompt = prompts[-1]
        self.assertIn("### 1. 🌟【美しく連動している筋肉と姿勢】", prompt)
        self.assertIn("### 2. 🧬【3D筋肉活動＆骨格連動の立体観察（見えた事実）】", prompt)
        self.assertIn("### 4. 🧪【自分で試せる工夫・実験プラン】", prompt)
        self.assertIn("wrist_flexion_extension_deg", observation_prompts[0])
        self.assertIn("thumb_index_opening_velocity_ratio_s", observation_prompts[0])
        self.assertIn("五重十文字", observation_prompts[0])
        self.assertIn("https://www.kyudo.jp/howto/syaho", observation_prompts[0])
        self.assertIn('"trunk_roll_cm": 2.0', observation_prompts[0])
        self.assertIn("弓・弦・矢が映像で見えない", observation_prompts[0])
        self.assertIn("五重十文字", prompt)
        self.assertIn("理想骨格との単純な一致だけで欠点と断定しない", prompt)
        self.assertEqual(events[0]["type"], "viz")
        self.assertEqual(events[0]["muscle_data"], scores)
        self.assertEqual(
            events[0]["kai_frame_b64"],
            base64.b64encode(b"\xff\xd8kai-frame\xff\xd9").decode("ascii"),
        )
        self.assertEqual(events[0]["kai_frame_t_sec"], 3.25)
        self.assertNotIn("kai_frame_b64", events[0]["posture_data"])
        token_text = "".join(event.get("text", "") for event in events)
        self.assertIn("https://example.org/kyudo-study", token_text)
        self.assertTrue(configs[0].tools)
        self.assertEqual(save_research.call_count, 1)
        self.assertEqual(save_video.call_args.args[-1][0]["url"], "https://example.org/kyudo-study")

    def test_media_stream_continues_after_midstream_503(self):
        scores = {"首肩の脱力(僧帽筋)": 80}
        posture = {"camera_angle": "front"}
        prompts = []

        class FakeModels:
            def generate_content(self, **kwargs):
                return SimpleNamespace(text=json.dumps({
                    "muscle_scores": scores,
                    "posture_3d": posture,
                    "visual_facts": "正面撮影",
                }, ensure_ascii=False))

            def generate_content_stream(self, **kwargs):
                prompts.append(kwargs["contents"][-1])
                if kwargs["model"] == "gemini-3.5-flash-lite":
                    yield SimpleNamespace(text="前半の解析結果。")
                    raise RuntimeError("503 UNAVAILABLE")
                yield SimpleNamespace(text="後半の具体的な指導。")

        fake_client = SimpleNamespace(models=FakeModels())
        fake_biomechanics = SimpleNamespace(
            is_cv_pose_available=lambda: False,
            fuse_with_gemini_scores=lambda bio, obs, user_profile=None: (scores, posture),
        )
        fake_genai = SimpleNamespace(Client=lambda **kwargs: fake_client)
        with (
            patch.object(core, "genai", fake_genai),
            patch.object(core, "kb", fake_biomechanics),
            patch.object(core, "get_secret", return_value="test-key"),
            patch.object(core, "_research_kyudo_for_query", side_effect=_research_context),
            patch.object(core, "_video_user_context", return_value=""),
            patch.object(core, "_save_learned_research"),
            patch.object(core, "_save_video_learning_record"),
        ):
            events = list(core.analyze_media_stream(
                "guest_stream_test",
                "射技動作分析AI（KYUDO-ANALYST）",
                "",
                b"fake image data",
                "practice.jpg",
            ))

        token_text = "".join(event["text"] for event in events if event["type"] == "token")
        self.assertIn("前半の解析結果。", token_text)
        self.assertIn("後半の具体的な指導。", token_text)
        self.assertNotIn("混雑しており", token_text)
        self.assertIn("表示済み", prompts[1])

    def test_media_stream_fuses_two_views_before_visual_observation(self):
        scores = {"首肩の脱力(僧帽筋)": 81}
        posture = {"camera_angle": "front"}
        observed_media = []
        extracted_paths = []

        class FakeModels:
            def generate_content(self, **kwargs):
                observed_media.extend(kwargs["contents"][:2])
                return SimpleNamespace(text=json.dumps({
                    "muscle_scores": scores,
                    "posture_3d": posture,
                    "visual_facts": "正面と側面を確認",
                }, ensure_ascii=False))

            def generate_content_stream(self, **kwargs):
                return iter([SimpleNamespace(text="2視点解析")])

        def extract(path, is_video, user_profile):
            extracted_paths.append((path, is_video))
            return {"available": True, "camera_angle": "front" if len(extracted_paths) == 1 else "side"}

        def fuse(front, side, user_profile=None):
            self.assertEqual(front["camera_angle"], "front")
            self.assertEqual(side["camera_angle"], "side")
            return {"available": True, "posture_3d": {"fusion_mode": "dual_view"}}

        fake_client = SimpleNamespace(models=FakeModels())
        fake_biomechanics = SimpleNamespace(
            is_cv_pose_available=lambda: True,
            extract_media_biomechanics=extract,
            fuse_dual_view_biomechanics=fuse,
            fuse_with_gemini_scores=lambda bio, obs, user_profile=None: (scores, posture),
        )
        fake_genai = SimpleNamespace(Client=lambda **kwargs: fake_client)
        with (
            patch.object(core, "genai", fake_genai),
            patch.object(core, "kb", fake_biomechanics),
            patch.object(core, "get_secret", return_value="test-key"),
            patch.object(core, "_research_kyudo_for_query", side_effect=_research_context),
            patch.object(core, "_video_user_context", return_value=""),
            patch.object(core, "_video_learning_hint", return_value=""),
            patch.object(core, "_save_learned_research"),
            patch.object(core, "_save_video_learning_record"),
        ):
            events = list(core.analyze_media_stream(
                "guest_two_view_test",
                "射技動作分析AI（KYUDO-ANALYST）",
                "",
                [(b"front image", "front.jpg"), (b"side image", "side.jpg")],
            ))

        self.assertEqual(len(extracted_paths), 2)
        self.assertEqual(extracted_paths[0][1:], (False,))
        self.assertEqual(extracted_paths[1][1:], (False,))
        self.assertEqual(len(observed_media), 2)
        self.assertEqual(events[0]["type"], "viz")

    def test_media_stream_uploads_both_video_files_to_gemini(self):
        uploaded_names = []
        deleted_names = []
        observed_media = []

        class FakeFiles:
            def upload(self, file):
                name = file.rsplit("\\", 1)[-1]
                uploaded_names.append(name)
                return SimpleNamespace(name=name, state=SimpleNamespace(name="ACTIVE"))

            def delete(self, name):
                deleted_names.append(name)

        class FakeModels:
            def generate_content(self, **kwargs):
                observed_media.extend(kwargs["contents"][:2])
                return SimpleNamespace(text=json.dumps({
                    "muscle_scores": {"首肩の脱力(僧帽筋)": 80},
                    "posture_3d": {"camera_angle": "front"},
                    "visual_facts": "2視点の動画",
                }, ensure_ascii=False))

            def generate_content_stream(self, **kwargs):
                return iter([SimpleNamespace(text="動画解析")])

        fake_client = SimpleNamespace(models=FakeModels(), files=FakeFiles())
        fake_biomechanics = SimpleNamespace(
            is_cv_pose_available=lambda: False,
            fuse_with_gemini_scores=lambda bio, obs, user_profile=None: (
                {"首肩の脱力(僧帽筋)": 80}, {"camera_angle": "front"},
            ),
        )
        fake_genai = SimpleNamespace(Client=lambda **kwargs: fake_client)
        with (
            patch.object(core, "genai", fake_genai),
            patch.object(core, "kb", fake_biomechanics),
            patch.object(core, "get_secret", return_value="test-key"),
            patch.object(core, "_research_kyudo_for_query", side_effect=_research_context),
            patch.object(core, "_video_user_context", return_value=""),
            patch.object(core, "_video_learning_hint", return_value=""),
            patch.object(core, "_save_learned_research"),
            patch.object(core, "_save_video_learning_record"),
        ):
            events = list(core.analyze_media_stream(
                "guest_video_upload_test",
                "射技動作分析AI（KYUDO-ANALYST）",
                "",
                [(b"front video", "front.mp4"), (b"side video", "side.webm")],
            ))

        self.assertEqual(len(uploaded_names), 2)
        self.assertEqual(len(observed_media), 2)
        self.assertEqual(deleted_names, uploaded_names)
        self.assertEqual(events[0]["type"], "viz")


class MediaApiTests(unittest.TestCase):
    def setUp(self):
        self.previous_override = main.app.dependency_overrides.get(main._resolve_user)
        main.app.dependency_overrides[main._resolve_user] = lambda: ("media_api_test", False)

    def tearDown(self):
        if self.previous_override is None:
            main.app.dependency_overrides.pop(main._resolve_user, None)
        else:
            main.app.dependency_overrides[main._resolve_user] = self.previous_override

    def _post_media(self, files):
        with (
            patch.object(main.core, "load_session_messages", return_value=[]),
            patch.object(main.core, "save_current_session", return_value={
                "id": "session_test", "title": "test", "updated_at": "now",
            }),
            patch.object(main.core, "analyze_media_stream", return_value=iter([
                {"type": "token", "text": "analysis"},
            ])) as analyze,
        ):
            response = TestClient(main.app).post(
                "/api/analyze/stream",
                data={"session_id": "session_test"},
                files=files,
            )
        return response, analyze

    def test_api_accepts_two_files_and_preserves_legacy_single_file_field(self):
        response, analyze = self._post_media([
            ("files", ("front.jpg", b"front", "image/jpeg")),
            ("files", ("side.mp4", b"side", "video/mp4")),
        ])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(analyze.call_args.args[3], [(b"front", "front.jpg"), (b"side", "side.mp4")])

        response, analyze = self._post_media({
            "file": ("legacy.jpg", b"legacy", "image/jpeg"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(analyze.call_args.args[3], [(b"legacy", "legacy.jpg")])


if __name__ == "__main__":
    unittest.main()
