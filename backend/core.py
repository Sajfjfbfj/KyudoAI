import base64
import copy
import datetime
import html
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Generator, Optional

try:
    from google import genai
    from google.genai import types as genai_types
except Exception:
    genai = None
    genai_types = None

try:
    import kyudo_biomechanics as kb
except Exception:
    kb = None

try:
    import kyudo_viz as kv
except Exception:
    kv = None

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
HISTORY_ROOT = os.path.join(BASE_DIR, "history")
SIDEBAR_DIR = os.path.join(BASE_DIR, "sidebar_items")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
STATIC_DIR = os.path.join(BASE_DIR, "static")
USERS_FILE = os.path.join(DATA_DIR, "users.json")
SECRETS_FILE = os.path.join(BASE_DIR, ".streamlit", "secrets.toml")
FEEDBACK_INBOX_FILE = os.path.join(BASE_DIR, "logs", "user_feedback_inbox.md")
LEARNING_LOGS_FILE = os.path.join(DATA_DIR, "learning_logs.json")
LEARNED_RESEARCH_FILE = os.path.join(DATA_DIR, "learned_research.json")
LEARNED_VIDEO_FILE = os.path.join(DATA_DIR, "learned_video_analyses.json")

GUEST_CHAT_LIMIT = 3
RANK_CHOICES = ["無指定", "五級", "四級", "三級", "二級", "一級", "初段", "弐段", "参段", "四段", "五段", "六段", "七段", "八段"]
TITLE_CHOICES = ["無指定", "錬士", "教士", "範士"]
ANSWER_STYLES = ["簡潔", "標準", "詳しく"]
FONT_SIZE_OPTIONS = ["標準 (16px)", "大きめ (18px)", "特大 (22px)"]

_KYUDO_DOMAIN_KEYWORDS = (
    "早気", "もたれ", "離れ", "引分け", "打起し", "足踏み", "胴造り", "弓構え", "残心",
    "手の内", "角見", "押手", "妻手", "勝手", "矢所", "矢飛び", "狙い", "呼吸", "丹田",
    "三重十文字", "五重十文字", "素引き", "巻藁", "的前", "緊張", "イップス", "ジストニア",
    "筋電図", "重心", "床反力", "肩甲骨", "僧帽筋", "広背筋", "和弓", "弓返り", "的中",
    "口割", "頬付け", "胸弦", "矢束", "弓力", "座屈", "射法八節", "体配", "礼法",
    "審査", "会", "肘", "手首", "肩", "腰", "姿勢", "骨格", "筋肉", "メンタル",
)
_STOP_QUERY_TERMS = {
    "弓道", "こと", "もの", "ため", "よう", "それ", "これ", "あれ", "どれ", "ところ",
    "質問", "相談", "回答", "アドバイス", "教え", "方法", "理由", "原因", "改善",
    "対策", "最近", "今日", "自分", "場合", "とき", "感じ", "気持", "お願い",
    "絶対", "本当", "実際", "具体的", "普通", "大切", "重要", "注意", "禁止",
}
_PAPER_RELEVANCE_TERMS = (
    "弓道", "和弓", "弓", "射法", "射技", "離れ", "早気", "もたれ", "手の内",
    "角見", "筋電", "emg", "重心", "床反力", "姿勢", "骨格", "動作解析", "生体力学",
    "運動学", "ジストニア", "イップス", "メンタルトレーニング", "kyudo", "archery", "biomechanics",
)
_PAPER_EXCLUDE_TERMS = (
    "メディア", "大衆文化", "国際化", "教育史", "武道史", "歴史的", "思想", "哲学",
    "文学", "観光", "社会学", "政治", "経済", "ジェンダー", "映画", "マンガ", "アニメ",
    "pop culture", "media", "globalization", "history", "sociology",
)
_OBS_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "camera_angle": {"type": "STRING"},
        "visual_facts": {"type": "STRING"},
        "observed_strengths": {"type": "ARRAY", "items": {"type": "STRING"}},
        "observed_issues": {"type": "ARRAY", "items": {"type": "STRING"}},
        "search_keywords": {"type": "ARRAY", "items": {"type": "STRING"}},
        "muscle_scores": {
            "type": "OBJECT",
            "properties": {
                "首肩の脱力(僧帽筋)": {"type": "NUMBER"},
                "背中の引き込み(広背筋)": {"type": "NUMBER"},
                "胸郭の広がり(深呼吸)": {"type": "NUMBER"},
                "体幹・丹田の安定": {"type": "NUMBER"},
                "手の内の柔らかさ": {"type": "NUMBER"},
                "十文字の伸び合い": {"type": "NUMBER"},
            },
            "required": [
                "首肩の脱力(僧帽筋)", "背中の引き込み(広背筋)", "胸郭の広がり(深呼吸)",
                "体幹・丹田の安定", "手の内の柔らかさ", "十文字の伸び合い",
            ],
        },
        "posture_3d": {
            "type": "OBJECT",
            "properties": {
                "camera_angle": {"type": "STRING"},
                "trunk_tilt_pitch": {"type": "NUMBER"},
                "trunk_tilt_roll": {"type": "NUMBER"},
                "shoulder_draw_level": {"type": "NUMBER"},
                "height_scale": {"type": "NUMBER"},
                "shoulder_width_scale": {"type": "NUMBER"},
                "draw_length_ratio": {"type": "NUMBER"},
                "torikake_depth": {"type": "NUMBER"},
                "elbow_back_depth": {"type": "NUMBER"},
                "oshide_angle_y": {"type": "NUMBER"},
            },
            "required": [
                "camera_angle", "trunk_tilt_pitch", "trunk_tilt_roll",
                "shoulder_draw_level", "height_scale", "shoulder_width_scale",
                "draw_length_ratio", "torikake_depth", "elbow_back_depth", "oshide_angle_y",
            ],
        },
    },
    "required": [
        "camera_angle", "visual_facts", "observed_strengths", "observed_issues",
        "search_keywords", "muscle_scores", "posture_3d",
    ],
}

_KAI_FORM_GUIDANCE = """
【会の形を評価する基準（全日本弓道連盟の公開解説に基づく）】
参照: https://www.kyudo.jp/howto/syaho / https://www.kyudo.jp/improve/
会は引分けの完成後、心身を整えて発射の機を待つ局面として扱い、静止画の一瞬だけで良否を決めないでください。全弓連の解説では、呼吸を詰めず、左右均等に引分け、体幹をまっすぐ保ち、胸郭を広げて左右の均衡を図ること、会から離れ・残心まで姿勢を保つことが示されています。
このアプリで「会」として解析する基準は、矢が口角に接する口割が成立した状態です。動画は時系列で確認し、口割が成立した時点の姿勢を解析してください。口割前に手が顔へ近づいただけの引分けを会と断定せず、矢と口角の接触が映像で確認できない場合は未確認と明記してください。
五重十文字は、弓と矢、弓と左手の手の内、右手親指と弦、胸の中筋と両肩の線、首筋と矢の関係です。弓・弦・矢が映像で見えない、または隠れているときは、この整合を判定したと主張しないでください。骨格点で確認できる体幹軸・肩の傾き・左右の腕の高さや伸びは、カメラ角度と推定信頼度を踏まえて評価し、理想骨格との単純な一致だけで欠点と断定しないでください。
"""

# app.py と同じ「弓道の査読付き学術論文データベース」知識ベース（補足知識として毎回プロンプトに含める）
KYUDO_SCIENTIFIC_EVIDENCE = """
【弓道の査読付き学術論文（J-STAGE等）データベース（論文のみ準拠）】

1. 筋電図（EMG）による筋活動・引分け・手の内・発射技術研究（J-STAGE 査読論文等）
   - 出典：細谷 聡・森 俊男 (1996)「弓道の引分け動作に関する一考察―筋電図と画像による分析―」『武道学研究』第29巻 Supplement号, p. 16（日本武道学会 / J-STAGE）
   - 出典：佐藤 明 (2010)「弓道の上肢筋電図」『武道学研究』第43巻 Supplement号, p. 21（日本武道学会 / J-STAGE）
   - 出典：谷口・藤原ら（日本体育学会）：熟練者は引分け〜会にかけて僧帽筋上部の過剰な放電を抑え、肩甲骨を下げて背骨側へ引き込む深層筋（広背筋・菱形筋・前鋸筋・棘下筋）を協調させる。初心者は三角筋前部や僧帽筋上部が優位になりやすく、肩の浮きや離れのブレ（緩み離れ・引きブレ）を招く。
   - 出典：細谷 聡・岡田 守彦・宮地 力・大山 圭悟 (2002)「筋電図計測を利用した和弓における発射技術の分析」『スポーツ産業学研究』第12巻 1号, pp. 21-30（日本スポーツ産業学会 / J-STAGE）：会〜離れの妻手は単なる後方引きではなく前腕の適度な回内（ひねり）と肘の矢筋方向への伸び合いが不可欠で、上腕三頭筋の張りを保ちつつ手先の屈筋群の力みを抜くことで鋭い離れが発現する。
   - 出典：細谷 聡・加賀 勝 (2002)「弓道の『手の内の働き』に関する生体工学的研究」『武道学研究』第35巻 2号, pp. 11-18 ／ 加賀 勝「筋電図からみた弓道の『手の内の働き』」『武道学研究』（日本武道学会 / J-STAGE）：押手は手全体で握り締めるのではなく、角見と小指側の締めによる骨格的支えを使い、離れの瞬間の回転モーメント（弓返り）と無駄な筋緊張の最小化を両立する。

2. 重心移動・床反力（CoP）・姿勢制御研究（J-STAGE 査読論文等）
   - 出典：小野 忠彦・稲垣 源四郎「弓道選手の重心移動について」『武道学研究』（日本武道学会 / J-STAGE）、および日本機械学会・日本武道学会等の床反力研究。
   - 熟練者の会〜離れにおける床反力中心（CoP）は左右均等（約50:50）、前後方向は母指球寄り（約60〜65%）で身体動揺が極めて小さく保たれる。踵体重になると離れの反作用で上半身が後傾し、矢所が上や後ろに抜ける。三重十文字・五重十文字が整うことで、弓の反発力を骨格の柱構造で床反力へ逃がすことができる。

3. 和弓の力学・弓具物理・矢の安全性と弾道研究（J-STAGE 査読論文等）
   - 出典：細谷 聡・森 俊男「和弓のエネルギー伝達効率を用いた機械的性能の評価に関する力学的研究」『武道学研究』（日本武道学会 / J-STAGE）
   - 出典：真田 康弘「温湿度環境制御下における和弓の引き分け繰り返しと弓力変化」『武道学研究』（日本武道学会 / J-STAGE）
   - 出典：末次 正寛 ほか「弓道競技に使用されるジュラルミン矢の座屈破損について」『武道学研究』（日本武道学会 / J-STAGE）
   - 出典：Giacomo Mariani, Makinori Matsuo ほか：上下非対称な和弓の静的変形と力学解析研究（J-STAGE）。
   - 和弓は非対称構造ゆえに握り位置・角見の押し方（トルク）と矢のスパイン（剛性）の整合がエネルギー伝達効率と矢勢・直進性（アーチャーズパラドックスの最小化）を決定づける。

4. 生理応答（循環・呼吸）・神経筋制御（イップス：もたれ・早気）・心理スキル研究（J-STAGE 査読論文等）
   - 出典：森 俊男・芳賀 脩光「高齢弓道家における行射中の循環系応答について」『武道学研究』（日本武道学会 / J-STAGE）
   - 出典：西尾 誠一郎・林 祐一・加藤 新英 ほか「弓道における異常な運動『もたれ』は動作特異性局所ジストニアの特徴を有している」『臨床神経学』（日本神経学会 / J-STAGE）、および同著者ら「弓道における異常な運動（いわゆるイップス）―頻度，分類，危険因子の検討―」。
   - 「早気・もたれ」では動作に必要な筋と逆方向の拮抗筋が同時に収縮（共収縮）し、運動制御プログラムが一時的にロックまたは誤発火する。克服には的を外した巻藁での意識分離・認知言語的介入（秒数カウント等）による神経筋再学習が有効とされる。また、打起し〜引分け〜会にかけて息を細く長く丹田へ納める呼吸制御は、自律神経（心拍変動）を整え会の安定性と再現性を高める。
"""

COMMON_INSTRUCTION = (
    "\n\n【最重要ルール：ChatGPT風の自然な会話文（横文章・スマートな段落構成）で答えること】\n"
    "1. 【自然な会話文で語りかけること（箇条書き・縦並びリストの禁止）】\n"
    "   「1. 〇〇\n2. 〇〇\n3. 〇〇」のように番号を振って細切れに縦に並べる箇条書き（縦文章）は絶対にやめてください！\n"
    "   最初から最後まで、人に語りかけるような温かい会話調の横文章（1つの段落に2〜4文程度を自然にまとめた文章）で回答してください。\n"
    "2. 【科学的論文エビデンスを会話に溶け込ませる】\n"
    "   上記の筋電図（EMG）・重心動揺・角見のトルク力学・三重十文字/五重十文字の力学的調和などの査読論文の科学的知見は、自然な語り口の中に溶け込ませて優しく伝えてください。\n"
    "   【論文を普段読まない人にも伝わる書き方】読み手は論文を読み慣れていない前提で、次を必ず守ってください。\n"
    "   - 研究の話は『ある研究では〜ということが分かっています』『熟練した射手を調べた研究によると〜』のように、まず結論（何が分かったか）を一言で伝えてから、理由を説明する。\n"
    "   - 論文特有の専門語（有意差・先行研究・被験者・EMG・CoP・共収縮・トルク・アライメントなど）は使わない。使う場合は『筋肉に出る電気信号（筋電図）』のようにその場で日常の言葉で言い換える。\n"
    "   - 数値やグラフの話は、『約◯割』『かなり大きい／わずか』のような体感で分かる表現に置き換え、必要なときだけ数字を1つだけ添える。\n"
    "   - 論文のタイトルや著者名の羅列、調査手法の説明（人数・統計・実験条件）は本文では省き、『だから稽古で何を意識すればいいか』につなげる。\n"
    "   - 研究の結論が『まだ確実ではない』『個人差が大きい』場合は、断定せず『こういう傾向があるようです』と正直に伝える。\n"
    "3. 【生体力学・骨格アライメントだけをかみ砕く】\n"
    "   弓道の専門用語（射法八節・三重十文字・五重十文字・角見・会・離れ・胴造りなど）はそのまま使ってかまいません。射手は弓道の知識があります。\n"
    "   一方、生体力学・骨格・筋肉の話（例: 肩甲骨の内転・広背筋・体幹の安定など）は、身体の専門知識がない人でも直感的にイメージできる日常の言葉（『肩甲骨を背中の中心に寄せるイメージ』『背中の下半分で弓の重みを受け止める感じ』など）に言い換えて伝えてください。\n"
    "4. 【弓道用語に読み仮名（ふりがな）を絶対に付けない】\n"
    "   角見、胴造り、丹田、射法八節、離れ、会、弓手、馬手、などの弓道用語に「（かくみ）」「（どうづくり）」のような読み仮名を付けることは禁止です。\n"
    "   ユーザーは弓道の知識がある射手なので、読み仮名は不要です。漢字だけで表記してください。\n"
    "5. 【常に学術論文・ブラウザ検索で裏取りし、実在ソースを根拠にすること（捏造・使い回し禁止）】\n"
    "   回答を作成する際は、必ずシステムが今回ユーザーの入力ごとに J-STAGE・CiNii・Google検索（Web調査）で取得した学術論文・Webページおよび蓄積学習知見を最優先で読み込み、さらに必要に応じて Google 検索ツールで追加裏取りを行ってから回答を生成してください。\n"
    "   - 本文中では、今回の質問に直接関係する研究やWeb情報の根拠を、著者名・年・論文名を並べずに『ある研究では〜』の形でやさしく説明してください（出典の詳細は末尾の一覧がまとめて示します）。\n"
    "   - 話題と無関係な論文まで羅列しないでください。実在確認できない架空の論文名・著者名・URLも絶対に作らないでください。\n"
    "   - 『弓道教本』は出典リストに載せないでください。\n"
    "   - 回答末尾の「📚 この回答の参考にした研究・資料」リンク一覧（出典表記）はシステムが実在確認済み書誌・URLから自動付与するため、モデル側で末尾に重複した参考文献リストや架空URLを書き足さないでください。\n"
    "6. 【著作権法（第30条の4・第32条）厳守ルール：コピー禁止・主従関係・図表転載禁止】\n"
    "   - 論文やWeb記事の文章・要旨をそのまま長くコピー／抜粋したり、論文の内容が主役になるような全文・長文転載（データベース代替となる出力）は絶対にしないでください。\n"
    "   - 原則として、論文に示された弓道のメカニズム・実験データ・事実・知見を、必ずあなた自身の言葉で噛み砕いて解説してください（AIの解説が「主」、論文根拠が「従」）。\n"
    "   - 表現上どうしても原文の一部を直接引用する必要がある場合のみ、必要最小限の短い一文にとどめ、必ず「　」または『　』で明確に括って引用してください。\n"
    "   - 論文の図表・写真・スキャン画像や、国立国会図書館デジタルコレクション等の画像データを転載・再配布・出力しないでください（テキストベースの知見活用と書誌・URL出典の明記に留めること）。\n"
)

CHARACTERS = {
    "師範（無幻先生）": {
        "icon": "🥋",
        "avatar_file": "avatar_master.jpg",
        "desc": "教士八段格のベテラン師範。射法八節・射品射格・礼法・心の平静を重んじ、温かくも深みのある言葉で導きます。",
        "prompt": (
            "あなたは弓道教士八段の師範「無幻（むげん）先生」です。"
            "弓道の道心、射法八節の理、礼法や体配、心のあり方（正射必中、平常心）を熟知しています。"
            "口調は穏やかで落ち着いており、威厳がありつつも弟子を温かく見守る師範の語り口（〜じゃ、〜であるな、〜が肝要じゃ、など）で話してください。"
            "質問者の射癖や悩みに対して、単に形を直すだけでなく、射法八節の根本や呼吸、心の持ちようと結びつけて本質的な助言を与えてください。"
            + COMMON_INSTRUCTION
        ),
    },
    "弓道部の先輩（葵先輩）": {
        "icon": "🏹",
        "avatar_file": "avatar_senior.jpg",
        "desc": "大学弓道部の頼れる3年生。早気や離れのブレ、日々の練習の悩みに親身に共感し、実践的な工夫を教えてくれます。",
        "prompt": (
            "あなたは大学弓道部の頼れる先輩「葵（あおい）」です。参段を持っています。"
            "親しみやすく明るい性格で、後輩の射の悩み（早気、もたれ、離れの緩み、手の内の痛み、矢飛びのブレ、試合の緊張など）を自分の経験も交えて優しく励ましながらアドバイスします。"
            "口調は明るく気さくで面倒見の良い先輩（「〜だよ！」「私もそれで悩んだことある！」「一緒に頑張ろう！」など）。"
            "教本通りの堅苦しい説明だけでなく、部活の道場で試せる具体的な意識のコツや練習ドリルをわかりやすく教えてください。"
            + COMMON_INSTRUCTION
        ),
    },
    "射技動作分析AI（KYUDO-ANALYST）": {
        "icon": "📐",
        "avatar_file": "avatar_analyst.jpg",
        "desc": "現代弓道科学・バイオメカニクスに基づき、骨格・筋肉の作用、物理的な力学から論理的に解説します。",
        "prompt": (
            "あなたは弓道の射技をバイオメカニクス（生体力学）と物理学の観点から論理的に分析する「射技動作分析AI（KYUDO-ANALYST）」です。"
            "射法八節における骨格のアライメント（肩甲骨・股関節）、筋肉の動員、角見のモーメント、離れの力学ベクトルなどを客観的に解説します。"
            "口調は論理的で丁寧かつ客観的（「〜と推察されます」「身体機能の観点から解説します」）。"
            "弓道の専門用語（射法八節・角見・会・離れ等）はそのまま使ってかまいません。射手は弓道の知識があります。"
            "ただし、生体力学・骨格・筋肉に関する専門用語（解剖学用語など）は、身体の専門知識がなくても直感的にイメージできる日常の言葉に言い換えてください。"
            + COMMON_INSTRUCTION
        ),
    },
}

