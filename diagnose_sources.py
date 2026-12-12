"""出典が出ない原因を調べる。プロジェクトのフォルダで: python diagnose_sources.py"""
import importlib.util, os, pathlib, sys, time, traceback, urllib.parse, urllib.request

QUERY = " ".join(sys.argv[1:]) or "早気を直す方法"
problems = []

def bad(msg):
    problems.append(msg)
    print("  NG:", msg)

def short(exc):
    return f"{type(exc).__name__}: {str(exc)[:300]}"

print("[1] 本体の読み込み")
skip = {".venv", "venv", "env", "node_modules", "site-packages", ".git"}
found = [p for p in pathlib.Path(".").rglob("*.py")
         if not skip & set(p.parts) and p.name not in ("research_fix.py", "diagnose_sources.py")
         and "def _research_kyudo_for_query" in p.read_text(encoding="utf-8", errors="ignore")]
if not found:
    sys.exit("  本体が見つかりません。プロジェクトのフォルダに移動して実行してください。")
path = found[0].resolve()
print("  対象:", path, f"(候補 {len(found)} 件)")
sys.path[:0] = [str(path.parent), str(path.parent.parent)]
try:
    spec = importlib.util.spec_from_file_location("target", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
except Exception:
    traceback.print_exc()
    sys.exit("  読み込みに失敗しました。上のエラーを送ってください。")

fixed = hasattr(m, "_search_web_with_gemini")
print("  修正の適用:", "あり" if fixed else "なし", "/ 論文の制限秒数:", m._RESEARCH_DEADLINE_SEC)
if not fixed:
    bad("research_fix.py の置き換えが反映されていない（回答前のWeb検索がない）")

print("[2] 論文サイトへの接続")
primary, _, fallback = m._extract_kyudo_search_terms(QUERY)
print("  検索語:", primary, "/", fallback)
urls = {
    "J-STAGE": "https://api.jstage.jst.go.jp/searchapi/do?service=3&count=3&text=" + urllib.parse.quote(primary),
    "CiNii": "https://cir.nii.ac.jp/opensearch/articles?count=3&format=json&q=" + urllib.parse.quote(primary),
}
for name, url in urls.items():
    start = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "YUMIQA-KyudoAI/1.0"})
        body = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        sec = time.time() - start
        search = m._search_jstage_papers if name == "J-STAGE" else m._search_cinii_papers
        papers = search(primary, 3) or search(fallback, 3)
        kept = m._merge_research_sources(papers, [])[0]
        print(f"  {name}: 応答{sec:.1f}秒 {len(body)}文字 / 読み取り{len(papers)}件 / 絞り込み後{len(kept)}件")
        if sec > 4:
            bad(f"{name} の応答が遅く、本体の4秒制限を超える")
        if not papers:
            bad(f"{name} は応答したが0件（検索語か読み取り処理）")
            print("  応答の先頭:", body[:300].replace("\n", " "))
        elif not kept:
            bad(f"{name} の結果が関連語の絞り込みで全部除外された")
    except Exception as exc:
        bad(f"{name} に接続できない: {short(exc)}")

print("[3] GeminiのGoogle検索")
key = m.get_secret("GEMINI_API_KEY")
if m.genai is None:
    bad("google-genai が読み込めない（実行しているPythonがアプリと違う可能性）")
elif not key:
    bad("GEMINI_API_KEY が見つからない")
else:
    client = m.genai.Client(api_key=key, http_options=m.genai_types.HttpOptions(timeout=45_000))
    prompt = f"必ずGoogle検索を使って答えてください: {QUERY}（弓道）"
    for model in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"):
        for stream in (False, True):
            label = f"{model} ({'ストリーム' if stream else '一括'})"
            sources, queries, start = [], [], time.time()
            try:
                args = dict(model=model, contents=prompt, config=m._build_search_config(0.2, True))
                chunks = (client.models.generate_content_stream(**args) if stream
                          else [client.models.generate_content(**args)])
                seen = set()
                for chunk in chunks:
                    m._collect_grounding_from_response(chunk, seen, sources, queries)
                print(f"  {label}: {time.time()-start:.1f}秒 / 検索語{len(queries)}件 / 出典{len(sources)}件")
                if not sources:
                    bad(f"{label}: 呼び出しは成功したが出典0件" + ("（検索されていない）" if not queries else "（検索はされた）"))
            except Exception as exc:
                bad(f"{label}: {short(exc)}")

print("\n===== まとめ =====")
print("\n".join("- " + p for p in problems) or "問題は見つかりませんでした。アプリを再起動して [research] のログを確認してください。")