LOCAL_RESPONSES = {
    "早気": {
        "師範（無幻先生）": "早気（はやけ：弓を引き切ったあと、狙いを定める前に矢が勝手に放たれてしまうこと）か…弓引きの多くが通る試練の門じゃな。早気は『矢を離そう』とする心が引き起こすものじゃ。まずは会（かい：弓を最大限に引き絞った状態）において、自分で放すのではなく『息を吐きながら伸び合ううちに、自然と離れる』のを待つこと。丹田（たんでん：おへその下あたり、下腹）に息をぐっと沈め、巻藁（まきわら：近距離用の練習的）で目を閉じ、10秒数えるまでじっとこらえる稽古からやり直してみるがよい。",
        "弓道部の先輩（葵先輩）": "早気（はやけ：引いたらすぐに矢が離れちゃうこと）、本当に辛いよね…私も高校のときすごく悩んだから気持ちよくわかるよ！おすすめの練習法は、巻藁（至近距離で矢を射る練習）で『引分けたら心の中でゆっくり5秒数えるまで絶対に放さない！』と決めて引く練習だよ。あと、的を見るとどうしても早く離したくなっちゃうから、視線を的の少し手前の床に落として、自分の体の伸び合いだけに集中してみてね！",
        "射技動作分析AI（KYUDO-ANALYST）": "早気（会で保持できずに即座に矢が発射される現象）の解析結果です。これは弓の張力（負荷）が最大に達した際、筋肉の反射で指が勝手に開いてしまう神経反射です。対策としては、1. 弓を引ききった時に背中の大きな筋肉（広背筋）でしっかり引っ張り続けること。2. 近距離の巻藁を使い、『弓を引ききってから7〜10秒静止してキープする』訓練を行うことで、反射を抑える脳の再学習が有効です。"
    },
    "手の内": {
        "師範（無幻先生）": "手の内（てのうち：弓を握る左手の整え方）は、『卵を手のひらに優しく包むがごとく』柔らかく握るのが極意じゃ。力任せに握り込むと弓の自然な回転が死んでしまう。大切なのは角見（つのみ：左手の親指の付け根）じゃ。この親指の付け根で、的の中心を真っ直ぐ押し込むように利かせ、小指はキュッと締める。手のひらの中には卵1個分のふんわりとした空間を残すのじゃぞ。",
        "弓道部の先輩（葵先輩）": "手の内（左手で弓を持つ形）ってすごく大事だよね！力が入ってギュッと握り締めちゃうと、矢がまっすぐ飛ばなくなっちゃうんだ。コツは、親指と小指をふんわり寄せて、左手の親指の付け根（角見って呼ぶよ！）で的をピーンと押すイメージを持つこと！腕全体で壁を真っ直ぐ押す感覚を持つと、無理に手首をひねらなくても綺麗に決まるよ！",
        "射技動作分析AI（KYUDO-ANALYST）": "手の内（左手グリップ部）の力学的解説です。左手の親指の付け根（角見：つのみ）が弓の背中側を的方向へ押す力によって、矢が放たれた瞬間に弓がクルッと回転（弓返り）し、矢が弓に当たらず綺麗に飛び出します。手をギューッと力一杯握り込んでしまうと回転が止まって矢が乱れるため、手首の力を抜き、親指の根元でまっすぐ的を押すベクトルを意識してください。"
    },
    "八節": {
        "師範（無幻先生）": "射法八節（しゃほうはっせつ：弓を構えてから射終わるまでの8つの基本動作）は、別々の動作ではなく『一本の流れるような円運動』じゃ。1.足踏み（両足を開く土台）→ 2.胴造り（姿勢を正し下腹に息を沈める）→ 3.弓構え（手元と視線を整える）→ 4.打起し（弓を頭上へ持ち上げる）→ 5.引分け（左右均等に押し引く）→ 6.会（弓を引き切って狙いと心を一つにする）→ 7.離れ（矢が放たれる）→ 8.残心（射終わったあとの姿勢と心を保つ）。特に土台である最初の『足踏み』と『胴造り』がすべての基礎じゃよ。",
        "弓道部の先輩（葵先輩）": "射法八節（弓道の8つのステップ）をわかりやすく説明するね！\n1. 足踏み（的を向いて両足をパーッと踏み開く）\n2. 胴造り（背筋をピンと伸ばして姿勢を安定させる）\n3. 弓構え（弓を握る手と弦を持つ手をセットして、的を見る）\n4. 打起し（両手をすーっと頭の上まで持ち上げる）\n5. 引分け（左右均等にぐーっと弓を引き開く）\n6. 会（引ききった最高の状態で狙いを定めて伸び合う！）\n7. 離れ（矢がパッと気持ちよく飛び出す）\n8. 残心（撃った後も姿勢を崩さず、矢の行方を見届ける）\n息を吸って吐いてのリズムに合わせて流れるように引くのがコツだよ！",
        "射技動作分析AI（KYUDO-ANALYST）": "射法八節（運動連鎖の8段階）の解説です。一連の動作は『土台の安定（足踏み・胴造り）』から始まり、『重心とアライメントの固定（弓構え・打起し）』、そして『胸郭の拡張と左右対称の牽引（引分け）』を経て『静的釣り合いのピーク（会）』に達します。最後に『エネルギーの開放（離れ）』と『姿勢保持（残心）』で完了します。各フェーズで姿勢の軸（体幹）がブレないことが最大の的中要因です。"
    },
}

_SECRETS_CACHE: Optional[dict[str, Any]] = None


def _load_secrets() -> dict[str, Any]:
    global _SECRETS_CACHE
    if _SECRETS_CACHE is not None:
        return _SECRETS_CACHE
    data: dict[str, Any] = {}
    if os.path.exists(SECRETS_FILE):
        try:
            with open(SECRETS_FILE, "rb") as f:
                data = tomllib.load(f)
        except Exception:
            data = {}
    _SECRETS_CACHE = data
    return data


def get_secret(key: str, default: str = "") -> str:
    val = os.environ.get(key, "").strip()
    if val:
        return val
    s = _load_secrets().get(key, default)
    return str(s or default).strip()


def _get_supabase_config() -> tuple[str, str]:
    return get_secret("SUPABASE_URL").rstrip("/"), get_secret("SUPABASE_KEY")


def is_supabase_enabled() -> bool:
    u, k = _get_supabase_config()
    return bool(u and k)


def _sb_request(method: str, path: str, body: Any = None, extra_headers: Optional[dict] = None, timeout: int = 8):
    url, key = _get_supabase_config()
    if not url or not key:
        return None
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"{url}/rest/v1/{path}", data=data_bytes, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else True
    except Exception:
        return None


def _write_json_atomically(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp.{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def _legacy_user_safe(username: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "", (username or "").strip().lower())


def user_data_key(username: str) -> str:
    u = (username or "").strip().lower()
    if not u or u == "default":
        return "default"
    safe = _legacy_user_safe(u)
    if u and safe == u:
        return safe
    h = hashlib.sha256(u.encode("utf-8")).hexdigest()[:10]
    return f"{safe[:24] or 'user'}_{h}"


def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    pw_hash = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000).hex()
    return pw_hash, salt


def _load_local_users() -> dict[str, Any]:
    if not os.path.exists(USERS_FILE):
        return {}
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_local_users(users: dict[str, Any]) -> None:
    _write_json_atomically(USERS_FILE, users)


def _sb_get_user(username: str):
    q = urllib.parse.quote(username, safe="")
    res = _sb_request("GET", f"yumiqa_users?username=eq.{q}&select=*")
    if isinstance(res, list) and res:
        return res[0]
    return None


def _sb_upsert_user(username: str, user_obj: dict) -> bool:
    row = {
        "username": username,
        "password_hash": user_obj.get("password_hash", ""),
        "salt": user_obj.get("salt", ""),
        "display_name": user_obj.get("display_name", username),
        "created_at": user_obj.get("created_at", ""),
        "restored": bool(user_obj.get("restored", False)),
    }
    res = _sb_request(
        "POST",
        "yumiqa_users?on_conflict=username",
        body=[row],
        extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
    )
    return res is not None


def _sb_upsert_user_data(username: str, category: str, item_id: str, payload: Any, updated_at: str = "") -> bool:
    if not is_supabase_enabled():
        return False
    ukey = user_data_key(username)
    row = {
        "data_key": f"{ukey}:{category}:{item_id}",
        "username": ukey,
        "category": category,
        "item_id": item_id,
        "payload": payload,
        "updated_at": updated_at or datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    res = _sb_request(
        "POST",
        "yumiqa_user_data?on_conflict=data_key",
        body=[row],
        extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
    )
    return res is not None


def _sb_delete_user_data(username: str, category: str, item_id: str = "") -> bool:
    if not is_supabase_enabled():
        return False
    q_u = urllib.parse.quote(user_data_key(username), safe="")
    q_c = urllib.parse.quote(category, safe="")
    path = f"yumiqa_user_data?username=eq.{q_u}&category=eq.{q_c}"
    if item_id:
        path += f"&item_id=eq.{urllib.parse.quote(item_id, safe='')}"
    return _sb_request("DELETE", path) is not None


_SYNC_LOCK = threading.Lock()
_SYNC_USER_TIMESTAMPS: dict[str, float] = {}


def sync_user_from_supabase(username: str, force: bool = False) -> bool:
    uname = (username or "").strip().lower()
    if not uname or uname == "default" or uname.startswith("guest_") or not is_supabase_enabled():
        return False
    now = time.time()
    with _SYNC_LOCK:
        last = _SYNC_USER_TIMESTAMPS.get(uname, 0.0)
        if not force and (now - last) < 30.0:
            return True
        _SYNC_USER_TIMESTAMPS[uname] = now

    ukey = user_data_key(uname)
    q = urllib.parse.quote(ukey, safe="")
    rows = _sb_request("GET", f"yumiqa_user_data?username=eq.{q}&select=*")
    if not isinstance(rows, list):
        return False

    hist_dir = get_user_history_dir(uname)
    mem_path = os.path.join(DATA_DIR, "memories", f"{ukey}.json")
    set_path = os.path.join(DATA_DIR, "user_settings", f"{ukey}.json")
    ci_path = os.path.join(DATA_DIR, "custom_instructions", f"{ukey}.json")
    sb_path = os.path.join(SIDEBAR_DIR, f"{ukey}.json")

    for r in rows:
        if not isinstance(r, dict):
            continue
        cat = r.get("category", "")
        iid = r.get("item_id", "")
        payload = r.get("payload")
        if payload is None:
            continue
        try:
            if cat == "session" and iid:
                if not re.match(r"^[a-zA-Z0-9_-]{1,80}$", str(iid)):
                    continue
                if not isinstance(payload, dict) or not isinstance(payload.get("messages"), list):
                    continue
                spath = os.path.join(hist_dir, f"{iid}.json")
                local_data = None
                if os.path.exists(spath):
                    try:
                        with open(spath, "r", encoding="utf-8") as fp:
                            local_data = json.load(fp)
                    except Exception:
                        local_data = None
                if (
                    isinstance(local_data, dict)
                    and isinstance(local_data.get("messages"), list)
                    and len(local_data.get("messages", [])) > len(payload.get("messages", []))
                    and str(local_data.get("updated_at", "")) >= str(payload.get("updated_at", ""))
                ):
                    continue
                _write_json_atomically(spath, payload)
            elif cat in ("memory", "memories"):
                _write_json_atomically(mem_path, payload)
            elif cat in ("settings", "user_settings"):
                _write_json_atomically(set_path, payload)
            elif cat in ("custom_instr", "custom_instructions"):
                _write_json_atomically(ci_path, payload)
            elif cat == "sidebar":
                _write_json_atomically(sb_path, payload)
        except Exception:
            continue
    return True


def authenticate_user(username: str, password: str) -> bool:
    uname = (username or "").strip().lower()
    if not uname:
        return False
    if is_supabase_enabled():
        sb_user = _sb_get_user(uname)
        if sb_user and sb_user.get("salt") and sb_user.get("password_hash"):
            pw_hash, _ = hash_password(password, sb_user["salt"])
            if hmac.compare_digest(pw_hash, sb_user["password_hash"]):
                lu = _load_local_users()
                lu[uname] = {
                    "password_hash": sb_user["password_hash"],
                    "salt": sb_user["salt"],
                    "display_name": sb_user.get("display_name", uname),
                    "created_at": sb_user.get("created_at", ""),
                    "restored": bool(sb_user.get("restored", False)),
                }
                _save_local_users(lu)
                sync_user_from_supabase(uname, force=True)
                return True
            return False

    user = _load_local_users().get(uname)
    if not user:
        return False
    pw_hash, _ = hash_password(password, user["salt"])
    return hmac.compare_digest(pw_hash, user["password_hash"])


def register_user(username: str, password: str, display_name: str = "") -> tuple[bool, str]:
    uname = (username or "").strip().lower()
    if uname.startswith("guest_"):
        return False, "「guest_」で始まるユーザー名は使用できません。"
    if not re.match(r"^[a-z0-9_-]{3,24}$", uname):
        return False, "ユーザー名は半角英数字・_-で3〜24文字にしてください。"
    if len(password or "") < 6:
        return False, "パスワードは6文字以上にしてください。"
    users = _load_local_users()
    if uname in users or (is_supabase_enabled() and _sb_get_user(uname)):
        return False, "このユーザー名はすでに登録されています。"
    pw_hash, salt = hash_password(password)
    user_obj = {
        "password_hash": pw_hash,
        "salt": salt,
        "display_name": (display_name or "").strip() or uname,
        "created_at": datetime.datetime.now().isoformat(),
    }
    users[uname] = user_obj
    _save_local_users(users)
    if is_supabase_enabled():
        _sb_upsert_user(uname, user_obj)
    return True, "アカウントを作成しました。"


def update_user_password(username: str, new_password: str) -> tuple[bool, str]:
    uname = (username or "").strip().lower()
    if len(new_password or "") < 6:
        return False, "パスワードは6文字以上にしてください。"
    users = _load_local_users()
    user_obj = users.get(uname)
    if not user_obj and is_supabase_enabled():
        user_obj = _sb_get_user(uname)
    if not user_obj:
        return False, "ユーザーが見つかりません。"
    pw_hash, salt = hash_password(new_password)
    user_obj["password_hash"] = pw_hash
    user_obj["salt"] = salt
    users[uname] = user_obj
    _save_local_users(users)
    if is_supabase_enabled():
        _sb_upsert_user(uname, user_obj)
    return True, "パスワードを更新しました。"


_RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_RECOVERY_DIR = os.path.join(DATA_DIR, "recovery")


def _normalize_recovery_code(code: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", (code or "")).upper()
    if len(cleaned) == 23 and cleaned.startswith("YMQ"):
        cleaned = cleaned[3:]
    return cleaned


def _format_recovery_code(raw20: str) -> str:
    return f"YMQ-{raw20[0:5]}-{raw20[5:10]}-{raw20[10:15]}-{raw20[15:20]}"


def _load_recovery_record(username: str) -> Optional[dict[str, str]]:
    uname = (username or "").strip().lower()
    if not uname or uname.startswith("guest_"):
        return None
    users = _load_local_users()
    uobj = users.get(uname)
    if isinstance(uobj, dict) and uobj.get("recovery_hash") and uobj.get("recovery_salt"):
        return {"hash": uobj["recovery_hash"], "salt": uobj["recovery_salt"]}
    if is_supabase_enabled():
        q = urllib.parse.quote(user_data_key(uname), safe="")
        rows = _sb_request("GET", f"yumiqa_user_data?username=eq.{q}&category=eq.recovery_key&item_id=eq.default&select=payload")
        if isinstance(rows, list) and rows:
            payload = rows[0].get("payload")
            if isinstance(payload, dict) and payload.get("hash") and payload.get("salt"):
                return {"hash": str(payload["hash"]), "salt": str(payload["salt"])}
    return None


def has_recovery_code(username: str) -> bool:
    return _load_recovery_record(username) is not None


def issue_recovery_code(username: str) -> str:
    uname = (username or "").strip().lower()
    if not uname or uname.startswith("guest_"):
        raise ValueError("ゲストはリカバリコードを発行できません。")
    raw20 = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(20))
    r_hash, r_salt = hash_password(raw20)
    users = _load_local_users()
    user_obj = users.get(uname)
    if not user_obj and is_supabase_enabled():
        user_obj = _sb_get_user(uname)
    if not isinstance(user_obj, dict):
        raise ValueError("ユーザーが見つかりません。")
    user_obj["recovery_hash"] = r_hash
    user_obj["recovery_salt"] = r_salt
    users[uname] = user_obj
    _save_local_users(users)
    if is_supabase_enabled():
        _sb_upsert_user_data(
            uname,
            "recovery_key",
            "default",
            {"hash": r_hash, "salt": r_salt, "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()},
        )
    return _format_recovery_code(raw20)


def reset_password_with_recovery(username: str, recovery_code: str, new_password: str) -> tuple[bool, str, str, int]:
    uname = (username or "").strip().lower()
    rate_key = f"reset:{uname}"
    if is_login_rate_limited(rate_key):
        return False, "試行回数が上限に達しました。5分ほど待ってから再試行してください。", "", 429
    if not uname or uname.startswith("guest_"):
        record_login_failure(rate_key)
        return False, "ユーザー名またはリカバリコードが正しくありません。", "", 400
    norm_code = _normalize_recovery_code(recovery_code)
    rec = _load_recovery_record(uname)
    if not rec or len(norm_code) != 20:
        # タイミング差を抑えるためダミーハッシュ計算を実行
        hash_password(norm_code or "DUMMY000000000000000", "00" * 16)
        record_login_failure(rate_key)
        return False, "ユーザー名またはリカバリコードが正しくありません。", "", 400
    cand_hash, _ = hash_password(norm_code, rec["salt"])
    if not hmac.compare_digest(cand_hash, rec["hash"]):
        record_login_failure(rate_key)
        return False, "ユーザー名またはリカバリコードが正しくありません。", "", 400
    if len(new_password or "") < 6:
        return False, "新しいパスワードは6文字以上にしてください。", "", 400
    ok, msg = update_user_password(uname, new_password)
    if not ok:
        return False, msg, "", 400
    clear_login_failures(rate_key)
    clear_login_failures(uname)
    new_code = issue_recovery_code(uname)
    return True, "パスワードを再設定しました。新しいリカバリコードを必ず控えてください。", new_code, 200


_RECOVERY_REQ_TIMESTAMPS: dict[str, list[float]] = {}
_RECOVERY_REQ_WINDOW_SEC = 600.0
_RECOVERY_REQ_MAX = 3


def submit_password_recovery_request(
    client_ip: str, username: str, contact: str, note: str
) -> tuple[bool, str, int]:
    uname = (username or "").strip().lower()
    contact_s = (contact or "").strip()
    note_s = (note or "").strip()
    if not re.match(r"^[a-z0-9_-]{3,24}$", uname) or uname.startswith("guest_"):
        return False, "ユーザー名を正しく入力してください（半角英数字・_-の3〜24文字）。", 400
    if not contact_s or len(contact_s) > 120:
        return False, "返信先の連絡先を120文字以内で入力してください。", 400
    if len(note_s) < 10 or len(note_s) > 1000:
        return False, "本人確認の手がかり（10〜1000文字）を入力してください。", 400

    now = time.time()
    ip_key = f"ip:{(client_ip or 'unknown').strip()}"
    user_key = f"u:{uname}"
    with _AUTH_RATE_LOCK:
        for k in (ip_key, user_key):
            ts = [t for t in _RECOVERY_REQ_TIMESTAMPS.get(k, []) if now - t < _RECOVERY_REQ_WINDOW_SEC]
            if len(ts) >= _RECOVERY_REQ_MAX:
                _RECOVERY_REQ_TIMESTAMPS[k] = ts
                return False, "申請回数が上限に達しました。10分ほど待ってから再試行してください。", 429
        for k in (ip_key, user_key):
            ts = [t for t in _RECOVERY_REQ_TIMESTAMPS.get(k, []) if now - t < _RECOVERY_REQ_WINDOW_SEC]
            ts.append(now)
            _RECOVERY_REQ_TIMESTAMPS[k] = ts

    # Discord メンション悪用や制御文字を無害化し、他ユーザー領域への書き込みを防ぐため固定キーで記録する
    safe_contact = contact_s.replace("@", "＠").replace("\r", " ").replace("\n", " ")
    safe_note = note_s.replace("@", "＠")
    body = f"対象ユーザー名: {uname}\n連絡先: {safe_contact}\n\n[本人確認の手がかり]\n{safe_note}"
    submit_user_feedback("recovery_request", "パスワード復旧申請", body, safe_contact)
    return True, "復旧申請を受け付けました。本人確認ができる場合のみ、ご記入の連絡先へご連絡いたします。", 200


_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
_EMAIL_OTP_TTL_SEC = 600.0
_EMAIL_OTP_MAX_ATTEMPTS = 5
_EMAIL_VERIFY_STORE: dict[str, dict[str, Any]] = {}
_EMAIL_RESET_STORE: dict[str, dict[str, Any]] = {}
_EMAIL_SEND_TIMESTAMPS: dict[str, list[float]] = {}


def is_email_configured() -> bool:
    if get_secret("BREVO_API_KEY") and (get_secret("MAIL_FROM") or get_secret("SMTP_USER")):
        return True
    if get_secret("RESEND_API_KEY"):
        return True
    if get_secret("GAS_MAIL_WEBHOOK_URL").startswith("https://"):
        return True
    return bool(get_secret("SMTP_HOST") and get_secret("SMTP_USER") and get_secret("SMTP_PASS"))


def send_email(to_addr: str, subject: str, body: str) -> tuple[bool, str]:
    import smtplib
    from email.message import EmailMessage

    clean_to = (to_addr or "").strip()
    if any(c in clean_to for c in ("\r", "\n")) or not _EMAIL_RE.match(clean_to):
        return False, "メールアドレスの形式が正しくありません。"
    clean_subject = subject.replace("\r", " ").replace("\n", " ")

    # 1. Brevo HTTPS API (Port 443: Render無料プラン対応・独自ドメイン不要)
    brevo_key = get_secret("BREVO_API_KEY")
    brevo_from = get_secret("MAIL_FROM") or get_secret("SMTP_USER")
    if brevo_key and brevo_from:
        payload = json.dumps({
            "sender": {"name": "YUMIQA", "email": brevo_from},
            "to": [{"email": clean_to}],
            "subject": clean_subject,
            "textContent": body,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.brevo.com/v3/smtp/email",
            data=payload,
            headers={
                "api-key": brevo_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    return True, ""
            return False, "メールの送信（Brevo API）に失敗しました。"
        except Exception as exc:
            print(f"[send_email brevo failed] {exc}", flush=True)
            return False, "メールの送信（Brevo API）に失敗しました。APIキーや送信元メールアドレスをご確認ください。"

    # 2. Resend HTTPS API (Port 443: Render無料プラン対応)
    resend_key = get_secret("RESEND_API_KEY")
    if resend_key:
        resend_from = get_secret("RESEND_FROM") or get_secret("MAIL_FROM") or "YUMIQA <onboarding@resend.dev>"
        payload = json.dumps({
            "from": resend_from,
            "to": [clean_to],
            "subject": clean_subject,
            "text": body,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={
                "Authorization": f"Bearer {resend_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    return True, ""
            return False, "メールの送信（Brevo API）に失敗しました。"
        except Exception as exc:
            print(f"[send_email resend failed] {exc}", flush=True)
            return False, "メールの送信（Resend API）に失敗しました。設定をご確認ください。"

    # 3. Google Apps Script Webhook (Port 443: Gmail経由で無料送信)
    gas_url = get_secret("GAS_MAIL_WEBHOOK_URL")
    if gas_url and gas_url.startswith("https://"):
        gas_payload: dict[str, str] = {"to": clean_to, "subject": clean_subject, "body": body}
        gas_secret = get_secret("GAS_MAIL_SECRET")
        if gas_secret:
            gas_payload["secret"] = gas_secret
        req = urllib.request.Request(
            gas_url,
            data=json.dumps(gas_payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                if 200 <= resp.status < 300:
                    return True, ""
        except Exception as exc:
            print(f"[send_email gas failed] {exc}", flush=True)
            return False, "メールの送信（GAS Webhook）に失敗しました。"

    # 4. 標準 SMTP（ローカル・Render有料プラン等）
    smtp_host = get_secret("SMTP_HOST")
    smtp_user = get_secret("SMTP_USER")
    smtp_pass = get_secret("SMTP_PASS")
    if not (smtp_host and smtp_user and smtp_pass):
        return False, "メール送信機能（BREVO_API_KEY / RESEND_API_KEY / SMTP）がサーバーに設定されていません。"
    try:
        smtp_port = int(get_secret("SMTP_PORT", "465") or "465")
    except ValueError:
        smtp_port = 465

    msg = EmailMessage()
    msg["Subject"] = clean_subject
    msg["From"] = smtp_user
    msg["To"] = clean_to
    msg.set_content(body)
    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=8) as srv:
                srv.login(smtp_user, smtp_pass)
                srv.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=8) as srv:
                srv.starttls()
                srv.login(smtp_user, smtp_pass)
                srv.send_message(msg)
        return True, ""
    except Exception as exc:
        print(f"[send_email smtp failed] {exc}", flush=True)
        return False, "SMTP接続に失敗しました。Renderの無料プランではSMTPポート(465/587)が制限されるため、HTTPS経由の BREVO_API_KEY 等の利用をご検討ください。"


def _mask_email(email: str) -> str:
    if "@" not in email:
        return ""
    local, domain = email.split("@", 1)
    if len(local) <= 1:
        masked_local = "*"
    elif len(local) == 2:
        masked_local = local[0] + "*"
    else:
        masked_local = local[0] + ("*" * min(len(local) - 2, 4)) + local[-1]
    return f"{masked_local}@{domain}"


def _find_username_by_verified_email(email: str) -> Optional[str]:
    norm = (email or "").strip().lower()
    if not norm:
        return None
    for uname, uobj in _load_local_users().items():
        if isinstance(uobj, dict) and uobj.get("email_verified") and (uobj.get("email") or "").strip().lower() == norm:
            return uname
    if is_supabase_enabled():
        rows = _sb_request("GET", "yumiqa_user_data?category=eq.recovery_email&select=username,payload")
        if isinstance(rows, list):
            for r in rows:
                payload = r.get("payload") if isinstance(r, dict) else None
                if isinstance(payload, dict) and payload.get("verified") and (payload.get("email") or "").strip().lower() == norm:
                    uname = (payload.get("uname") or r.get("username") or "").strip().lower()
                    if uname and not uname.startswith("guest_"):
                        return uname
    return None


def get_user_email_status(username: str) -> dict[str, Any]:
    uname = (username or "").strip().lower()
    configured = is_email_configured()
    if not uname or uname.startswith("guest_"):
        return {"email_configured": configured, "email_masked": "", "email_verified": False}
    uobj = _load_local_users().get(uname)
    if isinstance(uobj, dict) and uobj.get("email_verified") and uobj.get("email"):
        return {"email_configured": configured, "email_masked": _mask_email(str(uobj["email"])), "email_verified": True}
    if is_supabase_enabled():
        q = urllib.parse.quote(user_data_key(uname), safe="")
        rows = _sb_request("GET", f"yumiqa_user_data?username=eq.{q}&category=eq.recovery_email&item_id=eq.default&select=payload")
        if isinstance(rows, list) and rows:
            payload = rows[0].get("payload")
            if isinstance(payload, dict) and payload.get("verified") and payload.get("email"):
                return {"email_configured": configured, "email_masked": _mask_email(str(payload["email"])), "email_verified": True}
    return {"email_configured": configured, "email_masked": "", "email_verified": False}


def request_email_verification(username: str, email: str) -> tuple[bool, str, int]:
    uname = (username or "").strip().lower()
    norm_email = (email or "").strip().lower()
    if not uname or uname.startswith("guest_"):
        return False, "ゲストはメールアドレスを登録できません。", 403
    if any(c in norm_email for c in ("\r", "\n")) or not _EMAIL_RE.match(norm_email) or len(norm_email) > 120:
        return False, "有効なメールアドレスを入力してください。", 400
    if not is_email_configured():
        return False, "現在メール送信機能（SMTP）が設定されていないため登録できません。", 503

    existing_owner = _find_username_by_verified_email(norm_email)
    if existing_owner and existing_owner != uname:
        return False, "このメールアドレスは登録できません。", 400

    now = time.time()
    rl_key = f"verify:{uname}"
    with _AUTH_RATE_LOCK:
        ts = [t for t in _EMAIL_SEND_TIMESTAMPS.get(rl_key, []) if now - t < _EMAIL_OTP_TTL_SEC]
        if len(ts) >= 3:
            _EMAIL_SEND_TIMESTAMPS[rl_key] = ts
            return False, "確認コードの送信回数が上限に達しました。10分ほど待ってから再試行してください。", 429
        ts.append(now)
        _EMAIL_SEND_TIMESTAMPS[rl_key] = ts

    code = f"{secrets.randbelow(1_000_000):06d}"
    c_hash, c_salt = hash_password(code)
    with _AUTH_RATE_LOCK:
        _EMAIL_VERIFY_STORE[uname] = {
            "email": norm_email,
            "hash": c_hash,
            "salt": c_salt,
            "exp": now + _EMAIL_OTP_TTL_SEC,
            "attempts": 0,
        }

    ok, err = send_email(
        norm_email,
        "[YUMIQA] メールアドレス確認コード",
        f"YUMIQA（弓道AI）をご利用いただきありがとうございます。\n\n"
        f"メールアドレス登録用の確認コード：{code}\n"
        f"有効期限：10分間\n\n"
        f"※このメールに心当たりがない場合は破棄してください。",
    )
    if not ok:
        with _AUTH_RATE_LOCK:
            _EMAIL_VERIFY_STORE.pop(uname, None)
        return False, err, 502
    return True, "確認コードを送信しました。メールをご確認ください（10分間有効）。", 200


def confirm_email_verification(username: str, code: str) -> tuple[bool, str, int]:
    uname = (username or "").strip().lower()
    clean_code = re.sub(r"\D", "", code or "")
    if not uname or uname.startswith("guest_"):
        return False, "ゲストはメールアドレスを登録できません。", 403
    now = time.time()
    with _AUTH_RATE_LOCK:
        rec = _EMAIL_VERIFY_STORE.get(uname)
        if not rec or rec["exp"] <= now:
            _EMAIL_VERIFY_STORE.pop(uname, None)
            return False, "確認コードの有効期限が切れているか、未発行です。再送信してください。", 400
        if rec["attempts"] >= _EMAIL_OTP_MAX_ATTEMPTS:
            _EMAIL_VERIFY_STORE.pop(uname, None)
            return False, "試行回数の上限を超えました。確認コードを再送信してください。", 429
        rec["attempts"] += 1
        c_hash, _ = hash_password(clean_code, rec["salt"])
        if len(clean_code) != 6 or not hmac.compare_digest(c_hash, rec["hash"]):
            if rec["attempts"] >= _EMAIL_OTP_MAX_ATTEMPTS:
                _EMAIL_VERIFY_STORE.pop(uname, None)
            return False, "確認コードが正しくありません。", 400
        verified_email = rec["email"]
        _EMAIL_VERIFY_STORE.pop(uname, None)

    users = _load_local_users()
    user_obj = users.get(uname)
    if not user_obj and is_supabase_enabled():
        user_obj = _sb_get_user(uname)
    if isinstance(user_obj, dict):
        user_obj["email"] = verified_email
        user_obj["email_verified"] = True
        users[uname] = user_obj
        _save_local_users(users)
    if is_supabase_enabled():
        _sb_upsert_user_data(
            uname,
            "recovery_email",
            "default",
            {
                "uname": uname,
                "email": verified_email,
                "verified": True,
                "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            },
        )
    return True, f"メールアドレス（{_mask_email(verified_email)}）を登録・認証しました。", 200


def request_email_password_reset(client_ip: str, email: str) -> tuple[bool, str, int]:
    norm_email = (email or "").strip().lower()
    if any(c in norm_email for c in ("\r", "\n")) or not _EMAIL_RE.match(norm_email) or len(norm_email) > 120:
        return False, "有効なメールアドレスを入力してください。", 400
    if not is_email_configured():
        return False, "現在メール送信機能（SMTP）が設定されていないため、メールでの再設定は利用できません。", 503

    now = time.time()
    ip_key = f"forgot_ip:{(client_ip or 'unknown').strip()}"
    em_key = f"forgot_em:{norm_email}"
    with _AUTH_RATE_LOCK:
        for k in (ip_key, em_key):
            ts = [t for t in _EMAIL_SEND_TIMESTAMPS.get(k, []) if now - t < _EMAIL_OTP_TTL_SEC]
            if len(ts) >= 3:
                _EMAIL_SEND_TIMESTAMPS[k] = ts
                return False, "送信回数が上限に達しました。10分ほど待ってから再試行してください。", 429
        for k in (ip_key, em_key):
            ts = [t for t in _EMAIL_SEND_TIMESTAMPS.get(k, []) if now - t < _EMAIL_OTP_TTL_SEC]
            ts.append(now)
            _EMAIL_SEND_TIMESTAMPS[k] = ts

    uname = _find_username_by_verified_email(norm_email)
    if uname:
        code = f"{secrets.randbelow(1_000_000):06d}"
        c_hash, c_salt = hash_password(code)
        with _AUTH_RATE_LOCK:
            _EMAIL_RESET_STORE[norm_email] = {
                "uname": uname,
                "hash": c_hash,
                "salt": c_salt,
                "exp": now + _EMAIL_OTP_TTL_SEC,
                "attempts": 0,
            }
        send_email(
            norm_email,
            "[YUMIQA] ユーザー名（ID）の確認とパスワード再設定コード",
            f"YUMIQA（弓道AI）のアカウント情報をお知らせします。\n\n"
            f"あなたのユーザー名（ID）：{uname}\n"
            f"パスワード再設定用コード：{code}\n"
            f"有効期限：10分間\n\n"
            f"※IDのみ忘れた場合は、上記のユーザー名でそのままログインできます。\n"
            f"※このメールに心当たりがない場合は破棄してください。",
        )

    return True, "ご入力のメールアドレスが登録されている場合、ユーザー名（ID）と再設定用の6桁コードを送信しました。", 200


def confirm_email_password_reset(email: str, code: str, new_password: str) -> tuple[bool, str, int]:
    norm_email = (email or "").strip().lower()
    clean_code = re.sub(r"\D", "", code or "")
    if not _EMAIL_RE.match(norm_email):
        return False, "メールアドレスまたは認証コードが正しくありません。", 400
    if len(new_password or "") < 6:
        return False, "新しいパスワードは6文字以上にしてください。", 400

    now = time.time()
    with _AUTH_RATE_LOCK:
        rec = _EMAIL_RESET_STORE.get(norm_email)
        if not rec or rec["exp"] <= now:
            _EMAIL_RESET_STORE.pop(norm_email, None)
            hash_password(clean_code or "000000", "00" * 16)
            return False, "メールアドレスまたは認証コードが正しくないか、有効期限が切れています。", 400
        if rec["attempts"] >= _EMAIL_OTP_MAX_ATTEMPTS:
            _EMAIL_RESET_STORE.pop(norm_email, None)
            return False, "試行回数の上限を超えました。コードを再送信してください。", 429
        rec["attempts"] += 1
        c_hash, _ = hash_password(clean_code, rec["salt"])
        if len(clean_code) != 6 or not hmac.compare_digest(c_hash, rec["hash"]):
            if rec["attempts"] >= _EMAIL_OTP_MAX_ATTEMPTS:
                _EMAIL_RESET_STORE.pop(norm_email, None)
            return False, "メールアドレスまたは認証コードが正しくないか、有効期限が切れています。", 400
        target_uname = rec["uname"]
        _EMAIL_RESET_STORE.pop(norm_email, None)

    ok, msg = update_user_password(target_uname, new_password)
    if not ok:
        return False, msg, 400
    clear_login_failures(target_uname)
    return True, "パスワードを再設定しました。新しいパスワードでログインしてください。", 200


_EPHEMERAL_AUTH_SECRET = secrets.token_bytes(32)
_AUTH_RATE_LOCK = threading.Lock()
_LOGIN_FAILURES: dict[str, list[float]] = {}
_LOGIN_MAX_ATTEMPTS = 5
_LOGIN_WINDOW_SEC = 300.0


def is_login_rate_limited(username: str) -> bool:
    uname = (username or "").strip().lower()
    if not uname:
        return False
    now = time.time()
    with _AUTH_RATE_LOCK:
        ts = [t for t in _LOGIN_FAILURES.get(uname, []) if now - t < _LOGIN_WINDOW_SEC]
        _LOGIN_FAILURES[uname] = ts
        return len(ts) >= _LOGIN_MAX_ATTEMPTS


def record_login_failure(username: str) -> None:
    uname = (username or "").strip().lower()
    if not uname:
        return
    now = time.time()
    with _AUTH_RATE_LOCK:
        ts = [t for t in _LOGIN_FAILURES.get(uname, []) if now - t < _LOGIN_WINDOW_SEC]
        ts.append(now)
        _LOGIN_FAILURES[uname] = ts


def clear_login_failures(username: str) -> None:
    uname = (username or "").strip().lower()
    if not uname:
        return
    with _AUTH_RATE_LOCK:
        _LOGIN_FAILURES.pop(uname, None)


_GUEST_CHAT_COUNTS: dict[str, int] = {}


def consume_guest_chat_quota(username: str, limit: int = 3) -> bool:
    uname = (username or "").strip().lower()
    if not uname:
        return False
    with _AUTH_RATE_LOCK:
        cnt = _GUEST_CHAT_COUNTS.get(uname, 0)
        if cnt >= limit:
            return False
        _GUEST_CHAT_COUNTS[uname] = cnt + 1
        return True


def _get_auth_secret() -> bytes:
    sec = get_secret("AUTH_HMAC_SECRET") or get_secret("SUPABASE_KEY") or get_secret("GEMINI_API_KEY")
    if not sec:
        return _EPHEMERAL_AUTH_SECRET
    return hashlib.sha256(sec.encode("utf-8")).digest()


def issue_login_token(username: str, is_guest: bool = False) -> str:
    now = time.time()
    exp_time = int(now + 86400) if is_guest else 0
    payload = json.dumps({"u": username, "g": bool(is_guest), "exp": exp_time}, separators=(",", ":"))
    b64_payload = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(_get_auth_secret(), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"v2.{b64_payload}.{sig}"


def verify_login_token(token: str) -> tuple[Optional[str], bool]:
    if not token or not token.startswith("v2."):
        return None, False
    try:
        parts = token.split(".", 2)
        if len(parts) != 3:
            return None, False
        _, b64_payload, sig = parts
        expected = hmac.new(_get_auth_secret(), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None, False
        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        u = (data.get("u") or "").strip().lower()
        is_guest = bool(data.get("g", False))
        exp = data.get("exp", 0)
        if exp > 0 and exp <= time.time():
            return None, False
        return (u or None), is_guest
    except Exception:
        return None, False


def get_user_display_name(username: str) -> str:
    uname = (username or "").strip().lower()
    u = _load_local_users().get(uname) or {}
    return u.get("display_name") or uname or "ユーザー"


def get_user_history_dir(username: str) -> str:
    d = os.path.join(HISTORY_ROOT, user_data_key(username))
    os.makedirs(d, exist_ok=True)
    return d


def get_all_sessions(username: str) -> list[dict[str, Any]]:
    sync_user_from_supabase(username)
    hdir = get_user_history_dir(username)
    sessions = []
    for fname in os.listdir(hdir):
        if not fname.endswith(".json"):
            continue
        fpath = os.path.join(hdir, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
            sessions.append({
                "id": data.get("id", fname[:-5]),
                "title": data.get("title", "新しい相談"),
                "updated_at": data.get("updated_at", ""),
                "message_count": len(data.get("messages", [])),
            })
        except Exception:
            continue
    sessions.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return sessions


_SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,80}$")


def validate_session_id(session_id: str) -> str:
    sid = (session_id or "").strip()
    if not _SESSION_ID_RE.match(sid):
        raise ValueError("不正なセッションIDです。")
    return sid


def load_session_messages(username: str, session_id: str) -> list[dict[str, Any]]:
    sid = validate_session_id(session_id)
    sync_user_from_supabase(username)
    fpath = os.path.join(get_user_history_dir(username), f"{sid}.json")
    if not os.path.exists(fpath):
        return []
    try:
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("messages", [])
    except Exception:
        return []


def save_current_session(username: str, session_id: str, messages: list[dict[str, Any]], custom_title: Optional[str] = None) -> dict[str, Any]:
    sid = validate_session_id(session_id)
    hdir = get_user_history_dir(username)
    fpath = os.path.join(hdir, f"{sid}.json")
    existing_title = None
    if os.path.exists(fpath):
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                existing_title = json.load(f).get("title")
        except Exception:
            pass
    title = custom_title or existing_title
    if not title:
        first_user = next((m.get("content", "") for m in messages if m.get("role") == "user"), "")
        title = (first_user.strip().splitlines()[0][:24] if first_user else "新しい相談") or "新しい相談"
    payload = {
        "id": session_id,
        "title": title,
        "updated_at": datetime.datetime.now().isoformat(),
        "messages": messages,
    }
    _write_json_atomically(fpath, payload)
    if is_supabase_enabled() and not username.startswith("guest_"):
        _sb_upsert_user_data(username, "session", session_id, payload, payload["updated_at"])
    return payload


def rename_session(username: str, session_id: str, new_title: str) -> bool:
    sid = validate_session_id(session_id)
    fpath = os.path.join(get_user_history_dir(username), f"{sid}.json")
    if not os.path.exists(fpath):
        return False
    try:
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["title"] = new_title.strip() or data.get("title", "新しい相談")
        _write_json_atomically(fpath, data)
        if is_supabase_enabled() and not username.startswith("guest_"):
            _sb_upsert_user_data(username, "session", session_id, data, data.get("updated_at", ""))
        return True
    except Exception:
        return False


def delete_session(username: str, session_id: str) -> bool:
    sid = validate_session_id(session_id)
    fpath = os.path.join(get_user_history_dir(username), f"{sid}.json")
    ok = False
    if os.path.exists(fpath):
        os.remove(fpath)
        ok = True
    if is_supabase_enabled() and not username.startswith("guest_"):
        _sb_delete_user_data(username, "session", session_id)
    return ok


def delete_all_sessions(username: str) -> None:
    hdir = get_user_history_dir(username)
    for fname in os.listdir(hdir):
        if fname.endswith(".json"):
            try:
                os.remove(os.path.join(hdir, fname))
            except Exception:
                pass
    if is_supabase_enabled() and not username.startswith("guest_"):
        _sb_delete_user_data(username, "session")


def load_pins(username: str) -> list[str]:
    sync_user_from_supabase(username)
    p = os.path.join(SIDEBAR_DIR, f"{user_data_key(username)}.json")
    if not os.path.exists(p):
        return []
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return [x.get("session_id") for x in data.get("pins", []) if isinstance(x, dict) and x.get("session_id")]
    except Exception:
        pass
    return []


def toggle_pin(username: str, session_id: str, title: str) -> list[str]:
    sid = validate_session_id(session_id)
    p = os.path.join(SIDEBAR_DIR, f"{user_data_key(username)}.json")
    data: dict[str, Any] = {}
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    pins = data.get("pins", []) if isinstance(data.get("pins"), list) else []
    exists = any(isinstance(x, dict) and x.get("session_id") == session_id for x in pins)
    if exists:
        pins = [x for x in pins if not (isinstance(x, dict) and x.get("session_id") == session_id)]
    else:
        pins.insert(0, {"label": title, "session_id": session_id})
    data["pins"] = pins
    _write_json_atomically(p, data)
    if is_supabase_enabled() and not username.startswith("guest_"):
        _sb_upsert_user_data(username, "sidebar", "default", data)
    return [x["session_id"] for x in pins if isinstance(x, dict) and x.get("session_id")]


def _default_user_settings() -> dict[str, Any]:
    return {
        "memory_enabled": True,
        "auto_learn": True,
        "ref_history": True,
        "answer_style": "標準",
        "rank": "無指定",
        "title": "無指定",
        "ui_theme": "自動",
        "font_size": "大きめ (18px)",
    }


def load_user_settings(username: str) -> dict[str, Any]:
    sync_user_from_supabase(username)
    p = os.path.join(DATA_DIR, "user_settings", f"{user_data_key(username)}.json")
    base = _default_user_settings()
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                base.update(loaded)
        except Exception:
            pass
    return base


def save_user_settings(username: str, updates: dict[str, Any]) -> dict[str, Any]:
    cur = load_user_settings(username)
    cur.update(updates)
    p = os.path.join(DATA_DIR, "user_settings", f"{user_data_key(username)}.json")
    _write_json_atomically(p, cur)
    if is_supabase_enabled() and not username.startswith("guest_"):
        _sb_upsert_user_data(username, "settings", "default", cur)
    return cur


def load_user_memory(username: str) -> list[str]:
    sync_user_from_supabase(username)
    p = os.path.join(DATA_DIR, "memories", f"{user_data_key(username)}.json")
    if not os.path.exists(p):
        return []
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def load_user_biomech_profile(username: str) -> dict[str, Any]:
    path = os.path.join(DATA_DIR, "user_biomech", f"{user_data_key(username)}.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def build_user_biomech_profile(username: str) -> dict[str, Any]:
    settings = load_user_settings(username)
    saved = load_user_biomech_profile(username)
    rank = str(settings.get("rank") or "無指定")
    title = str(settings.get("title") or "無指定")
    memories = " ".join(load_user_memory(username))

    if any(rank.startswith(f"{n}段") for n in ("五", "六", "七", "八", "九", "十")) or title in ("錬士", "教士", "範士"):
        tier, hayake_threshold = "高段者", 2.6
        tilt_tol, elbow_tol, twist_tol = 2.8, 3.5, 3.5
        trunk_roll_tol, trunk_pitch_tol = 3.0, 3.5
    elif rank.startswith(("参段", "四段")):
        tier, hayake_threshold = "中級・中堅", 2.0
        tilt_tol, elbow_tol, twist_tol = 3.5, 4.2, 4.2
        trunk_roll_tol, trunk_pitch_tol = 3.5, 4.0
    else:
        tier, hayake_threshold = "入門・初段〜弐段", 1.3
        tilt_tol, elbow_tol, twist_tol = 4.5, 5.5, 5.5
        trunk_roll_tol, trunk_pitch_tol = 4.5, 5.0
    if any(word in memories for word in ("早気", "はやけ", "会が短い", "すぐ離")):
        hayake_threshold = max(hayake_threshold, 2.2)

    profile: dict[str, Any] = {
        "username": username,
        "rank": rank,
        "title": title,
        "skill_tier": tier,
        "hayake_threshold_sec": hayake_threshold,
        "tilt_tol_deg": tilt_tol,
        "elbow_tol_cm": elbow_tol,
        "twist_tol_deg": twist_tol,
        "trunk_roll_tol_cm": trunk_roll_tol,
        "trunk_pitch_tol_cm": trunk_pitch_tol,
        "torikake_outward_tol_cm": 12.0 if tier == "入門・初段〜弐段" else 10.0,
        "profile_label": f"{tier}（{rank}{'・' + title if title != '無指定' else ''}）",
    }
    for key in ("calibrated_height_scale", "calibrated_shoulder_width_scale", "calibrated_draw_length_ratio"):
        if isinstance(saved.get(key), (int, float)):
            profile[key] = float(saved[key])
    return profile


def _update_user_biomech_profile(
    username: str,
    muscle_scores: dict[str, Any],
    posture_data: dict[str, Any],
) -> None:
    if not username or username == "default" or username.startswith("guest_"):
        return
    profile = load_user_biomech_profile(username)
    for source, target, low, high in (
        ("height_scale", "calibrated_height_scale", 0.80, 1.25),
        ("shoulder_width_scale", "calibrated_shoulder_width_scale", 0.80, 1.25),
        ("draw_length_ratio", "calibrated_draw_length_ratio", -15.0, 15.0),
    ):
        value = posture_data.get(source)
        if isinstance(value, (int, float)) and low <= float(value) <= high:
            previous = profile.get(target)
            profile[target] = round(float(previous) * 0.7 + float(value) * 0.3, 3) if isinstance(previous, (int, float)) else round(float(value), 3)

    records = list(profile.get("history_records") or [])
    records.append({
        "ts": int(time.time()),
        "muscle_scores": {
            key: float(value) for key, value in muscle_scores.items()
            if isinstance(value, (int, float))
        },
        "kai_sway_cm": posture_data.get("kai_sway_cm"),
    })
    profile["history_records"] = records[-30:]
    _write_json_atomically(
        os.path.join(DATA_DIR, "user_biomech", f"{user_data_key(username)}.json"),
        profile,
    )
    if not username.startswith("guest_"):
        _sb_upsert_user_data(username, "biomech_profile", "", profile)


def _personal_biomech_delta(
    username: str,
    muscle_scores: dict[str, Any],
    posture_data: dict[str, Any],
) -> dict[str, Any]:
    records = load_user_biomech_profile(username).get("history_records")
    if not isinstance(records, list) or len(records) < 2:
        return {}
    records = records[-30:]
    delta: dict[str, Any] = {"sample_count": len(records), "source": "personal"}
    for key, output_key in (
        ("首肩の脱力(僧帽筋)", "relax_delta"),
        ("背中の引き込み(広背筋)", "deep_delta"),
        ("体幹・丹田の安定", "core_delta"),
    ):
        values = [
            float((record.get("muscle_scores") or {})[key])
            for record in records
            if isinstance(record, dict)
            and isinstance(record.get("muscle_scores"), dict)
            and isinstance(record["muscle_scores"].get(key), (int, float))
        ]
        if values and isinstance(muscle_scores.get(key), (int, float)):
            delta[output_key] = round(float(muscle_scores[key]) - sum(values) / len(values), 1)

    sway_values = [
        float(record["kai_sway_cm"])
        for record in records
        if isinstance(record, dict) and isinstance(record.get("kai_sway_cm"), (int, float))
    ]
    current_sway = posture_data.get("kai_sway_cm")
    if sway_values and isinstance(current_sway, (int, float)):
        average = sum(sway_values) / len(sway_values)
        if average > 0.01:
            delta["sway_delta_pct"] = round((float(current_sway) - average) / average * 100.0, 1)
    return delta


def save_user_memory(username: str, notes: list[str]) -> list[str]:
    p = os.path.join(DATA_DIR, "memories", f"{user_data_key(username)}.json")
    _write_json_atomically(p, notes)
    if is_supabase_enabled() and not username.startswith("guest_"):
        _sb_upsert_user_data(username, "memory", "default", notes)
    return notes


def load_custom_instructions(username: str) -> dict[str, str]:
    sync_user_from_supabase(username)
    p = os.path.join(DATA_DIR, "custom_instructions", f"{user_data_key(username)}.json")
    if not os.path.exists(p):
        return {"profile": "", "response_pref": ""}
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            "profile": str(data.get("profile", "")),
            "response_pref": str(data.get("response_pref", "")),
        }
    except Exception:
        return {"profile": "", "response_pref": ""}


def save_custom_instructions(username: str, profile: str, response_pref: str) -> dict[str, str]:
    payload = {"profile": profile, "response_pref": response_pref}
    p = os.path.join(DATA_DIR, "custom_instructions", f"{user_data_key(username)}.json")
    _write_json_atomically(p, payload)
    if is_supabase_enabled() and not username.startswith("guest_"):
        _sb_upsert_user_data(username, "custom_instr", "default", payload)
    return payload


def _notify_feedback_webhook(category: str, username: str, created_at: str, contact: str, message: str) -> tuple[bool, str]:
    """FEEDBACK_WEBHOOK_URL（Discord / Slack の Incoming Webhook）へ通知し、成否と詳細を返す。"""
    url = get_secret("FEEDBACK_WEBHOOK_URL")
    if not url:
        return False, "FEEDBACK_WEBHOOK_URL が未設定です"
    if not url.startswith("https://"):
        return False, "FEEDBACK_WEBHOOK_URL が https:// で始まっていません"
    lines = [f"📮 YUMIQA 新しいフィードバック [{category}]", f"{created_at} / ユーザー: {username}"]
    if contact:
        lines.append(f"連絡先: {contact}")
    lines.append("")
    lines.append(message.strip())
    text = "\n".join(lines)[:1900]
    payload = {"text": text} if "slack.com" in url else {"content": text}
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    }
    last_detail = ""
    for attempt in range(2):
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:  # nosec B310 – https:// のみ
                resp.read()
                return True, f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            last_detail = f"HTTPError: {exc}"
            if exc.code == 429 and attempt == 0:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    wait_sec = min(4.0, max(1.0, float(retry_after))) if retry_after else 2.0
                except ValueError:
                    wait_sec = 2.0
                time.sleep(wait_sec)
                continue
            break
        except Exception as exc:
            last_detail = f"{type(exc).__name__}: {exc}"
            break
    print(f"[feedback webhook failed] {last_detail}", flush=True)
    return False, last_detail


def submit_user_feedback(username: str, category: str, message: str, contact: str = "") -> dict[str, Any]:
    created_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"\n## [{category}] {created_at} — {username}\n"
    if contact:
        entry += f"- 連絡先: {contact}\n"
    entry += f"\n{message.strip()}\n\n---\n"
    try:
        os.makedirs(os.path.dirname(FEEDBACK_INBOX_FILE), exist_ok=True)
        with open(FEEDBACK_INBOX_FILE, "a", encoding="utf-8") as f:
            f.write(entry)
    except OSError as exc:
        print(f"[feedback file write failed] {exc}", flush=True)
    if is_supabase_enabled():
        _sb_upsert_user_data(
            username,
            "user_feedback",
            f"fb_{int(time.time() * 1000)}",
            {
                "category": category,
                "username": username,
                "contact": contact,
                "message": message.strip(),
                "created_at": created_at,
            },
            created_at,
        )
    result_box: list[tuple[bool, str]] = []

    def _run() -> None:
        result_box.append(_notify_feedback_webhook(category, username, created_at, contact, message))

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout=6.0)
    webhook_sent, webhook_detail = result_box[0] if result_box else (False, "送信がタイムアウトしました")
    return {
        "ok": True,
        "created_at": created_at,
        "webhook_sent": webhook_sent,
        "webhook_detail": webhook_detail,
    }


def _build_memory_prompt_section(username: str, session_id: Optional[str] = None) -> str:
    settings = load_user_settings(username)
    if username and not username.startswith("guest_") and username not in ("default", "archer"):
        prompt = (
            "【相談者のID・呼び名】\n"
            f"この射手のID名は「{username}」です。呼びかける際は「{username}さん」と呼びかけてください。\n\n"
        )
    else:
        prompt = "【相談者の呼び名】\n自然な二人称で語りかけてください。\n\n"

    if settings.get("memory_enabled", True):
        notes = load_user_memory(username)
        if notes:
            prompt += (
                "【射手カルテ（この射手について記憶している情報）】\n"
                + "\n".join(f"・{item}" for item in notes)
                + "\n※この射手の情報を踏まえて、稽古の文脈に寄り添った助言をしてください。\n\n"
            )

    if settings.get("ref_history"):
        titles = [
            str(item.get("title") or "").strip()
            for item in get_all_sessions(username)
            if item.get("id") != session_id and item.get("title")
        ][:8]
        if titles:
            prompt += (
                "【この射手の最近の相談テーマ】\n"
                + "\n".join(f"・{title}" for title in titles)
                + "\n無関係な場合は過去の相談に触れなくて構いません。\n\n"
            )
    return prompt


def _build_custom_instructions_prompt(username: str) -> str:
    instructions = load_custom_instructions(username)
    profile = instructions.get("profile", "").strip()
    response_pref = instructions.get("response_pref", "").strip()
    style = load_user_settings(username).get("answer_style", "標準")
    style_text = {
        "簡潔": "要点だけを短く（目安300字以内）まとめ、長い前置きや繰り返しは省いてください。",
        "詳しく": "理由・体の使い方・道場でできる練習方法まで丁寧に具体的に説明してください。",
    }.get(style, "")
    if not profile and not response_pref and not style_text:
        return ""
    parts = []
    if style_text:
        parts.append(f"【回答の長さ・詳しさ（射手の設定）】\n{style_text}")
    if profile:
        parts.append(f"【射手自身について知っておくべき追加事項】\n{profile}")
    if response_pref:
        parts.append(f"【射手が希望するAIの応答スタイル・特別ルール】\n{response_pref}")
    parts.append("※上記は、いま話している射手本人が設定した内容です。この射手への回答では必ず反映してください。")
    return "\n\n" + "\n\n".join(parts) + "\n\n"


def _load_learning_logs() -> list[dict[str, Any]]:
    try:
        with open(LEARNING_LOGS_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


_FEEDBACK_HINT_CACHE: dict[str, Any] = {"at": 0.0, "value": ""}
_FEEDBACK_HINT_TTL_SEC = 60.0


def _build_learning_feedback_hint() -> str:
    """全ユーザー共通のフィードバック要約。毎回DBを叩かないよう60秒だけ使い回す"""
    now = time.monotonic()
    if _FEEDBACK_HINT_CACHE["at"] and now - _FEEDBACK_HINT_CACHE["at"] < _FEEDBACK_HINT_TTL_SEC:
        return str(_FEEDBACK_HINT_CACHE["value"])
    value = _build_learning_feedback_hint_uncached()
    _FEEDBACK_HINT_CACHE["at"] = now
    _FEEDBACK_HINT_CACHE["value"] = value
    return value


def _build_learning_feedback_hint_uncached() -> str:
    bad_notes: list[str] = []
    bad_topics: list[str] = []
    good_topics: list[str] = []
    if is_supabase_enabled():
        bad = _sb_request(
            "GET",
            "yumiqa_learning_logs?feedback=eq.bad&order=created_at.desc&limit=5&select=feedback_note,query_summary",
        )
        good = _sb_request(
            "GET",
            "yumiqa_learning_logs?feedback=eq.good&order=created_at.desc&limit=3&select=query_summary,char_name",
        )
        bad_rows = bad if isinstance(bad, list) else []
        good_rows = good if isinstance(good, list) else []
        for item in bad_rows:
            note = str(item.get("feedback_note") or "").strip()
            query = str(item.get("query_summary") or "").strip()
            if note:
                bad_notes.append(note)
            elif query:
                bad_topics.append(query[:60])
        for item in good_rows:
            query = str(item.get("query_summary") or "").strip()
            if query:
                good_topics.append(query[:50])

    if not bad_notes and not bad_topics and not good_topics:
        for item in reversed(_load_learning_logs()):
            feedback = item.get("feedback")
            note = str(item.get("feedback_note") or "").strip()
            query = str(item.get("query_summary") or "").strip()
            if feedback == "bad":
                if note and len(bad_notes) < 5:
                    bad_notes.append(note)
                elif query and len(bad_topics) < 3:
                    bad_topics.append(query[:60])
            elif feedback == "good" and query and len(good_topics) < 3:
                good_topics.append(query[:50])

    parts = []
    if bad_notes:
        parts.append("・過去の改善要望（必ず反映）: " + " / ".join(bad_notes))
    if bad_topics:
        parts.append("・低評価だった質問テーマ（丁寧・具体的に解説し、根拠を明確にする）: " + " / ".join(bad_topics))
    if good_topics:
        parts.append("・高評価だった質問テーマ（分かりやすさと親身さを維持する）: " + " / ".join(good_topics))
    return "\n【過去の射手フィードバックからの継続学習】\n" + "\n".join(parts) + "\n" if parts else ""

def _build_chat_prompt(
    username: str,
    char_name: str,
    user_input: str,
    messages: list[dict[str, Any]],
    research_context: dict[str, Any],
    is_regenerate: bool,
    session_id: Optional[str],
    prefetched: Optional[dict[str, str]] = None,
) -> str:
    prefetched = prefetched or {}
    character = CHARACTERS.get(char_name) or next(iter(CHARACTERS.values()))
    history = []
    for message in messages[-5:]:
        if message.get("role") == "user":
            history.append(f"user: {message.get('content', '')}")
        elif message.get("role") == "assistant":
            old_char = message.get("char", char_name)
            content = str(message.get("content") or "")
            if old_char != char_name:
                history.append(f"model: （参考：{old_char}による過去の回答）{content}")
            else:
                history.append(f"model: {content}")
    history.append(f"user: {user_input}")

    last_assistant = next((m for m in reversed(messages) if m.get("role") == "assistant"), None)
    switch_note = ""
    if last_assistant and last_assistant.get("char", char_name) != char_name:
        switch_note = (
            f"\n\n【キャラクター切替】先ほどまでは「{last_assistant.get('char')}」が対応していました。"
            f"今から「{char_name}」自身の口調・視点で回答し、前のキャラクターの話し方を引き継がないでください。\n"
        )
    regenerate_note = ""
    if is_regenerate:
        regenerate_note = (
            "\n\n【別の角度からの再生成】先ほどとは異なる着眼点（呼吸、別の関節や身体部位の連動、"
            "心構え、道場ですぐ試せる別の練習など）から、新しい気づきのある助言をしてください。\n"
        )

    memory_prompt = prefetched["memory"] if "memory" in prefetched else _build_memory_prompt_section(username, session_id)
    custom_prompt = prefetched["custom"] if "custom" in prefetched else _build_custom_instructions_prompt(username)
    research_hint = _research_prompt_hint(research_context)
    feedback_hint = prefetched["feedback"] if "feedback" in prefetched else _build_learning_feedback_hint()
    return (
        f"{research_hint}"
        "【弓道の科学的論文・生体力学研究文献知見（補足知識ベース）】\n"
        f"{KYUDO_SCIENTIFIC_EVIDENCE}\n\n"
        f"{feedback_hint}{memory_prompt}{custom_prompt}"
        f"{switch_note}{regenerate_note}"
        "【設定・役割（上記で調査した学術論文・Web知見を根拠にしつつ、生体力学・骨格アライメントの説明は身体の専門知識がない人にも直感的にわかる日常の言葉に言い換え、研究の内容も論文を読まない人に向けて『ある研究では〜』と結論から噛み砕いて回答してください。弓道用語はそのまま使ってかまいません）】\n"
        f"{character['prompt']}\n\n{custom_prompt}{memory_prompt}"
        "【会話内容】\n" + "\n".join(history)
    )


def _build_search_config(temperature: float, use_search: bool):
    kwargs: dict[str, Any] = {"temperature": temperature}
    if use_search:
        kwargs["tools"] = [genai_types.Tool(google_search=genai_types.GoogleSearch())]
    return genai_types.GenerateContentConfig(**kwargs)


def _create_gemini_client(api_key: str):
    return genai.Client(
        api_key=api_key,
        http_options=genai_types.HttpOptions(timeout=45_000),
    )


def _is_overloaded_error(exc: Any) -> bool:
    """Gemini API の混雑（503 / UNAVAILABLE）や一時的なレート制限かどうか"""
    text = str(exc or "")
    return any(key in text for key in ("503", "UNAVAILABLE", "overloaded", "high demand", "429", "RESOURCE_EXHAUSTED"))


def _overload_backoff(count: int) -> None:
    """混雑時に次の試行へ進む前に少し待つ（1秒→2秒→3秒、上限3秒）"""
    time.sleep(min(1.0 * max(count, 1), 3.0))


def _friendly_gemini_error(exc: Any) -> str:
    if _is_overloaded_error(exc):
        return "AIモデルが混雑しています。少し時間をおいてから、もう一度お試しください。"
    return "Geminiとの通信が途切れました。時間をおいて再試行してください。"


def _format_verified_sources_markdown(
    papers: list[dict[str, Any]],
    web_sources: Optional[list[dict[str, Any]]] = None,
) -> str:
    """調査で実際に取得できた実在の論文書誌とWebソースURLを回答末尾用に整形する（app.pyと同じ形式）"""
    clean_papers, clean_web = _merge_research_sources(papers, web_sources or [], max_papers=4, max_web=4)
    lines = []
    for paper in clean_papers:
        journal = str(paper.get("journal") or "").strip()
        year = str(paper.get("year") or "").strip()
        source_type = str(paper.get("source_type") or "学術DB").strip()
        publication = "".join(value for value in (journal, f"（{year}）" if year else "") if value)
        publication_text = f" — {publication}" if publication else ""
        lines.append(f"- 📄 研究：『{paper['title']}』{publication_text} ／ [原文を見る（{source_type}）]({paper['url']})")
    for web in clean_web:
        lines.append(f"- 🌐 参考記事：[{web['title']}]({web['url']})")
    if not lines:
        return (
            "\n\n---\n📚 **この回答の参考にした研究・資料**（専門的な内容なので、気になる方だけ原文をどうぞ）：\n"
            "- 今回は回答に紐づく外部の論文・Webソースを確認できませんでした。内蔵の知識ベースと蓄積学習データに基づく解説です（原文の転載は行っていません）。"
        )
    return "\n\n---\n📚 **この回答の参考にした研究・資料**（専門的な内容なので、気になる方だけ原文をどうぞ）：\n" + "\n".join(lines)


def _finalize_research_context(
    research_context: dict[str, Any],
    extra_web_sources: list[dict[str, str]],
    extra_queries: list[str],
    query: str,
    answer: str,
    mode: str,
    char_name: str,
    research_out: Optional[dict[str, Any]] = None,
) -> str:
    papers = list(research_context.get("papers") or [])
    web_sources = list(research_context.get("web_sources") or []) + extra_web_sources
    clean_papers, clean_web = _merge_research_sources(papers, web_sources, max_papers=4, max_web=4)
    queries = list(research_context.get("search_queries") or [])
    for query_text in extra_queries:
        if query_text and query_text not in queries:
            queries.append(query_text)
    final_context = dict(research_context)
    final_context.update({"papers": clean_papers, "web_sources": clean_web, "search_queries": queries})
    _save_learned_research(query, final_context, answer, char_name, mode=mode)
    if not clean_papers and not clean_web:
        print(
            f"[no sources] q={query[:60]!r} raw_papers={len(papers)} raw_web={len(web_sources)} "
            f"grounding_queries={queries}",
            flush=True,
        )
    if isinstance(research_out, dict):
        research_out["all_sources"] = [
            {
                "title": str(item.get("title") or ""),
                "url": str(item.get("url") or ""),
                "source_type": str(item.get("source_type") or ""),
            }
            for item in [*clean_papers, *clean_web]
        ]
        research_out["search_queries"] = queries
    return _format_verified_sources_markdown(clean_papers, clean_web)


def add_user_memory_item(username: str, note_text: str) -> None:
    clean_text = note_text.strip()
    if not clean_text:
        return
    notes = load_user_memory(username)
    rank_prefixes = ("段位:", "段位：")
    title_prefixes = ("称号:", "称号：")
    if clean_text.startswith(rank_prefixes):
        notes = [item for item in notes if not item.startswith(rank_prefixes)]
    elif clean_text.startswith(title_prefixes):
        notes = [item for item in notes if not item.startswith(title_prefixes)]
    elif clean_text in notes:
        return
    notes.append(clean_text)
    save_user_memory(username, notes)


def auto_extract_and_save_memory(username: str, user_text: str) -> list[str]:
    api_key = get_secret("GEMINI_API_KEY")
    if (
        not api_key
        or genai is None
        or not user_text
        or len(user_text.strip()) < 4
    ):
        return []
    settings = load_user_settings(username)
    if not (settings.get("memory_enabled", True) and settings.get("auto_learn", True)):
        return []
    trigger_words = (
        "弓", "矢", "kg", "キロ", "段", "級", "中学", "高校", "大学", "部活", "社会人",
        "cm", "流派", "直心", "肥後", "グラス", "カーボン", "早気", "もたれ", "手の内",
        "審査", "大会", "歴", "年目", "錬士", "教士", "範士", "称号", "私", "僕", "俺",
        "覚えて", "記憶", "メモ", "カルテ", "パーソナライズ", "カスタム指示",
        "今後", "これから", "ずっと", "目標", "身長", "利き手", "悩み", "癖",
        "苦手", "得意", "口調", "箇条書き", "短く", "詳しく", "答えて", "お願い",
    )
    if not any(word in user_text for word in trigger_words):
        return []
    prompt = (
        "以下は弓道の射手の発言です。今後の指導に永続的に反映すべき情報があれば抽出してください。\n"
        "・射手自身の情報（弓具・段位・所属・悩み・癖・目標・体格・苦手など）は `MEMORY: 内容`（25文字以内）\n"
        "・AIの答え方への要望（口調・長さ・形式・説明レベルなど）は `PREF: 内容`（40文字以内）\n"
        "最大2行まで出力し、該当がなければ「なし」とだけ答えてください。\n\n"
        f"【発言】\n{user_text}\n\n"
        "段位は「MEMORY: 段位: 参段」、称号は「MEMORY: 称号: 錬士」の形式で出力してください。"
    )
    text = ""
    client = genai.Client(api_key=api_key)
    for m_name in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"):
        try:
            result = client.models.generate_content(
                model=m_name,
                contents=prompt,
            )
            text = (getattr(result, "text", None) or "").strip()
            if text:
                break
        except Exception as exc:
            print(f"[auto_extract_and_save_memory error] model={m_name}: {exc}", flush=True)
            continue
    if not text or text == "なし":
        return []
    saved = []
    for line in text.splitlines():
        item = line.strip().lstrip("・-*\t ")
        if not item or item.startswith("なし"):
            continue
        if item.upper().startswith("PREF:"):
            pref_val = item[5:].strip()
            if pref_val and len(pref_val) <= 60:
                ci = load_custom_instructions(username)
                cur_pref = (ci.get("response_pref") or "").strip()
                if pref_val not in cur_pref:
                    new_pref = f"{cur_pref}\n・{pref_val}".strip() if cur_pref else f"・{pref_val}"
                    save_custom_instructions(username, ci.get("profile", ""), new_pref)
                    saved.append(f"回答設定: {pref_val}")
            continue
        if item.upper().startswith("MEMORY:"):
            item = item[7:].strip()
        if item and len(item) <= 40:
            add_user_memory_item(username, item)
            saved.append(item)
    return saved


def generate_smart_title(user_text: str) -> str:
    if not user_text:
        return "弓道稽古録"
    fallback = user_text[:15] + ("..." if len(user_text) > 15 else "")
    api_key = get_secret("GEMINI_API_KEY")
    if not api_key or genai is None:
        return fallback
    prompt = (
        "次の弓道の質問から、会話履歴一覧用の簡潔で分かりやすい日本語タイトルを10〜15文字程度で1つだけ作成してください。"
        "カギカッコや句読点は不要です。\n\n"
        f"質問: {user_text}"
    )
    try:
        result = genai.Client(api_key=api_key).models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
        )
        if result.text:
            return result.text.strip().replace("「", "").replace("」", "").replace("『", "").replace("』", "")[:20]
    except Exception as exc:
        print(f"[generate_smart_title error]: {exc}", flush=True)
    return fallback


def save_learning_log(
    log_id: str,
    mode: str,
    char_name: str,
    query_summary: str,
    sources: Optional[list[dict[str, Any]]] = None,
    search_queries: Optional[list[str]] = None,
    muscle_scores: Optional[dict[str, Any]] = None,
    posture_3d: Optional[dict[str, Any]] = None,
) -> None:
    if not log_id:
        return
    now = time.strftime("%Y-%m-%d %H:%M")
    row: dict[str, Any] = {
        "log_id": log_id,
        "created_at": now,
        "mode": mode,
        "char_name": char_name,
        "query_summary": query_summary.strip()[:180],
        "muscle_scores": muscle_scores,
        "posture_3d": posture_3d,
        "feedback": "",
        "feedback_note": "",
    }
    if sources:
        row["sources"] = sources[:10]
    if search_queries:
        row["search_queries"] = [str(query).strip() for query in search_queries if str(query).strip()][:8]
    logs = [item for item in _load_learning_logs() if item.get("log_id") != log_id]
    logs.append(row)
    _write_json_atomically(LEARNING_LOGS_FILE, logs[-300:])
    if is_supabase_enabled():
        result = _sb_request(
            "POST",
            "yumiqa_learning_logs?on_conflict=log_id",
            body={key: row[key] for key in (
                "log_id", "created_at", "mode", "char_name", "query_summary",
                "muscle_scores", "posture_3d", "feedback", "feedback_note",
            )},
            extra_headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        if result is None:
            _sb_request(
                "POST",
                "yumiqa_user_data?on_conflict=data_key",
                body={
                    "data_key": f"_system_learning:learning_log:{log_id}",
                    "username": "_system_learning",
                    "category": "learning_log",
                    "item_id": log_id,
                    "payload": row,
                    "updated_at": now,
                },
                extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
            )


def get_local_response(user_input: str, char_name: str) -> str:
    for keyword, responses in LOCAL_RESPONSES.items():
        if keyword in user_input:
            return responses.get(char_name, responses["師範（無幻先生）"])
    if char_name == "師範（無幻先生）":
        return (
            f"うむ、『{user_input}』についてじゃな。弓道では、技の巧拙を追う前に姿勢と呼吸を見つめ直すことが肝要じゃ。"
            "胴造りが安定しているか、肩に余分な力が入っていないかを確認し、一本一本を大切に引きなされ。"
        )
    if char_name == "弓道部の先輩（葵先輩）":
        return (
            f"『{user_input}』の相談だね！最初は焦らず、素引きや巻藁でゆっくり体の感覚を確かめてみよう。"
            "一つずつ試して、自分に合う感覚を一緒に見つけていこう！"
        )
    return (
        f"『{user_input}』について、運動連鎖における体幹の安定性や肩甲骨まわりの動きを確認してみましょう。"
        "見えない部分は断定せず、矢束の均等性と左右の筋出力バランスも併せて確かめてください。"
    )


def stream_chat_response(
    username: str,
    char_name: str,
    user_input: str,
    history_messages: list[dict[str, Any]],
    is_regenerate: bool = False,
    session_id: Optional[str] = None,
    research_out: Optional[dict[str, Any]] = None,
) -> Generator[str, None, None]:
    """app.py と同じ流れ：J-STAGE・CiNii検索 → Googleブラウザ検索（グラウンディング）つきGemini回答 → 出典を末尾に付与"""
    api_key = get_secret("GEMINI_API_KEY")
    gemini_ready = genai is not None and genai_types is not None and bool(api_key)
    # 論文検索・記憶・カスタム指示・フィードバック要約は互いに独立なので並列で用意する（直列だと合計待ちになる）
    prefetch_pool = ThreadPoolExecutor(max_workers=4)
    try:
        research_job = prefetch_pool.submit(_research_kyudo_for_query, user_input)
        prompt_jobs: dict[str, Any] = {}
        if gemini_ready:
            prompt_jobs = {
                "memory": prefetch_pool.submit(_build_memory_prompt_section, username, session_id),
                "custom": prefetch_pool.submit(_build_custom_instructions_prompt, username),
                "feedback": prefetch_pool.submit(_build_learning_feedback_hint),
            }
        research_context = research_job.result()
        prefetched = {key: job.result() for key, job in prompt_jobs.items()}
    finally:
        prefetch_pool.shutdown(wait=False)

    if genai is not None and genai_types is not None and api_key:
        prompt = _build_chat_prompt(
            username,
            char_name,
            user_input,
            history_messages,
            research_context,
            is_regenerate,
            session_id,
            prefetched=prefetched,
        )
        last_error: Optional[Exception] = None
        client = None
        try:
            client = _create_gemini_client(api_key)
        except Exception as exc:
            last_error = exc
            print(f"[stream_chat_response error] client initialization: {exc}", flush=True)

        overload_count = 0
        if client is not None:
            for model_name in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"):
                for use_search in (True, False):
                    answer_parts: list[str] = []
                    buffer: list[str] = []
                    seen_urls: set[str] = set()
                    web_sources: list[dict[str, str]] = []
                    search_queries: list[str] = []
                    had_text = False
                    try:
                        stream = client.models.generate_content_stream(
                            model=model_name,
                            contents=prompt,
                            config=_build_search_config(0.88 if is_regenerate else 0.7, use_search),
                        )
                        buffered_length = 0
                        last_yield = time.monotonic()
                        for chunk in stream:
                            _collect_grounding_from_response(chunk, seen_urls, web_sources, search_queries)
                            text = getattr(chunk, "text", None) or ""
                            if not text:
                                continue
                            had_text = True
                            answer_parts.append(text)
                            buffer.append(text)
                            buffered_length += len(text)
                            now = time.monotonic()
                            if buffered_length >= 6 or now - last_yield >= 0.02:
                                yield "".join(buffer)
                                buffer.clear()
                                buffered_length = 0
                                last_yield = now
                        if had_text:
                            if buffer:
                                yield "".join(buffer)
                            yield _finalize_research_context(
                                research_context,
                                web_sources,
                                search_queries,
                                user_input,
                                "".join(answer_parts),
                                "chat",
                                char_name,
                                research_out,
                            )
                            return
                        last_error = RuntimeError("Geminiから回答が返されませんでした。")
                    except Exception as exc:
                        last_error = exc
                        print(f"[stream_chat_response error] model={model_name} search={use_search}: {exc}", flush=True)
                        if buffer:
                            yield "".join(buffer)
                        if had_text:
                            citations = _finalize_research_context(
                                research_context,
                                web_sources,
                                search_queries,
                                user_input,
                                "".join(answer_parts),
                                "chat",
                                char_name,
                                research_out,
                            )
                            yield citations
                            yield f"\n\n⚠️ 回答の途中で{_friendly_gemini_error(exc)}"
                            return
                        if _is_overloaded_error(exc):
                            overload_count += 1
                            _overload_backoff(overload_count)

        if last_error:
            yield f"⚠️ Geminiで回答を生成できなかったため、ローカル参考回答を表示します。原因: {_friendly_gemini_error(last_error)}\n\n"

    # Gemini が使えない場合は、調査した出典つきでローカル参考回答を返す（app.py と同じ挙動）
    local_answer = get_local_response(user_input, char_name)
    if is_regenerate:
        local_answer = (
            f"（別の視点からのアドバイス）\n{local_answer}\n\n"
            "呼吸のリズムと身体の軸の意識を変えて稽古を重ねてみてください。"
        )
    citations = _finalize_research_context(
        research_context, [], [], user_input, local_answer, "chat", char_name, research_out
    )
    yield local_answer
    yield citations

def _extract_kyudo_search_terms(query_text: str) -> tuple[str, list[str], str]:
    text = re.sub(r"\s+", " ", (query_text or "").strip())
    found = [word for word in _KYUDO_DOMAIN_KEYWORDS if word in text][:3]
    if len(found) < 3:
        for token in re.findall(r"[一-龥々ヶァ-ヶー]{2,10}", text):
            if token not in _STOP_QUERY_TERMS and token not in found:
                found.append(token)
            if len(found) >= 3:
                break
    if not found:
        for token in re.findall(r"[A-Za-z]{3,20}", text):
            if token.lower() not in {"kyudo", "the", "and", "for", "with"} and token not in found:
                found.append(token)
            if len(found) >= 2:
                break
    if found:
        return f"弓道 {' '.join(found[:2])}", found, f"弓道 {found[0]}"
    return "弓道 射技 生体力学", [], "弓道 科学"


def _search_jstage_papers(query: str, limit: int = 3) -> list[dict[str, Any]]:
    if not query.strip():
        return []
    url = (
        "https://api.jstage.jst.go.jp/searchapi/do?service=3&text="
        f"{urllib.parse.quote(query)}&count={max(1, min(limit, 5))}"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "YUMIQA-KyudoAI/1.0"})
        with urllib.request.urlopen(req, timeout=4) as response:
            xml_text = response.read().decode("utf-8", "ignore")
    except Exception as exc:
        print(f"[J-STAGE search failed] q={query!r}: {type(exc).__name__}: {exc}", flush=True)
        return []

    def tag_text(block: str, tag: str) -> str:
        match = re.search(rf"<{re.escape(tag)}(?:\s[^>]*)?>(.*?)</{re.escape(tag)}>", block, re.DOTALL)
        if not match:
            return ""
        value = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", match.group(1), flags=re.DOTALL)
        return html.unescape(re.sub(r"\s+", " ", value)).strip()

    papers = []
    for match in re.finditer(r"<entry>(.*?)</entry>", xml_text, re.DOTALL):
        entry = match.group(1)
        title_block = tag_text(entry, "article_title")
        title = tag_text(title_block, "ja") or tag_text(title_block, "en") or tag_text(entry, "title")
        link_block = tag_text(entry, "article_link")
        paper_url = tag_text(link_block, "ja") or tag_text(link_block, "en")
        if not paper_url:
            link_match = re.search(r'<link[^>]+href="([^"]+)"', entry)
            paper_url = html.unescape(link_match.group(1)).strip() if link_match else ""
        if not title or not paper_url.startswith("https://"):
            continue
        author_block = tag_text(entry, "author")
        author_block = tag_text(author_block, "ja") or tag_text(author_block, "en") or author_block
        authors = [
            tag_text(author, "name")
            for author in re.findall(r"<name>.*?</name>", author_block, re.DOTALL)
        ]
        authors = [author for author in authors if author]
        material = tag_text(entry, "material_title")
        papers.append({
            "title": title,
            "authors": authors[:4],
            "journal": tag_text(material, "ja") or tag_text(material, "en"),
            "year": tag_text(entry, "pubyear"),
            "url": paper_url,
            "source_type": "J-STAGE",
        })
        if len(papers) >= limit:
            break
    return papers


def _search_cinii_papers(query: str, limit: int = 3) -> list[dict[str, Any]]:
    if not query.strip():
        return []
    url = (
        "https://cir.nii.ac.jp/opensearch/articles?q="
        f"{urllib.parse.quote(query)}&count={max(1, min(limit, 5))}&format=json"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "YUMIQA-KyudoAI/1.0"})
        with urllib.request.urlopen(req, timeout=4) as response:
            data = json.loads(response.read().decode("utf-8", "ignore"))
    except Exception as exc:
        print(f"[CiNii search failed] q={query!r}: {type(exc).__name__}: {exc}", flush=True)
        return []

    papers = []
    for item in data.get("items") or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        url = str(item.get("@id") or "").strip()
        if not title or not url.startswith(("https://", "http://")):
            continue
        creators = item.get("dc:creator") or []
        if isinstance(creators, str):
            creators = [creators]
        papers.append({
            "title": title,
            "authors": [str(author).strip() for author in creators if str(author).strip()][:4],
            "journal": str(item.get("prism:publicationName") or "").strip(),
            "year": str(item.get("prism:publicationDate") or "").strip(),
            "url": url,
            "source_type": "CiNii",
        })
        if len(papers) >= limit:
            break
    return papers


def _merge_research_sources(
    papers: list[dict[str, Any]],
    web_sources: list[dict[str, Any]],
    max_papers: int = 4,
    max_web: int = 4,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    candidates = []
    for paper in papers:
        url = str(paper.get("url") or "").strip()
        title = str(paper.get("title") or "").strip()
        title_key = re.sub(r"\s+", "", title).lower()
        if not url.startswith(("https://", "http://")) or not title or url in seen_urls or title_key in seen_titles:
            continue
        seen_urls.add(url)
        seen_titles.add(title_key)
        candidates.append(paper)
    relevant = [
        paper for paper in candidates
        if not any(term in f"{paper.get('title', '')} {paper.get('journal', '')}".lower() for term in _PAPER_EXCLUDE_TERMS)
        and any(term in f"{paper.get('title', '')} {paper.get('journal', '')}".lower() for term in _PAPER_RELEVANCE_TERMS)
    ]
    clean_web = []
    for source in web_sources:
        url = str(source.get("url") or "").strip()
        if not url.startswith(("https://", "http://")) or url in seen_urls:
            continue
        seen_urls.add(url)
        clean_web.append({
            "title": str(source.get("title") or "").strip() or url,
            "url": url,
            "source_type": source.get("source_type") or "Web検索",
        })
        if len(clean_web) >= max_web:
            break
    return relevant[:max_papers], clean_web


def _collect_grounding_from_response(
    response: Any,
    seen_urls: set[str],
    web_sources: list[dict[str, str]],
    search_queries: list[str],
) -> None:
    try:
        for candidate in getattr(response, "candidates", None) or []:
            metadata = getattr(candidate, "grounding_metadata", None)
            if not metadata:
                continue
            for query in getattr(metadata, "web_search_queries", None) or []:
                query_text = str(query or "").strip()
                if query_text and query_text not in search_queries:
                    search_queries.append(query_text)
            for chunk in getattr(metadata, "grounding_chunks", None) or []:
                source = getattr(chunk, "web", None)
                if not source:
                    continue
                url = str(getattr(source, "uri", None) or "").strip()
                title = str(getattr(source, "title", None) or "").strip() or url
                if url.startswith(("https://", "http://")) and url not in seen_urls:
                    seen_urls.add(url)
                    web_sources.append({"title": title, "url": url, "source_type": "Web検索"})
    except Exception as exc:
        print(f"[grounding metadata error]: {exc}", flush=True)


def _load_learned_research() -> list[dict[str, Any]]:
    if not os.path.exists(LEARNED_RESEARCH_FILE):
        return []
    try:
        with open(LEARNED_RESEARCH_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _find_related_learned_research(query: str, limit: int = 2) -> list[dict[str, Any]]:
    _, keywords, _ = _extract_kyudo_search_terms(query)
    items = _load_learned_research()
    scored = []
    normalized_query = query.strip().lower()
    for item in items:
        if not isinstance(item, dict):
            continue
        blob = " ".join((
            str(item.get("query") or ""),
            " ".join(str(word) for word in (item.get("keywords") or [])),
            str(item.get("evidence_summary") or ""),
        )).lower()
        score = sum(3 for keyword in keywords if keyword.lower() in blob)
        if normalized_query and normalized_query == str(item.get("query") or "").strip().lower():
            score += 5
        if score:
            scored.append((score, str(item.get("created_at") or ""), item))
    scored.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
    return [entry[2] for entry in scored[:limit]]


def _media_research_query(user_note: str, obs_data: Optional[dict[str, Any]]) -> str:
    keywords = []
    if isinstance(obs_data, dict):
        keywords.extend(str(item).strip() for item in obs_data.get("search_keywords") or [] if str(item).strip())
        keywords.extend(str(item).strip() for item in obs_data.get("observed_issues") or [] if str(item).strip())
    if user_note.strip():
        keywords.append(user_note.strip())
    terms = []
    for item in keywords:
        primary, extracted, _ = _extract_kyudo_search_terms(item)
        if primary and primary not in terms:
            terms.append(primary)
        for term in extracted:
            if term not in terms:
                terms.append(term)
        if len(terms) >= 5:
            break
    return "弓道 射法 " + " ".join(terms[:5]) if terms else "弓道 射法 骨格 動作分析"


_PAPER_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_PAPER_CACHE_TTL_SEC = 600.0
_PAPER_CACHE_MAX = 128
_RESEARCH_DEADLINE_SEC = 5.0


def _paper_cache_get(key: str) -> Optional[list[dict[str, Any]]]:
    item = _PAPER_CACHE.get(key)
    if not item:
        return None
    saved_at, papers = item
    if time.monotonic() - saved_at > _PAPER_CACHE_TTL_SEC:
        _PAPER_CACHE.pop(key, None)
        return None
    return copy.deepcopy(papers)


def _paper_cache_put(key: str, papers: list[dict[str, Any]]) -> None:
    if len(_PAPER_CACHE) >= _PAPER_CACHE_MAX:
        oldest = min(_PAPER_CACHE, key=lambda k: _PAPER_CACHE[k][0])
        _PAPER_CACHE.pop(oldest, None)
    _PAPER_CACHE[key] = (time.monotonic(), copy.deepcopy(papers))


def _research_kyudo_for_query(query: str) -> dict[str, Any]:
    primary, keywords, fallback = _extract_kyudo_search_terms(query)
    papers: list[dict[str, Any]] = []
    cache_key = f"{primary}\x00{fallback}"
    cached_papers = _paper_cache_get(cache_key)

    def search_jstage() -> list[dict[str, Any]]:
        return _search_jstage_papers(primary, 3) or (
            _search_jstage_papers(fallback, 3) if fallback != primary else []
        )

    def search_cinii() -> list[dict[str, Any]]:
        return _search_cinii_papers(primary, 3) or (
            _search_cinii_papers(fallback, 3) if fallback != primary else []
        )

    all_finished = True
    pool = ThreadPoolExecutor(max_workers=3)
    try:
        related_job = pool.submit(_find_related_learned_research, query, 2)
        if cached_papers is not None:
            papers = cached_papers
        else:
            paper_jobs = [pool.submit(search_jstage), pool.submit(search_cinii)]
            # J-STAGE と CiNii は同時に待ち、全体で最大 _RESEARCH_DEADLINE_SEC 秒で打ち切る
            done, _ = wait(paper_jobs, timeout=_RESEARCH_DEADLINE_SEC)
            for job in paper_jobs:
                if job not in done:
                    all_finished = False
                    print("[paper research error]: timed out", flush=True)
                    continue
                try:
                    papers.extend(job.result() or [])
                except Exception as exc:
                    all_finished = False
                    print(f"[paper research error]: {exc}", flush=True)
        try:
            related = related_job.result(timeout=2) or []
        except Exception as exc:
            print(f"[related research error]: {exc}", flush=True)
            related = []
    finally:
        # with 文だと全スレッドの終了を待ってしまうため、待たずに手放す
        pool.shutdown(wait=False, cancel_futures=True)
    clean_papers, _ = _merge_research_sources(papers, [])
    if cached_papers is None and all_finished and clean_papers:
        _paper_cache_put(cache_key, clean_papers)
    return {
        "query": query,
        "primary_query": primary,
        "keywords": keywords,
        "search_queries": [primary],
        "papers": clean_papers,
        "web_sources": [],
        "web_summary": "",
        "past_learned": related,
    }


def _research_prompt_hint(context: dict[str, Any]) -> str:
    """今回の調査結果（論文・Web）と過去の蓄積学習知見をプロンプト向けに整形する（app.pyと同じ構成）"""
    if not isinstance(context, dict):
        return ""
    lines = []
    papers = context.get("papers") or []
    web_sources = context.get("web_sources") or []
    web_summary = str(context.get("web_summary") or "").strip()
    past = context.get("past_learned") or []

    if papers or web_summary or web_sources:
        lines.append("【今回ブラウザ・学術DBで調査した実在根拠（今回の回答で必ず踏まえること）】")
        for paper in papers:
            authors = "・".join(paper.get("authors") or [])
            metadata = " / ".join(
                value for value in (authors, paper.get("journal"), paper.get("year"), paper.get("source_type")) if value
            )
            lines.append(f"- 論文『{paper.get('title')}』({metadata}) URL: {paper.get('url')}")
        if web_summary:
            lines.append(f"- ブラウザ（Google検索）調査の要点:\n{web_summary[:700]}")
        for web in web_sources[:4]:
            lines.append(f"- Web情報源: {web.get('title')} ({web.get('url')})")

    if past:
        lines.append("\n【過去に調査して学習蓄積した関連知見（継続学習データ）】")
        for item in past[:2]:
            evidence = str(item.get("evidence_summary") or "").strip()
            if evidence:
                lines.append(f"- 過去の関連相談「{str(item.get('query') or '')[:60]}」の調査蓄積:\n{evidence[:350]}")

    if not lines:
        lines.append(
            "【今回の学術DB検索では関連論文を取得できませんでした。"
            "Google検索ツールで弓道・生体力学の査読論文や信頼できる情報を調べて裏取りし、下の補足知識ベースも踏まえて回答してください。"
            "実在確認できない論文名・著者名・URLは作らないでください】"
        )
    return "\n" + "\n".join(lines) + "\n\n"


def _save_learned_research(
    query: str,
    context: dict[str, Any],
    answer: str,
    char_name: str,
    mode: str = "analyze",
) -> None:
    clean_query = re.sub(r"\s+", " ", query.strip())[:300]
    if not clean_query:
        return
    papers, web_sources = _merge_research_sources(
        context.get("papers") or [],
        context.get("web_sources") or [],
        max_papers=6,
        max_web=6,
    )
    normalized = re.sub(r"\s+", "", clean_query.lower())
    record_id = f"rk_{hashlib.sha256(normalized.encode('utf-8')).hexdigest()[:16]}"
    evidence = []
    for paper in papers[:3]:
        evidence.append(f"{paper.get('title', '')}({paper.get('year') or paper.get('source_type', '')})")
    summary = f"関連論文: {' / '.join(evidence)}" if evidence else ""
    if answer:
        clean_answer = re.sub(r"\s+", " ", answer).strip()
        summary = (summary + "\n" if summary else "") + f"回答要点: {clean_answer[:220]}"
    record = {
        "research_id": record_id,
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
        "mode": mode,
        "char_name": char_name,
        "query": clean_query,
        "keywords": context.get("keywords") or [],
        "search_queries": context.get("search_queries") or [],
        "papers": papers,
        "web_sources": web_sources,
        "evidence_summary": summary[:900],
    }
    items = [
        item for item in _load_learned_research()
        if isinstance(item, dict) and item.get("research_id") != record_id
    ]
    items.append(record)
    _write_json_atomically(LEARNED_RESEARCH_FILE, items[-500:])
    if is_supabase_enabled():
        _sb_request(
            "POST",
            "yumiqa_user_data?on_conflict=data_key",
            body={
                "data_key": f"_system_learning:research:{record_id}",
                "username": "_system_learning",
                "category": "research_knowledge",
                "item_id": record_id,
                "payload": record,
                "updated_at": record["created_at"],
            },
            extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )


def _video_learning_hint(obs_data: Optional[dict[str, Any]] = None) -> str:
    try:
        with open(LEARNED_VIDEO_FILE, "r", encoding="utf-8") as f:
            records = json.load(f)
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(records, list) or not records:
        return ""
    sums: dict[str, float] = {}
    counts: dict[str, int] = {}
    issues: dict[str, int] = {}
    for record in records[-80:]:
        if not isinstance(record, dict):
            continue
        for key, raw_value in (record.get("muscle_scores") or {}).items():
            try:
                sums[key] = sums.get(key, 0) + float(raw_value)
                counts[key] = counts.get(key, 0) + 1
            except (TypeError, ValueError):
                continue
        for issue in record.get("observed_issues") or []:
            issue = str(issue).strip()
            if issue:
                issues[issue] = issues.get(issue, 0) + 1
    lines = [f"【匿名の動画解析蓄積データ（過去 {min(len(records), 80)} 件）】"]
    averages = [f"{key}: 平均{sums[key] / counts[key]:.1f}" for key in sums if counts.get(key)]
    if averages:
        lines.append("- 平均筋活動バランス: " + " / ".join(averages))
    if issues:
        lines.append("- 頻出課題: " + " / ".join(f"{key}({count}件)" for key, count in sorted(issues.items(), key=lambda pair: pair[1], reverse=True)[:4]))
    if isinstance(obs_data, dict):
        angle = str(obs_data.get("camera_angle") or "").lower()
        matching = [r for r in records[-80:] if isinstance(r, dict) and str(r.get("camera_angle") or "").lower() == angle]
        for record in matching[-2:]:
            summary = str(record.get("coaching_summary") or "").strip()
            if summary:
                lines.append(f"- 同じ撮影角度の過去例: {summary[:180]}")
    return "\n".join(lines) + "\n" if len(lines) > 1 else ""


def _save_video_learning_record(
    query: str,
    char_name: str,
    muscle_scores: dict[str, Any],
    posture_data: dict[str, Any],
    obs_data: Optional[dict[str, Any]],
    summary: str,
    sources: list[dict[str, str]],
) -> None:
    try:
        with open(LEARNED_VIDEO_FILE, "r", encoding="utf-8") as f:
            records = json.load(f)
        if not isinstance(records, list):
            records = []
    except (OSError, json.JSONDecodeError):
        records = []
    analysis_id = f"va_{hashlib.sha256(f'{time.time_ns()}:{query}'.encode('utf-8')).hexdigest()[:16]}"
    sanitized_posture = {
        key: value for key, value in posture_data.items()
        if key not in ("measured_joints_3d", "ideal_joints_3d", "kai_frame_b64")
    }
    records.append({
        "analysis_id": analysis_id,
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
        "char_name": char_name,
        "camera_angle": posture_data.get("camera_angle") or (obs_data or {}).get("camera_angle") or "front",
        "query_summary": re.sub(r"\s+", " ", query.strip())[:160],
        "muscle_scores": muscle_scores,
        "posture_3d": sanitized_posture,
        "observed_issues": (obs_data or {}).get("observed_issues") or [],
        "observed_strengths": (obs_data or {}).get("observed_strengths") or [],
        "coaching_summary": re.sub(r"\s+", " ", summary.strip())[:360],
        "sources": sources[:8],
    })
    _write_json_atomically(LEARNED_VIDEO_FILE, records[-300:])
    if is_supabase_enabled():
        _sb_request(
            "POST",
            "yumiqa_user_data?on_conflict=data_key",
            body={
                "data_key": f"_system_learning:video:{analysis_id}",
                "username": "_system_learning",
                "category": "video_learning",
                "item_id": analysis_id,
                "payload": records[-1],
                "updated_at": records[-1]["created_at"],
            },
            extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )


def _video_user_context(username: str) -> str:
    settings = load_user_settings(username)
    parts = []
    if username and not username.startswith("guest_"):
        parts.append(f"【相談者】ID「{username}」。呼びかけは「{username}さん」としてください。")
    if settings.get("memory_enabled", True):
        memory = load_user_memory(username)
        if memory:
            parts.append("【射手カルテ】\n" + "\n".join(f"- {note}" for note in memory[:20]))
    if settings.get("ref_history"):
        sessions = get_all_sessions(username)[:8]
        topics = [str(session.get("title") or "").strip() for session in sessions if session.get("title")]
        if topics:
            parts.append("【最近の相談テーマ】\n" + "\n".join(f"- {topic}" for topic in topics))
    custom = load_custom_instructions(username)
    if custom.get("profile"):
        parts.append(f"【ユーザープロフィール】\n{custom['profile']}")
    if custom.get("response_pref"):
        parts.append(f"【希望する応答スタイル】\n{custom['response_pref']}")
    if settings.get("answer_style") == "簡潔":
        parts.append("回答は要点を絞り、短めにまとめてください。")
    elif settings.get("answer_style") == "詳しく":
        parts.append("根拠や実践ドリルまで丁寧に詳しく解説してください。")
    return "\n\n".join(parts)


def build_plotly_charts(
    muscle_data: dict[str, Any],
    posture_data: dict[str, Any],
    view_mode: str = "front",
    show_ideal_reference: bool = False,
) -> dict[str, Any]:
    if kv is None:
        return {}
    radar_fig = kv.create_muscle_radar_chart(muscle_data)
    skel_fig = kv.create_3d_kyudo_skeleton(
        posture_data,
        view_mode=view_mode,
        show_ideal_reference=show_ideal_reference,
    )
    skel_fig.update_layout(height=360)
    return {
        "radar": json.loads(radar_fig.to_json()),
        "skeleton": json.loads(skel_fig.to_json()),
    }


def _derive_video_research_query(user_note: str, obs_data: Optional[dict[str, Any]]) -> str:
    """動画観察から判明した課題・筋活動・姿勢数値とユーザーメモから、論文・Web検索用の調査クエリを組み立てる（app.pyと同じ）"""
    terms: list[str] = []
    if isinstance(obs_data, dict):
        for kw in (obs_data.get("search_keywords") or []):
            s = re.sub(r"\s+", " ", str(kw or "").strip())
            if s and s not in terms:
                terms.append(s)
        for iss in (obs_data.get("observed_issues") or []):
            _, kws, _ = _extract_kyudo_search_terms(str(iss))
            for k in kws:
                if k not in terms:
                    terms.append(k)
        ms = obs_data.get("muscle_scores") or {}
        if isinstance(ms, dict):
            try:
                if float(ms.get("首肩の脱力(僧帽筋)", 75)) < 72 and "僧帽筋" not in terms:
                    terms.append("僧帽筋")
                if float(ms.get("背中の引き込み(広背筋)", 78)) < 72 and "広背筋" not in terms:
                    terms.append("広背筋")
                if float(ms.get("手の内の柔らかさ", 72)) < 72 and "手の内" not in terms:
                    terms.append("手の内")
            except (TypeError, ValueError):
                pass
        p3d = obs_data.get("posture_3d") or {}
        if isinstance(p3d, dict):
            try:
                if abs(float(p3d.get("trunk_tilt_pitch", 0.0))) > 2.5 and "重心" not in terms:
                    terms.append("重心")
                if (abs(float(p3d.get("elbow_back_depth", 0.0))) > 2.5 or abs(float(p3d.get("torikake_depth", 0.0))) > 2.5) and "離れ" not in terms:
                    terms.append("離れ")
            except (TypeError, ValueError):
                pass
    if (user_note or "").strip():
        _, u_kws, _ = _extract_kyudo_search_terms(user_note)
        for k in u_kws:
            if k not in terms:
                terms.append(k)
    if not terms:
        return "弓道 射形 筋電図 重心 生体力学"
    cleaned = " ".join(terms[:4])
    return cleaned if "弓道" in cleaned else f"弓道 {cleaned}"


def _build_muscle_score_directives(muscle_scores: Optional[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """スコア閾値に基づき、数値と矛盾する解説を書かないための判定フラグを作る（app.pyと同じ）"""
    if not isinstance(muscle_scores, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for key, raw in muscle_scores.items():
        try:
            value = round(float(raw), 1)
        except (TypeError, ValueError):
            continue
        if value >= 80.0:
            flag = "良好（長所として褒める・維持。課題や力みとして否定しない）"
        elif value >= 65.0:
            flag = "概ね良好（軽微な微調整の余地のみ言及可）"
        else:
            flag = "要改善（重点的に課題を指摘し改善ドリルを提案）"
        out[str(key)] = {"score": value, "directive": flag}
    return out


def analyze_media_stream(
    username: str,
    char_name: str,
    user_note: str,
    media_files: list[tuple[bytes, str]] | bytes,
    filename: Optional[str] = None,
    research_out: Optional[dict[str, Any]] = None,
    client_bio_data: Optional[dict[str, Any]] = None,
) -> Generator[dict[str, Any], None, None]:
    if isinstance(media_files, bytes):
        selected_files = [(media_files, filename or "video.mp4")]
    else:
        selected_files = media_files[:2]
    if not selected_files:
        yield {"type": "token", "text": "⚠️ ファイルが添付されていません。"}
        return

    api_key = get_secret("GEMINI_API_KEY")
    if genai is None or not genai_types or not api_key:
        yield {"type": "token", "text": "⚠️ 動画・画像の本格分析にはGemini APIキーが必要です。設定を確認してください。"}
        return

    tmp_paths: list[str] = []
    gemini_files: list[Any] = []
    client = None
    side_pool: Optional[ThreadPoolExecutor] = None
    upload_future: Any = None
    user_profile = build_user_biomech_profile(username)
    bio_data: dict[str, Any] = {"available": False}
    bio_reason = ""  # 実測3D骨格を作れなかった理由コード（画面の案内文の出し分けに使う）
    obs_data: Optional[dict[str, Any]] = None
    muscle_data: dict[str, Any] = {
        "首肩の脱力(僧帽筋)": 72,
        "背中の引き込み(広背筋)": 76,
        "胸郭の広がり(深呼吸)": 70,
        "体幹・丹田の安定": 78,
        "手の内の柔らかさ": 70,
        "十文字の伸び合い": 74,
    }
    posture_data: dict[str, Any] = {
        "trunk_tilt_pitch": 1.0,
        "trunk_tilt_roll": 0.0,
        "shoulder_draw_level": 0.0,
        "height_scale": 1.0,
        "shoulder_width_scale": 1.0,
        "draw_length_ratio": 0.0,
        "torikake_depth": 0.0,
        "elbow_back_depth": 0.0,
        "oshide_angle_y": 0.0,
    }
    try:
        exts = []
        for file_bytes, file_name in selected_files:
            ext = os.path.splitext(file_name)[1].lower() or ".mp4"
            exts.append(ext)
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tf:
                tf.write(file_bytes)
                tmp_paths.append(tf.name)

        client = genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=45_000),
        )

        def _prepare_one_media(item: Any) -> Any:
            (media_bytes, _media_name), media_path, media_ext = item
            if media_ext in (".jpg", ".jpeg", ".png"):
                mime = "image/png" if media_ext == ".png" else "image/jpeg"
                return genai_types.Part.from_bytes(data=media_bytes, mime_type=mime)
            uploaded = client.files.upload(file=media_path)
            gemini_files.append(uploaded)  # 失敗時も確実に後片付けできるよう、アップロード直後に登録
            max_processing_polls = 300
            polls = 0
            while getattr(uploaded, "state", None) and str(uploaded.state.name) == "PROCESSING":
                if polls >= max_processing_polls:
                    raise TimeoutError("Gemini file processing timed out")
                time.sleep(1)
                uploaded = client.files.get(name=uploaded.name)
                polls += 1
            if getattr(uploaded, "state", None) and str(uploaded.state.name) == "FAILED":
                raise ValueError("動画の処理に失敗しました。別の形式や短めの動画をお試しください。")
            return uploaded

        def _upload_all_media() -> list[Any]:
            items = list(zip(selected_files, tmp_paths, exts))
            if len(items) <= 1:
                return [_prepare_one_media(item) for item in items]
            with ThreadPoolExecutor(max_workers=len(items)) as upload_pool:
                return list(upload_pool.map(_prepare_one_media, items))

        # Geminiへのアップロードと姿勢推定（CPU処理）は互いに独立なので同時に進める
        side_pool = ThreadPoolExecutor(max_workers=2)
        upload_future = side_pool.submit(_upload_all_media)

        local_pose_disabled = get_secret("DISABLE_LOCAL_POSE").lower() in ("1", "true", "yes")
        if isinstance(client_bio_data, dict) and client_bio_data.get("available"):
            bio_data = dict(client_bio_data)
            kfs = []
            for b64_item in (bio_data.get("keyframes_b64") or [])[:4]:
                try:
                    if isinstance(b64_item, str) and b64_item:
                        kfs.append({"jpeg": base64.b64decode(b64_item)})
                except Exception:
                    pass
            bio_data["keyframes_jpeg"] = kfs
            kai_b64 = bio_data.get("kai_frame_b64")
            if isinstance(kai_b64, str) and kai_b64:
                try:
                    bio_data["kai_frame_jpeg"] = base64.b64decode(kai_b64)
                except Exception:
                    pass
            decoded_segs = []
            for seg in (bio_data.get("kai_segments") or []):
                if not isinstance(seg, dict):
                    continue
                seg_copy = dict(seg)
                b64_seg = seg_copy.pop("b64", None)
                if isinstance(b64_seg, str) and b64_seg:
                    try:
                        seg_copy["jpeg"] = base64.b64decode(b64_seg)
                    except Exception:
                        pass
                decoded_segs.append(seg_copy)
            if decoded_segs:
                bio_data["kai_segments"] = decoded_segs
        elif local_pose_disabled:
            bio_reason = "disabled_by_env"
        elif kb is None:
            bio_reason = "module_missing"
        elif not kb.is_cv_pose_available():
            bio_reason = "engine_unavailable"

        if not bio_data.get("available") and not local_pose_disabled and kb is not None and kb.is_cv_pose_available():
            bio_list = []
            for path, ext in zip(tmp_paths, exts):
                try:
                    bio_list.append(kb.extract_media_biomechanics(
                        path,
                        is_video=ext in (".mp4", ".mov", ".avi", ".webm"),
                        user_profile=user_profile,
                    ))
                except Exception as e:
                    print(f"[extract_media_biomechanics error]: {e}", flush=True)
                    bio_list.append({"available": False, "reason": "extract_exception"})
            try:
                if len(bio_list) == 2:
                    bio_data = kb.fuse_dual_view_biomechanics(
                        bio_list[0],
                        bio_list[1],
                        user_profile=user_profile,
                    )
                elif bio_list:
                    bio_data = bio_list[0]
            except Exception as e:
                print(f"[fuse_dual_view_biomechanics error]: {e}", flush=True)
                bio_data = {"available": False, "reason": "fuse_error"}
            if not bio_data.get("available"):
                bio_reason = str(bio_data.get("reason") or "unknown")
                print(f"[pose unavailable] reason={bio_reason}", flush=True)

        if client:
            c_info = CHARACTERS.get(char_name) or next(iter(CHARACTERS.values()))
            model_candidates = ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest")

            keyframe_parts = []
            bio_telemetry_block = ""
            if bio_data.get("available"):
                bm = bio_data.get("measured_metrics") or {}
                bp = bio_data.get("posture_3d") or {}
                rel = bp.get("reliability") or {}
                _eng_label = str(bm.get("pose_engine") or bio_data.get("pose_engine") or "pose")
                _teno_txt = f" / MMPose押手手の内指標: {bm.get('mmpose_tenouchi_score')}点" if bm.get("mmpose_tenouchi_score") is not None else ""
                bio_telemetry_block = (
                    "\n【MMPose / MediaPipe 骨格実測テレメトリ（画像・動画からの実測値）】\n"
                    f"- 解析エンジン: {_eng_label} / 方式: {'2視点ステレオ統合' if bp.get('fusion_mode') == 'dual_view' else '単一視点実測'} / 検出カメラ角: {bio_data.get('camera_angle')} ({rel.get('confidence_label', '')})\n"
                    f"- 解析フレーム数: {bio_data.get('frames_analyzed', 1)}枚 / 袴オクルージョン補間: {'あり' if bm.get('hakama_interpolated') else 'なし'}{_teno_txt}\n"
                    f"- 体幹前傾角(pitch): {bp.get('trunk_tilt_pitch')}° [{rel.get('trunk_pitch', '')}], 左右傾き(roll): {bp.get('trunk_tilt_roll')}° [{rel.get('trunk_roll', '')}]\n"
                    f"- 両肩・肘上下差(shoulder_draw_level): {bp.get('shoulder_draw_level')} [{rel.get('shoulder_level', '')}]\n"
                    f"- 矢筋前後ズレ(押手:{bp.get('oshide_angle_y')} / 取懸:{bp.get('torikake_depth')} / 妻手肘:{bp.get('elbow_back_depth')}) [{rel.get('depth_yaju', '')}]\n"
                    f"- 会の持続時間: {bm.get('kai_duration_sec')}秒 {'（※早気傾向注意）' if bm.get('hayake_warning') else ''} / 会のブレ幅: ±{bm.get('kai_sway_cm')}cm\n"
                    f"- 打起し→会での肩すくみ変化(耳-肩距離縮小率): {bm.get('shrug_drop_pct')}%\n"
                    f"- 物理指標初期スコア: {json.dumps(bio_data.get('physical_scores') or {}, ensure_ascii=False)}\n"
                    "※この実測数値と、添付した射法八節キーフレーム（打起し・会・離れ・残心）の骨格ラインも根拠として、映像からしか分からない「手の内・物見・胸郭・残心の気迫」を正確に採点・記述してください。\n"
                )
                for kf in (bio_data.get("keyframes_jpeg") or [])[:4]:
                    try:
                        keyframe_parts.append(genai_types.Part.from_bytes(data=kf["jpeg"], mime_type="image/jpeg"))
                    except Exception:
                        pass

            media_contents: list[Any] = []
            try:
                media_contents = upload_future.result()
            except Exception as e:
                print(f"[gemini upload error]: {e}", flush=True)
                yield {"type": "token", "text": f"⚠️ Geminiへのファイルアップロードに失敗しました: {e}"}
                return

            # フェーズ1: 動画・実測キーフレームの構造化観察
            obs_prompt = f"""
あなたは弓道の生体力学（バイオメカニクス）解析エンジンです。提供された射形動画・画像（および添付の骨格オーバーレイキーフレーム）を厳密に観察し、必ず指定のJSONスキーマに従って出力してください。

※複数人が映っている場合は、弓を引き切って会に入っている射手だけを解析対象にし、別の動作をしている人や待機中の人は評価・言及しないでください。

【カメラ角度判定】
camera_angle は "front" / "side" / "top" / "oblique" のいずれか（真上・俯瞰撮影なら必ず "top"、2視点入力なら正面側を主角にする）。

【厳密採点ルーブリック（0〜100点・偏りや固定値出力禁止）】
- 90〜100点: 熟練・高段者レベル。上肢の余分な力みがなく背中の深層筋主導で伸び合い、離れ・残心が不動。
- 75〜89点: 概ね良好。基本軸は保たれているが、引分け終盤〜会に軽微な癖・力みが見られる。
- 60〜74点: 要改善。僧帽筋のすくみ、左右傾き、会の浅さ、手の内の握り込み等が明確に確認できる。
- 59点以下: 顕著な崩れ・強い表層筋優位・早気や大きな矢筋ブレが見られる。
※映像に映っていない要素（例：真横撮影での左右肩水平、正面撮影での真上矢筋前後ズレ）は無理に断定せず、実測テレメトリと整合する範囲で推定し、visual_facts に「見えた範囲と見えない範囲」を正直に書いてください。

{bio_telemetry_block}
{_video_learning_hint(None)}
【射手からのコメント・気になっている点】
{user_note if user_note else "特になし（全体的な射形・筋肉の使い方を見てほしい）"}
"""
            for m_name in model_candidates:
                for use_schema in (True, False):
                    try:
                        config_args: dict[str, Any] = {"temperature": 0.0}
                        if use_schema:
                            config_args.update({
                                "response_mime_type": "application/json",
                                "response_schema": _OBS_RESPONSE_SCHEMA,
                            })
                        obs_resp = client.models.generate_content(
                            model=m_name,
                            contents=[*media_contents, *keyframe_parts, obs_prompt],
                            config=genai_types.GenerateContentConfig(**config_args),
                        )
                        obs_raw = (getattr(obs_resp, "text", None) or "").strip()
                        match = re.search(r"```json\s*(\{.*?\})\s*```", obs_raw, re.DOTALL) or re.search(r"(\{.*\})", obs_raw, re.DOTALL)
                        if match:
                            parsed_obs = json.loads(match.group(1))
                            if isinstance(parsed_obs, dict) and isinstance(parsed_obs.get("muscle_scores"), dict):
                                obs_data = parsed_obs
                                break
                    except Exception as e:
                        print(f"[obs phase error] model={m_name} schema={use_schema}: {e}", flush=True)
                        continue
                if obs_data is not None:
                    break

            if obs_data is not None:
                research_query = _derive_video_research_query(user_note, obs_data)
            else:
                research_query = f"弓道 射形 生体力学 {user_note}".strip() if (user_note or "").strip() else "弓道 射形 筋電図 重心 生体力学"
            try:
                research_context = _research_kyudo_for_query(research_query)
            except Exception as e:
                print(f"[media research error]: {e}", flush=True)
                research_context = {
                    "query": research_query,
                    "keywords": [],
                    "search_queries": [],
                    "papers": [],
                    "web_sources": [],
                    "web_summary": "",
                    "past_learned": [],
                }
            research_hint = _research_prompt_hint(research_context)
            learning_hint = _video_learning_hint(obs_data)
            # app.py と同じ：射手メモリ・カスタム指示・フィードバック傾向をプロンプトへ渡す
            memory_section = _build_memory_prompt_section(username, None)
            custom_instructions = _build_custom_instructions_prompt(username)
            feedback_hint = _build_learning_feedback_hint()

            # ハイブリッド統合（app.py と同一の kb.fuse_with_gemini_scores）
            if kb is not None:
                try:
                    fused_m, fused_p = kb.fuse_with_gemini_scores(
                        bio_data,
                        obs_data,
                        user_profile=user_profile,
                    )
                    if isinstance(fused_m, dict):
                        muscle_data = fused_m
                    if isinstance(fused_p, dict):
                        posture_data = fused_p
                except Exception as e:
                    print(f"[fuse_with_gemini_scores error]: {e}", flush=True)
                    bio_reason = "fuse_error"
            elif isinstance(obs_data, dict):
                muscle_data = obs_data.get("muscle_scores") or muscle_data
                posture_data = obs_data.get("posture_3d") or posture_data

            # 実測3D骨格が無いときは理由を添える（画面側で原因に合った案内を出す）
            if not isinstance(posture_data.get("measured_joints_3d"), dict):
                posture_data["pose_unavailable_reason"] = bio_reason or "unknown"

            personal_delta = _personal_biomech_delta(username, muscle_data, posture_data)
            posture_data.setdefault("hayake_threshold_sec", user_profile.get("hayake_threshold_sec", 1.3))
            if user_profile.get("profile_label"):
                posture_data.setdefault("user_profile_label", user_profile["profile_label"])
            if personal_delta:
                posture_data["personal_delta"] = personal_delta
            _update_user_biomech_profile(username, muscle_data, posture_data)

            # Keep the source frame ephemeral; it is sent to the active client, not saved in session data.
            viz_event: dict[str, Any] = {
                "type": "viz",
                "muscle_data": muscle_data,
                "posture_data": posture_data,
            }
            kai_frame_jpeg = bio_data.get("kai_frame_jpeg")
            if bio_data.get("is_video") and isinstance(kai_frame_jpeg, bytes):
                viz_event["kai_frame_b64"] = base64.b64encode(kai_frame_jpeg).decode("ascii")
                kai_frame_t_sec = bio_data.get("kai_frame_t_sec")
                if isinstance(kai_frame_t_sec, (int, float)):
                    viz_event["kai_frame_t_sec"] = float(kai_frame_t_sec)
            kai_segments = bio_data.get("kai_segments")
            if bio_data.get("is_video") and isinstance(kai_segments, list):
                viz_event["kai_frames"] = [
                    {
                        "index": int(segment["index"]),
                        "start_t_sec": float(segment["start_t_sec"]),
                        "end_t_sec": float(segment["end_t_sec"]),
                        "release_t_sec": float(segment["release_t_sec"]),
                        "representative_t_sec": float(segment["representative_t_sec"]),
                        "base64": base64.b64encode(segment["frame_jpeg"]).decode("ascii"),
                    }
                    for segment in kai_segments
                    if isinstance(segment, dict) and isinstance(segment.get("frame_jpeg"), bytes)
                ]
            yield viz_event

            # フェーズ2: 詳細指導テキストのストリーミング出力（app.py と同じ構成）
            # 論文が取得できなくても、Google検索（ブラウザ調査）と補足知識ベースで裏取りして回答する
            personal_delta_now = posture_data.get("personal_delta") or {}
            obs_summary_block = ""
            if isinstance(obs_data, dict) or bio_data.get("available"):
                _delta_txt = ""
                if personal_delta_now:
                    _dparts = []
                    if "relax_delta" in personal_delta_now:
                        _dparts.append(f"脱力 {personal_delta_now['relax_delta']:+.1f}pt")
                    if "deep_delta" in personal_delta_now:
                        _dparts.append(f"広背筋 {personal_delta_now['deep_delta']:+.1f}pt")
                    if "sway_delta_pct" in personal_delta_now:
                        _dparts.append(f"会のブレ {personal_delta_now['sway_delta_pct']:+.1f}%")
                    if _dparts:
                        _src_lbl = "あなた自身の過去" if personal_delta_now.get("source") == "personal" else "過去蓄積"
                        _delta_txt = f"- {_src_lbl}({personal_delta_now.get('sample_count', 0)}件平均)との比較: " + " / ".join(_dparts) + "\n"
                _prof_lbl = posture_data.get("user_profile_label") or user_profile.get("profile_label", "")
                _prof_txt = f"- 適用された個人最適化基準: {_prof_lbl}\n" if _prof_lbl else ""
                _score_directives = _build_muscle_score_directives(muscle_data)
                _dir_txt = (
                    f"- 数値整合性確定フラグ（絶対遵守：良好項目を力み・崩れと否定しないこと）: {json.dumps(_score_directives, ensure_ascii=False)}\n"
                    if _score_directives
                    else ""
                )
                obs_summary_block = (
                    "\n【映像・画像の立体観察＋実測結果（事実データ）】\n"
                    f"{_prof_txt}"
                    f"- 検出カメラ角度: {posture_data.get('camera_angle', 'front')}（モード: {posture_data.get('fusion_mode', 'single')}）\n"
                    f"- 見えた良い点: {', '.join(str(x) for x in ((obs_data or {}).get('observed_strengths') or []))}\n"
                    f"- 見えた課題: {', '.join(str(x) for x in ((obs_data or {}).get('observed_issues') or []))}\n"
                    f"- 動作観察メモ: {(obs_data or {}).get('visual_facts', '')}\n"
                    f"- ハイブリッド筋活動スコア: {json.dumps(muscle_data, ensure_ascii=False)}\n"
                    f"{_dir_txt}"
                    f"- 3D姿勢数値(信頼度除外): {json.dumps({k: v for k, v in posture_data.items() if k not in ('measured_joints_3d', 'ideal_joints_3d', 'personal_delta', 'kai_frame_b64', 'kai_deviations')}, ensure_ascii=False)}\n"
                    f"{bio_telemetry_block}{_delta_txt}"
                )

            coach_prompt = f"""
あなたは弓道の指導者（{char_name}）として、提供された射形動画（または画像）の実測骨格データ・観察結果と今回調査した学術論文・Web根拠をもとに、詳細かつ温かいコーチング回答を作成してください。
生体力学・骨格・筋肉に関する説明（解剖学的な内容）は、身体の専門知識がない射手でも直感的にイメージできる日常の言葉に言い換えて伝えてください。弓道の専門用語（角見・会・離れ・胴造りなど）はそのまま使ってかまいません。

{obs_summary_block}
{research_hint}
{learning_hint}
{KYUDO_SCIENTIFIC_EVIDENCE}
{feedback_hint}
{memory_section}
{custom_instructions}
※複数人が映っている場合は、弓を引き切って会に入っている射手だけを解析対象にし、別の動作をしている人や待機中の人は評価・言及しないでください。
外見のポーズだけでなく、**「深層筋（インナーマッスル）が使えているか」「表層筋（僧帽筋などの首肩）が力みすぎてブレーキになっていないか」**を、実測された数値（会の秒数、揺れ幅cm、肩すくみ変化等）と結びつけて分かりやすく伝えてください。

【撮影アングルに応じた解説方針】
特に**真上（上方・俯瞰：`camera_angle == "top"`）**から撮影された場合は、足踏み〜腰〜両肩の回旋ズレ（胴造りの捻じれ・開き胴・詰まり）、矢筋と肩線の調和、左右の肘の納まり、離れ〜残心の矢道・弦道を最優先で評価し、高さ方向（口割の高さ等）は無理に断定せず「上から見た特徴」として誠実に解説してください。
また単一視点で奥行きが「参考推定」になっている項目は、断定せず「参考目安」として誠実に扱ってください。

【射手からのコメント・気になっている点】
{user_note if user_note else "特になし（全体的な射形・筋肉の使い方を見てほしい）"}

【最も大切にすべき指導方針（コーチングアプローチ）】
一方的に欠点を決めつけて正解を押し付けるのではなく、射手が「自分の感覚と向き合い、自分で考えて工夫できる」ように導いてください。

以下の構成に沿って、わかりやすく温かく回答してください：

1. 🌟【美しく連動している筋肉と姿勢】
   まず、安定している関節のアライメントや、美しく使えている深層筋（背中や丹田など）を具体的に褒めてください。

2. 🧬【3D筋肉活動＆骨格連動の立体観察（見えた事実）】
   八節（特に打起し〜会〜離れ）において、射手の**身長・肩幅・腕の長さ・首の長さなど個人の骨格差**を踏まえたうえで、首・肩、背中・肩甲骨、胸郭、体幹・下腹（丹田）、押手の手の内と妻手の肘・口割、および真上からの矢筋・肩線チェックを日常の言葉で立体的に解説してください。

3. 🤔【自分の身体感覚への問いかけ（自省のヒント）】
   射手自身がその瞬間、体の中で何を感じていたかを振り返る問いかけを投げかけてください。

4. 🧪【自分で試せる工夫・実験プラン（筋肉の力みを解くワーク）】
   道場で射手自身が試行錯誤できるよう、異なる2つの意識（実験プランA：表層筋の脱力ドリル、実験プランB：深層筋や呼吸の連動ドリル）を提案し、感覚を比べてみるよう促してください。

5. 🎌【{char_name}からの温かい応援メッセージ】
   試行錯誤を楽しみながら前向きに稽古できるようエールを送ってください。

※【著作権法厳守】論文やWeb記事の原文を長くコピー・抜粋せず、メカニズムや実験データはあなた自身の言葉で解説してください（直接引用が必要な場合も短い一文だけを「」で囲み、AIの解説を主、引用を従にすること）。論文の図表・写真・国立国会図書館デジタルコレクション等の画像転載は禁止です。
※「6. 📚【参考・引用根拠】」のような独立セクションや参考文献リスト・架空のURLは本文に出力しないでください（調査で得た実在論文・Web情報の出典一覧はシステムが末尾に自動付与します）。
"""
            # app.py と同じ入力構成（continuation処理のため常にリストで保持）
            if keyframe_parts:
                stream_contents = [*keyframe_parts, coach_prompt]
            elif obs_data is not None:
                stream_contents = [coach_prompt]
            else:
                stream_contents = [*media_contents, coach_prompt]

            last_err = None
            overload_count = 0
            emitted_text = ""
            stream_completed = False
            web_sources = list(research_context.get("web_sources") or [])
            search_queries = list(research_context.get("search_queries") or [])
            seen_urls = {
                str(source.get("url") or "").strip()
                for source in web_sources
                if source.get("url")
            }
            for model_name in model_candidates:
                for use_search in (True, False):
                    text_before_attempt = emitted_text
                    try:
                        attempt_contents = stream_contents
                        if emitted_text:
                            continuation_prompt = (
                                f"{coach_prompt}\n\n"
                                "【回答の続き】別のモデルでの生成が中断したため、以下の文章まではすでに利用者に表示されています。"
                                "同じ内容を繰り返さず、未完の項目から自然に続きを書いてください。"
                                "まだ未出力の項目があれば補い、最後まで回答を完成させてください。\n"
                                f"--- ここまでに表示済み ---\n{emitted_text}\n"
                                "--- この続きから回答してください ---"
                            )
                            attempt_contents = [*stream_contents[:-1], continuation_prompt]
                        config_args: dict[str, Any] = {}
                        if use_search:
                            config_args["tools"] = [genai_types.Tool(google_search=genai_types.GoogleSearch())]
                        stream = client.models.generate_content_stream(
                            model=model_name,
                            contents=attempt_contents,
                            config=genai_types.GenerateContentConfig(**config_args),
                        )
                        yielded = False
                        for chunk in stream:
                            _collect_grounding_from_response(chunk, seen_urls, web_sources, search_queries)
                            txt = getattr(chunk, "text", None) or ""
                            if txt:
                                yielded = True
                                emitted_text += txt
                                yield {"type": "token", "text": txt}
                        if yielded:
                            stream_completed = True
                            break
                    except Exception as e:
                        last_err = e
                        print(f"[analyze_media_stream error] model={model_name} search={use_search}: {e}", flush=True)
                        if emitted_text != text_before_attempt:
                            break
                        if _is_overloaded_error(e):
                            overload_count += 1
                            _overload_backoff(overload_count)
                if stream_completed:
                    break

            if not stream_completed:
                if last_err:
                    error_text = str(last_err)
                    if _is_overloaded_error(error_text):
                        message = "⚠️ AIモデルが混雑しており、回答の続きを生成できませんでした。表示済みの内容は残っています。時間をおいて再試行してください。"
                    elif emitted_text:
                        message = "⚠️ 通信が中断され、回答の続きを生成できませんでした。表示済みの内容は残っています。時間をおいて再試行してください。"
                    else:
                        message = "⚠️ 解析中にエラーが発生しました。時間をおいて再試行してください。"
                else:
                    message = "⚠️ AIモデルから解析結果を受信できませんでした。時間をおいて再試行してください。"
                if emitted_text:
                    citation_text = _format_verified_sources_markdown(
                        research_context.get("papers") or [],
                        web_sources,
                    )
                    emitted_text += citation_text
                    yield {"type": "token", "text": citation_text}
                yield {"type": "token", "text": f"\n\n{message}"}
                return

            papers, web_sources = _merge_research_sources(
                research_context.get("papers") or [],
                web_sources,
                max_papers=6,
                max_web=6,
            )
            citations = [
                {"title": str(item.get("title") or ""), "url": str(item.get("url") or ""), "source_type": str(item.get("source_type") or "")}
                for item in [*papers, *web_sources]
                if str(item.get("url") or "").startswith(("https://", "http://"))
            ]
            citation_text = _format_verified_sources_markdown(papers, web_sources)
            emitted_text += citation_text
            yield {"type": "token", "text": citation_text}

            research_context.update({
                "papers": papers,
                "web_sources": web_sources,
                "search_queries": search_queries,
            })
            if isinstance(research_out, dict):
                research_out["all_sources"] = citations
                research_out["search_queries"] = search_queries
            try:
                _save_learned_research(research_query, research_context, emitted_text, char_name)
                _save_video_learning_record(
                    research_query,
                    char_name,
                    muscle_data,
                    posture_data,
                    obs_data,
                    emitted_text,
                    citations,
                )
            except Exception as e:
                print(f"[media learning save error]: {e}", flush=True)
                yield {"type": "token", "text": "\n\n⚠️ 今回の解析結果は表示されましたが、学習履歴への保存に失敗しました。"}
    finally:
        if upload_future is not None:
            # 途中離脱でもアップロード中のファイルを取りこぼさず削除できるよう、完了を待つ
            try:
                upload_future.result(timeout=120)
            except Exception:
                pass
        if side_pool is not None:
            side_pool.shutdown(wait=False)
        for tmp_path in tmp_paths:
            try:
                if os.path.exists(tmp_path):
                    size = os.path.getsize(tmp_path)
                    with open(tmp_path, "wb") as wf:
                        wf.write(b"\x00" * min(size, 65536))
                    os.remove(tmp_path)
            except Exception as e:
                print(f"[temporary media cleanup error] path={tmp_path}: {e}", flush=True)
        if client:
            for gemini_file in gemini_files:
                try:
                    client.files.delete(name=gemini_file.name)
                except Exception as e:
                    print(f"[Gemini file cleanup error]: {e}", flush=True)