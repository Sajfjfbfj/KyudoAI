import os
import math
import time
import datetime
import json
import re
import tempfile
import hashlib
import hmac
import shutil
import html
import secrets
import urllib.request
import urllib.parse
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from typing import Any
import base64
ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go
from google import genai
from google.genai import types
try:
    import kyudo_biomechanics as kb
except Exception:
    kb = None

def get_asset_base64(filename: str) -> str:
    """assetsディレクトリ内の画像をBase64文字列に変換"""
    asset_path = os.path.join(os.path.dirname(__file__), "assets", filename)
    if os.path.exists(asset_path):
        try:
            with open(asset_path, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
        except Exception:
            return ""
    return ""

def _toolbar_theme_css() -> str:
    t = st.session_state.get("ui_theme", "自動")
    if t == "ライト":
        return ":root{color-scheme:light}html,body{background:#ffffff}.btn{color:#3d4a44}.btn:hover{background:rgba(0,105,80,.08);color:#171d1a}"
    if t == "ダーク":
        return ":root{color-scheme:dark}html,body{background:#090f0d}.btn{color:#8f9d95}.btn:hover{background:rgba(97,219,180,.10);color:#dee4df}"
    return ""

def render_chatgpt_toolbar(text_content: str):
    """ChatGPT（2026年版）風：アイコンのみのアクションバー（コピー／読み上げ）。ダークテーマ対応"""
    safe_text_json = json.dumps(text_content).replace("</", "<\\/")
    toolbar_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            :root { color-scheme: light dark; }
            /* iframeは配色が食い違うと不透明な既定色(#121212)で塗られるため、ページ背景(--canvas)と同じ色で明示的に塗る */
            html, body { background: #ffffff; }
            body {
                margin: 0;
                padding: 0;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            }
            .bar { display: flex; align-items: center; gap: 2px; padding-top: 4px; }
            .btn {
                width: 32px; height: 32px; border: none; border-radius: 8px;
                background: transparent; color: #6f6f6f;
                display: inline-flex; align-items: center; justify-content: center;
                cursor: pointer; transition: background 0.15s ease, color 0.15s ease;
            }
            .btn:hover { background: rgba(0, 0, 0, 0.06); color: #0d0d0d; }
            .btn:active { transform: scale(0.94); }
            .btn svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
            @media (prefers-color-scheme: dark) {
                html, body { background: #090f0d; }
                .btn { color: #8f9d95; }
                .btn:hover { background: rgba(97, 219, 180, 0.10); color: #dee4df; }
            }
            __THEME_CSS__
        </style>
    </head>
    <body>
        <div class="bar">
            <button class="btn" id="copyBtn" title="コピーする" aria-label="コピーする" onclick="doCopy()"></button>
            <button class="btn" id="speakBtn" title="読み上げ" aria-label="読み上げ" onclick="doSpeakToggle()"></button>
        </div>
        <script>
            const textToProcess = __TEXT__;
            const ICONS = {
                copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
                check: '<path d="M20 6 9 17l-5-5"/>',
                speak: '<path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>',
                stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>'
            };
            let speaking = false;

            function setIcon(id, name) {
                document.getElementById(id).innerHTML = '<svg viewBox="0 0 24 24">' + ICONS[name] + '</svg>';
            }
            setIcon('copyBtn', 'copy');
            setIcon('speakBtn', 'speak');

            function doCopy() {
                const onSuccess = () => {
                    setIcon('copyBtn', 'check');
                    setTimeout(() => setIcon('copyBtn', 'copy'), 1800);
                };
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    navigator.clipboard.writeText(textToProcess).then(onSuccess).catch(() => fallbackCopy(onSuccess));
                } else {
                    fallbackCopy(onSuccess);
                }
            }

            function fallbackCopy(cb) {
                const ta = document.createElement('textarea');
                ta.value = textToProcess;
                ta.style.position = 'fixed';
                ta.style.opacity = '0';
                document.body.appendChild(ta);
                ta.focus();
                ta.select();
                try {
                    document.execCommand('copy');
                    if (cb) cb();
                } catch (e) {
                    console.error('Copy failed', e);
                }
                document.body.removeChild(ta);
            }

            function resetSpeak() {
                speaking = false;
                setIcon('speakBtn', 'speak');
                document.getElementById('speakBtn').title = '読み上げ';
            }

            function doSpeakToggle() {
                if (!('speechSynthesis' in window)) {
                    alert('お使いの端末はブラウザ音声読み上げに対応していません。');
                    return;
                }
                if (speaking) {
                    window.speechSynthesis.cancel();
                    resetSpeak();
                    return;
                }
                window.speechSynthesis.cancel();
                const u = new SpeechSynthesisUtterance(textToProcess);
                u.lang = 'ja-JP';
                u.rate = 1.05;
                u.onend = resetSpeak;
                u.onerror = resetSpeak;
                speaking = true;
                setIcon('speakBtn', 'stop');
                document.getElementById('speakBtn').title = '読み上げを停止';
                window.speechSynthesis.speak(u);
            }
        </script>
    </body>
    </html>
    """.replace("__TEXT__", safe_text_json).replace("__THEME_CSS__", _toolbar_theme_css())
    # components.html は非推奨のため、st.iframe があればそちらを優先（旧バージョンはフォールバック）
    if hasattr(st, "iframe"):
        st.iframe(toolbar_html.strip(), height=40)
    else:
        components.html(toolbar_html, height=40)



# ==================== 個人情報保護・完全消去ユーティリティ ====================
def secure_shred_file(filepath: str):
    """ファイルをゼロフィルおよび乱数上書きして物理的に復元不可能な状態にしてから削除する（完全抹消）"""
    if not filepath or not os.path.exists(filepath):
        return
    try:
        size = os.path.getsize(filepath)
        if size > 0:
            with open(filepath, "ba+", buffering=0) as f:
                # パス1: ゼロフィル上書き
                f.seek(0)
                f.write(b"\x00" * size)
                f.flush()
                os.fsync(f.fileno())
                # パス2: 乱数データ上書き
                f.seek(0)
                f.write(os.urandom(size))
                f.flush()
                os.fsync(f.fileno())
        os.remove(filepath)
    except Exception:
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
        except Exception:
            pass

def cleanup_residual_files():
    """起動時に残留ファイル（uploadsフォルダや古いtmpファイル等）があれば即座にシュレッダー抹消"""
    base_dir = os.path.dirname(__file__)
    upload_dir = os.path.join(base_dir, "uploads")
    if os.path.exists(upload_dir):
        for fname in os.listdir(upload_dir):
            fpath = os.path.join(upload_dir, fname)
            if os.path.isfile(fpath):
                secure_shred_file(fpath)

# アプリ起動時に残留ファイルをクリーンアップ
cleanup_residual_files()

# ページ基本設定
st.set_page_config(
    page_title="YUMIQA｜AI弓道分析",
    page_icon="assets/yumiqa_icon.png",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── PWA メタタグ＆ServiceWorker注入（ホーム画面追加・スプラッシュ対応） ──
st.html("""
<link rel="manifest" href="app/static/manifest.json?v=6">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="YUMIQA">
<meta name="application-name" content="YUMIQA">
<meta name="theme-color" content="#101D35">
<link rel="icon" type="image/png" href="app/static/favicon.png?v=6">
<link rel="shortcut icon" href="app/static/favicon.ico?v=6">
<link rel="apple-touch-icon" href="app/static/icon-192.png?v=6">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content">
<script>
(function() {
    if (!window.__yumiqaMobileChatBlurBound) {
        window.__yumiqaMobileChatBlurBound = true;
        function isTouchDevice() {
            return (window.matchMedia && window.matchMedia('(pointer: coarse)').matches) ||
                   /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');
        }
        function blurChatInputAfterSubmit() {
            window.setTimeout(function() {
                var active = document.activeElement;
                if (active && active.matches('[data-testid="stChatInput"] textarea')) {
                    active.blur();
                }
            }, 80);
        }
        document.addEventListener('click', function(event) {
            if (!isTouchDevice()) return;
            var submitButton = event.target.closest &&
                               event.target.closest('[data-testid="stChatInputSubmitButton"]');
            if (submitButton) blurChatInputAfterSubmit();
        }, true);
        document.addEventListener('keydown', function(event) {
            if (!isTouchDevice() || event.key !== 'Enter' || event.shiftKey ||
                event.isComposing || event.keyCode === 229) return;
            var input = event.target;
            if (!input || input.tagName !== 'TEXTAREA' ||
                !input.closest('[data-testid="stChatInput"]')) return;
            blurChatInputAfterSubmit();
        }, true);
    }

    function setupPWA() {
        var pDoc = window.parent.document;
        if (!pDoc || !pDoc.head) return;

        // 即座に自動ログイン復元（localStorage にトークンがあれば即座にauthパラメータ付与）
        try {
            var pWin = window.parent;
            var savedTok = pWin.localStorage.getItem('kyudo_auth');
            var curUrl = new URL(pWin.location.href);
            if (savedTok && !curUrl.searchParams.get('auth')) {
                curUrl.searchParams.set('auth', savedTok);
                pWin.location.replace(curUrl.toString());
                return;
            }
        } catch(e) {}

        // 既存の Streamlit 公式 manifest やアイコンを削除して上書き
        var oldEls = pDoc.querySelectorAll('link[rel="manifest"], link[rel="apple-touch-icon"], link[rel*="icon"]');
        oldEls.forEach(function(el) {
            try { el.parentNode.removeChild(el); } catch(e) {}
        });

        // YUMIQA アプリアイコン・ファビコン
        var appStaticUrl = new URL('app/static/', window.location.href).href;
        var iconUrl = appStaticUrl + 'icon-192.png?v=6';
        var favUrl = appStaticUrl + 'favicon.png?v=6';
        var fav = pDoc.createElement('link');
        fav.rel = 'icon';
        fav.type = 'image/png';
        fav.href = favUrl;
        pDoc.head.appendChild(fav);

        var appleIcon = pDoc.createElement('link');
        appleIcon.rel = 'apple-touch-icon';
        appleIcon.href = iconUrl;
        pDoc.head.appendChild(appleIcon);

        // 新しい Manifest を <head> の先頭に挿入
        var manifestLink = pDoc.createElement('link');
        manifestLink.rel = 'manifest';
        manifestLink.href = appStaticUrl + 'manifest.json?v=6';
        pDoc.head.insertBefore(manifestLink, pDoc.head.firstChild);

        pDoc.title = 'YUMIQA｜AI弓道分析';
        try {
            pDoc.documentElement.lang = 'ja';
            pDoc.documentElement.setAttribute('translate', 'no');
            pDoc.documentElement.classList.add('notranslate');
            if (pDoc.body) {
                pDoc.body.setAttribute('translate', 'no');
                pDoc.body.classList.add('notranslate');
            }
        } catch(e) {}

        var metaTags = [
            { name: 'google', content: 'notranslate' },
            { name: 'mobile-web-app-capable', content: 'yes' },
            { name: 'apple-mobile-web-app-capable', content: 'yes' },
            { name: 'apple-mobile-web-app-status-bar-style', content: 'black-translucent' },
            { name: 'apple-mobile-web-app-title', content: 'YUMIQA' },
            { name: 'application-name', content: 'YUMIQA' },
            { name: 'theme-color', content: '#101D35' }
        ];

        metaTags.forEach(function(tag) {
            var existing = pDoc.querySelector('meta[name="' + tag.name + '"]');
            if (existing) { try { existing.parentNode.removeChild(existing); } catch(e) {} }
            var m = pDoc.createElement('meta');
            m.name = tag.name;
            m.content = tag.content;
            pDoc.head.appendChild(m);
        });

        // 各機種のノッチ・ステータスバー・セーフエリアを動的検出してCSS変数に適用
        function updateDeviceSafeArea() {
            try {
                var viewportMeta = pDoc.querySelector('meta[name="viewport"]');
                if (viewportMeta) {
                    var content = viewportMeta.getAttribute('content') || '';
                    if (!content.includes('viewport-fit=cover')) content += ', viewport-fit=cover';
                    if (!content.includes('interactive-widget=resizes-content')) content += ', interactive-widget=resizes-content';
                    viewportMeta.setAttribute('content', content);
                } else {
                    var vm = pDoc.createElement('meta');
                    vm.name = 'viewport';
                    vm.content = 'width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content';
                    pDoc.head.appendChild(vm);
                }

                var testDiv = pDoc.createElement('div');
                testDiv.style.position = 'fixed';
                testDiv.style.top = '0';
                testDiv.style.left = '0';
                testDiv.style.height = 'env(safe-area-inset-top, 0px)';
                testDiv.style.width = 'env(safe-area-inset-left, 0px)';
                testDiv.style.visibility = 'hidden';
                testDiv.style.pointerEvents = 'none';
                pDoc.body.appendChild(testDiv);

                var computedTop = parseFloat(window.getComputedStyle(testDiv).height) || 0;
                var computedLeft = parseFloat(window.getComputedStyle(testDiv).width) || 0;
                try { pDoc.body.removeChild(testDiv); } catch(e) {}

                // Android APK / Standalone で env が 0px の場合の機種補正
                var ua = navigator.userAgent || '';
                var isStandalone = window.matchMedia('(display-mode: standalone)').matches || 
                                   window.navigator.standalone || 
                                   (ua.indexOf('wv') !== -1 || (ua.indexOf('Android') !== -1 && ua.indexOf('Version/') !== -1));
                var safeTop = computedTop;
                if (safeTop === 0 && isStandalone) {
                    safeTop = 28; // 機種ステータスバーの標準安全余白
                }

                pDoc.documentElement.style.setProperty('--device-safe-top', safeTop + 'px');
                pDoc.documentElement.style.setProperty('--device-safe-left', computedLeft + 'px');
                document.documentElement.style.setProperty('--device-safe-top', safeTop + 'px');
                document.documentElement.style.setProperty('--device-safe-left', computedLeft + 'px');
            } catch(err) {}
        }
        updateDeviceSafeArea();
        window.addEventListener('resize', updateDeviceSafeArea);
        window.addEventListener('orientationchange', updateDeviceSafeArea);

        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.register(appStaticUrl + 'sw.js?v=6').catch(function(e) {
                console.warn('YUMIQA service worker registration failed:', e);
            });
        }
    }
    setupPWA();
    setTimeout(setupPWA, 300);
    setTimeout(setupPWA, 1000);
})();
</script>
""", unsafe_allow_javascript=True)
# ─────────────────────────────────────────────────────────────────────────────

# ── 文字サイズ設定定義（アカウントと紐付け対応） ──────────────────
FONT_SIZE_OPTIONS = ["標準 (16px)", "大きめ (18px)", "特大 (22px)"]

FONT_SIZE_MAP = {
    "標準 (16px)": {
        "base": "16px",
        "chat": "16px",
        "chat_line": "1.75",
        "h1": "26px",
        "h2": "20px",
        "h3": "17px",
        "h4": "16px",
        "input": "15px",
        "sidebar": "12.5px",
    },
    "大きめ (18px)": {
        "base": "18px",
        "chat": "18px",
        "chat_line": "1.8",
        "h1": "29px",
        "h2": "22px",
        "h3": "19px",
        "h4": "18px",
        "input": "16.5px",
        "sidebar": "13px",
    },
    "特大 (22px)": {
        "base": "22px",
        "chat": "22px",
        "chat_line": "1.85",
        "h1": "33px",
        "h2": "25px",
        "h3": "22px",
        "h4": "20px",
        "input": "18.5px",
        "sidebar": "15px",
    },
}

def get_mato_svg(size: int = 28, center_color: str = "#B83B2A") -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">'
        f'<circle cx="12" cy="12" r="9.5"></circle>'
        f'<circle cx="12" cy="12" r="5.5"></circle>'
        f'<circle cx="12" cy="12" r="2" fill="{center_color}" stroke="none"></circle>'
        f'</svg>'
    )

# ==================== 表示テーマ（自動／ライト／ダーク） ====================
THEME_CHOICES = ["自動", "ライト", "ダーク"]
UI_THEME_COOKIE = "yumiqa_theme"
_THEME_LIGHT_VARS = (
    "--canvas: #FFFFFF; "
    "--canvas-subtle: #EFF5F0; "
    "--surface-1: #EFF5F0; "
    "--surface-2: #FFFFFF; "
    "--surface-3: #E9EFEA; "
    "--surface-hover: #E1EAE4; "
    "--surface-glass: rgba(255, 255, 255, 0.92); "
    "--composer: #E9EFEA; "
    "--user-bubble: #E9EFEA; "
    "--border-hairline: #BCCAC2; "
    "--border-subtle: #BCCAC2; "
    "--border-strong: #6D7A73; "
    "--border-new: #BCCAC2; "
    "--border-divider: #BCCAC2; "
    "--border-chip: #BCCAC2; "
    "--primary-indigo: #006950; "
    "--primary-container: #BEEDD9; "
    "--on-primary-container: #00382A; "
    "--accent-red: #9A3F35; "
    "--accent-red-soft: rgba(154, 63, 53, 0.10); "
    "--shu: #006950; "
    "--shu-light: #008466; "
    "--shu-soft: rgba(0, 105, 80, 0.08); "
    "--on-accent: #FFFFFF; "
    "--link: #006950; "
    "--ink-primary: #171D1A; "
    "--ink-heading: #171D1A; "
    "--ink-btn: #3D4A44; "
    "--ink-row: #3D4A44; "
    "--ink-chip: #3D4A44; "
    "--ink-secondary: #3D4A44; "
    "--ink-muted: #3D4A44; "
    "--ink-faint: #6D7A73; "
    "--ink-dim: #6D7A73; "
    "--shadow-sm: none; "
    "--shadow-md: 0 8px 24px -8px rgba(0, 0, 0, 0.08); "
    "--shadow-lg: 0 16px 40px -12px rgba(0, 0, 0, 0.14); "
    "--shadow-float: none; "
    "--space-1: 4px; "
    "--space-2: 8px; "
    "--space-3: 12px; "
    "--space-4: 16px; "
    "--space-6: 24px; "
    "--space-8: 32px; "
    "--radius-full: 9999px; "
    "--radius-xl: 24px; "
    "--radius-lg: 16px; "
    "--radius-md: 12px; "
    "--radius-sm: 4px; "
    "--ease: cubic-bezier(0.2, 0, 0, 1); "
    "--font-serif: 'Mulish', 'Noto Sans JP', 'Hiragino Sans', 'Yu Gothic', Meiryo, sans-serif; "
    "--font-sans: 'Instrument Sans', 'Noto Sans JP', 'Hiragino Sans', 'Yu Gothic', Meiryo, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
    "--font-mono: 'Source Code Pro', 'JetBrains Mono', monospace;"
)
_THEME_DARK_VARS = (
    "--canvas: #090F0D; "
    "--canvas-subtle: #171D1A; "
    "--surface-1: #171D1A; "
    "--surface-2: #1B211E; "
    "--surface-3: #252B28; "
    "--surface-hover: #2E3531; "
    "--surface-glass: rgba(9, 15, 13, 0.92); "
    "--composer: #1B211E; "
    "--user-bubble: #1B211E; "
    "--border-hairline: #3D4A44; "
    "--border-subtle: #3D4A44; "
    "--border-strong: #86948D; "
    "--border-new: #3D4A44; "
    "--border-divider: #3D4A44; "
    "--border-chip: #3D4A44; "
    "--primary-indigo: #61DBB4; "
    "--primary-container: #265142; "
    "--on-primary-container: #95C2AF; "
    "--accent-red: #FFB4AA; "
    "--accent-red-soft: rgba(255, 180, 170, 0.14); "
    "--shu: #61DBB4; "
    "--shu-light: #12A480; "
    "--shu-soft: rgba(97, 219, 180, 0.12); "
    "--on-accent: #00382A; "
    "--link: #61DBB4; "
    "--ink-primary: #DEE4DF; "
    "--ink-heading: #DEE4DF; "
    "--ink-btn: #BCCAC2; "
    "--ink-row: #BCCAC2; "
    "--ink-chip: #BCCAC2; "
    "--ink-secondary: #BCCAC2; "
    "--ink-muted: #86948D; "
    "--ink-faint: #86948D; "
    "--ink-dim: #86948D; "
    "--shadow-sm: none; "
    "--shadow-md: 0 8px 24px -6px rgba(0, 0, 0, 0.45); "
    "--shadow-lg: 0 20px 48px -10px rgba(0, 0, 0, 0.65); "
    "--shadow-float: none; "
    "--space-1: 4px; "
    "--space-2: 8px; "
    "--space-3: 12px; "
    "--space-4: 16px; "
    "--space-6: 24px; "
    "--space-8: 32px; "
    "--radius-full: 9999px; "
    "--radius-xl: 24px; "
    "--radius-lg: 16px; "
    "--radius-md: 12px; "
    "--radius-sm: 4px; "
    "--ease: cubic-bezier(0.2, 0, 0, 1); "
    "--font-serif: 'Mulish', 'Noto Sans JP', 'Hiragino Sans', 'Yu Gothic', Meiryo, sans-serif; "
    "--font-sans: 'Instrument Sans', 'Noto Sans JP', 'Hiragino Sans', 'Yu Gothic', Meiryo, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
    "--font-mono: 'Source Code Pro', 'JetBrains Mono', monospace;"
)

_YUMIQA_MAIN_BG_URI = "data:image/png;base64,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eBHcAAAAAAAAvAhuAAAAAAAAXgQ3AAAAAAAAL4IbAAAAAACAF8ENAAAAAADAi+AGAAAAAADgRXADAAAAAADwIrgBAAAAAAB4EdwAAAAAAAC8CG4AAAAAAABeBDcAAAAAAAAvghsAAAAAAIAXwQ0AAAAAAMCL4AYAAAAAAOBFcAMAAAAAAPAiuAEAAAAAAHgR3AAAAAAAALwIbgAAAAAAAF4ENwAAAAAAAC+CGwAAAAAAgBfBDQAAAAAAwIvgBgAAAAAA4EVwAwAAAAAA8CK4AQAAAAAAeBHcAAAAAAAAvAhuAAAAAAAAXgQ3AAAAAAAAL4IbAAAAAACAF8ENAAAAAADAi+AGAAAAAADgRXADAAAAAADwIrgBAAAAAAB4EdwAAAAAAAC8CG4AAAAAAABeBDcAAAAAAAAvghsAAAAAAIAXwQ0AAAAAAMCL4AYAAAAAAOBFcAMAAAAAAPAiuAEAAAAAAHgR3AAAAAAAALwIbgAAAAAAAF4ENwAAAAAAAC+CGwAAAAAAgBfBDQAAAAAAwIvgBgAAAAAA4EVwAwAAAAAA8CK4AQAAAAAAeBHcAAAAAAAAvAhuAAAAAAAAXgQ3AAAAAAAAL4IbAAAAAACAF8ENAAAAAADAi+AGAAAAAADgRXADAAAAAADwIrgBAAAAAAB4EdwAAAAAAAC8CG4AAAAAAABeBDcAAAAAAAAvghsAAAAAAIAXwQ0AAAAAAMCL4AYAAAAAAOBFcAMAAAAAAPAiuAEAAAAAAHgR3AAAAAAAALwIbgAAAAAAAF4ENwAAAAAAAC+CGwAAAAAAgBfBDQAAAAAAwIvgBgAAAAAA4EVwAwAAAAAA8CK4AQAAAAAAeBHcAAAAAAAAvAhuAAAAAAAAXgQ3AAAAAAAAL4IbAAAAAACAF8ENAAAAAADAi+AGAAAAAADgRXADAAAAAADwIrgBAAAAAAB4EdwAAAAAAAC8CG4AAAAAAABeBDcAAAAAAAAvghsAAAAAAIAXwQ0AAAAAAMCL4AYAAAAAAOBFcAMAAAAAAPAiuAEAAAAAAHgR3AAAAAAAALwIbgAAAAAAAF4ENwAAAAAAAC+CGwAAAAAAgBfBDQAAAAAAwIvgBgAAAAAA4EVwAwAAAAAA8CK4AQAAAAAAeBHcAAAAAAAAvAhuAAAAAAAAXgQ3AAAAAAAAL4IbAAAAAACAF8ENAAAAAADAi+AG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"
_YUMIQA_MATO_MARK_URI = "data:image/png;base64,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"
_YUMIQA_SEND_BTN_URI = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACgAAAAoCAIAAAADnC86AAAEBklEQVR4nLyYDUwTVxzAH9deaenHtbShOOsGDtLadGwC6iZougmUbUxhko3hTLZ1DKeZW1ycmcuyQba5LSMxM1vXEJNlWTIgWyQZLCuiNkECVeInRgpCi6IUC7RVqLUt4r8B0SqFd7XtL2lz7+v/y7179+69x5yenkZ42Cdcx8zdJ6x9/aM269h1y+gIZKZKpKnipOWS5NUp6XmKjEQuHzNa3KLiYZfjgLG56fzJ89cuo8XIXLb8FVXW9vUvL6FEKGwxKH88fEjfZrjl8yI6cEjWtnWa3fklC+jnF4etfFS/t7BUwhNgib1+386Gg/rjBhQJKnM1P7+hZTHJRcRjEzdf033bYTGjyPFCqvzfD78Q84LGHfFgwjflL9J9E1krAAE36fdB8JDij+prOy29KAq091+E4POLf2v7X3+8BUUNCA6KueTsM7a5HClfVt72+1A0YZOsgWrdEioRzd3x18110bYCHp/3h5ZDM9cB8cCorba9FcUE6PBh1/isuPq/hjvTd1BMgJuuaq6HCyb8OiP9/iyMsa8b/oke25B55BqiDSnPeH1PxtJ4RBvQgZQhy885Yj6H6EE+lfVe07ubyzIzJPau1mH3FKKHTChmSNSrLgxfodOKlCq3NmlfVcHsyxBkP6PiXTYZ7R5abgmPD+LVg+N2/DbS9PLGiuJs9r00Q/S8agXT0nVk3IMfBL5XDJStcN1yYzagUor+rNii5k92thm6hfK026f2n7yhSJPnKZ909neZnLgzAZskCdsNB2ZtSqb5XastpLxnjtaUGbqdgbxJo6Gm7KjFQ2Xu1+6slCVghrK5nASbycKrnKBIz1WLvT0dB4obTw/ez7cbGve90zHkEavK0mUUwoWZTAldHpyudpvaatRDSU5L76A/uMRvr/+r2trJtVqsLoQFSJnJAhHue+x3nu1zhiiym/pojFCQgliIYg5IiedkqSjmgJQofnYNijkgDSwEFFU7wpquw0QufaLnq18Cn8VCZSaKITN9HBB//GJR/CPr3igBol0bNs6KYeP1yUtFKCaAKIkvRHNrrs81mwVs3AkvbPhszl5N6cz1rJjicHVvVaIoU7tlu4CTECQGylet31NQgqIGBH8zK3cuGbST+G7j2+vSlCgKFCpXQvAHc4LEBEH8XbF7mUiCIgosdOq0n0LwkGIAhtylql9hb4kihHZtXn+1DsbQQ/khTwRgn7OjrvZx1ttEHKEv3/Z+Tv68pQsdRZhHrv50uPEPk9E75Ud0IAnG1jXqzwpK5NKloeosfvgy5Bj7vuWfg+2tHozNFZcV/0Fuwa4Nm2Qi8cI14/CPmzoGzA2n2k9Yex3uSYd7wumehExhAlfI4SZyeTlPryhduRYOnTCj3QUAAP//xPGWXAAAAAZJREFUAwAWYpPkdUiD2wAAAABJRU5ErkJggg=="
_YUMIQA_UPLOAD_CLOUD_URI = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAIAAADYYG7QAAAFP0lEQVR4nNSZ0U9aVxzHD5cD9yKXSeVm3Mq1Ns7ZpjA1tbFLH8zWdI1r3JLuoalNm6yJJlvSx+3v2N7rAw9kM/FBYxPXzEQbkzaZmaY6MdGqAQULBvUyQS5y4e53AcExKvciYvcNgXDugd8nv3PO73fO72BJkpBKpZDEJ2JhMSYkE/GUGE/J79BOEjqSwPCitLpabDDrDATSIJXSKAcCq1sHezuJKNAAU8n+QANMdTrjh3oTUCJlUgSUkJKe2LZf4FU785CMo85dMJzTabQlO5cASiJpPbazEdtJovJg8tIiTYOh7gJ1TqshUHlA0eTBwp5/P5VAlVMNoW811Ru0eqQWCObKwt7bJMzgSkunIRy0DaYXUg4E02V5fwudmmDtXTayLPkBUgLkj4eXo0F0+moxWm1kbUFj4fwKJ2JvqkIDAkMQQdAxQBDo/opsnnQ5KRYYWohsglFUFEiUkkADIQdVUYm00aSUKgK0IfCRZBxVXWB0XdhFBUCQFjaOtFZZPmE3kUr+C2hd2DnqtypLlFI5J8lA4J5NIYzOVOCkzJZBBgoloilUtbVVXAAAGIdAB3voJBIioUAgwAsiOpEyGBhW+25iH5UlMbQ09fz3Vyu54TZam9tu3LphZymkXoCRkiRNMP63O/IWqVfEM/Gr61WwiFssV+/33rlsRurVZrJh2GMg9RJDc6ODaRqqsbPn886LLI34wMrs+PNpv7A9OzJm7bvXwSjdJeYUFgVCKGe7E1l9MbEmAE3TV329tx2cmcaYZrj224/67l4B1whrUy9WI0i1AIYoSCWlfxNa+mNkeGwBVgTZ1H3HnnaDyMOklgcPM/abn7WQsLlbmfPySK0AhjhIqVgcgu/l0MDQ+GtvNG38EkfjzPA5Bwaco3Mh+a9o7iMWWoWgN6TaRwBDxJVnU8E7NTLphZHCtU3Xvrh7/8tLZizy7lHXs0VwBr/4zDXq5kUMpyC5d3jW9fNPzpdeNVQAQyjvHfHMuEPwael82P+g57q9maUiS2PO4cXc0PCLw84xdwQznNVCy1RRz+QvgxM+QbkRRJAKjiZZc56gPFJsayuXCTMi75lb5ZHWbE1v+2qtZi3iV90hy81v+7//4cfvelqMcG7xzUyvKPUSwGA9gcs9V2Cm/ZvHTECkolPOoTCydT3sMgqY5cw4+7Sr88/lyUA86OORg1byjwBD6BWfKWm2FpYPCszP58cAmzmOyYVliuGyNGmJ8XC6I6aVmgAY8JDSITM3X7cza7Oh7WnX01B7Z1szQ1MkybBs5rEQ9XtWKSpnWwi8npiF6YVtV5oZhSYARl3qEAIzo4O/LecDjLaxu7/3GppxPR33FF2tWuunDx51NyrMbXb6PFGHa5RXKCi2496TJ723WptYY74VMx09X1/ljAWdSbOtteexchrAgMqEfC6b2/PtlJvwK6g6XU2biZPjEKM3ofdAGYw0kM6I3gNlMGQgqCZdNFjQmQoAMkWtbOpoIM06xSG74gLTDVR2Q5cFwoS20VCHzkhgGh+6I59cbaQZKpWo6qrFFJjOfc0DERqNgz6vvDpZEYE5B10PpvMYRx9DKvmErlddyS1XUAwFcwXJtHA/ZMLUx0YrqoqgiAbmChqLDJBc1ZKkN/tbp3eYhUFoqbFaySIB+Z1FTyilzUf84ilUIPQarcNU/64FdFxZOJZMQIWrskUjo1YPCeuYpVOicC4hySfwUMY/uauwhmg0WCAAao69AFF0tQA0wAQVk7KvFhrkqwWIfqXPFP/Py5cC/ed6Sr6hQukol7mhOsn11D8AAAD//znC1hwAAAAGSURBVAMA0OxrahugwRkAAAAASUVORK5CYII="

def _ui_theme_path(user=None):
    user = user or st.session_state.get("logged_in_user")
    if not user:
        return None
    user_safe = "".join(c for c in user if c.isalnum() or c in ("-", "_")) or "archer"
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sidebar_items")
    return os.path.join(d, f"{user_safe}_theme.json")

def _read_saved_ui_theme(user):
    path = _ui_theme_path(user)
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        st.warning(f"保存済みのテーマ設定を読み込めませんでした: {exc}")
        return None
    theme = data.get("theme") if isinstance(data, dict) else None
    if theme not in THEME_CHOICES:
        st.warning("保存済みのテーマ設定が無効なため、ブラウザーの設定を使用します。")
        return None
    return theme

def _browser_ui_theme() -> str:
    cookie_value = st.context.cookies.get(UI_THEME_COOKIE, "")
    cookie_themes = {"auto": "自動", "light": "ライト", "dark": "ダーク"}
    theme = cookie_themes.get(cookie_value, cookie_value if cookie_value in THEME_CHOICES else None)
    if theme:
        return theme
    last_user = st.context.cookies.get("yumiqa_last_u", "")
    return _read_saved_ui_theme(last_user) or "自動"

def load_ui_theme(user: str = None) -> str:
    return _read_saved_ui_theme(user or st.session_state.get("logged_in_user")) or _browser_ui_theme()

def save_ui_theme():
    theme = st.session_state.get("ui_theme", "自動")
    if theme not in THEME_CHOICES:
        st.error("テーマを保存できませんでした。選択し直してください。")
        return
    user = st.session_state.get("logged_in_user")
    if user and not st.session_state.get("is_guest"):
        path = _ui_theme_path(user)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fp:
                json.dump({"theme": theme}, fp, ensure_ascii=False)
        except OSError as exc:
            st.error(f"アカウントのテーマ設定を保存できませんでした: {exc}")
    st.session_state["_ui_theme_cookie_set"] = theme

def _user_font_size_path(user: str = None) -> str:
    target_user = user or st.session_state.get("logged_in_user") or "archer"
    user_safe = "".join(c for c in target_user if c.isalnum() or c in ("-", "_")) or "archer"
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sidebar_items")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{user_safe}_font.json")

def load_user_font_size(user: str = None) -> str:
    try:
        with open(_user_font_size_path(user), "r", encoding="utf-8") as fp:
            v = json.load(fp).get("font_size", "大きめ (18px)")
        return v if v in FONT_SIZE_OPTIONS else "大きめ (18px)"
    except Exception:
        return "大きめ (18px)"

def save_user_font_size():
    try:
        val = st.session_state.get("sb_font_size_choice", "大きめ (18px)")
        st.session_state.font_size_choice = val
        with open(_user_font_size_path(), "w", encoding="utf-8") as fp:
            json.dump({"font_size": val}, fp, ensure_ascii=False)
    except Exception:
        pass

if "ui_theme" not in st.session_state:
    st.session_state.ui_theme = load_ui_theme()

if "sb_font_size_choice" not in st.session_state:
    st.session_state.sb_font_size_choice = load_user_font_size()
st.session_state.font_size_choice = st.session_state.sb_font_size_choice

# ==================== UI：弓道AI「射心」モダン和風デザイン ====================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=Mulish:wght@600;700&family=Noto+Sans+JP:wght@400;500;700&family=Source+Code+Pro:wght@400;500&display=swap');
@import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=block');

/* =====================================================================
   弓道AI「YUMIQA」 — Lumina Chat × YUMIQA デザインシステム
   ===================================================================== */
:root {
    color-scheme: light dark;

    --canvas: #FFFFFF;
    --canvas-subtle: #EFF5F0;
    --surface-1: #EFF5F0;
    --surface-2: #FFFFFF;
    --surface-3: #E9EFEA;
    --surface-hover: #E1EAE4;
    --surface-glass: rgba(255, 255, 255, 0.92);
    --composer: #E9EFEA;
    --user-bubble: #E9EFEA;
    --border-hairline: #BCCAC2;
    --border-subtle: #BCCAC2;
    --border-strong: #6D7A73;
    --border-new: #BCCAC2;
    --border-divider: #BCCAC2;
    --border-chip: #BCCAC2;
    --primary-indigo: #006950;
    --primary-container: #BEEDD9;
    --on-primary-container: #00382A;
    --accent-red: #9A3F35;
    --accent-red-soft: rgba(154, 63, 53, 0.10);
    --shu: #006950;
    --shu-light: #008466;
    --shu-soft: rgba(0, 105, 80, 0.08);
    --on-accent: #FFFFFF;
    --link: #006950;
    --ink-primary: #171D1A;
    --ink-heading: #171D1A;
    --ink-btn: #3D4A44;
    --ink-row: #3D4A44;
    --ink-chip: #3D4A44;
    --ink-secondary: #3D4A44;
    --ink-muted: #3D4A44;
    --ink-faint: #6D7A73;
    --ink-dim: #6D7A73;
    --shadow-sm: none;
    --shadow-md: 0 8px 24px -8px rgba(0, 0, 0, 0.08);
    --shadow-lg: 0 16px 40px -12px rgba(0, 0, 0, 0.14);
    --shadow-float: none;
    --space-1: 4px;
    --space-2: 8px;
    --space-3: 12px;
    --space-4: 16px;
    --space-6: 24px;
    --space-8: 32px;
    --radius-full: 9999px;
    --radius-xl: 24px;
    --radius-lg: 16px;
    --radius-md: 12px;
    --radius-sm: 4px;
    --ease: cubic-bezier(0.2, 0, 0, 1);
    --font-serif: 'Mulish', 'Noto Sans JP', 'Hiragino Sans', 'Yu Gothic', Meiryo, sans-serif;
    --font-sans: 'Instrument Sans', 'Noto Sans JP', 'Hiragino Sans', 'Yu Gothic', Meiryo, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    --font-mono: 'Source Code Pro', 'JetBrains Mono', monospace;
}
@media (prefers-color-scheme: dark) {
    :root {
        --canvas: #090F0D;
        --canvas-subtle: #171D1A;
        --surface-1: #171D1A;
        --surface-2: #1B211E;
        --surface-3: #252B28;
        --surface-hover: #2E3531;
        --surface-glass: rgba(9, 15, 13, 0.92);
        --composer: #1B211E;
        --user-bubble: #1B211E;
        --border-hairline: #3D4A44;
        --border-subtle: #3D4A44;
        --border-strong: #86948D;
        --border-new: #3D4A44;
        --border-divider: #3D4A44;
        --border-chip: #3D4A44;
        --primary-indigo: #61DBB4;
        --primary-container: #265142;
        --on-primary-container: #95C2AF;
        --accent-red: #FFB4AA;
        --accent-red-soft: rgba(255, 180, 170, 0.14);
        --shu: #61DBB4;
        --shu-light: #12A480;
        --shu-soft: rgba(97, 219, 180, 0.12);
        --on-accent: #00382A;
        --link: #61DBB4;
        --ink-primary: #DEE4DF;
        --ink-heading: #DEE4DF;
        --ink-btn: #BCCAC2;
        --ink-row: #BCCAC2;
        --ink-chip: #BCCAC2;
        --ink-secondary: #BCCAC2;
        --ink-muted: #86948D;
        --ink-faint: #86948D;
        --ink-dim: #86948D;
        --shadow-sm: none;
        --shadow-md: 0 8px 24px -6px rgba(0, 0, 0, 0.45);
        --shadow-lg: 0 20px 48px -10px rgba(0, 0, 0, 0.65);
        --shadow-float: none;
        --space-1: 4px;
        --space-2: 8px;
        --space-3: 12px;
        --space-4: 16px;
        --space-6: 24px;
        --space-8: 32px;
        --radius-full: 9999px;
        --radius-xl: 24px;
        --radius-lg: 16px;
        --radius-md: 12px;
        --radius-sm: 4px;
        --ease: cubic-bezier(0.2, 0, 0, 1);
        --font-serif: 'Mulish', 'Noto Sans JP', 'Hiragino Sans', 'Yu Gothic', Meiryo, sans-serif;
        --font-sans: 'Instrument Sans', 'Noto Sans JP', 'Hiragino Sans', 'Yu Gothic', Meiryo, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        --font-mono: 'Source Code Pro', 'JetBrains Mono', monospace;
    }
}

/* ---------- 地 ---------- */
html, body, [class*="css"], .stApp {
    font-family: var(--font-sans) !important;
    background: var(--canvas) !important;
    color: var(--ink-primary) !important;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    color: var(--ink-primary) !important;
    background-color: var(--canvas) !important;
}
::selection { background: var(--shu-soft); color: var(--ink-primary); }

::-webkit-scrollbar { width: 6px !important; height: 6px !important; }
::-webkit-scrollbar-track { background: transparent !important; }
::-webkit-scrollbar-thumb { background: var(--border-subtle) !important; border-radius: 9999px !important; }
::-webkit-scrollbar-thumb:hover { background: var(--border-strong) !important; }

[data-testid="stHeader"] {
    background: transparent !important;
    border-bottom: 0 !important;
    height: 0 !important; min-height: 0 !important;
    pointer-events: none !important;
}
/* 回答生成中（Streamlit再実行中）に画面や過去の会話が暗く・半透明にならないようにする */
[data-stale="true"],
[data-stale="true"] > *,
.stApp [data-stale="true"],
[data-testid="stVerticalBlock"][data-stale="true"],
[data-testid="stElementContainer"][data-stale="true"],
.element-container[data-stale="true"] {
    opacity: 1 !important;
    filter: none !important;
    transition: none !important;
}
[data-testid="stHeader"] button, [data-testid="stHeader"] a { pointer-events: auto !important; }
[data-testid="stAppDeployButton"], [data-testid="stMainMenu"], [data-testid="stToolbarActions"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"], [data-testid="manage-app-button"],
footer, [class*="viewerBadge"], [class*="profileContainer"],
a[href*="streamlit.io"] { display: none !important; visibility: hidden !important; pointer-events: none !important; }
[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapseButton"] button {
    position: relative; z-index: 1002;
    color: var(--ink-secondary) !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    border-radius: 999px !important;
    box-shadow: none !important;
    transition: background 0.15s ease, border-color 0.15s ease !important;
}
[data-testid="stExpandSidebarButton"] {
    position: fixed !important;
    top: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 12px) !important;
    left: calc(var(--device-safe-left, env(safe-area-inset-left, 0px)) + 12px) !important;
    width: 44px !important;
    height: 44px !important;
    background: var(--surface-2) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 10px rgba(0,0,0,0.2) !important;
    z-index: 999999 !important;
    pointer-events: auto !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    cursor: pointer !important;
    touch-action: manipulation !important;
}
[data-testid="stExpandSidebarButton"] button {
    width: 100% !important;
    height: 100% !important;
    background: transparent !important;
    border: none !important;
    border-radius: 12px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    pointer-events: auto !important;
    cursor: pointer !important;
}
[data-testid="stExpandSidebarButton"]:hover, [data-testid="stSidebarCollapseButton"] button:hover {
    background: var(--surface-3) !important;
    border-color: var(--border-hairline) !important;
    color: var(--ink-primary) !important;
}
[data-testid="stExpandSidebarButton"] *, [data-testid="stSidebarCollapseButton"] button * { color: inherit !important; }

/* ✕ アイコン（サイドバー閉じるボタン）: double-arrow → close に差し替え
   button 内の全 span に当てると複数 × が出るため、アイコン span だけ狙う */
[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"] {
    font-size: 0 !important;
    width: 24px !important; height: 24px !important;
    display: inline-flex !important; align-items: center !important; justify-content: center !important;
}
[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"]::after {
    content: "close" !important;
    font-family: "Material Symbols Outlined", "Material Symbols Rounded", "Material Icons" !important;
    font-size: 22px !important; line-height: 1 !important;
    display: inline-block !important; color: inherit !important;
    font-style: normal !important; font-weight: 300 !important;
    font-variation-settings: 'FILL' 0, 'wght' 300, 'GRAD' 0, 'opsz' 24 !important;
}

/* サイドバーヘッダー：ブランドをボタン左横に配置 */
/* height/min-height は設定しない — Streamlit内部の 2.875rem 計算を壊さないため */
[data-testid="stSidebarHeader"] {
    padding: 0 8px 0 14px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
    overflow: visible !important;
}
[data-testid="stSidebarHeader"] #kyudo-sidebar-brand {
    display: flex !important; align-items: center !important;
    gap: 8px !important; flex: 1 1 auto !important;
    padding: 0 !important; margin: 0 !important; min-width: 0 !important;
    overflow: hidden !important;
}
[data-testid="stSidebarHeader"] .sb-brand-name {
    font-size: 13px !important; line-height: 1.2 !important;
    white-space: nowrap !important; overflow: hidden !important;
    text-overflow: ellipsis !important;
}
[data-testid="stSidebarHeader"] .sb-brand-tag {
    font-size: 9.5px !important; letter-spacing: 0.06em !important;
    white-space: nowrap !important;
}
/* ロゴ円をヘッダー高さに収まるようコンパクトに */
[data-testid="stSidebarHeader"] #kyudo-sidebar-brand > div:first-child {
    width: 26px !important; height: 26px !important; min-width: 26px !important;
    font-size: 13px !important;
}
/* stSidebarUserContent 内のブランド（JSで header へ移動後）は完全に消す */
[data-testid="stSidebarUserContent"] #kyudo-sidebar-brand {
    display: none !important;
    height: 0 !important;
    overflow: hidden !important;
    margin: 0 !important;
    padding: 0 !important;
}
/* stSidebarUserContent のブランド移動後は余分な上パディングを取り除く */
[data-testid="stSidebarUserContent"] #kyudo-sidebar-brand ~ * {
    /* ブランドの直後の要素はそのまま自然な位置に */
}

[data-testid="stMainBlockContainer"] {
    max-width: 768px !important;
    padding: 44px 24px var(--kyudo-main-pad, 24px) !important;
    margin: 0 auto !important;
}

/* ---------- タイポグラフィ（Figma Type Scale & 日本語最適化） ---------- */
html, body, .stApp {
    font-feature-settings: "palt" 1;
    text-rendering: optimizeLegibility;
}
.stMarkdown, .stMarkdown p, .stMarkdown li,
[data-testid="stMarkdownContainer"], [data-testid="stMarkdownContainer"] p {
    color: var(--ink-primary) !important;
    font-size: 16px !important;
    line-height: 1.75 !important;
    letter-spacing: 0.01em !important;
}
h1, h2, h3, h4, h5, h6 {
    font-family: var(--font-sans) !important;
    color: var(--ink-primary) !important;
    font-weight: 600 !important;
    letter-spacing: -0.015em !important;
    margin-top: var(--space-6) !important;
    margin-bottom: var(--space-2) !important;
}
h1 { font-size: clamp(24px, 3vw, 30px) !important; line-height: 1.35 !important; }
h2 { font-size: 20px !important; line-height: 1.4 !important; }
h3 { font-size: 17px !important; line-height: 1.45 !important; }
h4 { font-size: 15.5px !important; line-height: 1.5 !important; }
strong { color: var(--ink-primary) !important; font-weight: 600 !important; }
hr, [data-testid="stDivider"] hr { border-color: var(--border-hairline) !important; }
a:not(#yumiqa-onetap-saved-btn) { color: var(--link) !important; text-underline-offset: 3px; }
a#yumiqa-onetap-saved-btn, a#yumiqa-onetap-saved-btn:visited, a#yumiqa-onetap-saved-btn:hover { color: #ffffff !important; text-decoration: none !important; }

div[data-testid="stMarkdownContainer"] code {
    background: var(--surface-3) !important;
    border: 0 !important;
    color: var(--ink-primary) !important;
    border-radius: 6px !important;
    padding: 2px 6px !important;
    font-size: 0.875em !important;
    font-family: var(--font-mono) !important;
}
div[data-testid="stMarkdownContainer"] pre {
    background: var(--canvas-subtle) !important;
    border: 1px solid var(--border-hairline) !important;
    border-radius: var(--radius-lg) !important;
}
div[data-testid="stMarkdownContainer"] blockquote {
    border-left: 3px solid var(--border-strong) !important;
    background: transparent !important;
    padding: 2px 16px !important;
    margin: 14px 0 !important;
    border-radius: 0 !important;
    color: var(--ink-muted) !important;
}
/* 表：ChatGPT のように罫線だけの軽い見た目 */
div[data-testid="stMarkdownContainer"] table {
    border-collapse: collapse !important; width: 100%; margin: 12px 0 !important;
    font-size: 15px !important;
}
div[data-testid="stMarkdownContainer"] th {
    background: transparent !important; color: var(--ink-primary) !important;
    font-weight: 600 !important; text-align: left !important;
    border: 0 !important; border-bottom: 1px solid var(--border-strong) !important;
    padding: 8px 12px !important;
}
div[data-testid="stMarkdownContainer"] td {
    background: transparent !important; color: var(--ink-primary) !important;
    border: 0 !important; border-bottom: 1px solid var(--border-hairline) !important;
    padding: 8px 12px !important;
}
[data-testid="stCaptionContainer"], .stCaption, small { color: var(--ink-muted) !important; }

/* ---------- サイドバー（Figma Auto Layout & Navigation List） ---------- */
section[data-testid="stSidebar"] {
    background: var(--surface-1) !important;
    border-right: 1px solid var(--border-hairline) !important;
}
section[data-testid="stSidebar"] > div { background: transparent !important; }
/* stSidebarContent（ヘッダー＋スクロール領域全体）はフレックス縦積み */
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    display: flex !important;
    flex-direction: column !important;
}
/* スクロール可能なユーザーコンテンツ領域は header の高さ分オフセット不要だが
   ヘッダーが sticky になった場合の被りを防ぐために scroll-padding を設定 */
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
    overflow-y: auto !important;
}
section[data-testid="stSidebar"] .stMarkdown,
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label { color: var(--ink-secondary) !important; }
section[data-testid="stSidebar"] strong { color: var(--ink-primary) !important; }

.sb-brand-name {
    font-family: var(--font-serif);
    font-size: 17px; font-weight: 600; letter-spacing: 0;
    color: var(--ink-primary); line-height: 1.2;
}
.sb-brand-tag {
    font-family: var(--font-sans);
    font-size: 10px; font-weight: 500; letter-spacing: 0.08em; color: var(--ink-muted);
    margin-top: 3px; display: block;
}
.sb-section-label {
    color: var(--ink-muted) !important;
    font-size: 11px !important;
    font-weight: 600 !important;
    letter-spacing: 0.06em !important;
    text-transform: uppercase !important;
    line-height: 1.4 !important;
    padding: var(--space-4) 10px 6px !important;
    margin: 2px 0 0 !important;
    display: block !important;
    position: relative !important;
    z-index: 3 !important;
}
/* 「今日」などの見出しが、直下のチャットタイトル行に隠れないよう、見出し側の要素を前面に出して高さを確保する */
section[data-testid="stSidebar"] [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .sb-section-label),
section[data-testid="stSidebar"] .stElementContainer:has(.sb-section-label),
section[data-testid="stSidebar"] .element-container:has(.sb-section-label) {
    position: relative !important;
    z-index: 3 !important;
    height: auto !important;
    min-height: 28px !important;
    overflow: visible !important;
    margin-bottom: 2px !important;
}
/* 見出しの直後の行（チャットタイトル）は見出しより下の層に置く */
section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"]) {
    position: relative !important;
    z-index: 1 !important;
}
/* 履歴タイトルを全行で同じ高さ・同じ位置に揃える（長いタイトルは1行で省略表示） */
section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"]) {
    margin: 0 !important;
    min-height: 36px !important;
    align-items: center !important;
    flex-wrap: nowrap !important;
}
section[data-testid="stSidebar"] [class*="st-key-sess_btn_"],
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] {
    margin: 0 !important;
}
section[data-testid="stSidebar"] [class*="st-key-sess_btn_"] button,
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] button {
    height: 36px !important;
    min-height: 36px !important;
    padding: 0 10px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: flex-start !important;
    text-align: left !important;
}
section[data-testid="stSidebar"] [class*="st-key-sess_btn_"] button > div,
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] button > div {
    width: 100% !important;
    justify-content: flex-start !important;
    text-align: left !important;
}
section[data-testid="stSidebar"] [class*="st-key-sess_btn_"] button p,
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] button p {
    margin: 0 !important;
    font-size: 13.5px !important;
    line-height: 1.4 !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
    text-align: left !important;
}

section[data-testid="stSidebar"] .stButton > button,
section[data-testid="stSidebar"] [data-testid="stPopover"] > button {
    background: transparent !important;
    color: var(--ink-secondary) !important;
    border: 0 !important;
    border-radius: var(--radius-md) !important;
    box-shadow: none !important;
    min-height: 36px !important;
    padding: 6px 10px !important;
    text-align: left !important;
    justify-content: flex-start !important;
    font-weight: 500 !important;
    font-size: 13.5px !important;
    letter-spacing: 0 !important;
    transition: color 0.18s var(--ease), background 0.18s var(--ease) !important;
}
section[data-testid="stSidebar"] .stButton > button:hover,
section[data-testid="stSidebar"] [data-testid="stPopover"] > button:hover {
    color: var(--ink-primary) !important;
    background: var(--surface-3) !important;
    box-shadow: none !important;
    transform: none !important;
}
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] button {
    color: var(--ink-primary) !important;
    background: var(--surface-3) !important;
    border: 0 !important;
    box-shadow: none !important;
    font-weight: 600 !important;
}
/* 新しい相談：モックアップ準拠のカードボタンスタイル＋⌘Kバッジ */
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button {
    color: var(--ink-primary) !important;
    background: var(--surface-2) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: var(--radius-md) !important;
    box-shadow: var(--shadow-sm) !important;
    padding: 8px 14px !important;
    min-height: 42px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: flex-start !important;
    font-weight: 600 !important;
    font-size: 14px !important;
    transition: all 0.16s ease !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button:hover {
    background: var(--surface-3) !important;
    border-color: var(--border-strong) !important;
    color: var(--ink-primary) !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button [data-testid="stIconMaterial"] {
    color: var(--primary-indigo) !important;
    font-size: 19px !important;
    margin-right: 6px !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button::after {
    content: "⌘K";
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 500;
    color: var(--ink-muted);
    padding: 2px 6px;
    background: var(--surface-3);
    border-radius: 4px;
    margin-left: auto;
}

[class*="st-key-hist_pin_"] { display: none !important; }
/* PC（マウス操作）では行の「···」を隠し、右クリックメニューから操作する。
   スマホ・タブレット（タッチ操作）では「···」をそのまま表示する。
   display:none にするとポップオーバーの表示位置がずれるため、幅0・透明にして場所だけ残す */
@media (hover: hover) and (pointer: fine) {
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"], [class*="st-key-pins_use_"]) > div:first-child {
        flex: 1 1 auto !important; width: auto !important; min-width: 0 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"], [class*="st-key-pins_use_"]) > div:last-child {
        flex: 0 0 0 !important; width: 0 !important; min-width: 0 !important;
        overflow: visible !important; opacity: 0 !important; pointer-events: none !important;
    }
}
/* スマホ（タッチ操作）: ···ボタンをタイトルボタンに重ねて右端に配置。
   タイトルテキストは右端へフェードアウト。行全体は相対配置のコンテナとして扱う */
@media (hover: none), (pointer: coarse) {
    /* 行全体を relative コンテナに */
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"], [class*="st-key-pins_use_"]) {
        position: relative !important;
        overflow: visible !important;
    }
    /* タイトル列（左）: 全幅に広げてフェードマスクを付ける */
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"], [class*="st-key-pins_use_"]) > div:first-child {
        flex: 1 1 auto !important; width: 100% !important; min-width: 0 !important;
    }
    /* タイトルボタン自体にフェードマスク（右端→透明）*/
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"], [class*="st-key-pins_use_"]) > div:first-child button {
        -webkit-mask-image: linear-gradient(to right, black 60%, transparent 92%) !important;
        mask-image: linear-gradient(to right, black 60%, transparent 92%) !important;
        overflow: hidden !important;
    }
    /* ···列（右）: absolute で右端に重ねる。幅は必要最小限 */
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"], [class*="st-key-pins_use_"]) > div:last-child {
        position: absolute !important; right: 0 !important; top: 50% !important;
        transform: translateY(-50%) !important;
        flex: 0 0 auto !important; width: auto !important; min-width: 0 !important;
        z-index: 10 !important;
        background: transparent !important;
    }
    /* ···ボタン自体のスタイル調整 */
    section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"], [class*="st-key-pins_use_"]) > div:last-child button {
        min-width: 32px !important; padding: 2px 4px !important;
        background: transparent !important; border: none !important;
        font-size: 15px !important; color: var(--ink-muted) !important;
    }
}
/* バッジ非表示化に伴い、下部の余分な持ち上げ余白（68px）を撤廃して詰める */
html.kyudo-lift div[data-testid="stBottom"] { padding-bottom: calc(8px + env(safe-area-inset-bottom, 0px)) !important; }

/* 履歴の検索欄 */
section[data-testid="stSidebar"] .st-key-sidebar_search_chats [data-baseweb="input"] {
    border-radius: 10px !important; min-height: 36px !important; background: var(--surface-2) !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_search_chats input { font-size: 13px !important; padding: 6px 10px !important; }
/* キーボード操作時だけ見えるフォーカスリング */
button:focus-visible, [role="button"]:focus-visible, a:focus-visible {
    outline: 2px solid var(--shu) !important; outline-offset: 2px !important;
}
/* サイドバーの縦の間隔を詰めて整頓 */
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.2rem !important; }
/* ブランドをヘッダーに移した後は UserContent の上パディングはデフォルト値（0.75rem）に戻す */
/* padding-top を大きくしすぎると header との間にスペースができ、今日ラベルが被る原因になる */
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 0.75rem !important; }
section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] { gap: 0.2rem !important; align-items: center !important; }
section[data-testid="stSidebar"] [data-testid="stPopover"] > button { color: var(--ink-muted) !important; }

/* ---------- ポップオーバー（サイドバー等より必ず前面） ---------- */
div[data-baseweb="popover"], div[data-baseweb="layer"], div[data-testid="stPopoverBody"] { z-index: 2147483000 !important; }
div[data-testid="stPopoverBody"] {
    background: var(--surface-2) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: var(--radius-xl) !important;
    box-shadow: var(--shadow-lg) !important;
    padding: 14px !important;
}
div[data-testid="stPopoverBody"] p,
div[data-testid="stPopoverBody"] span,
div[data-testid="stPopoverBody"] label { color: var(--ink-secondary) !important; }
div[data-testid="stPopoverBody"] button { color: var(--ink-primary) !important; }

/* ツールチップ（ボタンにカーソルを合わせたときの「⌘K / Ctrl+Shift+O」など）：ダークモードで白地に白文字にならないよう、テーマ色で塗る */
div[data-baseweb="tooltip"],
div[data-baseweb="tooltip"] > div,
[data-testid="stTooltipContent"],
[data-testid="stTooltipContent"] > div {
    background: var(--surface-2) !important;
    color: var(--ink-primary) !important;
    border-radius: 8px !important;
}
[data-testid="stTooltipContent"] {
    border: 1px solid var(--border-subtle) !important;
    box-shadow: var(--shadow-lg) !important;
}
[data-testid="stTooltipContent"] *,
div[data-baseweb="tooltip"] p,
div[data-baseweb="tooltip"] span {
    color: var(--ink-primary) !important;
    font-size: 12.5px !important;
    line-height: 1.5 !important;
}
div[data-baseweb="tooltip"] [data-baseweb="popover-arrow"],
div[data-baseweb="popover"] [data-baseweb="popover-arrow"] {
    background: var(--surface-2) !important;
}

/* 設定ポップアップ内の入力欄（カルテの「追加する情報」、指示の2つのテキスト欄、段位・称号の選択）：
   ダークモードで枠が白のまま、文字だけ明るくなって見えなくなる問題の対策。入力欄とその外枠を面の色で塗る */
div[data-testid="stPopoverBody"] div:has(> textarea),
div[data-testid="stPopoverBody"] div:has(> input),
div[data-testid="stPopoverBody"] div:has(> div > textarea),
div[data-testid="stPopoverBody"] div:has(> div > input),
div[data-testid="stPopoverBody"] [data-baseweb="input"],
div[data-testid="stPopoverBody"] [data-baseweb="base-input"],
div[data-testid="stPopoverBody"] [data-baseweb="textarea"],
div[data-testid="stPopoverBody"] [data-baseweb="select"] > div,
div[data-testid="stPopoverBody"] [data-testid="stTextInputRootElement"],
div[data-testid="stPopoverBody"] [data-testid="stTextAreaRootElement"] {
    background: var(--surface-3) !important;
    background-color: var(--surface-3) !important;
    color: var(--ink-primary) !important;
    border-color: var(--border-subtle) !important;
}
div[data-testid="stPopoverBody"] textarea,
div[data-testid="stPopoverBody"] input {
    background: transparent !important;
    background-color: transparent !important;
    color: var(--ink-primary) !important;
    -webkit-text-fill-color: var(--ink-primary) !important;
    caret-color: var(--ink-primary) !important;
}
div[data-testid="stPopoverBody"] textarea::placeholder,
div[data-testid="stPopoverBody"] input::placeholder {
    color: var(--ink-dim) !important;
    -webkit-text-fill-color: var(--ink-dim) !important;
}
/* 段位・称号のタップ選択ボタン */
div[data-testid="stPopoverBody"] button[kind="pills"] {
    background: var(--surface-3) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--border-subtle) !important;
}
div[data-testid="stPopoverBody"] button[kind="pillsActive"] {
    background: var(--shu-soft) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--shu) !important;
    font-weight: 600 !important;
}
/* 段位・称号のタップ選択ボタン：ダークでも読めるようテーマ色で塗る。選択中は朱色の縁で目立たせる */
div[data-testid="stPopoverBody"] button[data-testid="stBaseButton-pills"],
div[data-testid="stPopoverBody"] [data-testid="stButtonGroup"] button {
    background: var(--surface-3) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--border-subtle) !important;
}
div[data-testid="stPopoverBody"] button[data-testid="stBaseButton-pillsActive"] {
    background: var(--shu-soft) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--shu) !important;
    font-weight: 600 !important;
}
div[data-testid="stPopoverBody"] [data-testid="stButtonGroup"] button p,
div[data-testid="stPopoverBody"] [data-testid="stButtonGroup"] button span {
    color: var(--ink-primary) !important;
}
/* 選択ボックスを開いたときの一覧（ポップアップの外側に描画される） */
div[data-baseweb="popover"] ul[role="listbox"],
div[data-baseweb="popover"] [data-baseweb="menu"] {
    background: var(--surface-2) !important;
    color: var(--ink-primary) !important;
}
div[data-baseweb="popover"] li[role="option"],
div[data-baseweb="popover"] li[role="option"] * {
    background: transparent !important;
    color: var(--ink-primary) !important;
}
div[data-baseweb="popover"] li[role="option"]:hover,
div[data-baseweb="popover"] li[role="option"][aria-selected="true"] {
    background: var(--surface-3) !important;
}

/* ---------- 上部バー（コンテナ key="topbar"：Figma 完全準拠） ---------- */
.st-key-topbar {
    position: sticky; top: 0; z-index: 90;
    background: var(--canvas) !important;
    border-bottom: 0 !important;
    padding: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 8px) 24px 8px calc(var(--device-safe-left, env(safe-area-inset-left, 0px)) + 60px) !important;
    margin-left: -24px !important;
    margin-right: -24px !important;
    margin-top: -10px !important;
    margin-bottom: 16px !important;
}
.st-key-topbar [data-testid="stHorizontalBlock"] {
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 12px !important;
}
.st-key-topbar [data-testid="stHorizontalBlock"] > div:first-child {
    display: flex !important;
    align-items: center !important;
    flex: 0 0 auto !important;
}
.st-key-topbar [data-testid="stHorizontalBlock"] > div:nth-child(2) {
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    flex: 1 1 auto !important;
}
.st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child {
    display: flex !important;
    align-items: center !important;
    justify-content: flex-end !important;
    flex: 0 0 auto !important;
}
.st-key-topbar [data-testid="stPopover"] > button,
[data-testid="stMain"] [data-testid="stPopover"] > button {
    display: inline-flex !important;
    align-items: center !important;
    gap: 4px !important;
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
    color: var(--ink-primary) !important;
    font-weight: 600 !important;
    border-radius: 8px !important;
    font-size: 16px !important;
    letter-spacing: -0.2px !important;
    padding: 6px 10px !important;
    min-height: 36px !important;
    height: 36px !important;
    transition: background 0.16s ease !important;
}
.st-key-topbar [data-testid="stPopover"] > button:hover,
[data-testid="stMain"] [data-testid="stPopover"] > button:hover {
    background: var(--surface-3) !important; transform: none !important;
}

/* Figma ChatGPT UI Kit: ✦ Get Plus ピルボタン風 */
.figma-get-plus-pill {
    background: #F3EEFF !important;
    color: #7C3AED !important;
    border: 1px solid rgba(124, 58, 237, 0.16) !important;
    border-radius: 9999px !important;
    padding: 4px 13px !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    letter-spacing: -0.01em !important;
    display: inline-flex !important;
    align-items: center !important;
    gap: 6px !important;
    cursor: default !important;
    user-select: none !important;
    box-shadow: 0 1px 2px rgba(124, 58, 237, 0.05) !important;
}
@media (prefers-color-scheme: dark) {
    .figma-get-plus-pill {
        background: #2E2842 !important;
        color: #DDD6FE !important;
        border-color: rgba(221, 214, 254, 0.2) !important;
    }
}

/* ---------- ウェルカム（Figma ChatGPT UI Kit node-id=665-2049 完全準拠） ---------- */
.welcome-hero {
    text-align: center;
    margin: clamp(48px, 14vh, 120px) auto 24px;
    max-width: 680px;
    padding: 0 16px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
}
.welcome-title {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans JP", sans-serif !important;
    font-size: clamp(26px, 3.8vw, 34px) !important;
    font-weight: 600 !important; line-height: 1.3 !important;
    letter-spacing: -0.02em !important; color: var(--ink-primary) !important;
    margin: 0 0 12px !important;
}
.welcome-sub {
    font-size: 14px !important; line-height: 1.65 !important;
    color: var(--ink-muted) !important;
    max-width: 520px; margin: 0 auto !important;
}

/* Figma ChatGPT UI Kit: ピル型プロンプト提案チップ群 */
.welcome-chips-container {
    max-width: 760px;
    margin: 20px auto 0;
    padding: 0 8px;
}
[class*="st-key-welcome_chip_"] button {
    background: var(--surface-2) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: var(--radius-full) !important;
    padding: 8px 14px !important;
    min-height: 38px !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    box-shadow: 0 1px 2px rgba(0,0,0,0.03) !important;
    white-space: nowrap !important;
    transition: all 0.16s var(--ease) !important;
}
[class*="st-key-welcome_chip_"] button:hover {
    background: var(--surface-3) !important;
    border-color: var(--border-strong) !important;
    color: var(--ink-primary) !important;
    transform: translateY(-1px) !important;
    box-shadow: var(--shadow-sm) !important;
}
[class*="st-key-welcome_chip_"] button:active {
    transform: scale(0.98) !important;
}

/* Figma ChatGPT UI Kit: 下部リーガル・ポリシー表記 */
.welcome-legal-caption {
    text-align: center !important;
    font-size: 11.5px !important;
    line-height: 1.5 !important;
    color: var(--ink-muted) !important;
    margin: 36px auto 0 !important;
    max-width: 600px !important;
}
.welcome-legal-caption a {
    color: var(--ink-secondary) !important;
    text-decoration: underline !important;
    cursor: pointer !important;
}
.welcome-legal-caption a:hover {
    color: var(--ink-primary) !important;
}

@media (max-width: 680px) {
    .welcome-hero {
        margin: clamp(24px, 10vh, 56px) auto 16px !important;
    }
    .welcome-title {
        font-size: 24px !important;
        margin-bottom: 8px !important;
    }
    .welcome-sub {
        font-size: 13px !important;
        line-height: 1.6 !important;
    }
    [class*="st-key-welcome_chip_"] button {
        font-size: 12px !important;
        padding: 6px 8px !important;
        min-height: 34px !important;
    }
}

/* ---------- 会話（GPU合成レイヤーによる超スムーズなストリーミング描画） ---------- */
div[data-testid="stChatMessage"] {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
    padding: 6px 0 !important; margin: 0 auto 16px !important;
    max-width: 100% !important; width: 100% !important;
    contain: layout style !important;
    transform: translateZ(0) !important;
}

/* あなた：右寄せのやわらかい吹き出し（ChatGPT / Claude 公式準拠） */
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    max-width: 76% !important; width: fit-content !important;
    margin-left: auto !important; margin-right: 0 !important;
    background: var(--user-bubble, #F4F4F4) !important;
    border: 0 !important;
    border-radius: 22px !important;
    padding: 10px 18px !important;
    box-shadow: none !important;
}
div[data-testid="stChatMessage"] [data-testid="stChatMessageAvatarUser"] { display: none !important; }
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) p,
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) span,
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stMarkdownContainer"] * {
    color: var(--ink-primary) !important;
    font-size: 15px !important;
    line-height: 1.65 !important;
}

/* AI：地に直接。枠なし、最高峰のタイポグラフィ */
div[data-testid="stChatMessage"]:not(:has([data-testid="stChatMessageAvatarUser"])) {
    padding: 6px 0 !important;
}
div[data-testid="stChatMessage"]:not(:has([data-testid="stChatMessageAvatarUser"])) [data-testid^="stChatMessageAvatar"] {
    width: 30px !important; height: 30px !important;
    border-radius: 50% !important;
    background: var(--primary-indigo) !important;
    color: #ffffff !important;
    box-shadow: 0 2px 6px rgba(27, 54, 93, 0.2) !important;
    display: flex !important; align-items: center !important; justify-content: center !important;
}
div[data-testid="stChatMessage"]:not(:has([data-testid="stChatMessageAvatarUser"])) p,
div[data-testid="stChatMessage"]:not(:has([data-testid="stChatMessageAvatarUser"])) li {
    color: var(--ink-primary) !important; font-size: 15.5px !important; line-height: 1.78 !important;
}

/* 回答内の見出しは ChatGPT 並みに洗練されたメリハリへ */
div[data-testid="stChatMessage"] h1 { font-size: 20px !important; font-weight: 700 !important; margin: 18px 0 8px !important; }
div[data-testid="stChatMessage"] h2 { font-size: 18px !important; font-weight: 650 !important; margin: 16px 0 6px !important; }
div[data-testid="stChatMessage"] h3 { font-size: 16.5px !important; font-weight: 600 !important; margin: 14px 0 4px !important; }
div[data-testid="stChatMessage"] h4 { font-size: 15.5px !important; font-weight: 600 !important; margin: 12px 0 4px !important; }

.char-badge {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 3px 10px !important; margin: 0 0 10px !important;
    background: var(--surface-1) !important;
    border: 1px solid var(--border-hairline) !important;
    border-radius: var(--radius-full) !important;
    font-family: var(--font-sans) !important;
    font-size: 12px !important; font-weight: 600 !important; letter-spacing: 0.01em !important;
    color: var(--ink-secondary) !important;
}
.char-badge.char-master {
    color: var(--shu) !important;
    background: var(--shu-soft) !important;
    border-color: transparent !important;
}
.char-badge.char-senior {
    color: var(--accent-red) !important;
    background: var(--accent-red-soft) !important;
    border-color: transparent !important;
}
.char-badge.char-analyst {
    color: var(--ink-primary) !important;
    background: var(--surface-3) !important;
    border-color: var(--border-hairline) !important;
}
.memory-badge {
    display: inline-flex; align-items: center; gap: 6px; padding: 3px 12px; margin: 2px 0 12px;
    background: var(--shu-soft) !important; color: var(--shu) !important;
    border: 0 !important; border-radius: 999px !important;
    font-size: 11.5px !important; font-weight: 500 !important;
}
.file-attachment-card {
    display: inline-flex; align-items: center; gap: 12px;
    background: var(--surface-2) !important; border: 1px solid var(--border-hairline) !important;
    border-radius: var(--radius-lg) !important; padding: 10px 16px !important; margin-bottom: 10px !important;
    box-shadow: var(--shadow-sm) !important;
}
.file-attachment-details { display: flex; flex-direction: column; }
.file-attachment-name { color: var(--ink-primary) !important; font-weight: 600 !important; font-size: 13.5px !important; }
.file-attachment-meta { color: var(--ink-muted) !important; font-size: 11px !important; }

/* 回答下の操作列：控えめなテキストボタン（Hoverで明確化） */
div[data-testid="stChatMessage"] .stButton > button,
div[data-testid="stChatMessage"] [data-testid="stPopover"] > button {
    min-height: 30px !important; padding: 3px 10px !important;
    border-radius: var(--radius-sm) !important;
    font-size: 12px !important; font-weight: 500 !important; color: var(--ink-muted) !important;
    border: 1px solid transparent !important; background: transparent !important; box-shadow: none !important;
}
div[data-testid="stChatMessage"] .stButton > button:hover,
div[data-testid="stChatMessage"] [data-testid="stPopover"] > button:hover {
    color: var(--ink-primary) !important; border-color: var(--border-hairline) !important;
    background: var(--surface-1) !important; box-shadow: none !important; transform: none !important;
}

/* 回答下の「⋮」メニュー：アイコンだけの小さなボタン */
[class*="st-key-msg_more_"] [data-testid="stPopoverButton"] {
    min-width: 32px !important; width: 32px !important; height: 32px !important; min-height: 32px !important;
    padding: 0 !important; border-radius: 8px !important; color: var(--ink-muted) !important;
}
[class*="st-key-msg_more_"] [data-testid="stPopoverButton"] > div > div[aria-hidden="true"] { display: none !important; }
/* ⋮メニューの中身：枠なしのメニュー行（ChatGPT のメニューと同じ見た目） */
[class*="st-key-btn_regen_"] button[kind], [class*="st-key-regen_char_"] button[kind] {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
    border-radius: 8px !important; justify-content: flex-start !important;
    min-height: 38px !important; padding: 6px 12px !important;
    color: var(--ink-primary) !important; font-size: 14px !important;
}
[class*="st-key-btn_regen_"] button[kind] > div, [class*="st-key-regen_char_"] button[kind] > div { justify-content: flex-start !important; }
[class*="st-key-btn_regen_"] button[kind]:hover, [class*="st-key-regen_char_"] button[kind]:hover { background: var(--surface-3) !important; }

/* ---------- 入力欄（Gemini 公式完全準拠スタイル） ---------- */
div[data-testid="stBottom"], div[data-testid="stBottom"] > div {
    background: transparent !important; border-top: 0 !important;
}
div[data-testid="stBottom"] {
    background: linear-gradient(180deg, transparent 0%, var(--canvas) 42%) !important;
    padding: 8px 0 calc(8px + env(safe-area-inset-bottom, 0px)) !important;
    z-index: 9999 !important;
}
div[data-testid="stBottomBlockContainer"] {
    max-width: 768px !important;
    padding: 0 24px !important;
    margin: 0 auto !important;
    position: relative !important;
}
div[data-testid="stBottomBlockContainer"] div[data-testid="stVerticalBlock"] {
    gap: 0 !important;
}
/* 注意書きを入力欄のすぐ下に配置 */
div[data-testid="stBottomBlockContainer"]::after {
    content: "YUMIQAの助言は稽古の参考情報です。道場の先生・師範のご指導もあわせてご確認ください。";
    display: block !important;
    text-align: center !important;
    font-size: 11px !important;
    line-height: 1.4 !important;
    color: var(--ink-muted) !important;
    padding: 6px 0 0 !important;
}

/* カード型コンポーザー（Figma Elevation 2 ＋ Hairline Border ＋ Focus Ring） */
div[data-testid="stChatInput"] {
    background: var(--composer, #ffffff) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: 24px !important;
    box-shadow: var(--shadow-float) !important;
    padding: 10px 14px 8px 14px !important;
    transition: box-shadow 0.2s var(--ease), border-color 0.2s var(--ease), background 0.2s var(--ease) !important;
    position: relative !important;
}
div[data-testid="stChatInput"] div:has(> div > [data-testid="stChatInputSubmitButton"]) {
    display: flex !important;
    flex-wrap: wrap !important;
    align-items: center !important;
    gap: 6px 8px !important;
}
div[data-testid="stChatInput"] div:has(> div > [data-testid="stChatInputSubmitButton"]) > div:has([data-testid="stChatInputTextArea"]) {
    order: -1 !important;
    flex: 1 0 100% !important;
    width: 100% !important;
    max-width: 100% !important;
    min-height: 26px !important;
}
div[data-testid="stChatInput"] div:has(> div > [data-testid="stChatInputSubmitButton"]) > div:has(> [data-testid="stChatInputSubmitButton"]) {
    order: 3 !important;
    margin-left: auto !important;
}
div[data-testid="stChatInput"]:focus-within {
    border-color: var(--shu) !important;
    box-shadow: var(--shadow-md), 0 0 0 3px var(--shu-soft) !important;
    background: var(--composer, #ffffff) !important;
}
div[data-testid="stChatInput"] [data-baseweb="textarea"],
div[data-testid="stChatInput"] [data-baseweb="base-input"],
div[data-testid="stChatInput"] [data-baseweb="textarea"] > div {
    border: 0 !important; background: transparent !important; box-shadow: none !important; border-radius: 0 !important;
}
div[data-testid="stChatInput"] div,
div[data-testid="stChatInput"] [data-baseweb] {
    background: transparent !important; background-color: transparent !important; box-shadow: none !important;
}
div[data-testid="stChatInput"] textarea {
    background: transparent !important; color: var(--ink-primary, #1f1f1f) !important;
    font-size: 16px !important; line-height: 24px !important;
    padding: 2px 6px 6px 6px !important;
    min-height: 26px !important;
}
div[data-testid="stChatInput"] textarea::placeholder { color: var(--ink-dim, #5f6368) !important; font-size: 16px !important; }

/* ツールバー内のアイコンボタン共通（添付＋ボタン、マイクなど） */
div[data-testid="stChatInput"] button {
    background: transparent !important; color: var(--ink-secondary) !important;
    border: 0 !important; border-radius: 999px !important;
    width: 32px !important; height: 32px !important; min-height: 32px !important;
    display: inline-flex !important; align-items: center !important; justify-content: center !important;
    transition: all 0.18s ease !important;
}
div[data-testid="stChatInput"] button:hover {
    background: rgba(0, 0, 0, 0.06) !important;
    color: var(--ink-primary) !important;
}

/* 送信ボタン：Figma UI Kit 準拠の完全円形（ライト＝黒、ダーク＝白） */
div[data-testid="stChatInputSubmitButton"] button, div[data-testid="stChatInput"] button[data-testid="stChatInputSubmitButton"] {
    background: var(--shu) !important;
    color: var(--on-accent) !important;
    border-radius: 50% !important;
    width: 34px !important; height: 34px !important; min-width: 34px !important; min-height: 34px !important;
    box-shadow: none !important;
    transition: transform 0.16s var(--ease), opacity 0.16s var(--ease) !important;
}
div[data-testid="stChatInputSubmitButton"] button:hover, div[data-testid="stChatInput"] button[data-testid="stChatInputSubmitButton"]:hover {
    background: var(--shu) !important;
    color: var(--on-accent) !important;
    opacity: 0.85 !important;
    transform: scale(1.05) !important;
}
div[data-testid="stChatInputSubmitButton"] button:active, div[data-testid="stChatInput"] button[data-testid="stChatInputSubmitButton"]:active {
    transform: scale(0.94) !important;
}
div[data-testid="stChatInput"] button:disabled {
    background: rgba(0, 0, 0, 0.06) !important;
    color: rgba(0, 0, 0, 0.25) !important;
    box-shadow: none !important;
    cursor: not-allowed !important;
    transform: none !important;
}

/* キャラクター（指導陣）選択ピルボタン：Gemini の .bard-mode-switcher と同じ位置（2段目右下・送信ボタンの左隣）に枠線なしゴーストピルとして配置 */
.st-key-input_char_pill_row {
    position: relative !important;
    z-index: 20 !important;
    display: inline-flex !important;
    align-items: center !important;
    padding: 0 !important;
    height: 32px !important;
    width: fit-content !important;
    pointer-events: auto !important;
}
div[data-testid="stBottom"] .st-key-input_char_pill_row [data-testid="stPopover"] {
    display: inline-flex !important;
    pointer-events: auto !important;
    margin: 0 !important;
}
div[data-testid="stBottom"] .st-key-input_char_pill_row button[data-testid="stPopoverButton"],
div[data-testid="stBottom"] .st-key-input_char_pill_row [data-testid="stPopover"] > button {
    display: inline-flex !important;
    align-items: center !important;
    gap: 5px !important;
    background: transparent !important;
    background-color: transparent !important;
    border: 0 !important;
    border-radius: 9999px !important;
    padding: 0 10px !important;
    min-height: 32px !important;
    height: 32px !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    color: var(--ink-secondary, #444746) !important;
    box-shadow: none !important;
    transition: background 0.18s ease, color 0.18s ease !important;
    cursor: pointer !important;
    white-space: nowrap !important;
}
div[data-testid="stBottom"] .st-key-input_char_pill_row button[data-testid="stPopoverButton"]:hover,
div[data-testid="stBottom"] .st-key-input_char_pill_row [data-testid="stPopover"] > button:hover {
    background: var(--surface-3) !important;
    background-color: var(--surface-3) !important;
    color: var(--ink-primary) !important;
}

/* ---------- ボタン・フォーム（Figma ChatGPT UI Kit 準拠：ピル型・クリーンモノクロ） ---------- */
.stButton > button, .stDownloadButton > button, button[kind="secondary"] {
    background: var(--surface-2) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: var(--radius-full) !important;
    box-shadow: none !important;
    font-weight: 500 !important; font-size: 13.5px !important; letter-spacing: 0 !important;
    min-height: 38px !important; padding: 7px 18px !important;
    transition: background 0.16s var(--ease), border-color 0.16s var(--ease), transform 0.12s var(--ease) !important;
}
.stButton > button:hover, .stDownloadButton > button:hover {
    background: var(--surface-3) !important; border-color: var(--border-strong) !important;
    box-shadow: none !important;
    color: var(--ink-primary) !important; transform: none !important;
}
.stButton > button:active { transform: scale(0.985) !important; }
button[kind="primary"], .stFormSubmitButton > button,
button[kind="primary"]:hover, .stFormSubmitButton > button:hover,
button[kind="primary"]:focus, .stFormSubmitButton > button:focus,
button[kind="primary"]:active, .stFormSubmitButton > button:active,
button[kind="primary"]:focus-visible, .stFormSubmitButton > button:focus-visible,
button[kind="primary"]:disabled, .stFormSubmitButton > button:disabled,
button[kind="primary"][disabled], .stFormSubmitButton > button[disabled] {
    background: var(--shu) !important;
    background-color: var(--shu) !important;
    color: var(--on-accent) !important;
    border: 0 !important;
    border-radius: var(--radius-full) !important;
    min-height: 40px !important;
    font-weight: 600 !important;
    font-size: 14px !important;
    letter-spacing: 0 !important;
    box-shadow: none !important;
    outline: none !important;
    transition: opacity 0.16s var(--ease), transform 0.12s var(--ease) !important;
}
button[kind="primary"]:hover, .stFormSubmitButton > button:hover {
    opacity: 0.88 !important;
    box-shadow: none !important;
    transform: none !important;
}
button[kind="primary"]:active, .stFormSubmitButton > button:active {
    opacity: 0.85 !important;
    transform: scale(0.985) !important;
    box-shadow: none !important;
}

div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-baseweb="select"] > div {
    background: var(--surface-2) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: var(--radius-md) !important;
    color: var(--ink-primary) !important;
    transition: border-color 0.16s var(--ease), box-shadow 0.16s var(--ease) !important;
}
div[data-baseweb="input"]:hover, div[data-baseweb="textarea"]:hover, div[data-baseweb="select"] > div:hover {
    border-color: var(--border-strong) !important;
}
div[data-baseweb="input"]:focus-within, div[data-baseweb="textarea"]:focus-within, div[data-baseweb="select"]:focus-within {
    border-color: var(--shu) !important; box-shadow: 0 0 0 3px var(--shu-soft) !important;
}
input, textarea, [data-baseweb="select"] * { color: var(--ink-primary) !important; background-color: transparent !important; }
input::placeholder, textarea::placeholder { color: var(--ink-dim) !important; }
/* 入力欄の内側ラッパー（Streamlit/BaseWeb既定の背景＝OSダーク時は黒）も面の色に揃える。ログイン画面のライト時に黒く見える問題の対策 */
div[data-baseweb="base-input"], div[data-testid="stTextInputRootElement"], div[data-testid="stNumberInputContainer"],
div[data-baseweb="input"] > div, div[data-baseweb="textarea"] > div {
    background: transparent !important; background-color: transparent !important; color: var(--ink-primary) !important;
}
input, textarea { caret-color: var(--ink-primary) !important; -webkit-text-fill-color: var(--ink-primary) !important; }
input::placeholder, textarea::placeholder { -webkit-text-fill-color: var(--ink-dim) !important; }
input:-webkit-autofill, input:-webkit-autofill:hover, input:-webkit-autofill:focus {
    -webkit-text-fill-color: var(--ink-primary) !important;
    box-shadow: 0 0 0 1000px var(--surface-2) inset !important; -webkit-box-shadow: 0 0 0 1000px var(--surface-2) inset !important;
    transition: background-color 9999s ease-out 0s;
}
div[data-testid="stTextInput"] button { background: transparent !important; color: var(--ink-muted) !important; }
[data-testid="stWidgetLabel"] p, label { color: var(--ink-secondary) !important; font-size: 13px !important; }
div[role="radiogroup"] label p { color: var(--ink-secondary) !important; }

div[data-baseweb="tab-list"] { border-bottom: 1px solid var(--border-hairline) !important; gap: 18px !important; }
button[data-baseweb="tab"] { color: var(--ink-muted) !important; font-weight: 500 !important; font-size: 13px !important; padding: 10px 4px !important; }
button[data-baseweb="tab"][aria-selected="true"] { color: var(--ink-primary) !important; font-weight: 600 !important; }
div[data-baseweb="tab-highlight"] { background-color: var(--shu) !important; height: 2px !important; }

div[data-testid="stExpander"] {
    background: var(--surface-2) !important; border: 1px solid var(--border-hairline) !important;
    border-radius: var(--radius-lg) !important;
}
div[data-testid="stAlert"],
div[data-testid="stAlert"] > div,
div[data-testid="stAlertContainer"],
div[data-testid="stNotification"],
div[role="alert"],
div[data-testid="stPopoverBody"] div[data-testid="stAlert"],
div[data-testid="stPopoverBody"] div[data-testid="stAlertContainer"],
div[data-testid="stPopoverBody"] div[role="alert"] {
    background: var(--surface-3) !important;
    background-color: var(--surface-3) !important;
    border-color: var(--border-subtle) !important;
    color: var(--ink-primary) !important;
}
div[data-testid="stAlert"] {
    border: 1px solid var(--border-hairline) !important;
    border-left: 3px solid var(--shu) !important;
    border-radius: var(--radius-md) !important;
}
div[data-testid="stAlert"] p,
div[data-testid="stAlert"] span,
div[data-testid="stAlert"] div,
div[data-testid="stAlertContainer"] p,
div[data-testid="stAlertContainer"] span,
div[role="alert"] p,
div[role="alert"] span,
div[data-testid="stPopoverBody"] div[data-testid="stAlert"] p,
div[data-testid="stPopoverBody"] div[role="alert"] p {
    color: var(--ink-primary) !important;
}
.stSpinner > div { border-top-color: var(--shu) !important; }
.stPlotlyChart {
    background: var(--surface-2) !important; border: 1px solid var(--border-hairline) !important;
    border-radius: var(--radius-xl) !important; padding: 10px; box-shadow: var(--shadow-sm) !important;
}

/* ---------- ダークモード時に白背景のまま白文字になって見えなくなる要素の一括対策 ---------- */
/* 1) ダイアログ（@st.dialog）— Elevation 3 */
#stFloatingOverlayPortal {
    z-index: 2147483000 !important;
}
div[data-testid="stDialog"] > div,
div[data-testid="stDialog"] div[role="dialog"] {
    background: var(--surface-2) !important;
    background-color: var(--surface-2) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: var(--radius-xl) !important;
    box-shadow: var(--shadow-lg) !important;
    opacity: 1 !important;
}
div[data-testid="stPopoverBody"] {
    background: var(--surface-2) !important;
    background-color: var(--surface-2) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: var(--radius-lg) !important;
    box-shadow: var(--shadow-lg) !important;
    opacity: 1 !important;
    visibility: visible !important;
}
div[data-testid="stMenuButtonBody"] {
    background: var(--surface-2) !important;
    background-color: var(--surface-2) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: 14px !important;
    box-shadow: var(--shadow-lg) !important;
    opacity: 1 !important;
    visibility: visible !important;
}
div[data-testid="stMenuButtonBody"] [role="menu"],
div[data-testid="stMenuButtonBody"] ul {
    background: var(--surface-2) !important;
    background-color: var(--surface-2) !important;
    color: var(--ink-primary) !important;
}
div[data-testid="stMenuButtonBody"] [role="menuitem"],
div[data-testid="stMenuButtonBody"] [role="menuitem"] * {
    color: var(--ink-primary) !important;
}
div[data-testid="stMenuButtonBody"] [role="menuitem"]:hover,
div[data-testid="stMenuButtonBody"] [role="menuitem"][data-focused="true"] {
    background: var(--surface-3) !important;
}
div[data-testid="stDialog"] [data-testid="stMarkdownContainer"] p,
div[data-testid="stDialog"] [data-testid="stMarkdownContainer"] span,
div[data-testid="stDialog"] [data-testid="stMarkdownContainer"] li,
div[data-testid="stDialog"] h1, div[data-testid="stDialog"] h2, div[data-testid="stDialog"] h3, div[data-testid="stDialog"] h4,
div[data-testid="stDialog"] label {
    color: var(--ink-primary) !important;
}
div[data-testid="stDialog"] button[data-testid="stBaseButton-primary"],
div[data-testid="stDialog"] button[data-testid="stBaseButton-primaryFormSubmit"] {
    background: var(--shu) !important;
    background-color: var(--shu) !important;
    color: var(--on-accent) !important;
    border: 0 !important;
}
div[data-testid="stDialog"] button[data-testid="stBaseButton-primary"] *,
div[data-testid="stDialog"] button[data-testid="stBaseButton-primary"] [data-testid="stMarkdownContainer"],
div[data-testid="stDialog"] button[data-testid="stBaseButton-primary"] p,
div[data-testid="stDialog"] button[data-testid="stBaseButton-primaryFormSubmit"] *,
div[data-testid="stDialog"] button[data-testid="stBaseButton-primaryFormSubmit"] p {
    background: transparent !important;
    background-color: transparent !important;
    color: var(--on-accent) !important;
}
div[data-testid="stDialog"] button[data-testid="stBaseButton-secondary"] *,
div[data-testid="stDialog"] button[data-testid="stBaseButton-secondary"] [data-testid="stMarkdownContainer"] {
    background: transparent !important;
    background-color: transparent !important;
    color: var(--ink-primary) !important;
}
div[data-testid="stDialog"] .legal-doc-wrap {
    font-size: 14.5px;
    line-height: 1.85;
    padding: 4px 6px 12px;
}
div[data-testid="stDialog"] h3 {
    font-size: 16px !important;
    font-weight: 700 !important;
    margin-top: 20px !important;
    margin-bottom: 8px !important;
    padding-left: 10px !important;
    border-left: 3.5px solid var(--shu) !important;
}
div[data-testid="stDialog"] ul, div[data-testid="stDialog"] ol {
    padding-left: 20px !important;
    margin-bottom: 10px !important;
}
div[data-testid="stDialog"] li {
    margin-bottom: 6px !important;
}

/* --- 規約・プライバシーダイアログ：ライト/ダークどちらでも必ず読めるようにする --- */
div[data-testid="stDialog"] div[role="dialog"] {
    color-scheme: inherit;
    z-index: 2147483600 !important;
}
div[data-testid="stDialog"] {
    z-index: 2147483500 !important;
}
/* 中の入れ子コンテナ（st.container(height=...) 等）が暗い背景を引き継がないようにする */
div[data-testid="stDialog"] [data-testid="stVerticalBlock"],
div[data-testid="stDialog"] [data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stDialog"] [data-testid="stElementContainer"],
div[data-testid="stDialog"] [data-testid="stMarkdownContainer"],
div[data-testid="stDialog"] [data-testid="stMarkdown"],
div[data-testid="stDialog"] .legal-doc-wrap {
    background: transparent !important;
    color: var(--ink-primary) !important;
}
/* **太字** / 斜体 / リンク / コード / 表 / 引用 などの色が Streamlit 既定色（OS がダークだと白）のままにならないように */
div[data-testid="stDialog"] .legal-doc-wrap,
div[data-testid="stDialog"] .legal-doc-wrap * {
    color: var(--ink-primary) !important;
}
div[data-testid="stDialog"] .legal-doc-wrap a { color: var(--link) !important; text-decoration: underline; }
div[data-testid="stDialog"] .legal-doc-wrap code {
    background: var(--surface-3) !important; color: var(--ink-primary) !important;
}
div[data-testid="stDialog"] .legal-doc-wrap blockquote { border-left: 3px solid var(--border-strong) !important; }
div[data-testid="stDialog"] .legal-doc-wrap th,
div[data-testid="stDialog"] .legal-doc-wrap td { border-color: var(--border-subtle) !important; }
div[data-testid="stDialog"] .legal-doc-wrap hr { border-color: var(--border-subtle) !important; }
/* ダイアログのタイトル・閉じるボタン */
div[data-testid="stDialog"] [data-testid="stDialogTitle"],
div[data-testid="stDialog"] header,
div[data-testid="stDialog"] header * { color: var(--ink-primary) !important; background: transparent !important; }
div[data-testid="stDialog"] button[aria-label="Close"] { color: var(--ink-primary) !important; }
div[data-testid="stDialog"] button[aria-label="Close"] svg { fill: var(--ink-primary) !important; }

/* モーダルダイアログ（stDialog）表示中のみ背後のポップオーバーを非表示にする（※stPopoverBody 自身の role="dialog" には反応させない） */
body:has(div[data-testid="stDialog"]) div[data-baseweb="popover"]:has(div[data-testid="stPopoverBody"]),
body:has(div[data-testid="stDialog"]) div[data-testid="stPopoverBody"] {
    visibility: hidden !important;
    pointer-events: none !important;
}

/* 2) エクスパンダー（見出し・中身） */
div[data-testid="stExpander"] summary,
div[data-testid="stExpander"] details,
div[data-testid="stExpander"] [data-testid="stExpanderDetails"] {
    background: var(--surface-2) !important;
    color: var(--ink-primary) !important;
}
div[data-testid="stExpander"] summary p,
div[data-testid="stExpander"] summary svg {
    color: var(--ink-primary) !important;
    fill: var(--ink-primary) !important;
}

/* 3) コードブロック（st.code / Markdownコード） */
[data-testid="stCode"],
[data-testid="stCode"] pre,
[data-testid="stCode"] code,
[data-testid="stMarkdownContainer"] pre,
[data-testid="stMarkdownContainer"] code {
    background: var(--surface-3) !important;
    background-color: var(--surface-3) !important;
    color: var(--ink-primary) !important;
    border-color: var(--border-subtle) !important;
}

/* 4) 全画面共通の入力欄・テキストエリア・セレクトボックス */
[data-testid="stMain"] [data-baseweb="input"],
[data-testid="stMain"] [data-baseweb="base-input"],
[data-testid="stMain"] [data-baseweb="textarea"],
[data-testid="stMain"] [data-baseweb="select"] > div,
div[role="dialog"] [data-baseweb="input"],
div[role="dialog"] [data-baseweb="base-input"],
div[role="dialog"] [data-baseweb="textarea"],
div[role="dialog"] [data-baseweb="select"] > div,
div[data-testid="stExpander"] [data-baseweb="input"],
div[data-testid="stExpander"] [data-baseweb="base-input"] {
    background: var(--surface-3) !important;
    background-color: var(--surface-3) !important;
    color: var(--ink-primary) !important;
    border-color: var(--border-subtle) !important;
}
[data-testid="stMain"] input,
[data-testid="stMain"] textarea,
div[role="dialog"] input,
div[role="dialog"] textarea,
div[data-testid="stExpander"] input,
div[data-testid="stExpander"] textarea {
    color: var(--ink-primary) !important;
    -webkit-text-fill-color: var(--ink-primary) !important;
    caret-color: var(--ink-primary) !important;
}
[data-testid="stMain"] input::placeholder,
[data-testid="stMain"] textarea::placeholder {
    color: var(--ink-dim) !important;
    -webkit-text-fill-color: var(--ink-dim) !important;
}

/* 5) ファイルアップローダー */
[data-testid="stFileUploaderDropzone"],
[data-testid="stFileUploader"] section {
    background: var(--surface-2) !important;
    border-color: var(--border-subtle) !important;
    color: var(--ink-primary) !important;
}
[data-testid="stFileUploaderDropzone"] span,
[data-testid="stFileUploaderDropzone"] small {
    color: var(--ink-secondary) !important;
}

/* 6) 一般のセカンダリボタン・ダウンロードボタン（白背景化を防止） */
button[kind="secondary"],
button[data-testid="stBaseButton-secondary"],
[data-testid="stDownloadButton"] button {
    background: var(--surface-2) !important;
    color: var(--ink-primary) !important;
    border: 1px solid var(--border-subtle) !important;
}
button[kind="secondary"]:hover,
button[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stDownloadButton"] button:hover {
    background: var(--surface-3) !important;
    color: var(--ink-primary) !important;
}
button[kind="secondary"] *,
button[data-testid="stBaseButton-secondary"] *,
[data-testid="stDownloadButton"] button * {
    color: var(--ink-primary) !important;
}

/* 黒（ダークでは白）の塗りボタン内の文字は、背景と逆の色にする */
button[kind="primary"] *, .stFormSubmitButton > button *,
button[kind="primary"]:focus *, .stFormSubmitButton > button:focus *,
button[kind="primary"]:active *, .stFormSubmitButton > button:active *,
button[kind="primary"]:disabled *, .stFormSubmitButton > button:disabled *,
div[data-testid="stChatInputSubmitButton"] button svg {
    color: var(--on-accent) !important;
}
/* 文字だけのリンク風ボタンは、狭い幅でも途中で省略せず折り返す */
[class*="st-key-goto_"] button p, .st-key-guest_login button p { white-space: normal !important; text-overflow: clip !important; overflow: visible !important; }

/* 入力欄の内側にもう一枚ある枠線（フォーカス時は赤）を消す */
div[data-testid="stChatInput"] > div, div[data-testid="stChatInput"] > div > div {
    border: 0 !important; box-shadow: none !important; outline: none !important;
}
div[data-testid="stChatInput"] textarea:focus { outline: none !important; box-shadow: none !important; }

/* ポップオーバーのボタン */
section[data-testid="stSidebar"] [data-testid="stPopoverButton"] {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
    border-radius: var(--radius-md) !important; min-height: 36px !important; padding: 6px 10px !important;
    color: var(--ink-primary) !important; font-weight: 500 !important; font-size: 14px !important;
}
section[data-testid="stSidebar"] [data-testid="stPopoverButton"]:hover { background: var(--surface-3) !important; }
section[data-testid="stSidebar"] [data-testid="stPopoverButton"] > div { justify-content: flex-start !important; width: 100%; }


[class*="st-key-msg_more_"] [data-testid="stPopoverButton"] {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
}
[class*="st-key-msg_more_"] [data-testid="stPopoverButton"]:hover { background: var(--surface-3) !important; color: var(--ink-primary) !important; }

/* キャプション（補足文）は控えめな大きさに */
[data-testid="stCaptionContainer"] p, [data-testid="stCaptionContainer"] { font-size: 13px !important; color: var(--ink-muted) !important; line-height: 1.6 !important; }

/* サイドバー最下部のアカウントバー（常に画面の一番下に固定・上の履歴のみスクロール） */
section[data-testid="stSidebar"] > div,
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    height: 100dvh !important;
    max-height: 100dvh !important;
    display: flex !important;
    flex-direction: column !important;
    overflow: hidden !important;
    padding-bottom: 0 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] { flex: 0 0 auto !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
    flex: 1 1 0% !important;
    min-height: 0 !important;
    overflow-y: auto !important;
    overflow-x: hidden !important;
    overscroll-behavior: contain;
    display: flex !important;
    flex-direction: column !important;
    padding-bottom: 0 !important;   /* Streamlit標準の下余白を0にして最下端に密着 */
}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div,
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] div:has(> [data-testid="stVerticalBlock"] .st-key-sb_account),
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]:has(.st-key-sb_account) {
    flex: 1 0 auto !important;
    display: flex !important;
    flex-direction: column !important;
}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"]:has(.st-key-sb_account) > div:has(.st-key-sb_account),
section[data-testid="stSidebar"] .st-key-sb_account {
    margin-top: auto !important;
    position: sticky !important;
    bottom: 0 !important;
    z-index: 60 !important;
    background: var(--surface-1) !important;
    flex-shrink: 0 !important;
    width: 100% !important;
}
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopoverButton"],
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopover"] button { min-height: 50px !important; font-weight: 600 !important; }
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopoverButton"] > div,
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopover"] button > div { justify-content: flex-start !important; }

/* 不可視スクリプト・iframe（Cookie/localStorage保存用・右クリックJS用）を完全不可視・DOM外に隔離 */
.st-key-cookie_sync_slot,
.st-key-cookie_sync_slot *,
.st-key-sb_ctx_iframe_slot,
.st-key-sb_ctx_iframe_slot *,
iframe[height="0"], iframe[height="1"], iframe[height="0px"], iframe[height="1px"],
div[data-testid="stCustomComponentV1"]:has(iframe[height="0"]),
div[data-testid="stCustomComponentV1"]:has(iframe[height="1"]),
div[data-testid="stCustomComponentV1"]:has(iframe[height="0px"]),
div[data-testid="stCustomComponentV1"]:has(iframe[height="1px"]),
div[data-testid="stElementContainer"]:has(iframe[height="0"]),
div[data-testid="stElementContainer"]:has(iframe[height="1"]),
div[data-testid="stElementContainer"]:has(iframe[height="0px"]),
div[data-testid="stElementContainer"]:has(iframe[height="1px"]),
div[data-testid="stVerticalBlock"] > div:has(iframe[height="0"]),
div[data-testid="stVerticalBlock"] > div:has(iframe[height="1"]),
div[data-testid="stVerticalBlock"] > div:has(iframe[height="0px"]),
div[data-testid="stVerticalBlock"] > div:has(iframe[height="1px"]),
.element-container:has(iframe[height="0"]),
.element-container:has(iframe[height="1"]),
.element-container:has(iframe[height="0px"]),
.element-container:has(iframe[height="1px"]) {
    position: fixed !important;
    top: -9999px !important;
    left: -9999px !important;
    width: 0 !important;
    height: 0 !important;
    min-width: 0 !important;
    min-height: 0 !important;
    max-width: 0 !important;
    max-height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
    border: 0 !important;
    pointer-events: none !important;
    opacity: 0 !important;
    visibility: hidden !important;
    overflow: hidden !important;
    line-height: 0 !important;
    font-size: 0 !important;
    z-index: -9999 !important;
}

/* フォーム送信時の下部余白の乱れ・ショートカット指示文・ステータスちらつき防止 */
[data-testid="stFormInstructions"],
[data-testid="stFormSubmitButton"] + div {
    display: none !important;
}

/* ---------- ログイン（Elevation 2 カード & 洗練された余白） ---------- */
.st-key-login_card {
    background: var(--surface-2);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-xl);
    padding: 28px 26px 14px;
    box-shadow: var(--shadow-md);
    margin-bottom: var(--space-4);
    transition: none !important;
}
.st-key-goto_register button, .st-key-goto_login button, .st-key-guest_login button {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
    color: var(--ink-muted) !important; font-size: 13px !important; min-height: 32px !important;
}
.st-key-goto_register button:hover, .st-key-goto_login button:hover, .st-key-guest_login button:hover {
    background: transparent !important; color: var(--shu) !important;
}
.login-wrap { margin: clamp(24px, 5vh, 48px) auto 20px; text-align: center; transition: none !important; }
.login-title { font-size: 28px; font-weight: 600; font-family: var(--font-serif); letter-spacing: 0; color: var(--ink-primary); margin-bottom: 6px; }
.login-subtitle { font-size: 13.5px; line-height: 1.8; color: var(--ink-muted); }

/* ---------- レスポンシブ（スマホ・タブレット・APK特化の極上視認性） ---------- */
@media (max-width: 900px) {
    [data-testid="stMainBlockContainer"] {
        padding: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 52px) calc(var(--device-safe-right, env(safe-area-inset-right, 0px)) + 16px) var(--kyudo-main-pad, 130px) calc(var(--device-safe-left, env(safe-area-inset-left, 0px)) + 16px) !important;
    }
}
@media (max-width: 680px) {
    /* 画面全体の余白：スマホ・APK画面を左右いっぱいに見やすく活用（サイドバー開くボタンの下から綺麗に開始） */
    [data-testid="stMainBlockContainer"] {
        padding: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 48px) calc(var(--device-safe-right, env(safe-area-inset-right, 0px)) + 14px) var(--kyudo-main-pad, 130px) calc(var(--device-safe-left, env(safe-area-inset-left, 0px)) + 14px) !important;
    }

    /* サイドバー開くボタン：スマホ・APK機種ごとのノッチ・ステータスバーに合わせて自動配置 */
    [data-testid="stExpandSidebarButton"] {
        top: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 8px) !important;
        left: calc(var(--device-safe-left, env(safe-area-inset-left, 0px)) + 10px) !important;
        width: 44px !important;
        height: 44px !important;
        z-index: 999999 !important;
        pointer-events: auto !important;
    }

    /* あなたの吹き出し：スマホ画面幅に最適化（88%でゆったり折り返し） */
    div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        max-width: 88% !important;
        padding: 10px 16px !important;
        font-size: var(--font-size-chat, 16px) !important;
        line-height: 1.65 !important;
    }

    /* AI回答メッセージ：画面端に張り付かず、余白を広々確保 */
    div[data-testid="stChatMessage"]:not(:has([data-testid="stChatMessageAvatarUser"])) {
        padding: 4px 2px !important;
    }

    /* 入力エリア（下部固定・Gemini モバイル準拠） */
    div[data-testid="stBottomBlockContainer"] {
        padding: 0 12px !important;
    }
    div[data-testid="stChatInput"] {
        padding: 10px 12px 8px 12px !important;
        border-radius: 28px !important;
    }
    div[data-testid="stChatInput"] textarea {
        font-size: 16px !important;
        line-height: 24px !important;
    }

    /* 回答末尾のバー（コピー・読み上げ・⋮）：スマホでも綺麗に1行整列 */
    div[data-testid="stHorizontalBlock"]:has([class*="st-key-msg_more_"]) {
        flex-direction: row !important; flex-wrap: nowrap !important; align-items: center !important; gap: 4px !important;
    }
    div[data-testid="stHorizontalBlock"]:has([class*="st-key-msg_more_"]) > div[data-testid="stColumn"] {
        min-width: 0 !important; width: auto !important; flex: 0 0 auto !important;
    }
    div[data-testid="stHorizontalBlock"]:has([class*="st-key-msg_more_"]) > div[data-testid="stColumn"]:nth-child(1) { flex: 0 0 76px !important; width: 76px !important; }
    div[data-testid="stHorizontalBlock"]:has([class*="st-key-msg_more_"]) > div[data-testid="stColumn"]:nth-child(3) { flex: 1 1 0 !important; }
}
/* =====================================================================
   DESIGN LAYER — 「AI chat — Minimal」ベクター画像準拠のデザイン上書き
   ・機能／DOM構造は変更せず、見た目だけを上書きしています
   ・配色トークン（--canvas など）は冒頭の :root で定義
   ===================================================================== */

/* ---------- 0. 基本 ---------- */
html, body, [class*="css"], .stApp { font-family: var(--font-sans) !important; }
::selection { background: rgba(37, 37, 37, 0.12); color: var(--ink-primary); }

/* 回答生成中のくるくる・ステータス類を目立たせない */
.stSpinner > div { border-top-color: var(--shu) !important; }

/* ---------- 1. サイドバー（幅256px・Surface Container Low・Hairline右枠線） ---------- */
section[data-testid="stSidebar"] {
    background: var(--surface-1) !important;
    border-right: 1px solid var(--border-hairline) !important;
}
section[data-testid="stSidebar"]:not([data-collapsed="true"]) {
    width: 256px !important; min-width: 256px !important; max-width: 256px !important;
}
section[data-testid="stSidebar"][data-collapsed="true"] {
    width: 0 !important; min-width: 0 !important; max-width: 0 !important;
    visibility: hidden !important; border: 0 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
    padding: 18px 16px 0 !important;
}

/* ブランド：的アイコンSVG + Mulish 18px / 700 */
[data-testid="stSidebarHeader"] { padding: 20px 14px 0 16px !important; }
[data-testid="stSidebarHeader"] #kyudo-sidebar-brand > div:first-child { display: flex !important; }
[data-testid="stSidebarHeader"] .sb-brand-tag { display: none !important; }
[data-testid="stSidebarHeader"] .sb-brand-name {
    font-family: var(--font-display) !important;
    font-size: 18px !important; font-weight: 700 !important;
    letter-spacing: -0.02em !important; line-height: 1.2 !important;
    color: var(--ink-primary) !important;
}

/* サイドバーを開閉するアイコン（パネル型・常時表示） */
[data-testid="stSidebarCollapseButton"] { visibility: visible !important; opacity: 1 !important; }
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stExpandSidebarButton"] {
    color: var(--ink-secondary) !important;
}
[data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"]::after,
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"]::after {
    content: "" !important;
    display: inline-block !important;
    width: 18px !important; height: 18px !important;
    background-color: currentColor !important;
    -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='2.25' y='3' width='13.5' height='12' rx='2.25'/%3E%3Cpath d='M6.75 3v12'/%3E%3C/svg%3E") center / contain no-repeat !important;
    mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='2.25' y='3' width='13.5' height='12' rx='2.25'/%3E%3Cpath d='M6.75 3v12'/%3E%3C/svg%3E") center / contain no-repeat !important;
}
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] {
    font-size: 0 !important; width: 18px !important; height: 18px !important;
    display: inline-flex !important; align-items: center !important; justify-content: center !important;
}
[data-testid="stExpandSidebarButton"] {
    top: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 20px) !important;
    width: 38px !important; height: 38px !important;
    background: transparent !important; border: 0 !important;
    box-shadow: none !important; border-radius: 9999px !important;
}
[data-testid="stExpandSidebarButton"]:hover,
[data-testid="stSidebarCollapseButton"] button:hover { background: var(--surface-3) !important; }

/* 新しいチャット：YUMIQA サイドバー準拠（Surface Container / 12px角丸 / プライマリ色アイコン） */
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button {
    height: 42px !important; min-height: 42px !important;
    padding: 0 14px !important;
    background: var(--surface-3) !important;
    border: 1px solid transparent !important;
    border-radius: 12px !important;
    box-shadow: none !important;
    gap: 8px !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button:hover {
    background: var(--surface-hover) !important;
    border-color: var(--border-hairline) !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button::after { display: none !important; }
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button [data-testid="stIconMaterial"] {
    color: var(--shu) !important; font-size: 20px !important; margin-right: 0 !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button p,
section[data-testid="stSidebar"] .st-key-sidebar_new_chat_btn button [data-testid="stMarkdownContainer"] p {
    font-size: 13.5px !important;
    font-weight: 600 !important; color: var(--ink-primary) !important;
}

/* サイドバーの行（弓道AI道場／検索／アカウント）：枠なし・13.5px・角丸12px */
section[data-testid="stSidebar"] .stButton > button,
section[data-testid="stSidebar"] [data-testid="stPopover"] > button,
section[data-testid="stSidebar"] [data-testid="stPopoverButton"] {
    border: 0 !important; background: transparent !important;
    border-radius: 12px !important;
    min-height: 38px !important; padding: 0 12px !important;
    color: var(--ink-secondary) !important; font-weight: 500 !important;
}
section[data-testid="stSidebar"] .stButton > button:hover,
section[data-testid="stSidebar"] [data-testid="stPopover"] > button:hover,
section[data-testid="stSidebar"] [data-testid="stPopoverButton"]:hover {
    background: var(--surface-3) !important; color: var(--ink-primary) !important;
}
section[data-testid="stSidebar"] .stButton > button [data-testid="stMarkdownContainer"] p,
section[data-testid="stSidebar"] [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] p {
    font-size: 13.5px !important;
    font-weight: 500 !important; line-height: 1.4 !important;
}
section[data-testid="stSidebar"] [data-testid="stPopoverButton"] > div > div[aria-hidden="true"] { display: none !important; }
section[data-testid="stSidebar"] [data-testid="stPopoverButton"] > div { justify-content: flex-start !important; }
section[data-testid="stSidebar"] [data-testid="stPopoverButton"] [data-testid="stIconMaterial"],
section[data-testid="stSidebar"] .stButton > button [data-testid="stIconMaterial"] {
    color: var(--ink-secondary) !important; font-size: 20px !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_video_diag_btn button { justify-content: flex-start !important; }
section[data-testid="stSidebar"] .st-key-sidebar_video_diag_btn button p { white-space: nowrap !important; overflow: hidden !important; text-overflow: ellipsis !important; }

/* 検索：枠なしの行＋虫眼鏡アイコン */
section[data-testid="stSidebar"] .st-key-sidebar_search_chats [data-baseweb="input"],
section[data-testid="stSidebar"] .st-key-sidebar_search_chats [data-testid="stTextInputRootElement"] {
    background-color: transparent !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='-1 -1 15 15' fill='none' stroke='%233D4A44' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M9.75 4.875C9.75 7.567 7.567 9.75 4.875 9.75C2.183 9.75 0 7.567 0 4.875C0 2.183 2.183 0 4.875 0C7.567 0 9.75 2.183 9.75 4.875Z'/%3E%3Cpath d='M9 9L12 12'/%3E%3C/svg%3E") !important;
    background-repeat: no-repeat !important;
    background-position: 12px center !important;
    border: 0 !important; border-radius: 12px !important;
    min-height: 38px !important; box-shadow: none !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_search_chats [data-baseweb="input"]:hover,
section[data-testid="stSidebar"] .st-key-sidebar_search_chats [data-baseweb="input"]:focus-within,
section[data-testid="stSidebar"] .st-key-sidebar_search_chats [data-testid="stTextInputRootElement"]:hover,
section[data-testid="stSidebar"] .st-key-sidebar_search_chats [data-testid="stTextInputRootElement"]:focus-within {
    background-color: var(--surface-3) !important; box-shadow: none !important; border: 0 !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_search_chats input {
    font-size: 13px !important;
    padding: 0 12px 0 38px !important;
    color: var(--ink-secondary) !important;
}
section[data-testid="stSidebar"] .st-key-sidebar_search_chats input::placeholder { color: var(--ink-secondary) !important; -webkit-text-fill-color: var(--ink-secondary) !important; }

/* セクション見出し（今日／昨日／最近のチャット）：11px / 600 */
.sb-section-label {
    text-transform: none !important; letter-spacing: 0.02em !important;
    font-size: 11px !important; font-weight: 600 !important;
    color: var(--ink-muted) !important;
    padding: 16px 8px 6px !important;
}

/* 履歴の行：13px・高さ36px・角丸12px */
section[data-testid="stSidebar"] [class*="st-key-sess_btn_"] button,
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] button,
section[data-testid="stSidebar"] [class*="st-key-pins_use_"] button {
    height: 36px !important; min-height: 36px !important;
    padding: 0 10px !important; border-radius: 12px !important;
    color: var(--ink-secondary) !important;
}
section[data-testid="stSidebar"] [class*="st-key-sess_btn_"] button p,
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] button p,
section[data-testid="stSidebar"] [class*="st-key-pins_use_"] button p {
    font-size: 13px !important;
    color: inherit !important;
}
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] button {
    background: var(--surface-3) !important; color: var(--ink-primary) !important;
}
section[data-testid="stSidebar"] [class*="st-key-sess_active_"] button p { font-weight: 600 !important; }
section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"]:has([class*="st-key-sess_btn_"], [class*="st-key-sess_active_"]) {
    margin-bottom: 2px !important;
}

/* 「もっと見る」 */
section[data-testid="stSidebar"] .st-key-hist_show_more button,
section[data-testid="stSidebar"] .st-key-hist_show_less button {
    min-height: 32px !important; padding: 0 8px !important;
    justify-content: flex-start !important;
    color: var(--ink-muted) !important;
}
section[data-testid="stSidebar"] .st-key-hist_show_more button:hover,
section[data-testid="stSidebar"] .st-key-hist_show_less button:hover { background: transparent !important; color: var(--ink-primary) !important; }
section[data-testid="stSidebar"] .st-key-hist_show_more button p,
section[data-testid="stSidebar"] .st-key-hist_show_less button p { font-size: 11.5px !important; }

/* 最下部のアカウントバー：上に1pxの区切り線・サイドバー下端にピタッと固定 */
section[data-testid="stSidebar"] .st-key-sb_account {
    border-top: 1px solid var(--border-hairline) !important;
    background: var(--surface-1) !important;
    margin-left: -16px !important;
    margin-right: -16px !important;
    width: calc(100% + 32px) !important;
    padding: 8px 10px calc(10px + env(safe-area-inset-bottom, 0px)) !important;
    box-sizing: border-box !important;
}
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopoverButton"],
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopover"] button {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    min-height: 50px !important;
    font-weight: 500 !important;
    background: transparent !important;
    border: 0 !important;
    border-radius: 12px !important;
    padding: 6px 10px !important;
    justify-content: flex-start !important;
    box-shadow: none !important;
}
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopoverButton"]:hover,
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopover"] button:hover {
    background: var(--surface-3) !important;
}
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] p,
section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopover"] button p {
    font-weight: 500 !important;
    color: var(--ink-primary) !important;
}
.sb-acc-sep {
    height: 1px;
    background: var(--border-hairline);
    margin: 6px 4px;
}
/* アカウントメニューポップオーバー（ChatGPT風の縦メニューリスト） */
div[data-testid="stPopoverBody"]:has(.sb-acc-head) {
    min-width: 248px !important;
    padding: 10px !important;
    border-radius: 16px !important;
}
.sb-acc-head {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 8px 10px;
}
.sb-acc-avatar {
    width: 32px;
    height: 32px;
    border-radius: 9999px;
    background: var(--shu);
    color: var(--on-accent);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 13px;
    font-weight: 700;
    flex-shrink: 0;
}
.sb-acc-name {
    font-size: 13.5px;
    font-weight: 600;
    color: var(--ink-primary);
    line-height: 1.25;
}
.sb-acc-sub {
    font-size: 11.5px;
    color: var(--ink-muted);
    line-height: 1.3;
}
div[data-testid="stPopoverBody"]:has(.sb-acc-head) .stButton > button {
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
    border-radius: 10px !important;
    justify-content: flex-start !important;
    min-height: 38px !important;
    padding: 0 10px !important;
    color: var(--ink-primary) !important;
}
div[data-testid="stPopoverBody"]:has(.sb-acc-head) .stButton > button:hover {
    background: var(--surface-3) !important;
}
div[data-testid="stPopoverBody"]:has(.sb-acc-head) .stButton > button > div {
    justify-content: flex-start !important;
}
div[data-testid="stPopoverBody"]:has(.sb-acc-head) .stButton > button p {
    font-size: 13.5px !important;
    font-weight: 500 !important;
    color: var(--ink-primary) !important;
}
div[data-testid="stPopoverBody"]:has(.sb-acc-head) .st-key-acc_menu_logout button p,
div[data-testid="stPopoverBody"]:has(.sb-acc-head) .st-key-acc_menu_logout button [data-testid="stIconMaterial"] {
    color: var(--accent-red) !important;
}
div[data-testid="stPopoverBody"]:has(.sb-acc-head) hr {
    margin: 6px 0 !important;
}

/* ---------- 2. メイン領域 ---------- */
[data-testid="stMainBlockContainer"] {
    max-width: 800px !important;
    padding-top: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 84px) !important;
}

/* 上部バー：YUMIQA画面準拠（左＝Mulish 指導陣選択、右＝撮影ガイド風ピル） */
.st-key-topbar {
    position: fixed !important;
    top: 0 !important;
    background: var(--canvas) !important;
    padding: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 20px) 32px 12px 32px !important;
    margin: 0 !important;
    z-index: 90 !important;
}
.st-key-topbar .figma-get-plus-pill { display: none !important; }
[data-testid="stMain"] .st-key-topbar button[data-testid="stPopoverButton"] {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
    border-radius: 12px !important;
    color: var(--ink-primary) !important;
    font-family: var(--font-display) !important;
    font-size: 18px !important; font-weight: 700 !important; letter-spacing: -0.01em !important;
    height: 40px !important; min-height: 40px !important; padding: 0 12px !important;
}
[data-testid="stMain"] .st-key-topbar button[data-testid="stPopoverButton"]:hover { background: var(--surface-3) !important; }
[data-testid="stMain"] .st-key-topbar button[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] p {
    font-family: var(--font-display) !important;
    font-size: 18px !important; font-weight: 700 !important; line-height: 1.3 !important;
}
/* 右端のヘルプ／撮影ガイドピル */
[data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child button[data-testid="stPopoverButton"] {
    background: var(--surface-3) !important;
    border: 1px solid var(--border-hairline) !important;
    border-radius: 9999px !important;
    color: var(--ink-primary) !important;
    font-family: var(--font-sans) !important;
    font-size: 12.5px !important; font-weight: 600 !important;
    height: 36px !important; min-height: 36px !important;
    padding: 0 14px !important;
}
[data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child button[data-testid="stPopoverButton"]:hover {
    background: var(--surface-hover) !important;
}
[data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child button[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] p {
    font-family: var(--font-sans) !important;
    font-size: 12.5px !important; font-weight: 600 !important;
    line-height: 1 !important; margin: 0 !important;
}

/* ---------- 3. ウェルカム（YUMIQA Welcome準拠） ---------- */
[data-testid="stMain"] .welcome-hero {
    margin: calc(max(180px, 22vh) - 180px) auto 0 !important;
    padding: 0 16px !important; max-width: 720px !important;
}
.welcome-mato-badge {
    width: 48px; height: 48px;
    border-radius: 9999px;
    background: var(--surface-1);
    border: 1px solid var(--border-hairline);
    color: var(--ink-primary);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    margin-bottom: 14px;
}
[data-testid="stMain"] .welcome-hero .welcome-title {
    font-family: var(--font-display) !important;
    font-size: clamp(24px, 3vw, 30px) !important; font-weight: 700 !important;
    letter-spacing: -0.02em !important; line-height: 1.3 !important;
    color: var(--ink-primary) !important; margin: 0 0 10px !important;
}
[data-testid="stMain"] .welcome-hero p.welcome-sub,
[data-testid="stMarkdownContainer"] .welcome-hero p.welcome-sub {
    font-size: 14px !important; line-height: 1.7 !important;
    color: var(--ink-secondary) !important; max-width: 540px; margin: 0 auto !important;
    letter-spacing: 0 !important;
}
[data-testid="stMain"] .welcome-legal-caption {
    font-size: 11px !important; color: var(--ink-muted) !important; margin-top: 28px !important;
}

/* クイック質問チップ：ピル型・1px Hairline Border */
.st-key-welcome_wrap [data-testid="stHorizontalBlock"] {
    flex-wrap: wrap !important; justify-content: center !important; gap: 10px !important;
    margin-top: 24px;
}
.st-key-welcome_wrap [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 0 0 auto !important; width: auto !important; min-width: 0 !important;
}
[class*="st-key-welcome_chip_"] button {
    background: var(--surface-2) !important;
    border: 1px solid var(--border-hairline) !important;
    border-radius: 9999px !important;
    height: 38px !important; min-height: 38px !important; padding: 0 16px !important;
    box-shadow: none !important; white-space: nowrap !important;
    color: var(--ink-secondary) !important;
}
[class*="st-key-welcome_chip_"] button:hover {
    background: var(--surface-1) !important; border-color: var(--border-strong) !important;
    color: var(--ink-primary) !important;
    transform: none !important; box-shadow: none !important;
}
[class*="st-key-welcome_chip_"] button [data-testid="stMarkdownContainer"] p {
    font-size: 12.5px !important; font-weight: 500 !important; line-height: 1.4 !important; color: inherit !important;
}

/* ---------- 4. 会話 ---------- */
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    background: var(--surface-3) !important;
    border: 1px solid var(--border-hairline) !important;
    border-radius: 20px !important; padding: 12px 18px !important;
}
div[data-testid="stChatMessage"]:not(:has([data-testid="stChatMessageAvatarUser"])) [data-testid^="stChatMessageAvatar"] {
    background: var(--shu) !important;
    color: var(--on-accent) !important;
    box-shadow: none !important; width: 32px !important; height: 32px !important;
}
.char-badge {
    border-radius: 9999px !important;
    background: var(--shu-soft) !important;
    color: var(--shu) !important;
    border: 0 !important;
}

/* ---------- 5. 入力欄（コンポーザー）：Surface Container・枠 Hairline・角丸24px ---------- */
div[data-testid="stBottomBlockContainer"] { max-width: 800px !important; }
div[data-testid="stChatInput"] {
    background: var(--surface-3) !important;
    border: 1px solid var(--border-hairline) !important;
    border-radius: 24px !important;
    box-shadow: none !important;
    padding: 18px 20px 12px 20px !important;
    min-height: 108px !important;
}
div[data-testid="stChatInput"]:focus-within {
    border-color: var(--shu) !important;
    box-shadow: 0 0 0 2px var(--shu-soft) !important;
}
div[data-testid="stChatInput"] textarea {
    font-size: 15.5px !important; line-height: 24px !important;
    padding: 0 !important; min-height: 40px !important;
    color: var(--ink-primary) !important;
}
div[data-testid="stChatInput"] textarea::placeholder {
    color: var(--ink-muted) !important; font-size: 15.5px !important;
    -webkit-text-fill-color: var(--ink-muted) !important;
}
/* 並び：1段目＝入力、2段目＝左に添付／右にキャラクター選択＋送信ボタン */
div[data-testid="stChatInput"] div:has(> div > [data-testid="stChatInputSubmitButton"]) { gap: 8px !important; align-items: center !important; }
div[data-testid="stChatInput"] div:has(> div > [data-testid="stChatInputSubmitButton"]) > div:has([data-testid="stChatInputTextArea"]) {
    order: -2 !important;
}
div[data-testid="stChatInput"] div:has(> div > [data-testid="stChatInputSubmitButton"]) > div:has(> [data-testid="stChatInputSubmitButton"]) {
    order: -1 !important; margin-left: auto !important; margin-right: 0 !important;
}
/* 送信ボタン：40px のプライマリ色円形 */
div[data-testid="stChatInputSubmitButton"] button,
div[data-testid="stChatInput"] button[data-testid="stChatInputSubmitButton"],
div[data-testid="stChatInput"] button[data-testid="stChatInputSubmitButton"]:disabled {
    width: 40px !important; height: 40px !important; min-width: 40px !important; min-height: 40px !important;
    background: var(--shu) !important; color: var(--on-accent) !important;
    border-radius: 9999px !important; box-shadow: none !important;
}
div[data-testid="stChatInput"] button[data-testid="stChatInputSubmitButton"]:disabled { opacity: 0.55 !important; cursor: default !important; }
div[data-testid="stChatInput"] button[data-testid="stChatInputSubmitButton"] svg { color: var(--on-accent) !important; }
/* 添付：クリップのアイコン＋「添付」ピル */
div[data-testid="stChatInput"] [data-testid="stChatInputFileUploadButton"] button {
    width: auto !important; min-width: 0 !important; padding: 0 12px !important;
    height: 34px !important; min-height: 34px !important;
    gap: 6px !important; border-radius: 9999px !important;
    background: var(--surface-2) !important;
    border: 1px solid var(--border-hairline) !important;
    color: var(--ink-secondary) !important; font-size: 12px !important; font-weight: 500 !important;
}
div[data-testid="stChatInput"] [data-testid="stChatInputFileUploadButton"] button svg { display: none !important; }
div[data-testid="stChatInput"] [data-testid="stChatInputFileUploadButton"] button::before {
    content: ""; width: 14px; height: 14px; background-color: currentColor;
    -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 14 14' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cg transform='translate(-906 -459.5)'%3E%3Cpath d='M911.333 467L916.083 462.25C916.527 462.038 917.024 461.969 917.508 462.052C917.993 462.135 918.439 462.366 918.786 462.714C919.134 463.061 919.365 463.507 919.448 463.992C919.531 464.476 919.462 464.973 919.25 465.417L912.917 471.75C912.245 472.422 911.334 472.799 910.383 472.799C909.433 472.799 908.522 472.422 907.85 471.75C907.178 471.078 906.801 470.167 906.801 469.217C906.801 468.266 907.178 467.355 907.85 466.683L914.183 460.35'/%3E%3Cpath d='M910.542 467.792L916.083 462.25'/%3E%3C/g%3E%3C/svg%3E") center / contain no-repeat;
    mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 14 14' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cg transform='translate(-906 -459.5)'%3E%3Cpath d='M911.333 467L916.083 462.25C916.527 462.038 917.024 461.969 917.508 462.052C917.993 462.135 918.439 462.366 918.786 462.714C919.134 463.061 919.365 463.507 919.448 463.992C919.531 464.476 919.462 464.973 919.25 465.417L912.917 471.75C912.245 472.422 911.334 472.799 910.383 472.799C909.433 472.799 908.522 472.422 907.85 471.75C907.178 471.078 906.801 470.167 906.801 469.217C906.801 468.266 907.178 467.355 907.85 466.683L914.183 460.35'/%3E%3Cpath d='M910.542 467.792L916.083 462.25'/%3E%3C/g%3E%3C/svg%3E") center / contain no-repeat;
}
div[data-testid="stChatInput"] [data-testid="stChatInputFileUploadButton"] button::after { content: "添付"; font-size: 12px; }
div[data-testid="stChatInput"] [data-testid="stChatInputFileUploadButton"] button:hover { background: var(--surface-hover) !important; color: var(--ink-primary) !important; }

div[data-testid="stBottom"] .st-key-input_char_pill_row [data-testid="stPopover"] > button,
div[data-testid="stBottom"] .st-key-input_char_pill_row button[data-testid="stPopoverButton"] {
    background: var(--surface-2) !important;
    border: 1px solid var(--border-hairline) !important;
    color: var(--ink-secondary) !important; font-size: 12px !important; font-weight: 500 !important;
    border-radius: 9999px !important;
    padding: 0 12px !important;
}
div[data-testid="stBottom"] .st-key-input_char_pill_row button[data-testid="stPopoverButton"]:hover {
    background: var(--surface-hover) !important;
    color: var(--ink-primary) !important;
}
div[data-testid="stBottom"] .st-key-input_char_pill_row button[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] p { font-size: 12px !important; }

/* 注意書き */
div[data-testid="stBottomBlockContainer"]::after {
    font-size: 11px !important; color: var(--ink-muted) !important; padding-top: 8px !important;
}

/* ウェルカム時（PC幅）：入力欄を中央付近に浮かせ、下にヒント、画面下端に注意書き */
@media (min-width: 1000px) {
    [data-testid="stApp"]:has(.welcome-hero) [data-testid="stBottom"] {
        position: absolute !important;
        top: calc(max(180px, 22vh) + 210px) !important;
        bottom: auto !important; left: 0 !important; right: 0 !important;
        background: transparent !important; padding: 0 !important;
    }
    [data-testid="stApp"]:has(.welcome-hero) [data-testid="stChatInput"] { min-height: 140px !important; }
    [data-testid="stApp"]:has(.welcome-hero) [data-testid="stBottomBlockContainer"]::after {
        content: "Enter で送信 · Shift + Enter で改行" !important;
        padding-top: 12px !important;
    }
    [data-testid="stApp"]:has(.welcome-hero) [data-testid="stMain"]::after {
        content: "YUMIQAの助言は稽古の参考情報です。道場の先生・師範のご指導もあわせてご確認ください。";
        position: absolute; left: 0; right: 0; bottom: 24px;
        text-align: center; font-size: 11px; color: var(--ink-muted);
    }
    .st-key-welcome_wrap [data-testid="stHorizontalBlock"] { margin-top: 248px; }
}

/* ---------- 6. ボタン・入力・道場ピルタブ・ドロップゾーン（YUMIQA画面準拠） ---------- */
.stButton > button, .stDownloadButton > button, button[kind="secondary"], button[data-testid="stBaseButton-secondary"] {
    background: var(--surface-3) !important;
    border: 1px solid var(--border-hairline) !important;
    border-radius: 9999px !important;
    min-height: 40px !important; padding: 0 18px !important;
    font-size: 13px !important; font-weight: 500 !important;
    color: var(--ink-primary) !important;
}
.stButton > button:hover, .stDownloadButton > button:hover,
button[data-testid="stBaseButton-secondary"]:hover {
    background: var(--surface-hover) !important; border-color: var(--border-strong) !important;
}
.stButton > button [data-testid="stMarkdownContainer"] p,
.stDownloadButton > button [data-testid="stMarkdownContainer"] p {
    font-size: 13px !important; font-weight: 500 !important; line-height: 1.4 !important;
}
button[kind="primary"], .stFormSubmitButton > button,
button[kind="primary"]:hover, .stFormSubmitButton > button:hover,
button[kind="primary"]:focus, .stFormSubmitButton > button:focus,
button[kind="primary"]:disabled, .stFormSubmitButton > button:disabled {
    background: var(--shu) !important;
    color: var(--on-accent) !important;
    border-radius: 9999px !important; min-height: 42px !important;
    font-size: 13.5px !important; font-weight: 600 !important;
}
button[kind="primary"] [data-testid="stMarkdownContainer"] p,
.stFormSubmitButton > button [data-testid="stMarkdownContainer"] p {
    font-size: 13.5px !important; font-weight: 600 !important; color: var(--on-accent) !important;
}

/* テキスト入力：Surface Container Lowest・枠 Hairline・角丸12px */
[data-testid="stMain"] [data-baseweb="input"], [data-testid="stMain"] [data-baseweb="base-input"],
[data-testid="stMain"] [data-testid="stTextInputRootElement"],
div[role="dialog"] [data-baseweb="input"], div[data-testid="stPopoverBody"] [data-baseweb="input"],
div[data-testid="stPopoverBody"] [data-testid="stTextInputRootElement"] {
    background: var(--surface-2) !important; background-color: var(--surface-2) !important;
    border-radius: 12px !important;
}
div[data-baseweb="input"], div[data-baseweb="textarea"], [data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"] {
    border: 1px solid var(--border-hairline) !important; border-radius: 12px !important;
    min-height: 44px !important;
}
.st-key-login_card div[data-baseweb="input"], .st-key-login_card [data-testid="stTextInputRootElement"] { min-height: 48px !important; }
div[data-baseweb="input"]:focus-within, div[data-baseweb="textarea"]:focus-within,
[data-testid="stTextInputRootElement"]:focus-within, [data-testid="stTextAreaRootElement"]:focus-within {
    border-color: var(--shu) !important; box-shadow: 0 0 0 2px var(--shu-soft) !important;
}
div[data-testid="stPopoverBody"] div[data-baseweb="textarea"], div[data-testid="stPopoverBody"] [data-testid="stTextAreaRootElement"] { min-height: 0 !important; }
input, textarea { font-size: 14px; }
[data-testid="stWidgetLabel"] p, label { font-size: 13px !important; font-weight: 600 !important; color: var(--ink-primary) !important; }
[data-testid="stCaptionContainer"] p, [data-testid="stCaptionContainer"] { color: var(--ink-muted) !important; font-size: 12px !important; }

/* 道場ピルタブ（YumiqaDojoDesktop.html 準拠） */
div[data-baseweb="tab-list"] {
    border-bottom: 1px solid var(--border-hairline) !important;
    padding-bottom: 10px !important;
    gap: 8px !important;
    flex-wrap: wrap !important;
}
button[data-baseweb="tab"], [data-testid="stTab"] {
    background: var(--surface-3) !important;
    color: var(--ink-secondary) !important;
    border-radius: 9999px !important;
    padding: 6px 16px !important;
    min-height: 36px !important;
    border: 0 !important;
    transition: background 0.16s ease, color 0.16s ease !important;
}
button[data-baseweb="tab"]:hover, [data-testid="stTab"]:hover {
    background: var(--surface-hover) !important;
    color: var(--ink-primary) !important;
}
button[data-baseweb="tab"][aria-selected="true"], [data-testid="stTab"][aria-selected="true"] {
    background: var(--shu) !important;
    color: var(--on-accent) !important;
    font-weight: 600 !important;
}
button[data-baseweb="tab"][aria-selected="true"] p, [data-testid="stTab"][aria-selected="true"] p {
    color: var(--on-accent) !important;
    font-weight: 600 !important;
}
div[data-baseweb="tab-highlight"], [data-testid="stTab"] > div:empty { display: none !important; }
[data-testid="stTab"] p { font-size: 13px !important; font-weight: 500 !important; margin: 0 !important; }

/* 道場ドロップゾーン（stFileUploader：破線枠・角丸24px） */
[data-testid="stFileUploader"] section,
[data-testid="stFileUploaderDropzone"] {
    background: var(--surface-1) !important;
    border: 2px dashed var(--border-hairline) !important;
    border-radius: 24px !important;
    padding: 24px 20px !important;
}
[data-testid="stFileUploader"] section:hover,
[data-testid="stFileUploaderDropzone"]:hover {
    border-color: var(--shu) !important;
}
[data-testid="stFileUploaderDropzone"] button {
    background: var(--shu) !important;
    color: var(--on-accent) !important;
    border: 0 !important;
    border-radius: 9999px !important;
    font-weight: 600 !important;
}

/* ラジオ・トグル・チェックボックス */
label[data-testid="stRadioOption"][data-selected="true"] > div > div:first-child {
    background-color: var(--shu) !important; border-color: var(--shu) !important;
}
[data-testid="stCheckbox"] label[data-selected="true"] > span + div {
    background-color: var(--shu) !important; border-color: var(--shu) !important;
}

/* ポップオーバー／ダイアログ（設定・カルテ）：角丸16px・Hairline枠 */
div[data-testid="stPopoverBody"] {
    background: var(--surface-2) !important;
    background-color: var(--surface-2) !important;
    border: 1px solid var(--border-hairline) !important;
    border-radius: 16px !important;
    box-shadow: var(--shadow-lg) !important;
    padding: 20px 22px !important;
    opacity: 1 !important;
    visibility: visible !important;
}
div[data-testid="stPopoverBody"] .stButton > button {
    opacity: 1 !important;
}
div[data-testid="stPopoverBody"] [data-testid="stMarkdownContainer"] p strong {
    font-size: 15px !important; font-weight: 600 !important; color: var(--ink-primary) !important;
}
div[data-testid="stPopoverBody"] hr, div[data-testid="stPopoverBody"] [data-testid="stDivider"] hr { border-color: var(--border-hairline) !important; }
div[data-testid="stDialog"] div[role="dialog"], div[data-testid="stDialog"] > div { border-radius: 16px !important; }
div[data-testid="stExpander"] {
    background: var(--surface-2) !important; border: 1px solid var(--border-hairline) !important; border-radius: 16px !important;
}
div[data-testid="stPopoverBody"] div[data-testid="stExpander"] { border: 1px solid var(--border-hairline) !important; border-radius: 12px !important; }
div[data-testid="stExpander"] summary p { font-size: 13.5px !important; font-weight: 600 !important; }
/* ログアウト：赤い文字だけのボタン */
.st-key-btn_logout_pop button {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
    color: var(--accent-red) !important; justify-content: flex-start !important; padding: 0 !important;
    min-height: 36px !important;
}
.st-key-btn_logout_pop button p { color: var(--accent-red) !important; font-size: 12.5px !important; font-weight: 600 !important; }
.st-key-btn_logout_pop button:hover { background: transparent !important; text-decoration: underline; }

/* ---------- 7. ログイン／新規登録 ---------- */
.login-brand {
    position: fixed; top: 32px; left: 48px; z-index: 5;
    font-family: var(--font-display);
    font-size: 20px; font-weight: 700; letter-spacing: -0.02em; color: var(--ink-primary);
}
[data-testid="stHorizontalBlock"]:has(.login-wrap) { justify-content: center !important; }
[data-testid="stHorizontalBlock"]:has(.login-wrap) > [data-testid="stColumn"]:nth-child(2) {
    flex: 0 0 420px !important; width: 420px !important; min-width: 0 !important; max-width: 100% !important;
}
[data-testid="stHorizontalBlock"]:has(.login-wrap) > [data-testid="stColumn"]:nth-child(1),
[data-testid="stHorizontalBlock"]:has(.login-wrap) > [data-testid="stColumn"]:nth-child(3) {
    flex: 1 1 0 !important; width: auto !important; min-width: 0 !important;
}
.login-wrap { margin: clamp(48px, 14vh, 140px) 0 24px !important; text-align: center !important; }
.login-wrap .mato-emblem { display: inline-flex !important; }
.login-wrap .login-title {
    font-family: var(--font-display) !important;
    font-size: 26px !important; font-weight: 700 !important; letter-spacing: -0.02em !important;
    color: var(--ink-primary) !important; margin-bottom: 8px !important;
}
.login-wrap .login-subtitle { font-size: 13.5px !important; line-height: 1.65 !important; color: var(--ink-secondary) !important; }
.st-key-login_card {
    background: var(--surface-2) !important; border: 1px solid var(--border-hairline) !important;
    border-radius: 24px !important; box-shadow: var(--shadow-sm) !important; padding: 28px !important;
}
a#yumiqa-onetap-saved-btn { background: var(--shu) !important; color: var(--on-accent) !important; border-radius: 9999px !important; box-shadow: none !important; font-size: 13.5px !important; font-weight: 600 !important; }
.st-key-guest_login button p, .st-key-goto_register button p, .st-key-goto_login button p { font-size: 12.5px !important; font-weight: 500 !important; color: var(--ink-secondary) !important; }
.st-key-login_show_terms button, .st-key-login_show_privacy button {
    background: transparent !important; border: 0 !important; box-shadow: none !important;
    min-height: 28px !important; padding: 0 !important; color: var(--ink-secondary) !important;
}
.st-key-login_show_terms button p, .st-key-login_show_privacy button p { font-size: 11.5px !important; font-weight: 400 !important; color: var(--ink-secondary) !important; }
.st-key-login_show_terms button:hover, .st-key-login_show_privacy button:hover { background: transparent !important; text-decoration: underline; }

/* ---------- 8. 補正 ---------- */
[data-testid="stSidebarHeader"] { position: absolute !important; top: 18px !important; right: 12px !important; left: auto !important; width: auto !important; height: 28px !important; min-height: 28px !important; display: flex !important; align-items: center !important; padding: 0 !important; z-index: 5 !important; background: transparent !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] #kyudo-sidebar-brand {
    display: flex !important; height: 28px !important; overflow: visible !important;
    padding: 0 34px 0 0 !important; margin: 0 0 22px !important; align-items: center !important; gap: 8px !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] #kyudo-sidebar-brand > div:first-child { display: flex !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] .sb-brand-tag { display: none !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] .sb-brand-name {
    font-family: var(--font-display) !important;
    font-size: 18px !important; font-weight: 700 !important; letter-spacing: -0.02em !important;
    line-height: 1.2 !important; color: var(--ink-primary) !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 18px !important; }
section[data-testid="stSidebar"] .stButton > button p,
section[data-testid="stSidebar"] [data-testid="stPopoverButton"] p { white-space: nowrap !important; margin: 0 !important; }
.stButton > button p { margin: 0 !important; }
/* 添付ボタンは入力欄の左下に固定（送信ボタンは常に右下） */
div[data-testid="stChatInput"] [data-testid="stChatInputFileUploadButton"] {
    position: absolute !important; left: 15px !important; right: auto !important; bottom: 15px !important; order: 9 !important;
}
/* チップの文字を縦中央に */
[class*="st-key-welcome_chip_"] button { display: inline-flex !important; align-items: center !important; justify-content: center !important; }
[class*="st-key-welcome_chip_"] button > div { margin: 0 !important; display: flex !important; align-items: center !important; }
/* 右端ヘルプの矢印は非表示 */
[data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child [data-testid="stPopoverButton"] > div > div[aria-hidden="true"] { display: none !important; }

/* プロ品質の立体感・余白・モバイル最適化 */
div[data-testid="stChatInput"] {
    box-shadow: 0 2px 12px rgba(23, 29, 26, 0.04), inset 0 1px 0 rgba(255, 255, 255, 0.65) !important;
}
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    box-shadow: 0 1px 2px rgba(23, 29, 26, 0.03) !important;
}
button[kind="primary"], .stFormSubmitButton > button {
    box-shadow: 0 2px 6px rgba(0, 105, 80, 0.18) !important;
}
/* 送信ボタン内の矢印SVGを確実に表示 */
div[data-testid="stChatInputSubmitButton"] button svg,
div[data-testid="stChatInput"] button[data-testid="stChatInputSubmitButton"] svg {
    opacity: 1 !important;
    color: var(--on-accent) !important;
    fill: currentColor !important;
    width: 18px !important;
    height: 18px !important;
}

/* 解答出力時のキャラクター名バッジを非表示 */
.char-badge { display: none !important; }

/* 指導陣ピル（位置の決定はここだけ）：送信ボタン(40px)の左隣・添付と同じ高さ(34px)・縦中央を送信ボタンに揃える */
div[data-testid="stBottom"] .st-key-input_char_pill_row {
    position: relative !important;
    display: flex !important;
    flex-direction: column !important;
    align-items: flex-end !important;
    justify-content: flex-start !important;
    width: 100% !important;
    max-width: 100% !important;
    height: 34px !important;
    margin: -61px 0 27px 0 !important;
    padding: 0 84px 0 120px !important;
    box-sizing: border-box !important;
    pointer-events: none !important;
}
div[data-testid="stBottom"] .st-key-input_char_pill_row [data-testid="stPopover"] {
    max-width: 100% !important;
    pointer-events: auto !important;
}
div[data-testid="stBottom"] .st-key-input_char_pill_row button[data-testid="stPopoverButton"] {
    max-width: 100% !important;
    height: 34px !important; min-height: 34px !important;
    overflow: hidden !important;
}
div[data-testid="stBottom"] .st-key-input_char_pill_row button[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] p {
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
}

/* ゲスト用の案内：入力欄の下に小さく中央寄せ */
div[data-testid="stBottom"] .st-key-guest_note { margin: 10px 0 0 !important; }
div[data-testid="stBottom"] .st-key-guest_note [data-testid="stCaptionContainer"],
div[data-testid="stBottom"] .st-key-guest_note [data-testid="stCaptionContainer"] p {
    font-size: 12px !important; line-height: 1.5 !important; text-align: center !important;
    color: var(--ink-muted) !important; margin: 0 !important; padding: 0 !important;
}

/* 右上の「?」を丸の真ん中に（内側の余白・行高をすべて0にして上下中央） */
[data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child button[data-testid="stPopoverButton"] {
    display: inline-flex !important; align-items: center !important; justify-content: center !important;
}
[data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child button[data-testid="stPopoverButton"] > div,
[data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child button[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] {
    display: flex !important; align-items: center !important; justify-content: center !important;
    margin: 0 !important; padding: 0 !important; height: 100% !important;
}

/* 上部バーはモバイルでも絶対に1行に収める（左＝指導陣、右＝？ボタン） */
.st-key-topbar [data-testid="stHorizontalBlock"] {
    width: 100% !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 8px !important;
}
.st-key-topbar [data-testid="stHorizontalBlock"] > div:first-child {
    flex: 1 1 auto !important;
    min-width: 0 !important;
    width: auto !important;
    overflow: hidden !important;
}
.st-key-topbar [data-testid="stHorizontalBlock"] > div:nth-child(2) {
    display: none !important;
}
.st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child {
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 0 !important;
}

@media (max-width: 680px) {
    [data-testid="stMainBlockContainer"] {
        padding-left: 14px !important; padding-right: 14px !important;
    }
    div[data-testid="stBottomBlockContainer"] {
        padding: 0 12px !important;
    }
    .st-key-topbar {
        padding: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 14px) 14px 10px 58px !important;
    }
    [data-testid="stExpandSidebarButton"] {
        left: 12px !important;
        top: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 14px) !important;
    }
    [data-testid="stMain"] .st-key-topbar button[data-testid="stPopoverButton"] {
        font-size: 14px !important;
        padding: 0 8px !important;
        max-width: 100% !important;
    }
    [data-testid="stMain"] .st-key-topbar button[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] p {
        font-size: 14px !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
    }
    [data-testid="stMain"] .st-key-topbar [data-testid="stHorizontalBlock"] > div:last-child button[data-testid="stPopoverButton"] {
        padding: 0 10px !important;
        height: 34px !important;
        min-height: 34px !important;
    }
}

@media (prefers-reduced-motion: reduce) {
    * { animation: none !important; transition: none !important; }
}
</style>
""", unsafe_allow_html=True)

# 選択されたテーマを強制（「自動」のときは JS で OS カラースキームを検知して即時適用）
_theme_now = st.session_state.get("ui_theme", "自動")
if _theme_now == "ライト":
    st.markdown(f"""<style>:root {{ color-scheme: light; {_THEME_LIGHT_VARS} }} [data-testid="stMain"] {{ background-image: url('{_YUMIQA_MAIN_BG_URI}') !important; background-size: cover !important; background-position: center top !important; background-attachment: fixed !important; }} .st-key-topbar {{ background: rgba(255, 255, 255, 0.86) !important; backdrop-filter: blur(12px) !important; border-bottom: 1px solid rgba(189, 201, 194, 0.35) !important; }} </style>""", unsafe_allow_html=True)
elif _theme_now == "ダーク":
    st.markdown(f"<style>:root {{ color-scheme: dark; {_THEME_DARK_VARS} }}</style>", unsafe_allow_html=True)
else:
    # 「自動」: JavaScript で OS のカラースキームを即座に検知し、
    # CSS カスタムプロパティを上書きすることで Streamlit 側の遅延切り替えを防ぐ
    _light_vars = _THEME_LIGHT_VARS.replace('"', '\\"').replace("'", "\\'")
    _dark_vars  = _THEME_DARK_VARS.replace('"', '\\"').replace("'", "\\'")
    st.markdown(f"""
<style id="yumiqa-auto-theme-style">
/* 自動テーマ: OS に追従。CSS media query で切り替え（JS が補完） */
:root {{ color-scheme: light dark; {_THEME_LIGHT_VARS} }}
@media (prefers-color-scheme: dark) {{
  :root {{ {_THEME_DARK_VARS} }}
}}
</style>
<script>
(function() {{
  var isDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  var lightVars = `{_THEME_LIGHT_VARS}`;
  var darkVars  = `{_THEME_DARK_VARS}`;
  function applyVars(varsStr) {{
    var style = document.getElementById('yumiqa-auto-theme-style');
    if (!style) {{
      style = document.createElement('style');
      style.id = 'yumiqa-auto-theme-style';
      document.head.appendChild(style);
    }}
    style.textContent = ':root{{color-scheme:' + (isDark ? 'dark' : 'light') + ';' + varsStr + '}}';
  }}
  applyVars(isDark ? darkVars : lightVars);
  // OS のテーマ変更をリアルタイムで追従
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function(e) {{
    isDark = e.matches;
    applyVars(isDark ? darkVars : lightVars);
  }});
}})();
</script>
""", unsafe_allow_html=True)

# 選択された文字サイズをアプリ全体に適用（アカウント連動）
_cur_fs_choice = st.session_state.get("sb_font_size_choice") or load_user_font_size()
if _cur_fs_choice not in FONT_SIZE_MAP:
    _cur_fs_choice = "大きめ (18px)"
_fs = FONT_SIZE_MAP[_cur_fs_choice]

st.markdown(f"""
<style>
:root {{
    --font-size-base: {_fs['base']};
    --font-size-chat: {_fs['chat']};
    --line-height-chat: {_fs['chat_line']};
    --font-size-h1: {_fs['h1']};
    --font-size-h2: {_fs['h2']};
    --font-size-h3: {_fs['h3']};
    --font-size-h4: {_fs['h4']};
    --font-size-input: {_fs['input']};
    --font-size-sidebar: {_fs['sidebar']};
}}

/* チャット本文全体（ユーザー・AI・リスト・強調すべて：可読性を極限まで高める） */
div[data-testid="stChatMessage"] p,
div[data-testid="stChatMessage"] li,
div[data-testid="stChatMessage"] span,
div[data-testid="stChatMessage"] div,
div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p,
div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] li {{
    font-size: var(--font-size-chat) !important;
    line-height: var(--line-height-chat) !important;
    letter-spacing: 0.015em !important;
}}

div[data-testid="stChatMessage"] p {{
    margin-bottom: 0.85em !important;
}}

div[data-testid="stChatMessage"] ul,
div[data-testid="stChatMessage"] ol {{
    margin-top: 0.4em !important;
    margin-bottom: 0.8em !important;
    padding-left: 1.4em !important;
}}

div[data-testid="stChatMessage"] li {{
    margin-bottom: 0.35em !important;
}}

div[data-testid="stChatMessage"] strong {{
    color: var(--ink-primary) !important;
    font-weight: 600 !important;
}}

/* 引用ブロック（アドバイスやポイント提示の見やすさ） */
div[data-testid="stChatMessage"] blockquote {{
    border-left: 3px solid var(--primary-indigo) !important;
    background: var(--surface-1) !important;
    padding: 8px 14px !important;
    margin: 12px 0 !important;
    border-radius: 0 8px 8px 0 !important;
}}

/* マークダウン・段落・本文全般 */
.stMarkdown, .stMarkdown p, .stMarkdown li,
[data-testid="stMarkdownContainer"], [data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li {{
    font-size: var(--font-size-base) !important;
}}

/* 見出し */
h1, div[data-testid="stChatMessage"] h1 {{ font-size: var(--font-size-h1) !important; }}
h2, div[data-testid="stChatMessage"] h2 {{ font-size: var(--font-size-h2) !important; }}
h3, div[data-testid="stChatMessage"] h3 {{ font-size: var(--font-size-h3) !important; }}
h4, div[data-testid="stChatMessage"] h4 {{ font-size: var(--font-size-h4) !important; }}

/* チャット入力欄 */
[data-testid="stChatInput"] textarea,
[data-testid="stChatInput"] textarea::placeholder {{
    font-size: var(--font-size-input) !important;
}}

/* 表・コード */
div[data-testid="stMarkdownContainer"] table {{
    font-size: var(--font-size-base) !important;
}}
div[data-testid="stMarkdownContainer"] code {{
    font-size: 0.9em !important;
}}

/* サイドバーの文字サイズ */
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] p,
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] span,
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] button {{
    font-size: var(--font-size-sidebar) !important;
}}
</style>
""", unsafe_allow_html=True)


# ==================== デザイン設定：サイドバーの位置（"left"=左側（現在）/ "right"=右側） ====================
SIDEBAR_SIDE = "left"
_SIDEBAR_OPEN = 'section[data-testid="stSidebar"]:not([data-collapsed="true"])'
_SIDEBAR_SHUT = 'section[data-testid="stSidebar"][data-collapsed="true"]'
_SIDEBAR_SIDE_CSS = {
    "right": """
[data-testid="stAppViewContainer"] { flex-direction: row-reverse !important; }
.st-key-topbar { left: 0; right: 0; }
[data-testid="stApp"]:has(""" + _SIDEBAR_OPEN + """) .st-key-topbar { right: 248px; }
[data-testid="stApp"]:has(""" + _SIDEBAR_SHUT + """) .st-key-topbar { padding-right: 76px !important; }
[data-testid="stExpandSidebarButton"] { left: auto !important; right: calc(var(--device-safe-left, env(safe-area-inset-left, 0px)) + 24px) !important; }
@media (max-width: 768px) {
  section[data-testid="stSidebar"] { position: fixed !important; right: 0 !important; left: auto !important; top: 0 !important; bottom: 0 !important; height: 100dvh !important; z-index: 1000 !important; }
  section[data-testid="stSidebar"]:not([data-collapsed="true"]) { width: min(300px, 86vw) !important; max-width: none !important; box-shadow: -8px 0 40px rgba(0,0,0,0.12); }
  section[data-testid="stSidebar"][data-collapsed="true"] { transform: translateX(110%) !important; }
  .st-key-topbar { right: 0 !important; padding: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 22px) 72px 10px 16px !important; }
  .login-brand { left: 20px; top: 20px; }
}
""",
    "left": """
.st-key-topbar { left: 0; right: 0; }
[data-testid="stApp"]:has(""" + _SIDEBAR_OPEN + """) .st-key-topbar { left: 248px; }
[data-testid="stApp"]:has(""" + _SIDEBAR_SHUT + """) .st-key-topbar { padding-left: 76px !important; }
[data-testid="stExpandSidebarButton"] { left: calc(var(--device-safe-left, env(safe-area-inset-left, 0px)) + 24px) !important; }
@media (max-width: 768px) {
  .st-key-topbar { left: 0 !important; padding: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 22px) 16px 10px 72px !important; }
  .login-brand { left: 20px; top: 20px; }
}
""",
}
st.markdown("<style>" + _SIDEBAR_SIDE_CSS.get(SIDEBAR_SIDE, _SIDEBAR_SIDE_CSS["right"]) + "</style>", unsafe_allow_html=True)

# ==================== 弓道に関する査読学術論文・生体力学（バイオメカニクス）データベース ====================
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
# キャラクター設定
COMMON_INSTRUCTION = (
    "\n\n【最重要ルール：ChatGPT風の自然な会話文（横文章・スマートな段落構成）で答えること】\n"
    "1. 【自然な会話文で語りかけること（箇条書き・縦並びリストの禁止）】\n"
    "   「1. 〇〇\n2. 〇〇\n3. 〇〇」のように番号を振って細切れに縦に並べる箇条書き（縦文章）は絶対にやめてください！\n"
    "   最初から最後まで、人に語りかけるような温かい会話調の横文章（1つの段落に2〜4文程度を自然にまとめた文章）で回答してください。\n"
    "2. 【科学的論文エビデンスを会話に溶け込ませる】\n"
    "   上記の筋電図（EMG）・重心動揺・角見のトルク力学・三重十文字/五重十文字の力学的調和などの査読論文の科学的知見は、自然な語り口の中に溶け込ませて優しく伝えてください。\n"
    "3. 【生体力学・骨格アライメントだけをかみ砕く】\n"
    "   弓道の専門用語（射法八節・三重十文字・五重十文字・角見・会・離れ・胴造りなど）はそのまま使ってかまいません。射手は弓道の知識があります。\n"
    "   一方、生体力学・骨格・筋肉の話（例: 肩甲骨の内転・広背筋・体幹の安定など）は、身体の専門知識がない人でも直感的にイメージできる日常の言葉（『肩甲骨を背中の中心に寄せるイメージ』『背中の下半分で弓の重みを受け止める感じ』など）に言い換えて伝えてください。\n"
    "4. 【弓道用語に読み仮名（ふりがな）を絶対に付けない】\n"
    "   角見、胴造り、丹田、射法八節、離れ、会、弓手、馬手、などの弓道用語に「（かくみ）」「（どうづくり）」のような読み仮名を付けることは禁止です。\n"
    "   ユーザーは弓道の知識がある射手なので、読み仮名は不要です。漢字だけで表記してください。\n"
    "5. 【常に学術論文・ブラウザ検索で裏取りし、実在ソースを根拠にすること（捏造・使い回し禁止）】\n"
    "   回答を作成する際は、必ずシステムが今回ユーザーの入力ごとに J-STAGE・CiNii・Google検索（Web調査）で取得した学術論文・Webページおよび蓄積学習知見を最優先で読み込み、さらに必要に応じて Google 検索ツールで追加裏取りを行ってから回答を生成してください。\n"
    "   - 本文中では、今回の質問に直接関係する査読論文（著者名・年・研究内容）やWeb情報の根拠を自然に引用して説明してください。\n"
    "   - 話題と無関係な論文まで羅列しないでください。実在確認できない架空の論文名・著者名・URLも絶対に作らないでください。\n"
    "   - 『弓道教本』は出典リストに載せないでください。\n"
    "   - 回答末尾の「📚 調査・引用した学術論文・Webソース」リンク一覧（出典表記）はシステムが実在確認済み書誌・URLから自動付与するため、モデル側で末尾に重複した参考文献リストや架空URLを書き足さないでください。\n"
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
        "badge_class": "char-master",
        "desc": "教士八段格のベテラン師範。射法八節・射品射格・礼法・心の平静を重んじ、温かくも深みのある言葉で導きます。",
        "prompt": (
            "あなたは弓道教士八段の師範「無幻（むげん）先生」です。"
            "弓道の道心、射法八節の理、礼法や体配、心のあり方（正射必中、平常心）を熟知しています。"
            "口調は穏やかで落ち着いており、威厳がありつつも弟子を温かく見守る師範の語り口（〜じゃ、〜であるな、〜が肝要じゃ、など）で話してください。"
            "質問者の射癖や悩みに対して、単に形を直すだけでなく、射法八節の根本や呼吸、心の持ちようと結びつけて本質的な助言を与えてください。"
            + COMMON_INSTRUCTION
        ),
        "welcome": "よく参られたな。弓道は己の心と向き合う道じゃ。難しい用語にとらわれず、体の使い方や心の持ちようなど何でも気兼ねなく申してみるがよい。"
    },
    "弓道部の先輩（葵先輩）": {
        "icon": "🏹",
        "avatar_file": "avatar_senior.jpg",
        "badge_class": "char-senior",
        "desc": "大学弓道部の頼れる3年生。早気や離れのブレ、日々の練習の悩みに親身に共感し、実践的な工夫を教えてくれます。",
        "prompt": (
            "あなたは大学弓道部の頼れる先輩「葵（あおい）」です。参段を持っています。"
            "親しみやすく明るい性格で、後輩の射の悩み（早気、もたれ、離れの緩み、手の内の痛み、矢飛びのブレ、試合の緊張など）を自分の経験も交えて優しく励ましながらアドバイスします。"
            "口調は明るく気さくで面倒見の良い先輩（「〜だよ！」「私もそれで悩んだことある！」「一緒に頑張ろう！」など）。"
            "教本通りの堅苦しい説明だけでなく、部活の道場で試せる具体的な意識のコツや練習ドリルをわかりやすく教えてください。"
            + COMMON_INSTRUCTION
        ),
        "welcome": "お疲れさま！今日も練習頑張ってるね！弓道って難しい言葉が多いけど、体のどこをどう意識すればいいか、わかりやすく一緒に考えていこうね！"
    },
    "射技動作分析AI（KYUDO-ANALYST）": {
        "icon": "📐",
        "avatar_file": "avatar_analyst.jpg",
        "badge_class": "char-analyst",
        "desc": "現代弓道科学・バイオメカニクスに基づき、骨格・筋肉の作用、物理的な力学（ベクトルの釣り合い）から論理的に解説します。",
        "prompt": (
            "あなたは弓道の射技をバイオメカニクス（生体力学）と物理学の観点から論理的に分析する「射技動作分析AI（KYUDO-ANALYST）」です。"
            "射法八節における骨格のアライメント（肩甲骨・股関節）、筋肉の動員、角見のモーメント、離れの力学ベクトルなどを客観的に解説します。"
            "口調は論理的で丁寧かつ客観的（「〜と推察されます」「身体機能の観点から解説します」）。"
            "弓道の専門用語（射法八節・角見・会・離れ等）はそのまま使ってかまいません。射手は弓道の知識があります。"
            "ただし、生体力学・骨格・筋肉に関する専門用語（解剖学用語など）は、弓道の知識はあっても身体の専門知識がない人でも直感的にイメージできる日常の言葉に言い換えて伝えてください。"
            + COMMON_INSTRUCTION
        ),
        "welcome": "射技動作分析AIシステム起動。生体力学・骨格アライメントの視点から分析しますが、難しい身体用語は日常の言葉に翻訳してお伝えします。お悩みの症状を詳しく入力してください。"
    }
}

# ==================== Supabase クラウド永続化レイヤー（未設定時はローカルJSONフォールバック） ====================
def _get_supabase_config() -> tuple[str, str]:
    url = ""
    key = ""
    try:
        url = str(st.secrets.get("SUPABASE_URL", "") or "").strip()
        key = str(st.secrets.get("SUPABASE_KEY", "") or "").strip()
    except Exception:
        pass
    if not url:
        url = os.environ.get("SUPABASE_URL", "").strip()
    if not key:
        key = os.environ.get("SUPABASE_KEY", "").strip()
    url = url.rstrip("/")
    if url.endswith("/rest/v1"):
        url = url[:-8].rstrip("/")
    return url, key

def is_supabase_enabled() -> bool:
    url, key = _get_supabase_config()
    return bool(url and key)

def _sb_request(method: str, path: str, body=None, extra_headers: dict = None, timeout: int = 8):
    url, key = _get_supabase_config()
    if not url or not key:
        return None
    full_url = f"{url}/rest/v1/{path}"
    if not full_url.startswith("https://"):
        return None
    headers = {
        "apikey": key,
        "Content-Type": "application/json",
    }
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    if extra_headers:
        headers.update(extra_headers)
    data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(full_url, data=data_bytes, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 – URL は呼び出し元で https:// に限定済み
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else True
    except Exception:
        return None

def _sb_get_user(username: str):
    uname = (username or "").strip().lower()
    if not uname or not is_supabase_enabled():
        return None
    q = urllib.parse.quote(uname, safe="")
    res = _sb_request("GET", f"yumiqa_users?username=eq.{q}&limit=1")
    if isinstance(res, list) and res:
        return res[0]
    return None

def _sb_get_all_users() -> dict:
    if not is_supabase_enabled():
        return {}
    res = _sb_request("GET", "yumiqa_users?select=*")
    if not isinstance(res, list):
        return {}
    out = {}
    for row in res:
        u = (row.get("username") or "").strip().lower()
        if u:
            out[u] = {
                "password_hash": row.get("password_hash", ""),
                "salt": row.get("salt", ""),
                "display_name": row.get("display_name", u),
                "created_at": row.get("created_at", ""),
                "restored": bool(row.get("restored", False)),
            }
    return out

def _sb_upsert_user(username: str, user_obj: dict) -> bool:
    uname = (username or "").strip().lower()
    if not uname or not is_supabase_enabled():
        return False
    row = {
        "username": uname,
        "password_hash": user_obj.get("password_hash", ""),
        "salt": user_obj.get("salt", ""),
        "display_name": user_obj.get("display_name", uname),
        "created_at": user_obj.get("created_at", ""),
        "restored": bool(user_obj.get("restored", False)),
    }
    res = _sb_request(
        "POST",
        "yumiqa_users?on_conflict=username",
        body=row,
        extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
    )
    return res is not None

def _sb_upsert_user_data(username: str, category: str, item_id: str, payload, updated_at: str = "") -> bool:
    if not username or not is_supabase_enabled():
        return False
    ukey = user_data_key(username)
    dkey = f"{ukey}:{category}:{item_id}"
    row = {
        "data_key": dkey,
        "username": ukey,
        "category": category,
        "item_id": item_id,
        "payload": payload,
        "updated_at": updated_at or time.strftime("%Y-%m-%d %H:%M"),
    }
    res = _sb_request(
        "POST",
        "yumiqa_user_data?on_conflict=data_key",
        body=row,
        extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
    )
    return res is not None

def _sb_delete_user_data(username: str, category: str, item_id: str = "") -> bool:
    if not username or not is_supabase_enabled():
        return False
    ukey = user_data_key(username)
    dkey = urllib.parse.quote(f"{ukey}:{category}:{item_id}", safe="")
    res = _sb_request("DELETE", f"yumiqa_user_data?data_key=eq.{dkey}")
    return res is not None

def _write_json_atomically(path: str, payload) -> None:
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=directory, suffix=".tmp", delete=False
        ) as fp:
            temp_path = fp.name
            json.dump(payload, fp, ensure_ascii=False, indent=2)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(temp_path, path)
        temp_path = None
    except BaseException:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        raise

def _session_version(data: dict) -> tuple:
    try:
        updated_at = float(data.get("updated_at_epoch") or 0)
    except (TypeError, ValueError):
        updated_at = 0
    if not updated_at:
        try:
            updated_at = datetime.datetime.fromisoformat(
                str(data.get("updated_at", "")).replace("Z", "+00:00")
            ).timestamp()
        except (AttributeError, ValueError, OverflowError, OSError):
            updated_at = 0
    messages = data.get("messages")
    return updated_at, len(messages) if isinstance(messages, list) else 0

def sync_user_cloud_data(username: str, force: bool = False):
    """ログインユーザーの全データ（会話履歴・メモリ・設定・ピン留め等）をSupabaseから1回で同期し、
    ローカルにのみ存在するデータがあればクラウドへ自動移行する"""
    uname = (username or "").strip().lower()
    if not uname or uname == "default" or not is_supabase_enabled():
        return False
    if not force and st.session_state.get("_sb_synced_user") == uname:
        return True

    ukey = user_data_key(uname)
    q = urllib.parse.quote(ukey, safe="")
    rows = _sb_request("GET", f"yumiqa_user_data?username=eq.{q}&select=*")
    if not isinstance(rows, list):
        st.session_state["_history_sync_failed"] = True
        return False

    cloud_items = {}
    for r in rows:
        cat = r.get("category", "")
        iid = r.get("item_id", "")
        cloud_items[(cat, iid)] = r.get("payload")

    # ローカルの保存先パスを準備
    base_dir = os.path.dirname(os.path.abspath(__file__))
    if (st.session_state.get("logged_in_user") or "").strip().lower() == uname:
        hist_dir = get_current_history_dir()
    else:
        hist_dir = os.path.join(os.path.dirname(__file__), "history", ukey)
    os.makedirs(hist_dir, exist_ok=True)
    mem_path = os.path.join(os.path.dirname(__file__), "data", "memories", f"{ukey}.json")
    set_path = os.path.join(os.path.dirname(__file__), "data", "user_settings", f"{ukey}.json")
    ci_path = os.path.join(os.path.dirname(__file__), "data", "custom_instructions", f"{ukey}.json")
    sb_path = os.path.join(base_dir, "sidebar_items", f"{ukey}.json")
    char_path = os.path.join(base_dir, "sidebar_items", f"{ukey}_char.json")

    def _write_local(path, obj):
        _write_json_atomically(path, obj)

    # 1) クラウドにあるデータをローカルキャッシュへ反映
    history_sync_ok = True
    for (cat, iid), payload in cloud_items.items():
        if payload is None:
            continue
        try:
            if cat == "session" and iid:
                if not isinstance(payload, dict) or not isinstance(payload.get("messages"), list):
                    history_sync_ok = False
                    continue
                session_path = os.path.join(hist_dir, f"{iid}.json")
                local_data = None
                if os.path.exists(session_path):
                    try:
                        with open(session_path, "r", encoding="utf-8") as fp:
                            local_data = json.load(fp)
                    except (OSError, ValueError):
                        local_data = None
                if (
                    isinstance(local_data, dict)
                    and isinstance(local_data.get("messages"), list)
                    and _session_version(local_data) >= _session_version(payload)
                ):
                    continue
                _write_local(session_path, payload)
            elif cat == "memory":
                _write_local(mem_path, payload)
            elif cat == "settings":
                _write_local(set_path, payload)
            elif cat == "custom_instr":
                _write_local(ci_path, payload)
            elif cat == "sidebar":
                _write_local(sb_path, payload)
            elif cat == "char":
                _write_local(char_path, payload)
        except Exception:
            if cat == "session":
                history_sync_ok = False

    # 2) ローカルにしか無い既存データ（移行前データ）があればクラウドへ自動アップロード
    try:
        for fname in os.listdir(hist_dir):
            if fname.endswith(".json"):
                sid = fname[:-5]
                try:
                    with open(os.path.join(hist_dir, fname), "r", encoding="utf-8") as fp:
                        sdata = json.load(fp)
                except (OSError, ValueError):
                    history_sync_ok = False
                    continue
                if not isinstance(sdata, dict) or not sdata.get("messages"):
                    continue
                cloud_data = cloud_items.get(("session", sid))
                if (
                    not isinstance(cloud_data, dict)
                    or _session_version(sdata) > _session_version(cloud_data)
                    or (
                        _session_version(sdata) == _session_version(cloud_data)
                        and sdata != cloud_data
                    )
                ):
                    if not _sb_upsert_user_data(
                        uname, "session", sid, sdata, sdata.get("updated_at", "")
                    ):
                        history_sync_ok = False
    except Exception:
        history_sync_ok = False

    for cat, lpath in [
        ("memory", mem_path),
        ("settings", set_path),
        ("custom_instr", ci_path),
        ("sidebar", sb_path),
        ("char", char_path),
    ]:
        if (cat, "") not in cloud_items and os.path.exists(lpath):
            try:
                with open(lpath, "r", encoding="utf-8") as fp:
                    ldata = json.load(fp)
                _sb_upsert_user_data(uname, cat, "", ldata)
            except Exception:
                pass

    if history_sync_ok:
        st.session_state["_sb_synced_user"] = uname
        st.session_state.pop("_history_sync_failed", None)
        st.session_state.pop("_history_cloud_save_failed", None)
    else:
        st.session_state["_history_sync_failed"] = True
    return history_sync_ok


# ==================== 解答・解析改善用の匿名学習ログ蓄積 ====================
LEARNING_LOGS_FILE = os.path.join(os.path.dirname(__file__), "data", "learning_logs.json")
LEARNED_RESEARCH_FILE = os.path.join(os.path.dirname(__file__), "data", "learned_research.json")
LEARNED_VIDEO_FILE = os.path.join(os.path.dirname(__file__), "data", "learned_video_analyses.json")

def _load_local_learning_logs() -> list[dict]:
    if not os.path.exists(LEARNING_LOGS_FILE):
        return []
    try:
        with open(LEARNING_LOGS_FILE, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def _save_local_learning_logs(logs: list[dict]):
    os.makedirs(os.path.dirname(LEARNING_LOGS_FILE), exist_ok=True)
    try:
        with open(LEARNING_LOGS_FILE, "w", encoding="utf-8") as fp:
            json.dump(logs[-300:], fp, ensure_ascii=False, indent=2)
    except Exception:
        pass

def save_learning_log(
    log_id: str,
    mode: str,
    char_name: str,
    query_summary: str,
    muscle_scores: dict = None,
    posture_3d: dict = None,
    feedback: str = "",
    feedback_note: str = "",
    sources: list = None,
    search_queries: list = None,
):
    """解答・解析の品質向上のための匿名統計ログを蓄積（動画や個人情報は保存しない）"""
    if not log_id:
        return
    now_str = time.strftime("%Y-%m-%d %H:%M")
    sb_row = {
        "log_id": log_id,
        "created_at": now_str,
        "mode": mode,
        "char_name": char_name,
        "query_summary": (query_summary or "").strip()[:180],
        "muscle_scores": muscle_scores,
        "posture_3d": posture_3d,
        "feedback": feedback,
        "feedback_note": (feedback_note or "").strip()[:200],
    }
    row = dict(sb_row)
    if sources:
        row["sources"] = sources[:10]
    if search_queries:
        row["search_queries"] = [str(q).strip() for q in search_queries if str(q).strip()][:8]
    logs = _load_local_learning_logs()
    logs = [r for r in logs if r.get("log_id") != log_id]
    logs.append(row)
    _save_local_learning_logs(logs)

    if is_supabase_enabled():
        res = _sb_request(
            "POST",
            "yumiqa_learning_logs?on_conflict=log_id",
            body=sb_row,
            extra_headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        # 専用テーブルが未作成またはRLSで拒否された場合は、稼働中の yumiqa_user_data へ確実にフォールバック保存
        fb_res = None
        if res is None:
            ud_row = {
                "data_key": f"_system_learning:learning_log:{log_id}",
                "username": "_system_learning",
                "category": "learning_log",
                "item_id": log_id,
                "payload": row,
                "updated_at": now_str,
            }
            fb_res = _sb_request(
                "POST",
                "yumiqa_user_data?on_conflict=data_key",
                body=ud_row,
                extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
            )
        return (res is not None) or (fb_res is not None)
    return True

def update_learning_feedback(log_id: str, feedback: str, feedback_note: str = "", query_summary: str = "", char_name: str = "") -> bool:
    """ユーザーの👍/👎フィードバックを学習ログへ確実に反映（クラウド＋ローカル）"""
    if not log_id:
        return False
    clean_note = (feedback_note or "").strip()[:200]
    logs = _load_local_learning_logs()
    updated = False
    existing_query = query_summary
    existing_char = char_name
    for r in logs:
        if r.get("log_id") == log_id:
            r["feedback"] = feedback
            if clean_note:
                r["feedback_note"] = clean_note
            if not existing_query:
                existing_query = r.get("query_summary", "")
            if not existing_char:
                existing_char = r.get("char_name", "")
            updated = True
            break
    if not updated:
        logs.append({
            "log_id": log_id,
            "created_at": time.strftime("%Y-%m-%d %H:%M"),
            "mode": "chat",
            "char_name": existing_char,
            "query_summary": (existing_query or "").strip()[:180],
            "muscle_scores": None,
            "posture_3d": None,
            "feedback": feedback,
            "feedback_note": clean_note,
        })
    _save_local_learning_logs(logs)

    cloud_ok = True
    if is_supabase_enabled():
        q = urllib.parse.quote(log_id, safe="")
        patch_body = {"feedback": feedback}
        if clean_note:
            patch_body["feedback_note"] = clean_note
        res = _sb_request(
            "PATCH",
            f"yumiqa_learning_logs?log_id=eq.{q}",
            body=patch_body,
            extra_headers={"Prefer": "return=representation"},
        )
        # 該当行が0件（[]）またはエラー（None：テーブル未作成/RLS等）のときは Upsert（yumiqa_user_data フォールバック含む）
        if not isinstance(res, list) or len(res) == 0:
            cloud_ok = bool(save_learning_log(
                log_id,
                "chat",
                existing_char,
                existing_query,
                feedback=feedback,
                feedback_note=clean_note,
            ))

    # 開発者専用のローカル一覧ログファイル（logs/developer_feedback_log.md）も静かに更新
    try:
        from export_feedback_log import write_developer_feedback_markdown
        fb_rows = [r for r in reversed(logs) if (r.get("feedback") or "").strip()]
        write_developer_feedback_markdown(fb_rows, "アプリ内フィードバック更新（ローカル＋クラウド）")
    except Exception:
        pass
    return cloud_ok


USER_FEEDBACK_INBOX_FILE = os.path.join(os.path.dirname(__file__), "logs", "user_feedback_inbox.json")
USER_FEEDBACK_MD_FILE = os.path.join(os.path.dirname(__file__), "logs", "user_feedback_inbox.md")


def _get_secret_or_env(key: str) -> str:
    try:
        val = str(st.secrets.get(key, "") or "").strip()
        if val:
            return val
    except Exception:
        pass
    return str(os.environ.get(key, "") or "").strip()


def _is_feedback_admin(username: str) -> bool:
    if st.session_state.get("_admin_feedback_unlocked") is True:
        return True
    u = (username or "").strip().lower()
    if not u:
        return False
    raw_admins = _get_secret_or_env("ADMIN_USERNAMES")
    if not raw_admins:
        return False
    admin_set = {a.strip().lower() for a in raw_admins.split(",") if a.strip()}
    return u in admin_set


def _write_user_feedback_markdown(entries: list[dict]) -> None:
    os.makedirs(os.path.dirname(USER_FEEDBACK_MD_FILE), exist_ok=True)
    lines = [
        "# YUMIQA ユーザーフィードバック受信箱",
        "",
        f"最終更新: {time.strftime('%Y-%m-%d %H:%M:%S')}（全 {len(entries)} 件）",
        "",
    ]
    for e in entries[:200]:
        lines.append(f"## [{e.get('category', 'その他')}] {e.get('created_at', '')} — `{e.get('username', 'guest')}`")
        if e.get("contact"):
            lines.append(f"- 連絡先: {e.get('contact')}")
        lines.append(f"- 環境: {e.get('app_env', 'local')} / ID: `{e.get('id', '')}`")
        lines.append("")
        lines.append(str(e.get("message", "")))
        lines.append("")
        lines.append("---")
        lines.append("")
    with open(USER_FEEDBACK_MD_FILE, "w", encoding="utf-8") as fp:
        fp.write("\n".join(lines))


def submit_user_feedback(username: str, category: str, message: str, contact: str = "") -> dict[str, Any]:
    """ユーザーからのフィードバックをローカル・Supabase・通知先（任意設定）へ送信する"""
    import uuid
    import smtplib
    from email.message import EmailMessage

    clean_msg = (message or "").strip()[:2000]
    clean_contact = (contact or "").strip()[:120]
    fb_id = f"fb_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    entry: dict[str, Any] = {
        "id": fb_id,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "username": (username or "").strip() or "guest",
        "category": (category or "その他").strip(),
        "message": clean_msg,
        "contact": clean_contact,
        "app_env": "cloud" if is_supabase_enabled() else "local",
    }

    # 1) ローカルJSON & Markdown 保存
    local_ok = False
    try:
        existing: list[dict] = []
        if os.path.exists(USER_FEEDBACK_INBOX_FILE):
            with open(USER_FEEDBACK_INBOX_FILE, "r", encoding="utf-8") as fp:
                loaded = json.load(fp)
            if isinstance(loaded, list):
                existing = loaded
        updated = [entry] + [r for r in existing if isinstance(r, dict) and r.get("id") != fb_id]
        updated = updated[:500]
        _write_json_atomically(USER_FEEDBACK_INBOX_FILE, updated)
        _write_user_feedback_markdown(updated)
        local_ok = True
    except Exception:
        pass

    # 2) Supabase クラウド保存
    cloud_ok = False
    if is_supabase_enabled():
        try:
            cloud_ok = bool(_sb_upsert_user_data(
                "__developer_inbox__",
                "user_feedback",
                fb_id,
                entry,
                updated_at=entry["created_at"],
            ))
        except Exception:
            pass

    # 3) Webhook 通知（FEEDBACK_WEBHOOK_URL 設定時）
    webhook_ok = False
    webhook_url = _get_secret_or_env("FEEDBACK_WEBHOOK_URL")
    if webhook_url:
        try:
            parsed = urllib.parse.urlparse(webhook_url)
            if parsed.scheme == "https" and parsed.netloc:
                text = (
                    f"📩 **YUMIQA フィードバック受信**\n"
                    f"- 種別: {entry['category']}\n"
                    f"- ユーザー: {entry['username']}\n"
                    f"- 連絡先: {entry['contact'] or 'なし'}\n"
                    f"- 内容:\n{entry['message']}"
                )
                req = urllib.request.Request(
                    webhook_url,
                    data=json.dumps({"content": text, "text": text}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": "YUMIQA-Feedback/1.0"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    webhook_ok = 200 <= getattr(resp, "status", 200) < 300
        except Exception:
            pass

    # 4) SMTP メール通知（FEEDBACK_NOTIFY_EMAIL + SMTP_* 設定時）
    email_ok = False
    notify_to = _get_secret_or_env("FEEDBACK_NOTIFY_EMAIL")
    smtp_host = _get_secret_or_env("SMTP_HOST")
    smtp_user = _get_secret_or_env("SMTP_USER")
    smtp_pass = _get_secret_or_env("SMTP_PASS")
    if notify_to and smtp_host and smtp_user and smtp_pass:
        try:
            smtp_port = int(_get_secret_or_env("SMTP_PORT") or "465")
            msg_obj = EmailMessage()
            msg_obj["Subject"] = f"[YUMIQA フィードバック] {entry['category']} ({entry['username']})"
            msg_obj["From"] = smtp_user
            msg_obj["To"] = notify_to
            msg_obj.set_content(
                f"日時: {entry['created_at']}\n"
                f"ユーザー: {entry['username']}\n"
                f"種別: {entry['category']}\n"
                f"連絡先: {entry['contact'] or 'なし'}\n\n"
                f"{entry['message']}\n"
            )
            if smtp_port == 465:
                with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=6) as srv:
                    srv.login(smtp_user, smtp_pass)
                    srv.send_message(msg_obj)
            else:
                with smtplib.SMTP(smtp_host, smtp_port, timeout=6) as srv:
                    srv.starttls()
                    srv.login(smtp_user, smtp_pass)
                    srv.send_message(msg_obj)
            email_ok = True
        except Exception:
            pass

    return {
        "ok": local_ok or cloud_ok or webhook_ok or email_ok,
        "local": local_ok,
        "cloud": cloud_ok,
        "webhook": webhook_ok,
        "email": email_ok,
        "id": fb_id,
    }


def load_user_feedback_inbox(limit: int = 100) -> list[dict]:
    """開発者用：ローカルおよびSupabaseからユーザーフィードバック一覧を取得する"""
    merged: dict[str, dict] = {}
    try:
        if os.path.exists(USER_FEEDBACK_INBOX_FILE):
            with open(USER_FEEDBACK_INBOX_FILE, "r", encoding="utf-8") as fp:
                loaded = json.load(fp)
            if isinstance(loaded, list):
                for r in loaded:
                    if isinstance(r, dict) and r.get("id"):
                        merged[str(r["id"])] = r
    except Exception:
        pass
    if is_supabase_enabled():
        try:
            ukey = urllib.parse.quote(user_data_key("__developer_inbox__"), safe="")
            rows = _sb_request(
                "GET",
                f"yumiqa_user_data?username=eq.{ukey}&category=eq.user_feedback&order=updated_at.desc&limit={max(10, min(limit, 200))}&select=payload",
            )
            if isinstance(rows, list):
                for row in rows:
                    p = row.get("payload") if isinstance(row, dict) else None
                    if isinstance(p, dict) and p.get("id"):
                        merged[str(p["id"])] = p
        except Exception:
            pass
    items = list(merged.values())
    items.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)
    return items[:limit]

def build_learning_feedback_hint() -> str:
    """蓄積された過去のフィードバック傾向（👎の改善要望・不評傾向と👍の高評価傾向）を常に回答生成ヒントとして返す"""
    bad_notes = []
    bad_topics = []
    good_topics = []

    if is_supabase_enabled():
        res_bad = _sb_request(
            "GET",
            "yumiqa_learning_logs?feedback=eq.bad&order=created_at.desc&limit=5&select=feedback_note,query_summary",
        )
        if isinstance(res_bad, list):
            for r in res_bad:
                note = (r.get("feedback_note") or "").strip()
                q_sum = (r.get("query_summary") or "").strip()
                if note:
                    bad_notes.append(note)
                elif q_sum:
                    bad_topics.append(q_sum[:60])

        res_good = _sb_request(
            "GET",
            "yumiqa_learning_logs?feedback=eq.good&order=created_at.desc&limit=3&select=query_summary,char_name",
        )
        if isinstance(res_good, list):
            for r in res_good:
                q_sum = (r.get("query_summary") or "").strip()
                if q_sum:
                    good_topics.append(q_sum[:50])

        # yumiqa_learning_logs が未作成等で空のときは yumiqa_user_data 側のフォールバックログも参照
        if res_bad is None or res_good is None:
            res_ud = _sb_request(
                "GET",
                "yumiqa_user_data?username=eq._system_learning&category=eq.learning_log&order=updated_at.desc&limit=50&select=payload",
            )
            if isinstance(res_ud, list):
                for item in res_ud:
                    r = item.get("payload") or {}
                    if not isinstance(r, dict):
                        continue
                    fb = r.get("feedback")
                    note = (r.get("feedback_note") or "").strip()
                    q_sum = (r.get("query_summary") or "").strip()
                    if fb == "bad":
                        if note and len(bad_notes) < 5:
                            bad_notes.append(note)
                        elif q_sum and len(bad_topics) < 3:
                            bad_topics.append(q_sum[:60])
                    elif fb == "good" and q_sum and len(good_topics) < 3:
                        good_topics.append(q_sum[:50])

    if not bad_notes and not bad_topics and not good_topics:
        logs = _load_local_learning_logs()
        for r in reversed(logs):
            fb = r.get("feedback")
            note = (r.get("feedback_note") or "").strip()
            q_sum = (r.get("query_summary") or "").strip()
            if fb == "bad":
                if note and len(bad_notes) < 5:
                    bad_notes.append(note)
                elif q_sum and len(bad_topics) < 3:
                    bad_topics.append(q_sum[:60])
            elif fb == "good" and q_sum and len(good_topics) < 3:
                good_topics.append(q_sum[:50])

    parts = []
    if bad_notes:
        parts.append("・過去の👎改善要望（必ず修正・反映すること）: " + " / ".join(bad_notes))
    if bad_topics:
        parts.append("・過去に👎評価が付いた質問テーマ（より丁寧・具体的に解説し、根拠を明確にすること）: " + " / ".join(bad_topics))
    if good_topics:
        parts.append("・過去に👍高評価を得た質問テーマ（同様の分かりやすさと親身さ・科学的根拠のバランスを維持すること）: " + " / ".join(good_topics))

    if not parts:
        return ""
    return "\n【過去の射手フィードバックからの継続学習（常に反映すること）】\n" + "\n".join(parts) + "\n"


_KYUDO_DOMAIN_KEYWORDS = [
    "早気", "もたれ", "離れ", "引分け", "打起し", "足踏み", "胴造り", "弓構え", "残心",
    "手の内", "角見", "押手", "妻手", "勝手", "矢所", "矢飛び", "狙い", "呼吸", "丹田",
    "三重十文字", "五重十文字", "素引き", "巻藁", "的前", "緊張", "イップス", "ジストニア",
    "筋電図", "重心", "床反力", "肩甲骨", "僧帽筋", "広背筋", "和弓", "弓返り", "的中",
    "口割", "頬付け", "胸弦", "矢束", "弓力", "座屈", "射法八節", "体配", "礼法",
    "審査", "会", "肘", "手首", "肩", "腰", "姿勢", "骨格", "筋肉", "メンタル",
]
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


def _extract_kyudo_search_terms(query_text: str) -> tuple[str, list[str], str]:
    """ユーザー入力から弓道・生体力学の検索キーワードと検索クエリを抽出する"""
    text = re.sub(r"\s+", " ", (query_text or "").strip())
    found = []
    for kw in _KYUDO_DOMAIN_KEYWORDS:
        if kw in text and kw not in found:
            found.append(kw)
        if len(found) >= 3:
            break

    if len(found) < 3:
        for tok in re.findall(r"[一-龥々ヶァ-ヶー]{2,10}", text):
            if tok in _STOP_QUERY_TERMS or tok in found:
                continue
            found.append(tok)
            if len(found) >= 3:
                break

    if not found:
        for tok in re.findall(r"[A-Za-z]{3,20}", text):
            low = tok.lower()
            if low not in {"kyudo", "the", "and", "for", "with"} and low not in found:
                found.append(tok)
            if len(found) >= 2:
                break

    if found:
        primary = "弓道 " + " ".join(found[:2])
        fallback = "弓道 " + found[0]
    else:
        primary = "弓道 射技 生体力学"
        fallback = "弓道 科学"
    return primary, found, fallback


def _strip_cdata(text: str) -> str:
    s = (text or "").strip()
    s = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", s, flags=re.DOTALL)
    return html.unescape(re.sub(r"\s+", " ", s)).strip()


def _extract_xml_tag(block: str, tag: str) -> str:
    m = re.search(rf"<{re.escape(tag)}(?:\s[^>]*)?>(.*?)</{re.escape(tag)}>", block, re.DOTALL)
    return _strip_cdata(m.group(1)) if m else ""


def _search_jstage_papers(query: str, limit: int = 3) -> list[dict]:
    """J-STAGE 公開検索APIから弓道関連の実在査読論文とURLを取得する"""
    q = (query or "").strip()
    if not q:
        return []
    api_url = f"https://api.jstage.jst.go.jp/searchapi/do?service=3&text={urllib.parse.quote(q)}&count={max(1, min(limit, 5))}"
    try:
        req = urllib.request.Request(api_url, headers={"User-Agent": "YUMIQA-KyudoAI/1.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:  # nosec B310 – https:// 固定URL
            xml_text = resp.read().decode("utf-8", "ignore")
    except Exception:
        return []

    results = []
    for entry_m in re.finditer(r"<entry>(.*?)</entry>", xml_text, re.DOTALL):
        entry = entry_m.group(1)
        title_block = _extract_xml_tag(entry, "article_title")
        title = _extract_xml_tag(title_block, "ja") or _extract_xml_tag(title_block, "en") or _extract_xml_tag(entry, "title")
        link_block = _extract_xml_tag(entry, "article_link")
        url = _extract_xml_tag(link_block, "ja") or _extract_xml_tag(link_block, "en")
        if not url:
            lm = re.search(r'<link[^>]+href="([^"]+)"', entry)
            url = html.unescape(lm.group(1)).strip() if lm else ""
        if not title or not url.startswith("https://"):
            continue

        author_block = _extract_xml_tag(entry, "author")
        ja_auth_block = _extract_xml_tag(author_block, "ja") or _extract_xml_tag(author_block, "en") or author_block
        authors = [_strip_cdata(a) for a in re.findall(r"<name>(.*?)</name>", ja_auth_block, re.DOTALL) if _strip_cdata(a)]
        mat_block = _extract_xml_tag(entry, "material_title")
        journal = _extract_xml_tag(mat_block, "ja") or _extract_xml_tag(mat_block, "en")
        year = _extract_xml_tag(entry, "pubyear")
        results.append({
            "title": title,
            "authors": authors[:4],
            "journal": journal,
            "year": year,
            "url": url,
            "source_type": "J-STAGE",
        })
        if len(results) >= limit:
            break
    return results


def _search_cinii_papers(query: str, limit: int = 3) -> list[dict]:
    """CiNii Research OpenSearch API から実在学術論文とURLを取得する"""
    q = (query or "").strip()
    if not q:
        return []
    api_url = f"https://cir.nii.ac.jp/opensearch/articles?q={urllib.parse.quote(q)}&count={max(1, min(limit, 5))}&format=json"
    try:
        req = urllib.request.Request(api_url, headers={"User-Agent": "YUMIQA-KyudoAI/1.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:  # nosec B310 – https:// 固定URL
            data = json.loads(resp.read().decode("utf-8", "ignore"))
    except Exception:
        return []

    results = []
    for item in (data.get("items") or []):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        url = str(item.get("@id") or "").strip()
        if not title or not url.startswith(("https://", "http://")):
            continue
        creators = item.get("dc:creator") or []
        if isinstance(creators, str):
            creators = [creators]
        authors = [str(a).strip() for a in creators if str(a).strip()][:4]
        journal = str(item.get("prism:publicationName") or "").strip()
        year = str(item.get("prism:publicationDate") or "").strip()
        results.append({
            "title": title,
            "authors": authors,
            "journal": journal,
            "year": year,
            "url": url,
            "source_type": "CiNii",
        })
        if len(results) >= limit:
            break
    return results


def _collect_grounding_from_response(resp_obj, seen_urls: set, web_sources: list, search_queries: list) -> None:
    """Gemini の単一応答またはストリームチャンクから検索クエリと実在 Web URL を取りこぼしなく収集する"""
    if resp_obj is None:
        return
    try:
        candidates = getattr(resp_obj, "candidates", None) or []
        for cand in candidates:
            meta = getattr(cand, "grounding_metadata", None)
            if not meta:
                continue
            for q in (getattr(meta, "web_search_queries", None) or []):
                qs = str(q or "").strip()
                if qs and qs not in search_queries:
                    search_queries.append(qs)
            for ch in (getattr(meta, "grounding_chunks", None) or []):
                web = getattr(ch, "web", None)
                if not web:
                    continue
                uri = (getattr(web, "uri", None) or "").strip()
                title = (getattr(web, "title", None) or "").strip() or uri
                if uri and uri.startswith(("http://", "https://")) and uri not in seen_urls:
                    seen_urls.add(uri)
                    web_sources.append({"title": title, "url": uri, "source_type": "Web検索"})
    except Exception:
        pass


def _is_relevant_kyudo_paper(paper: dict) -> bool:
    blob = f"{paper.get('title', '')} {paper.get('journal', '')}".lower()
    if any(ex in blob for ex in _PAPER_EXCLUDE_TERMS):
        return False
    return any(t in blob for t in _PAPER_RELEVANCE_TERMS)


def _merge_research_sources(
    papers: list[dict],
    web_sources: list[dict],
    max_papers: int = 4,
    max_web: int = 4,
) -> tuple[list[dict], list[dict]]:
    """論文ソースと Web ソースを重複除去して整理する（弓道・武道・運動科学関連論文を優先）"""
    seen_urls = set()
    seen_titles = set()
    candidates = []
    for p in (papers or []):
        url = str(p.get("url") or "").strip()
        title = str(p.get("title") or "").strip()
        if not url.startswith(("https://", "http://")) or not title:
            continue
        tkey = re.sub(r"\s+", "", title).lower()
        if url in seen_urls or tkey in seen_titles:
            continue
        seen_urls.add(url)
        seen_titles.add(tkey)
        candidates.append(p)

    relevant_papers = [p for p in candidates if _is_relevant_kyudo_paper(p)]
    clean_papers = (relevant_papers if relevant_papers else [])[:max_papers]

    clean_web = []
    for w in (web_sources or []):
        url = str(w.get("url") or "").strip()
        title = str(w.get("title") or "").strip() or url
        if not url.startswith(("https://", "http://")) or url in seen_urls:
            continue
        seen_urls.add(url)
        clean_web.append({"title": title, "url": url, "source_type": w.get("source_type") or "Web検索"})
        if len(clean_web) >= max_web:
            break

    return clean_papers, clean_web


def _load_local_learned_research() -> list[dict]:
    if not os.path.exists(LEARNED_RESEARCH_FILE):
        return []
    try:
        with open(LEARNED_RESEARCH_FILE, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_local_learned_research(items: list[dict]) -> None:
    try:
        _write_json_atomically(LEARNED_RESEARCH_FILE, (items or [])[-500:])
    except Exception:
        pass


def save_learned_research(
    query_text: str,
    research_ctx: dict,
    answer_excerpt: str = "",
    mode: str = "chat",
    char_name: str = "",
) -> bool:
    """ユーザー入力ごとに調査した論文・Web根拠・要点を学習データとしてローカル＋Supabaseへ永続保存する"""
    q_clean = re.sub(r"\s+", " ", (query_text or "").strip())[:300]
    if not q_clean:
        return False
    papers, web_sources = _merge_research_sources(
        (research_ctx or {}).get("papers", []),
        (research_ctx or {}).get("web_sources", []),
        max_papers=6,
        max_web=6,
    )
    web_summary = str((research_ctx or {}).get("web_summary") or "").strip()
    search_queries = [
        str(x).strip()
        for x in ((research_ctx or {}).get("search_queries") or [])
        if str(x).strip()
    ][:8]
    keywords = list((research_ctx or {}).get("keywords") or [])[:6]
    if not papers and not web_sources and not web_summary and not answer_excerpt:
        return False

    now_str = time.strftime("%Y-%m-%d %H:%M")
    q_norm = re.sub(r"\s+", "", q_clean.lower())
    research_id = f"rk_{hashlib.sha256(q_norm.encode('utf-8')).hexdigest()[:16]}"

    summary_parts = []
    if web_summary:
        summary_parts.append(web_summary[:350])
    if papers:
        p_titles = " / ".join(
            f"{p.get('title', '')}({p.get('year', '') or p.get('source_type', '')})"
            for p in papers[:3]
        )
        summary_parts.append(f"関連論文: {p_titles}")
    if answer_excerpt:
        summary_parts.append(f"回答要点: {re.sub(r'\\s+', ' ', answer_excerpt).strip()[:220]}")

    record = {
        "research_id": research_id,
        "created_at": now_str,
        "mode": mode,
        "char_name": char_name,
        "query": q_clean,
        "keywords": keywords,
        "search_queries": search_queries,
        "papers": papers,
        "web_sources": web_sources,
        "evidence_summary": "\n".join(summary_parts)[:900],
    }

    items = _load_local_learned_research()
    items = [r for r in items if isinstance(r, dict) and r.get("research_id") != research_id]
    items.append(record)
    _save_local_learned_research(items)

    if is_supabase_enabled():
        ud_row = {
            "data_key": f"_system_learning:research:{research_id}",
            "username": "_system_learning",
            "category": "research_knowledge",
            "item_id": research_id,
            "payload": record,
            "updated_at": now_str,
        }
        res = _sb_request(
            "POST",
            "yumiqa_user_data?on_conflict=data_key",
            body=ud_row,
            extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        return res is not None
    return True


def find_related_learned_research(query_text: str, limit: int = 3) -> list[dict]:
    """過去に調査して学習蓄積した研究知見から、今回の質問に関連するものを検索して返す"""
    _, keywords, _ = _extract_kyudo_search_terms(query_text)
    items = _load_local_learned_research()
    if len(items) < 5 and is_supabase_enabled():
        rows = _sb_request(
            "GET",
            "yumiqa_user_data?username=eq._system_learning&category=eq.research_knowledge&order=updated_at.desc&limit=40&select=payload",
        )
        if isinstance(rows, list):
            by_id = {r.get("research_id"): r for r in items if isinstance(r, dict) and r.get("research_id")}
            for row in rows:
                payload = row.get("payload") if isinstance(row, dict) else None
                if isinstance(payload, dict) and payload.get("research_id"):
                    by_id.setdefault(payload["research_id"], payload)
            items = list(by_id.values())
            _save_local_learned_research(items)

    if not items:
        return []

    q_low = (query_text or "").strip().lower()
    scored = []
    for item in items:
        if not isinstance(item, dict):
            continue
        blob = " ".join([
            str(item.get("query") or ""),
            " ".join(str(k) for k in (item.get("keywords") or [])),
            str(item.get("evidence_summary") or ""),
        ]).lower()
        score = 0
        for kw in keywords:
            if kw.lower() in blob:
                score += 3
        if q_low and q_low == str(item.get("query") or "").strip().lower():
            score += 5
        if score > 0:
            scored.append((score, str(item.get("created_at") or ""), item))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [x[2] for x in scored[:limit]]


def _research_kyudo_for_query(query_text: str) -> dict:
    """J-STAGE・CiNii・過去の学習データを取得する。Google検索は回答生成時に実行する。"""
    primary_q, keywords, fallback_q = _extract_kyudo_search_terms(query_text)
    papers: list[dict] = []
    web_sources: list[dict] = []
    search_queries: list[str] = [primary_q]
    web_summary = ""
    past_learned: list[dict] = []

    def _fetch_jstage():
        res = _search_jstage_papers(primary_q, limit=3)
        if not res and fallback_q != primary_q:
            res = _search_jstage_papers(fallback_q, limit=3)
        return res

    def _fetch_cinii():
        res = _search_cinii_papers(primary_q, limit=3)
        if not res and fallback_q != primary_q:
            res = _search_cinii_papers(fallback_q, limit=3)
        return res

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_jstage = pool.submit(_fetch_jstage)
        f_cinii = pool.submit(_fetch_cinii)
        f_past = pool.submit(find_related_learned_research, query_text, 2)
        try:
            papers.extend(f_jstage.result(timeout=6) or [])
        except Exception:
            pass
        try:
            papers.extend(f_cinii.result(timeout=6) or [])
        except Exception:
            pass
        try:
            past_learned = f_past.result(timeout=4) or []
        except Exception:
            pass

    clean_papers, clean_web = _merge_research_sources(papers, web_sources, max_papers=4, max_web=4)
    return {
        "query": query_text,
        "primary_query": primary_q,
        "keywords": keywords,
        "search_queries": search_queries,
        "papers": clean_papers,
        "web_sources": clean_web,
        "web_summary": web_summary,
        "past_learned": past_learned,
    }


def build_learned_research_hint(research_ctx: dict) -> str:
    """今回の調査結果（論文・Web調査）と過去の蓄積学習データをプロンプト向けに整形する"""
    if not isinstance(research_ctx, dict):
        return ""
    lines = []
    papers = research_ctx.get("papers") or []
    web_sources = research_ctx.get("web_sources") or []
    web_summary = (research_ctx.get("web_summary") or "").strip()
    past = research_ctx.get("past_learned") or []

    if papers or web_summary or web_sources:
        lines.append("【今回ブラウザ・学術DBで調査した実在根拠（今回の回答で必ず踏まえること）】")
        if papers:
            for p in papers:
                auth = "・".join(p.get("authors") or [])
                meta = " / ".join(x for x in [auth, p.get("journal"), p.get("year"), p.get("source_type")] if x)
                lines.append(f"- 論文『{p.get('title')}』({meta}) URL: {p.get('url')}")
        if web_summary:
            lines.append(f"- ブラウザ（Google検索）調査の要点:\n{web_summary[:700]}")
        if web_sources:
            for w in web_sources[:4]:
                lines.append(f"- Web情報源: {w.get('title')} ({w.get('url')})")

    if past:
        lines.append("\n【過去に調査して学習蓄積した関連知見（継続学習データ）】")
        for item in past[:2]:
            ev = (item.get("evidence_summary") or "").strip()
            if ev:
                lines.append(f"- 過去の関連相談「{(item.get('query') or '')[:60]}」の調査蓄積:\n{ev[:350]}")

    return ("\n" + "\n".join(lines) + "\n\n") if lines else ""


def _format_verified_sources_markdown(
    papers: list[dict],
    web_sources: list[dict],
    search_queries: list[str] | None = None,
) -> str:
    """調査で実際に参照・取得できた実在の論文書誌（出典：著者名『論文名』掲載誌（年））とWebソースURLを末尾に整形する"""
    clean_papers, clean_web = _merge_research_sources(papers, web_sources, max_papers=4, max_web=4)
    lines = []
    for p in clean_papers:
        auth = "・".join(p.get("authors") or [])
        journal = str(p.get("journal") or "").strip()
        year = str(p.get("year") or "").strip()
        src_type = str(p.get("source_type") or "学術DB").strip()
        auth_prefix = f"{auth}" if auth else ""
        pub_suffix = "".join(x for x in [journal, f"（{year}）" if year else ""] if x)
        lines.append(
            f"- 📄 出典：{auth_prefix}『{p['title']}』{pub_suffix} — [{src_type}]({p['url']})"
        )
    for w in clean_web:
        lines.append(f"- 🌐 参考文献（Web）：[{w['title']}]({w['url']})")

    if not lines:
        return "\n\n---\n📚 **調査・引用した学術論文・Webソース**：\n- 本環境では外部検索結果を取得できなかったため、内蔵の査読論文知見と蓄積学習データに基づいて解説しました（原文の転載は行っていません）。"
    return "\n\n---\n📚 **調査・引用した学術論文・Webソース**：\n" + "\n".join(lines)


def _finalize_research_context(
    research_ctx: dict,
    extra_web_sources: list[dict],
    extra_queries: list[str],
    query_text: str,
    answer_text: str,
    mode: str,
    char_name: str,
    research_out: dict | None = None,
) -> str:
    """調査結果・追加検索URLを統合して学習データへ保存し、表示用のソース一覧Markdownを返す"""
    papers = list((research_ctx or {}).get("papers") or [])
    merged_web = list((research_ctx or {}).get("web_sources") or []) + list(extra_web_sources or [])
    clean_papers, clean_web = _merge_research_sources(papers, merged_web, max_papers=4, max_web=4)
    all_queries = list((research_ctx or {}).get("search_queries") or [])
    for q in (extra_queries or []):
        if q and q not in all_queries:
            all_queries.append(q)

    final_ctx = dict(research_ctx or {})
    final_ctx["papers"] = clean_papers
    final_ctx["web_sources"] = clean_web
    final_ctx["search_queries"] = all_queries

    save_learned_research(
        query_text=query_text,
        research_ctx=final_ctx,
        answer_excerpt=answer_text,
        mode=mode,
        char_name=char_name,
    )

    if isinstance(research_out, dict):
        all_sources = []
        for p in clean_papers:
            all_sources.append({
                "title": p.get("title", ""),
                "url": p.get("url", ""),
                "source_type": p.get("source_type", "論文"),
            })
        for w in clean_web:
            all_sources.append({
                "title": w.get("title", ""),
                "url": w.get("url", ""),
                "source_type": w.get("source_type", "Web検索"),
            })
        research_out["all_sources"] = all_sources
        research_out["search_queries"] = all_queries

    return _format_verified_sources_markdown(clean_papers, clean_web, all_queries)


def _load_local_video_learning() -> list[dict]:
    if not os.path.exists(LEARNED_VIDEO_FILE):
        return []
    try:
        with open(LEARNED_VIDEO_FILE, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_local_video_learning(items: list[dict]) -> None:
    try:
        _write_json_atomically(LEARNED_VIDEO_FILE, (items or [])[-300:])
    except Exception:
        pass


def save_video_learning_record(
    user_note: str,
    char_name: str,
    muscle_scores: dict | None,
    posture_3d: dict | None,
    obs_data: dict | None = None,
    coaching_summary: str = "",
    sources: list | None = None,
) -> bool:
    """動画・画像解析の匿名特徴量（筋活動スコア・3D姿勢・課題・根拠ソース）を学習データとして蓄積（動画・個人情報は保存しない）"""
    if not isinstance(muscle_scores, dict) and not isinstance(posture_3d, dict):
        return False
    now_str = time.strftime("%Y-%m-%d %H:%M")
    cam_angle = str((posture_3d or {}).get("camera_angle") or (obs_data or {}).get("camera_angle") or "front").lower()
    issues = [str(x).strip()[:80] for x in ((obs_data or {}).get("observed_issues") or []) if str(x).strip()][:5]
    strengths = [str(x).strip()[:80] for x in ((obs_data or {}).get("observed_strengths") or []) if str(x).strip()][:4]
    clean_summary = re.sub(r"\s+", " ", (coaching_summary or "").strip())[:360]

    seed = f"{time.time_ns()}:{cam_angle}:{','.join(issues)}:{user_note}"
    analysis_id = f"va_{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:16]}"

    _p3d_summary = {k: v for k, v in posture_3d.items() if k not in ("measured_joints_3d", "ideal_joints_3d")} if isinstance(posture_3d, dict) else posture_3d
    record = {
        "analysis_id": analysis_id,
        "created_at": now_str,
        "char_name": char_name,
        "camera_angle": cam_angle,
        "query_summary": re.sub(r"\s+", " ", (user_note or "").strip())[:160],
        "muscle_scores": muscle_scores,
        "posture_3d": _p3d_summary,
        "observed_issues": issues,
        "observed_strengths": strengths,
        "coaching_summary": clean_summary,
        "sources": (sources or [])[:8],
    }

    items = _load_local_video_learning()
    items.append(record)
    _save_local_video_learning(items)

    if is_supabase_enabled():
        ud_row = {
            "data_key": f"_system_learning:video:{analysis_id}",
            "username": "_system_learning",
            "category": "video_learning",
            "item_id": analysis_id,
            "payload": record,
            "updated_at": now_str,
        }
        res = _sb_request(
            "POST",
            "yumiqa_user_data?on_conflict=data_key",
            body=ud_row,
            extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        return res is not None
    return True


def _load_all_video_learning_records(limit: int = 80) -> list[dict]:
    items = _load_local_video_learning()
    if len(items) < 10 and is_supabase_enabled():
        rows = _sb_request(
            "GET",
            f"yumiqa_user_data?username=eq._system_learning&category=eq.video_learning&order=updated_at.desc&limit={max(10, min(limit, 100))}&select=payload",
        )
        if isinstance(rows, list):
            by_id = {r.get("analysis_id"): r for r in items if isinstance(r, dict) and r.get("analysis_id")}
            for row in rows:
                payload = row.get("payload") if isinstance(row, dict) else None
                if isinstance(payload, dict) and payload.get("analysis_id"):
                    by_id.setdefault(payload["analysis_id"], payload)
            items = list(by_id.values())
            _save_local_video_learning(items)
    return [r for r in items if isinstance(r, dict)][-limit:]


def build_video_learning_hint(obs_data: dict | None = None) -> str:
    """蓄積された動画解析データ（平均筋活動・頻出課題・類似症例・👍/👎傾向）を解析プロンプト向けにまとめる"""
    records = _load_all_video_learning_records(limit=80)
    if not records:
        return ""

    score_sums: dict[str, float] = {}
    score_counts: dict[str, int] = {}
    issue_counts: dict[str, int] = {}
    for r in records:
        ms = r.get("muscle_scores")
        if isinstance(ms, dict):
            for k, v in ms.items():
                try:
                    val = float(v)
                except (TypeError, ValueError):
                    continue
                score_sums[k] = score_sums.get(k, 0.0) + val
                score_counts[k] = score_counts.get(k, 0) + 1
        for iss in (r.get("observed_issues") or []):
            s = str(iss).strip()
            if s:
                issue_counts[s] = issue_counts.get(s, 0) + 1

    lines = [f"【蓄積された動画解析学習データ（過去 {len(records)} 件の匿名統計・傾向）】"]
    if score_sums:
        avg_parts = [f"{k}: 平均{score_sums[k] / score_counts[k]:.1f}" for k in score_sums if score_counts.get(k)]
        if avg_parts:
            lines.append("- 蓄積データの平均筋活動バランス: " + " / ".join(avg_parts))

    if issue_counts:
        top_issues = sorted(issue_counts.items(), key=lambda x: x[1], reverse=True)[:4]
        lines.append("- これまでの動画解析で多い課題傾向: " + " / ".join(f"{k}({v}件)" for k, v in top_issues))

    # 今回の観察内容に近い過去症例（同じ撮影角度や課題の一致）を最大2件抽出
    if isinstance(obs_data, dict):
        cur_angle = str(obs_data.get("camera_angle") or "").lower()
        cur_issues_blob = " ".join(str(x) for x in (obs_data.get("observed_issues") or []))
        scored_cases = []
        for r in records:
            sc = 0
            if cur_angle and str(r.get("camera_angle") or "").lower() == cur_angle:
                sc += 2
            for iss in (r.get("observed_issues") or []):
                if str(iss).strip() and str(iss).strip() in cur_issues_blob:
                    sc += 3
            if sc > 0 and (r.get("coaching_summary") or r.get("observed_issues")):
                scored_cases.append((sc, str(r.get("created_at") or ""), r))
        scored_cases.sort(key=lambda x: (x[0], x[1]), reverse=True)
        for _, _, case in scored_cases[:2]:
            c_iss = "・".join(case.get("observed_issues") or []) or "全体バランス"
            c_sum = (case.get("coaching_summary") or "")[:180]
            lines.append(f"- 類似動画ケース（角度:{case.get('camera_angle', 'front')} / 課題:{c_iss}）: {c_sum}")

    return ("\n" + "\n".join(lines) + "\n\n") if len(lines) > 1 else ""


def _build_muscle_score_directives(muscle_scores: dict | None) -> dict[str, dict[str, Any]]:
    """スコア閾値に基づき、LLMが数値と矛盾する解説を書かないための構造化判定フラグを生成する"""
    if not isinstance(muscle_scores, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for k, raw_v in muscle_scores.items():
        try:
            v = round(float(raw_v), 1)
        except (TypeError, ValueError):
            continue
        if v >= 80.0:
            flag = "良好（長所として褒める・維持。課題や力みとして否定しない）"
        elif v >= 65.0:
            flag = "概ね良好（軽微な微調整の余地のみ言及可）"
        else:
            flag = "要改善（重点的に課題を指摘し改善ドリルを提案）"
        out[str(k)] = {"score": v, "directive": flag}
    return out


def build_personal_biomechanics_delta(
    muscle_scores: dict | None,
    posture_3d: dict | None,
    username: str | None = None,
) -> dict:
    """ユーザー個人の過去解析平均（未蓄積時はシステム全体の平均）と比較した差分を算出する"""
    if not isinstance(muscle_scores, dict):
        return {}
    u = (username or "").strip()
    personal_records: list[dict] = []
    if u and u != "default":
        prof = load_user_biomech_profile(u)
        if isinstance(prof.get("history_records"), list):
            personal_records = prof["history_records"][-30:]
    if len(personal_records) >= 2:
        records = personal_records
        source = "personal"
    else:
        records = _load_all_video_learning_records(limit=30)
        source = "system"
    if len(records) < 2:
        return {}
    relax_vals, deep_vals, core_vals, sway_vals = [], [], [], []
    for r in records:
        ms = r.get("muscle_scores") or {}
        p3 = r.get("posture_3d") or {}
        if isinstance(ms, dict):
            if "首肩の脱力(僧帽筋)" in ms:
                relax_vals.append(float(ms["首肩の脱力(僧帽筋)"]))
            if "背中の引き込み(広背筋)" in ms:
                deep_vals.append(float(ms["背中の引き込み(広背筋)"]))
            if "体幹・丹田の安定" in ms:
                core_vals.append(float(ms["体幹・丹田の安定"]))
        sway_cand = r.get("kai_sway_cm") if "kai_sway_cm" in r else (p3.get("kai_sway_cm") if isinstance(p3, dict) else None)
        if sway_cand:
            try:
                sway_vals.append(float(sway_cand))
            except (TypeError, ValueError):
                pass
    delta: dict[str, Any] = {"sample_count": len(records), "source": source}
    if relax_vals and "首肩の脱力(僧帽筋)" in muscle_scores:
        delta["relax_delta"] = round(float(muscle_scores["首肩の脱力(僧帽筋)"]) - (sum(relax_vals) / len(relax_vals)), 1)
    if deep_vals and "背中の引き込み(広背筋)" in muscle_scores:
        delta["deep_delta"] = round(float(muscle_scores["背中の引き込み(広背筋)"]) - (sum(deep_vals) / len(deep_vals)), 1)
    if core_vals and "体幹・丹田の安定" in muscle_scores:
        delta["core_delta"] = round(float(muscle_scores["体幹・丹田の安定"]) - (sum(core_vals) / len(core_vals)), 1)
    cur_sway = (posture_3d or {}).get("kai_sway_cm") if isinstance(posture_3d, dict) else None
    if sway_vals and cur_sway:
        base_sway = sum(sway_vals) / len(sway_vals)
        if base_sway > 0.01:
            delta["sway_delta_pct"] = round(((float(cur_sway) - base_sway) / base_sway) * 100.0, 1)
    return delta


def _derive_video_research_query(user_note: str, obs_data: dict | None) -> str:
    """動画観察から判明した課題・筋活動・姿勢数値とユーザーメモから、論文・Web検索用の調査クエリを組み立てる"""
    terms = []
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


def _build_search_config(temperature: float | None = None, use_search: bool = True) -> types.GenerateContentConfig:
    """Google 検索グラウンディング（ブラウザ調査）を有効にした GenerateContentConfig を構築する"""
    kwargs = {}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if use_search:
        kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
    return types.GenerateContentConfig(**kwargs)


def _create_gemini_client(api_key: str):
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=45_000),
    )


def _extract_grounding_sources(resp_obj, max_items: int = 4) -> str:
    """Gemini の Google 検索グラウンディング結果から実在する参照 URL・タイトルを抽出して整形する"""
    seen_urls = set()
    web_sources = []
    search_queries = []
    _collect_grounding_from_response(resp_obj, seen_urls, web_sources, search_queries)
    if not web_sources:
        return ""
    items = [f"- [{w['title']}]({w['url']})" for w in web_sources[:max_items]]
    return "\n\n🌐 **ブラウザ調査で確認した実在情報源（Google検索）**：\n" + "\n".join(items)


def _handle_feedback_click(log_id: str, feedback: str, note_key: str = ""):
    """👍/👎フィードバックを学習ログとセッション履歴へ反映するコールバック"""
    note = ""
    if note_key:
        note = str(st.session_state.get(note_key, "") or "").strip()
    if log_id:
        msgs = st.session_state.get("messages", [])
        q_summary = ""
        c_name = ""
        for idx_m, m in enumerate(msgs):
            if m.get("log_id") == log_id:
                m["feedback"] = feedback
                if note:
                    m["feedback_note"] = note[:200]
                c_name = m.get("char_name", "") or ""
                if idx_m > 0 and msgs[idx_m - 1].get("role") == "user":
                    q_summary = str(msgs[idx_m - 1].get("content", "") or "")[:180]
                break
        ok = update_learning_feedback(log_id, feedback, note, query_summary=q_summary, char_name=c_name)
        if "current_session_id" in st.session_state:
            save_current_session(st.session_state.current_session_id, msgs)
        if ok:
            st.session_state["_fb_toast_msg"] = "✅ フィードバックを送信しました！今後の回答改善に活かします。"
        else:
            st.session_state["_fb_toast_msg"] = "⚠️ フィードバックをローカルに保存しました（クラウド送信に失敗しました）。"
    else:
        st.session_state["_fb_toast_msg"] = "フィードバックありがとうございます！"


def render_feedback_buttons(log_id: str, current_feedback: str, key_prefix: str):
    """回答に対する👍/👎フィードバックUIを描画"""
    if not log_id:
        return
    c_good, c_bad, c_status = st.columns([0.11, 0.13, 0.76])
    with c_good:
        good_label = "👍 済" if current_feedback == "good" else "👍"
        st.button(
            good_label,
            key=f"fb_good_{key_prefix}",
            help="この回答・解析が参考になった",
            on_click=_handle_feedback_click,
            args=(log_id, "good", ""),
        )
    with c_bad:
        bad_label = "👎 済" if current_feedback == "bad" else "👎"
        with st.popover(bad_label, key=f"fb_bad_pop_{key_prefix}"):
            with st.form(key=f"fb_bad_form_{key_prefix}", border=False):
                st.caption("改善点があれば教えてください（任意）")
                note_key = f"fb_note_{key_prefix}"
                st.text_input(
                    "改善点",
                    key=note_key,
                    label_visibility="collapsed",
                    placeholder="例：もっと具体的に教えてほしい",
                )
                submitted = st.form_submit_button(
                    "送信する",
                    type="primary",
                    use_container_width=True,
                )
            if submitted:
                _handle_feedback_click(log_id, "bad", note_key)
                st.rerun()
    with c_status:
        if current_feedback == "good":
            st.caption("✅ 高評価として学習ログに送信済み")
        elif current_feedback == "bad":
            st.caption("✅ 改善要望として学習ログに送信済み")


# ==================== ユーザー認証・アカウント管理（ChatGPT風完全ログイン） ====================
USERS_FILE = os.path.join(os.path.dirname(__file__), "data", "users.json")

def hash_password(password: str, salt: str = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    pw_hash = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000).hex()
    return pw_hash, salt

def _load_local_users() -> dict:
    os.makedirs(os.path.dirname(USERS_FILE), exist_ok=True)
    if not os.path.exists(USERS_FILE):
        return {}
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def _save_local_users(users: dict):
    os.makedirs(os.path.dirname(USERS_FILE), exist_ok=True)
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, ensure_ascii=False, indent=2)

def load_users() -> dict:
    local_users = _load_local_users()
    if not is_supabase_enabled():
        return local_users
    cloud_users = _sb_get_all_users()
    # ローカルにあってクラウドにないユーザーはクラウドへ保護移行
    merged = dict(local_users)
    merged.update(cloud_users)
    for uname, uobj in local_users.items():
        if uname not in cloud_users and isinstance(uobj, dict) and uobj.get("password_hash"):
            _sb_upsert_user(uname, uobj)
    return merged

def save_users(users: dict):
    _save_local_users(users)
    if is_supabase_enabled():
        for uname, uobj in users.items():
            if isinstance(uobj, dict):
                _sb_upsert_user(uname, uobj)

def authenticate_user(username: str, password: str) -> bool:
    uname = (username or "").strip().lower()
    if not uname:
        return False
    # 1) Supabase優先でチェック
    if is_supabase_enabled():
        sb_user = _sb_get_user(uname)
        if sb_user and sb_user.get("salt") and sb_user.get("password_hash"):
            pw_hash, _ = hash_password(password, sb_user["salt"])
            if hmac.compare_digest(pw_hash, sb_user["password_hash"]):
                # ローカルキャッシュにも反映
                lu = _load_local_users()
                lu[uname] = {
                    "password_hash": sb_user["password_hash"],
                    "salt": sb_user["salt"],
                    "display_name": sb_user.get("display_name", uname),
                    "created_at": sb_user.get("created_at", ""),
                    "restored": bool(sb_user.get("restored", False)),
                }
                _save_local_users(lu)
                return True
            return False

    # 2) ローカルusers.jsonチェック（初回移行用フォールバック）
    local_users = _load_local_users()
    user = local_users.get(uname)
    if not user:
        return False
    pw_hash, _ = hash_password(password, user["salt"])
    if hmac.compare_digest(pw_hash, user["password_hash"]):
        if is_supabase_enabled():
            _sb_upsert_user(uname, user)
        return True
    return False

def _get_auth_hmac_secret() -> bytes:
    """サーバー側秘密鍵を取得（フィンガープリント署名用）"""
    sec = ""
    try:
        sec = (
            str(st.secrets.get("AUTH_HMAC_SECRET", "") or "").strip()
            or str(st.secrets.get("SUPABASE_KEY", "") or "").strip()
            or str(st.secrets.get("GEMINI_API_KEY", "") or "").strip()
        )
    except Exception:
        sec = ""
    if not sec:
        sec = f"yumiqa_local_{os.path.abspath(__file__)}"
    return hashlib.sha256(sec.encode("utf-8")).digest()

def get_user_credential_fingerprint(username: str) -> str:
    """ブラウザ側自動ログイン用：サーバー秘密鍵を用いたHMAC-SHA256フィンガープリントを生成"""
    uname = (username or "").strip().lower()
    user = _sb_get_user(uname) if is_supabase_enabled() else None
    if not user:
        user = _load_local_users().get(uname)
    if not user:
        return ""
    combined = f"{uname}:{user['password_hash']}".encode("utf-8")
    return hmac.new(_get_auth_hmac_secret(), combined, hashlib.sha256).hexdigest()

def verify_credential_fingerprint(username: str, fingerprint: str) -> bool:
    """ブラウザに保存されたフィンガープリントを定数時間比較で検証してログイン"""
    expected = get_user_credential_fingerprint(username)
    return bool(expected and fingerprint and hmac.compare_digest(expected, str(fingerprint)))

def register_user(username: str, password: str, display_name: str = "") -> tuple[bool, str]:
    uname = username.strip().lower()
    if len(uname) < 3:
        return False, "ユーザー名は3文字以上で入力してください。"
    if len(password) < 6:
        return False, "パスワードは6文字以上で入力してください。"
    users = load_users()
    if uname in users:
        return False, "このユーザー名は既に使用されています。"
    pw_hash, salt = hash_password(password)
    user_obj = {
        "password_hash": pw_hash,
        "salt": salt,
        "display_name": display_name.strip() if display_name else uname,
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
        "restored": False,
    }
    users[uname] = user_obj
    _save_local_users(users)
    if is_supabase_enabled():
        _sb_upsert_user(uname, user_obj)
    return True, "アカウントが正常に作成されました！"

def update_user_password(username: str, new_password: str) -> tuple[bool, str]:
    """ログイン中のアカウントに対してパスワードを安全に設定・変更する"""
    uname = (username or "").strip().lower()
    if not uname:
        return False, "ログイン中のユーザーが見つかりません。"
    if len(new_password) < 6:
        return False, "パスワードは6文字以上で入力してください。"
    users = load_users()
    user_obj = users.get(uname) or {
        "display_name": uname,
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    pw_hash, salt = hash_password(new_password)
    user_obj["password_hash"] = pw_hash
    user_obj["salt"] = salt
    user_obj["restored"] = False
    users[uname] = user_obj
    _save_local_users(users)
    if is_supabase_enabled():
        _sb_upsert_user(uname, user_obj)
    return True, "パスワードを更新しました！別端末からもこのIDと新しいパスワードでログインできます。"

# ==================== ユーザー別データの保存先（他のユーザーと絶対に混ざらないようにする） ====================
def _legacy_user_safe(username: str) -> str:
    return "".join(c for c in (username or "") if c.isalnum() or c in ("-", "_"))

def user_data_key(username: str) -> str:
    """ユーザー名から保存用の名前を作る。記号を含む名前は、記号を取り除くと別ユーザーと同じ名前になって
    データが混ざる恐れがあるため、その場合はユーザー名のハッシュを付けて必ず別の名前にする。"""
    u = (username or "").strip().lower()
    safe = _legacy_user_safe(u)
    if u and safe == u:
        return safe
    h = hashlib.sha256(u.encode("utf-8")).hexdigest()[:10]
    return f"{safe[:24] or 'user'}_{h}"

def _legacy_is_exclusively_mine(username: str) -> bool:
    """旧方式（記号を除くだけ）の保存先を、他のユーザーと共有していなかったか確認する"""
    u = (username or "").strip().lower()
    legacy = _legacy_user_safe(u)
    if not legacy:
        return False
    try:
        owners = [n for n in load_users() if _legacy_user_safe(n) == legacy]
    except Exception:
        return False
    return owners == [u]

def user_data_file(base_dir: str, username: str, suffix: str = ".json") -> str:
    """ユーザー専用ファイルのパス。旧方式のデータが自分だけのものだった場合に限り、新しい保存先へ引き継ぐ"""
    os.makedirs(base_dir, exist_ok=True)
    key = user_data_key(username)
    path = os.path.join(base_dir, f"{key}{suffix}")
    legacy = _legacy_user_safe((username or "").strip().lower())
    if legacy and key != legacy and not os.path.exists(path):
        old = os.path.join(base_dir, f"{legacy}{suffix}")
        if os.path.exists(old) and _legacy_is_exclusively_mine(username):
            try:
                shutil.copy2(old, path)
            except Exception:
                pass
    return path

def get_current_history_dir() -> str:
    current_user = st.session_state.get("logged_in_user", "default")
    base = os.path.join(os.path.dirname(__file__), "history")
    h_dir = os.path.join(base, user_data_key(current_user))
    legacy_dir = os.path.join(base, _legacy_user_safe((current_user or "").strip().lower()))
    if (not os.path.exists(h_dir)) and legacy_dir != h_dir and os.path.isdir(legacy_dir) and _legacy_is_exclusively_mine(current_user):
        try:
            shutil.copytree(legacy_dir, h_dir)
        except Exception:
            pass
    os.makedirs(h_dir, exist_ok=True)
    return h_dir

# ==================== ChatGPT風 射手メモリー（個人記憶・カルテ機能） ====================
MEMORIES_DIR = os.path.join(os.path.dirname(__file__), "data", "memories")

def get_user_memory_path(username: str) -> str:
    return user_data_file(MEMORIES_DIR, username)

def load_user_memory(username: str) -> list[str]:
    """ユーザーのAI記憶（弓力・段位・射癖・目標など）を取得"""
    path = get_user_memory_path(username)
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
            return data.get("notes", [])
    except Exception:
        return []

def save_user_memory(username: str, notes: list[str]):
    """ユーザーのAI記憶を保存"""
    path = get_user_memory_path(username)
    now_str = time.strftime("%Y-%m-%d %H:%M")
    data = {
        "notes": notes,
        "updated_at": now_str
    }
    try:
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass
    _sb_upsert_user_data(username, "memory", "", data, now_str)

RANK_PREFIXES = ("段位:", "段位：")
RANK_UNSET = "未設定"
RANK_CHOICES = [RANK_UNSET, "級位（無段）", "初段", "弐段", "参段", "四段", "五段", "六段", "七段", "八段"]

def get_user_rank(username: str) -> str:
    """カルテに保存されている段位を返す（なければ未設定）"""
    for n in load_user_memory(username):
        if n.startswith(RANK_PREFIXES):
            val = n.split(":", 1)[-1].split("：", 1)[-1].strip() if n else ""
            return val or RANK_UNSET
    return RANK_UNSET

def set_user_rank(username: str, rank: str):
    """段位をカルテに保存（未設定を選んだら削除）。AIが毎回の回答で参照する"""
    notes = [n for n in load_user_memory(username) if not n.startswith(RANK_PREFIXES)]
    if rank and rank != RANK_UNSET:
        notes.insert(0, f"段位: {rank}")
    save_user_memory(username, notes)

TITLE_PREFIXES = ("称号:", "称号：")
TITLE_CHOICES = [RANK_UNSET, "錬士", "教士", "範士"]

def get_user_title(username: str) -> str:
    """カルテに保存されている称号（錬士・教士・範士）を返す（なければ未設定）"""
    for n in load_user_memory(username):
        if n.startswith(TITLE_PREFIXES):
            val = n.split(":", 1)[-1].split("：", 1)[-1].strip()
            return val or RANK_UNSET
    return RANK_UNSET

def set_user_title(username: str, title: str):
    """称号をカルテに保存（未設定を選んだら削除）"""
    notes = [n for n in load_user_memory(username) if not n.startswith(TITLE_PREFIXES)]
    if title and title != RANK_UNSET:
        notes.insert(1 if notes and notes[0].startswith(RANK_PREFIXES) else 0, f"称号: {title}")
    save_user_memory(username, notes)

# ==================== ユーザー別の詳細設定（メモリーのON/OFFなど） ====================
USER_SETTINGS_DIR = os.path.join(os.path.dirname(__file__), "data", "user_settings")
ANSWER_STYLES = ["簡潔", "標準", "詳しく"]
_DEFAULT_USER_SETTINGS = {"memory_enabled": True, "auto_learn": True, "ref_history": False, "answer_style": "標準"}

def load_user_settings(username: str) -> dict:
    """そのユーザーだけの詳細設定を読み込む（未設定の項目は初期値）"""
    data = dict(_DEFAULT_USER_SETTINGS)
    try:
        with open(user_data_file(USER_SETTINGS_DIR, username), "r", encoding="utf-8") as fp:
            saved = json.load(fp)
        for k in data:
            if k in saved:
                data[k] = saved[k]
    except Exception:
        pass
    if data["answer_style"] not in ANSWER_STYLES:
        data["answer_style"] = "標準"
    return data

def save_user_settings(username: str, data: dict):
    try:
        with open(user_data_file(USER_SETTINGS_DIR, username), "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass
    _sb_upsert_user_data(username, "settings", "", data)


USER_BIOMECH_DIR = os.path.join(os.path.dirname(__file__), "data", "user_biomech")


def load_user_biomech_profile(username: str) -> dict[str, Any]:
    """ユーザー個人のバイオメカニクス設定・体格キャリブレーション・過去サマリーを読み込む"""
    u = (username or "default").strip() or "default"
    try:
        path = user_data_file(USER_BIOMECH_DIR, u)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fp:
                loaded = json.load(fp)
            if isinstance(loaded, dict):
                return loaded
    except Exception:
        pass
    return {}


def save_user_biomech_profile(username: str, data: dict[str, Any]) -> None:
    """ユーザー個人のバイオメカニクス設定・履歴（動画や画像は保存せず数値サマリーのみ）を保存する"""
    u = (username or "default").strip() or "default"
    try:
        with open(user_data_file(USER_BIOMECH_DIR, u), "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass
    _sb_upsert_user_data(u, "biomech_profile", "", data)


def build_user_biomech_profile(username: str) -> dict[str, Any]:
    """ユーザーの段位・称号・稽古カルテ・蓄積体格EMAから、個人最適化された解析パラメータを生成する"""
    u = (username or "default").strip() or "default"
    saved = load_user_biomech_profile(u)
    rank_str = get_user_rank(u) if u != "default" else "未設定"
    title_str = get_user_title(u) if u != "default" else "未設定"
    memories = load_user_memory(u) if u != "default" else []
    mem_text = " ".join(str(m) for m in memories)

    if any(k in rank_str for k in ("五段", "六段", "七段", "八段", "九段", "十段")) or title_str in ("錬士", "教士", "範士"):
        tier = "高段者"
        hayake_thr = 2.6
        tilt_tol, elbow_tol, twist_tol = 2.8, 3.5, 3.5
        trunk_roll_tol, trunk_pitch_tol = 3.0, 3.5
    elif any(k in rank_str for k in ("参段", "四段")):
        tier = "中級・中堅"
        hayake_thr = 2.0
        tilt_tol, elbow_tol, twist_tol = 3.5, 4.2, 4.2
        trunk_roll_tol, trunk_pitch_tol = 3.5, 4.0
    else:
        tier = "入門・初段〜弐段"
        hayake_thr = 1.3
        tilt_tol, elbow_tol, twist_tol = 4.5, 5.5, 5.5
        trunk_roll_tol, trunk_pitch_tol = 4.5, 5.0

    if any(w in mem_text for w in ("早気", "はやけ", "会が短い", "すぐ離")):
        hayake_thr = max(hayake_thr, 2.2)

    profile: dict[str, Any] = {
        "username": u,
        "rank": rank_str,
        "title": title_str,
        "skill_tier": tier,
        "hayake_threshold_sec": round(hayake_thr, 2),
        "tilt_tol_deg": tilt_tol,
        "elbow_tol_cm": elbow_tol,
        "twist_tol_deg": twist_tol,
        "trunk_roll_tol_cm": trunk_roll_tol,
        "trunk_pitch_tol_cm": trunk_pitch_tol,
        "torikake_outward_tol_cm": 12.0 if tier == "入門・初段〜弐段" else 10.0,
        "profile_label": f"{tier}（{rank_str}{'・' + title_str if title_str != '未設定' else ''}）",
    }
    for ck in ("calibrated_height_scale", "calibrated_shoulder_width_scale", "calibrated_draw_length_ratio"):
        if isinstance(saved.get(ck), (int, float)) and float(saved[ck]) > 0:
            profile[ck] = float(saved[ck])
    if isinstance(saved.get("history_records"), list):
        profile["history_count"] = len(saved["history_records"])
    return profile


def update_user_biomech_profile(
    username: str,
    muscle_scores: dict | None,
    posture_3d: dict | None,
) -> None:
    """解析完了後に体格EMAと匿名数値サマリー（最大30件）をユーザー別に更新保存する"""
    u = (username or "default").strip() or "default"
    if not u or u == "default":
        return
    saved = load_user_biomech_profile(u)
    p3 = posture_3d if isinstance(posture_3d, dict) else {}
    ms = muscle_scores if isinstance(muscle_scores, dict) else {}

    for src_k, dst_k, lo, hi in (
        ("height_scale", "calibrated_height_scale", 0.80, 1.25),
        ("shoulder_width_scale", "calibrated_shoulder_width_scale", 0.80, 1.25),
        ("draw_length_ratio", "calibrated_draw_length_ratio", -15.0, 15.0),
    ):
        val = p3.get(src_k)
        if isinstance(val, (int, float)) and lo <= float(val) <= hi:
            prev = saved.get(dst_k)
            if isinstance(prev, (int, float)) and lo <= float(prev) <= hi:
                saved[dst_k] = round(float(prev) * 0.70 + float(val) * 0.30, 3)
            else:
                saved[dst_k] = round(float(val), 3)

    if ms:
        hist = list(saved.get("history_records") or [])
        hist.append({
            "ts": int(time.time()),
            "muscle_scores": {k: float(v) for k, v in ms.items() if isinstance(v, (int, float))},
            "kai_sway_cm": float(p3["kai_sway_cm"]) if isinstance(p3.get("kai_sway_cm"), (int, float)) else None,
            "kai_duration_sec": float(p3["kai_duration_sec"]) if isinstance(p3.get("kai_duration_sec"), (int, float)) else None,
        })
        saved["history_records"] = hist[-30:]

    save_user_biomech_profile(u, saved)

def _on_user_setting_change():
    user = st.session_state.get("logged_in_user", "default")
    save_user_settings(user, {
        "memory_enabled": bool(st.session_state.get("sb_set_mem", True)),
        "auto_learn": bool(st.session_state.get("sb_set_auto", True)),
        "ref_history": bool(st.session_state.get("sb_set_ref", False)),
        "answer_style": st.session_state.get("sb_set_style") or "標準",
    })

def _pick_one(label: str, options: list, key: str, on_change, help_text: str = ""):
    """プルダウンはポップアップ内で開けないことがあるため、タップで選べるボタン形式にする"""
    if hasattr(st, "pills"):
        st.pills(label, options, selection_mode="single", key=key, on_change=on_change, help=help_text or None)
    else:
        st.radio(label, options, index=None, key=key, on_change=on_change, horizontal=True, help=help_text or None)

def _add_memory_from_input():
    """入力欄の内容を記憶に追加する。複数行なら1行ずつ別の記憶にする。追加後は入力欄を空にする"""
    user = st.session_state.get("logged_in_user", "default")
    raw = st.session_state.get("new_mem_pop", "") or ""
    for line in raw.splitlines():
        line = line.strip()
        if line:
            add_user_memory_item(user, line[:2000])
    st.session_state["new_mem_pop"] = ""

def _on_title_change():
    set_user_title(st.session_state.get("logged_in_user", "default"), st.session_state.get("sb_title_select") or RANK_UNSET)

def _on_rank_change():
    set_user_rank(st.session_state.get("logged_in_user", "default"), st.session_state.get("sb_rank_select") or RANK_UNSET)

def add_user_memory_item(username: str, note_text: str):
    """手動または自動で記憶を1つ追加"""
    clean_text = note_text.strip()
    if not clean_text:
        return
    notes = load_user_memory(username)
    # 段位は1件だけ持つ（AIの自動抽出や手動入力で新しい段位が来たら置き換える）
    if clean_text.startswith(RANK_PREFIXES):
        notes = [n for n in notes if not n.startswith(RANK_PREFIXES)]
        notes.append(clean_text)
        save_user_memory(username, notes)
        return
    # 称号（錬士・教士・範士）も1件だけ持つ
    if clean_text.startswith(TITLE_PREFIXES):
        notes = [n for n in notes if not n.startswith(TITLE_PREFIXES)]
        notes.append(clean_text)
        save_user_memory(username, notes)
        return
    # 重複防止
    if clean_text not in notes:
        notes.append(clean_text)
        save_user_memory(username, notes)

def remove_user_memory_item(username: str, index: int):
    """特定の記憶を削除"""
    notes = load_user_memory(username)
    if 0 <= index < len(notes):
        notes.pop(index)
        save_user_memory(username, notes)

def clear_all_user_memory(username: str):
    """すべての記憶を完全消去"""
    save_user_memory(username, [])

def _build_card_section(username: str) -> str:
    """プロンプトに注入する射手カルテ形式のテキストを生成"""
    notes = load_user_memory(username)
    if not notes:
        return ""
    bullet_points = "\n".join([f"・{item}" for item in notes])
    return (
        f"【射手カルテ（あなたがこの射手について記憶しているパーソナル情報）】\n"
        f"{bullet_points}\n"
        f"※上記の射手情報（使用弓具・弓力・目標・抱えている課題など）を熟知している前提で、"
        f"これまでの稽古の文脈に寄り添い、射手にとって最適なアドバイスを行ってください。\n"
        + ("※射手の段位・称号（錬士・教士・範士）に合わせて、説明の難しさや用語の深さ、次に目指す課題を調整してください。\n" if any(n.startswith(RANK_PREFIXES + TITLE_PREFIXES) for n in notes) else "")
        + "\n"
    )

def build_memory_prompt_section(username: str) -> str:
    """AIに渡すカルテ・過去の相談テーマ。そのユーザー本人の設定（メモリーON/OFF、過去の会話の参照）に従う"""
    cfg = load_user_settings(username)
    is_guest = bool(st.session_state.get("is_guest"))
    if not is_guest and username and username not in ("default", "archer"):
        out = (
            f"【相談者のID・呼び名】\n"
            f"この射手のID名は「{username}」です。"
            f"呼びかける際は「〇〇さん」「○○さん」などの伏せ字・プレースホルダーは絶対に使わず、「{username}さん」と呼びかけてください。\n\n"
        )
    else:
        out = (
            "【相談者の呼び名】\n"
            "呼びかける際は「〇〇さん」「○○さん」などの伏せ字・プレースホルダーは絶対に使わず、自然な二人称で語りかけてください。\n\n"
        )
    if cfg["memory_enabled"]:
        out += _build_card_section(username)
    if cfg["ref_history"]:
        try:
            cur_id = st.session_state.get("current_session_id")
            titles = [x["title"] for x in get_all_sessions() if x.get("id") != cur_id and x.get("title")][:8]
        except Exception:
            titles = []
        if titles:
            out += ("【この射手の最近の相談テーマ（過去の会話・参考情報）】\n"
                    + "\n".join(f"・{t}" for t in titles)
                    + "\n※これまでの相談の流れを踏まえて回答してよいですが、無関係なら触れなくて構いません。\n\n")
    return out

def auto_extract_and_save_memory(username: str, user_text: str, api_key: str) -> list[str]:
    """ユーザーの発言から弓道に関する自己情報（弓力・段位・悩みなど）をAIが自動抽出し記憶に追加。抽出した項目一覧を返す。"""
    if not api_key or not user_text or len(user_text.strip()) < 4:
        return []
    _cfg = load_user_settings(username)
    if not (_cfg["memory_enabled"] and _cfg["auto_learn"]):
        return []
    trigger_words = ["弓力", "kg", "キロ", "段", "級", "高校", "大学", "部活", "矢尺", "cm", "流派", "直心", "肥後", "グラス", "カーボン", "早気", "もたれ", "手の内", "審査", "大会", "歴", "年目", "錬士", "教士", "範士", "称号"]
    if not any(w in user_text for w in trigger_words):
        return []

    new_items = []
    try:
        client = genai.Client(api_key=api_key)
        extract_prompt = f"""
以下は弓道の射手が発言したテキストです。
射手のプロフィール、使用弓具（弓力・弓の種類・矢尺など）、段位・所属、抱えている射癖や悩み、目標など、
今後AIが指導する上で【覚えておくべき永続的な個人情報】があれば、1〜2個の簡潔な箇条書き（各20文字以内）で抽出してください。
新しい個人情報や設定がない場合は「なし」とだけ答えてください。

【発言テキスト】:
{user_text}

段位が分かる場合は必ず「段位: 参段」の形式（段位: ＋段・級だけ）、
称号（錬士・教士・範士）が分かる場合は「称号: 錬士」の形式で出力してください。

【出力形式の例】:
・弓力: 14kg (直心II)
・段位: 参段
・目標: 四段審査の合格
"""
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=extract_prompt
        )
        if response.text and "なし" not in response.text:
            lines = [line.strip().lstrip("・-*\t ") for line in response.text.split("\n") if line.strip()]
            for item in lines:
                if item and not item.startswith("なし") and len(item) <= 40:
                    add_user_memory_item(username, item)
                    new_items.append(item)
    except Exception:
        pass
    return new_items

# ==================== ChatGPT風 カスタム指示（Custom Instructions） ====================
CUSTOM_INSTR_DIR = os.path.join(os.path.dirname(__file__), "data", "custom_instructions")

def get_custom_instructions_path(username: str) -> str:
    return user_data_file(CUSTOM_INSTR_DIR, username)

def load_custom_instructions(username: str) -> dict:
    """ユーザー独自のカスタム指示を取得"""
    path = get_custom_instructions_path(username)
    if not os.path.exists(path):
        return {"profile": "", "response_pref": ""}
    try:
        with open(path, "r", encoding="utf-8") as fp:
            return json.load(fp)
    except Exception:
        return {"profile": "", "response_pref": ""}

def save_custom_instructions(username: str, profile: str, response_pref: str):
    """ユーザー独自のカスタム指示を保存"""
    path = get_custom_instructions_path(username)
    now_str = time.strftime("%Y-%m-%d %H:%M")
    data = {
        "profile": profile.strip(),
        "response_pref": response_pref.strip(),
        "updated_at": now_str
    }
    try:
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass
    _sb_upsert_user_data(username, "custom_instr", "", data, now_str)

def build_custom_instructions_prompt(username: str) -> str:
    """プロンプトに注入するカスタム指示ブロックを生成"""
    inst = load_custom_instructions(username)
    profile = inst.get("profile", "").strip()
    resp_pref = inst.get("response_pref", "").strip()
    _style = load_user_settings(username)["answer_style"]
    _style_txt = {
        "簡潔": "回答は要点だけを短く（目安300字以内）まとめ、長い前置きや繰り返しは省いてください。",
        "詳しく": "回答は丁寧に詳しく、理由・体の使い方・道場でできる練習方法まで具体的に説明してください。",
    }.get(_style, "")
    if not profile and not resp_pref and not _style_txt:
        return ""
    parts = []
    if _style_txt:
        parts.append(f"【回答の長さ・詳しさ（射手の設定）】\n{_style_txt}")
    if profile:
        parts.append(f"【射手自身について知っておくべき追加事項】\n{profile}")
    if resp_pref:
        parts.append(f"【射手が希望するAIの応答スタイル・特別ルール】\n{resp_pref}")
    parts.append("※上記は、いま話している射手本人が設定した内容です。この射手への回答では必ず反映し、守ってください（他の射手の情報は一切使いません）。")
    return "\n\n" + "\n\n".join(parts) + "\n\n"

# ==================== 会話履歴の管理（名前変更・削除・スマート要約） ====================

def rename_session(session_id: str, new_title: str):
    """セッションのタイトルを変更"""
    if not new_title.strip():
        return
    h_dir = get_current_history_dir()
    path = os.path.join(h_dir, f"{session_id}.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fp:
                data = json.load(fp)
            data["title"] = new_title.strip()
            now_epoch = time.time()
            data["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_epoch))
            data["updated_at_epoch"] = now_epoch
            _write_json_atomically(path, data)
            _cur_u = st.session_state.get("logged_in_user", "default")
            if is_supabase_enabled():
                if not _sb_upsert_user_data(_cur_u, "session", session_id, data, data.get("updated_at", "")):
                    st.session_state["_history_cloud_save_failed"] = True
                else:
                    st.session_state.pop("_history_cloud_save_failed", None)
        except Exception:
            pass

def delete_session(session_id: str):
    """セッションを削除"""
    h_dir = get_current_history_dir()
    path = os.path.join(h_dir, f"{session_id}.json")
    if os.path.exists(path):
        try:
            os.remove(path)
        except Exception:
            pass
    _cur_u = st.session_state.get("logged_in_user", "default")
    _sb_delete_user_data(_cur_u, "session", session_id)

def generate_smart_title(user_text: str, api_key: str) -> str:
    """ChatGPT風：最初の質問内容からAIが12文字前後の的確なタイトルを自動生成"""
    if not user_text:
        return "弓道稽古録"
    if not api_key:
        return user_text[:15] + ("..." if len(user_text) > 15 else "")
    try:
        client = genai.Client(api_key=api_key)
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=f"以下の弓道の質問から、ChatGPTの会話履歴一覧に並ぶような簡潔で分かりやすいタイトル（日本語10〜15文字程度・カギカッコや句読点なし）を1つだけ作成してください。\n\n質問: {user_text}"
        )
        if res.text:
            return res.text.strip().replace("「", "").replace("」", "").replace("『", "").replace("』", "")[:20]
    except Exception:
        pass
    return user_text[:15] + ("..." if len(user_text) > 15 else "")


# ==================== 会話履歴の永続化・記録機能 ====================

def get_all_sessions():
    # ログインユーザー専用の稽古セッション一覧を取得
    h_dir = get_current_history_dir()
    files = [f for f in os.listdir(h_dir) if f.endswith(".json")]
    sessions = []
    for f in files:
        path = os.path.join(h_dir, f)
        try:
            with open(path, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                sessions.append({
                    "id": data.get("id", f.replace(".json", "")),
                    "title": data.get("title", "無題の稽古録"),
                    "updated_at": data.get("updated_at", ""),
                    "path": path
                })
        except Exception:
            pass
    sessions.sort(key=lambda s: s["updated_at"], reverse=True)
    return sessions

def group_sessions_by_date(sessions: list) -> dict:
    """YUMIQAUI：会話履歴を『今日』『過去7日間』『先月』『それ以前』に分類"""
    import datetime
    today = datetime.date.today()
    seven_days_ago = today - datetime.timedelta(days=7)
    thirty_days_ago = today - datetime.timedelta(days=30)
    
    groups = {
        "今日": [],
        "過去7日間": [],
        "先月": [],
        "それ以前": []
    }
    
    for s in sessions:
        up_str = s.get("updated_at", "")
        try:
            s_date = datetime.datetime.strptime(up_str.split()[0], "%Y-%m-%d").date()
            if s_date == today:
                groups["今日"].append(s)
            elif s_date >= seven_days_ago:
                groups["過去7日間"].append(s)
            elif s_date >= thirty_days_ago:
                groups["先月"].append(s)
            else:
                groups["それ以前"].append(s)
        except Exception:
            groups["今日"].append(s)
            
    return {k: v for k, v in groups.items() if v}

def load_session_messages(session_id: str):
    """セッションIDからメッセージ履歴を復元"""
    h_dir = get_current_history_dir()
    path = os.path.join(h_dir, f"{session_id}.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                return data.get("messages", [])
        except Exception:
            pass
    return None

def save_current_session(session_id: str, messages: list, custom_title: str = None):
    """現在の会話履歴を自動保存（既存タイトルや手動命名を保護）"""
    if not messages:
        return
    h_dir = get_current_history_dir()
    path = os.path.join(h_dir, f"{session_id}.json")

    existing_title = None
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fp:
                existing_title = json.load(fp).get("title")
        except Exception:
            pass

    if custom_title:
        title = custom_title
    elif existing_title and existing_title not in ("弓道相談・稽古録", "無題の稽古録"):
        title = existing_title
    else:
        title = "弓道稽古録"
        for m in messages:
            if m["role"] == "user":
                first_text = m.get("content", "").replace("🎥 **射形分析をお願いします**\n\n【気になっていること】: ", "").strip()
                first_line = first_text.split("\n")[0]
                if first_line:
                    title = first_line[:16] + ("..." if len(first_line) > 16 else "")
                break

    now_epoch = time.time()
    now_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_epoch))
    data = {
        "id": session_id,
        "title": title,
        "updated_at": now_str,
        "updated_at_epoch": now_epoch,
        "messages": messages
    }
    _write_json_atomically(path, data)
    _cur_u = st.session_state.get("logged_in_user", "default")
    if is_supabase_enabled():
        if _sb_upsert_user_data(_cur_u, "session", session_id, data, now_str):
            st.session_state.pop("_history_cloud_save_failed", None)
        else:
            st.session_state["_history_cloud_save_failed"] = True


def export_session_to_text(messages: list) -> str:
    """会話履歴を読みやすいテキスト・Markdownに整形"""
    output = []
    output.append("# 🏹 YUMIQA 稽古録\n")
    output.append(f"記録日時: {time.strftime('%Y年%m月%d日 %H:%M')}\n")
    output.append("=" * 45 + "\n")
    
    for m in messages:
        if m["role"] == "user":
            output.append("\n【あなた】")
            if "file_name" in m:
                output.append(f"[添付ファイル: {m['file_name']}]")
            output.append(m.get("content", "") + "\n")
        else:
            char_name = m.get("char", "AIアドバイザー")
            output.append(f"\n【{char_name}】")
            output.append(m.get("content", "") + "\n")
        output.append("-" * 35)
        
    return "\n".join(output)

# 模擬応答用辞書（APIキー未設定時でも楽しめる弓道知識ベース）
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
    }
}

# ==================== 利用規約・プライバシーポリシー（YUMIQA専用） ====================
TERMS_OF_SERVICE_MD = """
**最終改定日：2026年11月30日**

本利用規約（以下「本規約」といいます）は、弓道AI「YUMIQA」（以下「本サービス」といいます）の利用条件を定めるものです。本サービスを利用（ログイン、新規登録、またはゲスト利用を含みます）することにより、利用者は本規約に同意したものとみなします。

### 第1条（本サービスの内容・位置づけ）
1. 本サービスは、生成AI（Google Gemini API 等）および学術論文知見を用いて、弓道に関する相談応答、射技・動画・画像の解析、3D姿勢・筋活動バランスの可視化等を提供する稽古支援ツールです。
2. 本サービスの出力・解析結果は稽古の参考情報であり、**医療行為、リハビリテーション診断、または公式の段級位審査基準を代替するものではありません**。
3. 弓道は弓具の張力や矢の飛翔を伴う武道です。実際の射技修正、身体の痛み・不調への対処、および道場での安全管理については、**必ず所属道場の先生・師範や医療機関の指導を優先**してください。

### 第2条（アカウント管理および利用制限）
1. 利用者は、自己の責任においてログインID・パスワードを適切に管理するものとします。
2. ゲスト利用にはチャット回数制限等の機能制限があります。
3. 不正アクセスや連続ログイン失敗が検知された場合、セキュリティ保護のため一時的に利用を制限することがあります。

### 第3条（入力データ・アップロード動画／画像の権利と禁止事項）
1. 利用者が本サービスに入力するテキストやアップロードする動画・画像（以下「ユーザーコンテンツ」といいます）の権利は、利用者または正当な権利者に留保されます。
2. 利用者は、本サービスの利用にあたり、以下の行為を行ってはなりません。
   - **他人の顔や姿が写り込んだ動画・画像を、本人の許可なくアップロードする行為（肖像権・プライバシー権の侵害）**
   - 第三者の著作権、商標権、名誉権その他の権利を侵害する情報の入力・送信
   - 本人または第三者の機微な個人情報（住所、電話番号、本名以外の識別情報、決済情報等）を不必要に入力する行為
   - 法令・公序良俗に反する行為、わいせつ・暴力的な画像や動画の送信
   - 本サービスまたは外部APIに対するリバースエンジニアリング、不正アクセス、過度な負荷をかける行為

### 第4条（AI生成物・解析結果の不確実性と免責）
1. 生成AIの特性上、回答や解析結果（3D骨格・筋活動スコア・引用情報を含む）には誤差や誤り（ハルシネーション）が含まれる場合があります。運営者はその正確性、完全性、有用性、特定目的への適合性を一切保証しません。
2. 利用者が本サービスの助言や解析結果に基づいて行った稽古・判断により生じた怪我、弓具の破損、トラブルその他の損害について、運営者は一切の責任を負いません。
3. 外部API（Google Gemini API）、クラウド基盤（Supabase、Streamlit Cloud）の障害、仕様変更、メンテナンス等によるサービスの中断・遅延・データ消失について、運営者は責任を負いません。

### 第5条（規約の変更）
運営者は、必要に応じて本規約を変更できるものとします。変更後の規約は本サービス上に表示した時点から効力を生じるものとします。
"""

PRIVACY_POLICY_MD = """
**最終改定日：2026年11月30日**

弓道AI「YUMIQA」（以下「本サービス」といいます）は、利用者のプライバシーを尊重し、個人情報保護法および電気通信事業法（外部送信規律）等の関連法令に配慮して利用者情報を適切に取り扱います。

### 第1条（取得・保存する情報）
本サービスでは、機能提供のために以下の情報を取り扱います。
1. **アカウント情報**：ログインID、表示名、ソルト付きPBKDF2-SHA256でハッシュ化されたパスワード（平文パスワードは保存しません）。
2. **会話・稽古記録**：チャット履歴、射手カルテ（段位・弓力・課題メモ等）、カスタム指示、表示設定（テーマ・文字サイズ）。
3. **アップロードされた動画・画像**：フォーム解析のために一時的にアップロードされるメディアデータ。
4. **フィードバック・学習統計ログ**：回答に対する👍／👎評価、改善メモ、質問概要、推定スコア等の統計情報（動画・画像本体やパスワードは含まれません）。
5. **端末・セッション情報**：ログイン状態維持のためのトークン、ブラウザの Cookie / localStorage、不正アクセス防止のための接続元情報。

### 第2条（利用目的）
取得した情報は、以下の目的にのみ利用します。
1. 本サービスの提供、本人認証、自動ログイン維持および会話履歴の複数端末同期のため
2. AIによる弓道相談応答、動画・画像の射技解析および3D姿勢可視化の実行のため
3. フィードバック（👍／👎・改善メモ）を活用した回答品質・精度の継続的改善のため
4. 不正ログイン（総当たり攻撃等）の防止およびセキュリティ維持のため

### 第3条（動画・画像データの取り扱いと自動削除）
アップロードされた動画・画像は、AI解析のために一時処理された後、**解析完了後ただちにサーバー上の一時ファイルおよび Google Gemini Files API 上から自動削除**されます。利用者の動画・画像が本サービスのデータベースに永続保存されたり、他の利用者に公開されたりすることはありません。

### 第4条（外部サービスへの送信・委託（外部送信規律に関する公表））
本サービスは機能提供のため、以下の外部事業者のサービス・APIを利用しています。
1. **Google LLC（Google Gemini API / Google Search Grounding）**
   - 送信情報：入力テキスト、射手カルテの要約、解析対象の動画・画像
   - 利用目的：AI回答生成、射技解析、学術論文等のWeb検索による裏取り調査
   - ※ API利用におけるデータの取り扱いは Google の API 利用規約・プライバシーポリシーに準拠します。
2. **Supabase, Inc.（クラウドデータベース）**
   - 送信情報：アカウント認証情報（ハッシュ化済み）、会話履歴、射手カルテ、設定、フィードバック学習ログ
   - 利用目的：クラウド永続化および複数端末間でのデータ同期
3. **Snowflake Inc.（Streamlit Community Cloud）**
   - 送信情報：アクセスリクエスト・セッション通信情報
   - 利用目的：Webアプリケーションのホスティングおよび配信
4. **Google LLC（Google Fonts）**
   - 送信情報：Webフォント読み込み時の一般的なブラウザ接続情報
   - 利用目的：画面フォントの表示

### 第5条（安全管理措置とデータの削除）
1. 通信には HTTPS（SSL/TLS）暗号化を使用し、パスワードは復元不可能な形式でハッシュ化保存しています。
2. 利用者は、アプリ内の機能からいつでも会話履歴や射手カルテを削除できます。

### 第6条（個人情報の入力に関するご注意）
AIへの相談文や動画・画像には、氏名・住所・連絡先などの**不要な個人情報や、許可のない第三者の姿を含めないよう**ご注意ください。
"""

def _legal_dialog_style() -> str:
    """規約・プライバシーダイアログの配色を、CSS変数に頼らず直接指定する。
    （ライト設定なのにダイアログだけ真っ黒になる／文字が背景に溶ける問題の対策）
    選択中のテーマ（ライト／ダーク／自動）に合わせて背景と文字色を必ず対にする。
    ※stPopoverBody の role="dialog" に干渉しないよう div[data-testid="stDialog"] 配下に限定する。"""
    def _rules(bg, fg, accent, on_accent, link, color_scheme):
        surf = ('html body div[data-testid="stDialog"] > div, '
                'html body div[data-testid="stDialog"] div[role="dialog"], '
                'html body div[data-testid="stDialog"] div[role="dialog"] > div')
        inner = ('html body div[data-testid="stDialog"] [data-testid="stVerticalBlock"], '
                 'html body div[data-testid="stDialog"] [data-testid="stVerticalBlockBorderWrapper"], '
                 'html body div[data-testid="stDialog"] [data-testid="stElementContainer"], '
                 'html body div[data-testid="stDialog"] .legal-doc-wrap')
        text = ('html body div[data-testid="stDialog"] .legal-doc-wrap, html body div[data-testid="stDialog"] .legal-doc-wrap *, '
                'html body div[data-testid="stDialog"] h1, html body div[data-testid="stDialog"] h2, html body div[data-testid="stDialog"] h3, '
                'html body div[data-testid="stDialog"] header, html body div[data-testid="stDialog"] header *, '
                'html body div[data-testid="stDialog"] [data-testid="stDialogTitle"]')
        return (
            f'{surf}{{background:{bg} !important;background-color:{bg} !important;color:{fg} !important;color-scheme:{color_scheme} !important;opacity:1 !important;}}'
            f'{inner}{{background:transparent !important;background-color:transparent !important;color:{fg} !important;}}'
            f'{text}{{color:{fg} !important;}}'
            f'html body div[data-testid="stDialog"] .legal-doc-wrap a{{color:{link} !important;}}'
            f'html body div[data-testid="stDialog"] .legal-doc-wrap h3{{border-left-color:{accent} !important;}}'
            f'html body div[data-testid="stDialog"] button[aria-label="Close"], html body div[data-testid="stDialog"] button[aria-label="Close"] svg{{color:{fg} !important;fill:{fg} !important;}}'
            f'html body div[data-testid="stDialog"] button[data-testid="stBaseButton-primary"]{{background:{accent} !important;background-color:{accent} !important;color:{on_accent} !important;border:0 !important;}}'
            f'html body div[data-testid="stDialog"] button[data-testid="stBaseButton-primary"] *, html body div[data-testid="stDialog"] button[data-testid="stBaseButton-primary"] [data-testid="stMarkdownContainer"], html body div[data-testid="stDialog"] button[data-testid="stBaseButton-primary"] p{{background:transparent !important;background-color:transparent !important;color:{on_accent} !important;}}'
            f'html body div[data-testid="stDialog"] button[data-testid="stBaseButton-secondary"] *, html body div[data-testid="stDialog"] button[data-testid="stBaseButton-secondary"] [data-testid="stMarkdownContainer"]{{background:transparent !important;background-color:transparent !important;color:{fg} !important;}}'
        )
    light = _rules("#FFFFFF", "#171D1A", "#006950", "#FFFFFF", "#006950", "light")
    dark = _rules("#1B211E", "#DEE4DF", "#61DBB4", "#00382A", "#61DBB4", "dark")
    theme = st.session_state.get("ui_theme", "自動")
    if theme == "ライト":
        css = light
    elif theme == "ダーク":
        css = dark
    else:
        css = light + "@media (prefers-color-scheme: dark){" + dark + "}"
    return f"<style>{css}</style>"

@st.dialog("利用規約", width="large")
def show_terms_dialog():
    st.markdown(_legal_dialog_style(), unsafe_allow_html=True)
    with st.container(height=460, border=False):
        st.markdown(f'<div class="legal-doc-wrap">\n\n{TERMS_OF_SERVICE_MD}\n\n</div>', unsafe_allow_html=True)
    # 開いただけでは「確認済み」にしない。最後まで読んで「確認して閉じる」を押したときだけ確認済みにする
    if st.button("確認して閉じる", key="close_terms_dlg", type="primary", use_container_width=True):
        st.session_state["_read_terms"] = True
        st.rerun()

@st.dialog("プライバシーポリシー", width="large")
def show_privacy_dialog():
    st.markdown(_legal_dialog_style(), unsafe_allow_html=True)
    with st.container(height=460, border=False):
        st.markdown(f'<div class="legal-doc-wrap">\n\n{PRIVACY_POLICY_MD}\n\n</div>', unsafe_allow_html=True)
    if st.button("確認して閉じる", key="close_privacy_dlg", type="primary", use_container_width=True):
        st.session_state["_read_privacy"] = True
        st.rerun()

# ==================== ログイン画面・新規登録画面 ====================
GUEST_CHAT_LIMIT = 3  # ゲストが送れるチャット回数（ファイル添付は不可）
GUEST_USAGE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "guest_usage.json")

def _client_ip() -> str:
    """接続元IP。プロキシ経由なら X-Forwarded-For の先頭を使う。取得できなければ共通の枠 'unknown'。"""
    try:
        h = st.context.headers
        fwd = h.get("X-Forwarded-For") or h.get("X-Real-Ip")
        if isinstance(fwd, str) and fwd:
            return fwd.split(",")[0].strip()
    except Exception:
        pass
    try:
        ip = st.context.ip_address
        if isinstance(ip, str) and ip:
            return ip
    except Exception:
        pass
    return "unknown"

def _guest_key() -> str:
    # IPそのものは保存せず、ハッシュだけを保存する
    return hashlib.sha256(("kyudo-guest:" + _client_ip()).encode("utf-8")).hexdigest()

def _load_guest_usage() -> dict:
    try:
        with open(GUEST_USAGE_FILE, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def guest_used_count() -> int:
    """この接続元がゲストとして既に送ったチャット回数（サーバー側に保存。再読み込みでは戻らない）。"""
    return int(_load_guest_usage().get(_guest_key(), {}).get("count", 0))

def guest_consume_one():
    data = _load_guest_usage()
    key = _guest_key()
    entry = data.get(key, {"count": 0, "first_at": time.strftime("%Y-%m-%d %H:%M")})
    entry["count"] = int(entry.get("count", 0)) + 1
    entry["last_at"] = time.strftime("%Y-%m-%d %H:%M")
    data[key] = entry
    os.makedirs(os.path.dirname(GUEST_USAGE_FILE), exist_ok=True)
    tmp = GUEST_USAGE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, GUEST_USAGE_FILE)

# ---- ログイン状態の保持（URLクエリパラメータ + サーバー側トークン + Cookie/localStorage：ログアウトするまで永久維持） ----
LOGIN_COOKIE = "kyudo_auth"
LOGIN_COOKIE_MAX_AGE = 3153600000  # 100年（実質永久）
LOGIN_TOKENS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "login_tokens.json")

def _load_login_tokens() -> dict:
    try:
        with open(LOGIN_TOKENS_FILE, "r", encoding="utf-8") as fp:
            d = json.load(fp)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}

def _save_login_tokens(d: dict):
    os.makedirs(os.path.dirname(LOGIN_TOKENS_FILE), exist_ok=True)
    tmp = LOGIN_TOKENS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(d, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, LOGIN_TOKENS_FILE)

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def _get_auth_secret() -> bytes:
    """設定済みのサーバー秘密鍵を取得し、未設定時は署名を拒否する"""
    try:
        secret = str(st.secrets.get("AUTH_SECRET", "") or "").strip()
    except Exception:
        secret = ""
    if not secret:
        secret = os.environ.get("AUTH_SECRET", "").strip()
    if not secret:
        raise RuntimeError("AUTH_SECRET must be configured in Streamlit secrets or the environment.")
    return hashlib.sha256(f"yumiqa:{secret}".encode("utf-8")).digest()

def _ensure_restored_user(username: str):
    """users.json が初期化された場合でもユーザーを自動復元（クラウドに存在する本アカウントは上書きしない）"""
    uname = (username or "").strip().lower()
    if not uname:
        return
    if is_supabase_enabled() and _sb_get_user(uname):
        return
    users = _load_local_users()
    if uname not in users:
        pw_hash, salt = hash_password(secrets.token_urlsafe(24))
        user_obj = {
            "password_hash": pw_hash,
            "salt": salt,
            "display_name": "弓道家" if uname.startswith("archer_") else uname,
            "created_at": time.strftime("%Y-%m-%d %H:%M"),
            "restored": True,
        }
        users[uname] = user_obj
        _save_local_users(users)
        if is_supabase_enabled():
            _sb_upsert_user(uname, user_obj)

def issue_login_token(username: str, is_guest: bool = False) -> str:
    now = time.time()
    exp_time = int(now + 86400) if is_guest else 0
    payload = json.dumps({"u": username, "g": bool(is_guest), "exp": exp_time}, separators=(",", ":"))
    b64_payload = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(_get_auth_secret(), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    token = f"v2.{b64_payload}.{sig}"
    # 互換用ファイルにも保存（失敗してもv2トークン自体は有効）
    try:
        tokens = {k: v for k, v in _load_login_tokens().items() if v.get("exp", 0) == 0 or v.get("exp", 0) > now}
        tokens[_hash_token(token)] = {"user": username, "is_guest": is_guest, "exp": exp_time}
        _save_login_tokens(tokens)
    except Exception:
        pass
    return token

def verify_login_token(token: str):
    """トークンを検証し、(username, is_guest) を返す。無効なら (None, False)"""
    if not token:
        return None, False
    # 1) 自己完結型 HMAC トークン (v2.<payload>.<sig>)：サーバー再起動・再デプロイ後も永久有効
    if token.startswith("v2."):
        try:
            parts = token.split(".", 2)
            if len(parts) == 3:
                _, b64_payload, sig = parts
                expected_sig = hmac.new(_get_auth_secret(), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
                if hmac.compare_digest(sig, expected_sig):
                    padded = b64_payload + "=" * (-len(b64_payload) % 4)
                    data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
                    u = (data.get("u") or "").strip().lower()
                    is_guest = bool(data.get("g", False))
                    exp = data.get("exp", 0)
                    if exp > 0 and exp <= time.time():
                        return None, False
                    if u:
                        if not is_guest:
                            _ensure_restored_user(u)
                        return u, is_guest
        except Exception:
            return None, False
        return None, False
    # 2) 旧ファイルベーストークン（後方互換）
    entry = _load_login_tokens().get(_hash_token(token))
    if not entry:
        return None, False
    exp = entry.get("exp", 0)
    if exp > 0 and exp <= time.time():
        return None, False
    u = entry.get("user")
    is_guest = bool(entry.get("is_guest", False))
    if is_guest and u:
        return u, True
    if u and u in load_users():
        return u, False
    return None, False

def username_from_token(token: str):
    user, _ = verify_login_token(token)
    return user

def revoke_login_token(token: str):
    if not token:
        return
    tokens = _load_login_tokens()
    if tokens.pop(_hash_token(token), None) is not None:
        _save_login_tokens(tokens)

def _browser_login_cookie() -> str:
    try:
        return st.context.cookies.get(LOGIN_COOKIE, "") or ""
    except Exception:
        return ""

def _flush_cookie_js():
    """ブラウザにトークンを保存／削除する（ログイン・ログアウト直後の次の再実行で1回だけ出力）。
    localStorage と Cookie の両方を使う（どちらかが使えない環境でも動くように）。"""
    set_tok = st.session_state.pop("_cookie_set", None)
    clear = st.session_state.pop("_cookie_clear", False)
    set_theme = st.session_state.pop("_ui_theme_cookie_set", None)
    if not (set_tok or clear or set_theme):
        return
    if set_tok:
        # ログイン成功トークン＋ユーザーフィンガープリント（app再起動後も自動ログインできるよう両方保存）
        _fp_user = st.session_state.get("logged_in_user", "")
        _fp_val = get_user_credential_fingerprint(_fp_user) if _fp_user else ""
        _is_g = bool(st.session_state.get("is_guest", False))
        _js_tok = json.dumps(str(set_tok))
        _js_u = json.dumps(str(_fp_user))
        _js_fp = json.dumps(str(_fp_val))
        _js_cookie = json.dumps(str(LOGIN_COOKIE))
        _js_enc_tok = json.dumps(urllib.parse.quote(str(set_tok), safe=""))
        _js_enc_u = json.dumps(urllib.parse.quote(str(_fp_user), safe=""))
        _save_last_js = "" if _is_g else (
            f"try{{P.localStorage.setItem('yumiqa_last_tok',{_js_tok});"
            f"P.localStorage.setItem('yumiqa_last_u',{_js_u});}}catch(e){{}}"
            f"try{{if(window.top&&window.top.localStorage){{window.top.localStorage.setItem('yumiqa_last_tok',{_js_tok});window.top.localStorage.setItem('yumiqa_last_u',{_js_u});}}}}catch(e){{}}"
            f"try{{var lc1='yumiqa_last_tok='+{_js_enc_tok}+'; path=/; max-age={LOGIN_COOKIE_MAX_AGE}; SameSite=Lax';"
            f"var lc2='yumiqa_last_u='+{_js_enc_u}+'; path=/; max-age={LOGIN_COOKIE_MAX_AGE}; SameSite=Lax';"
            "if(P.location.protocol==='https:'){lc1+='; Secure';lc2+='; Secure';}"
            "P.document.cookie=lc1;P.document.cookie=lc2;}catch(e){}"
        )
        js = (f"var P=window.parent;"
              f"try{{P.localStorage.setItem({_js_cookie},{_js_tok});}}catch(e){{}}"
              f"try{{var c={_js_cookie}+'='+{_js_enc_tok}+'; path=/; max-age={LOGIN_COOKIE_MAX_AGE}; SameSite=Lax';"
              "if(P.location.protocol==='https:'){c+='; Secure';}P.document.cookie=c;}catch(e){}"
              f"try{{P.localStorage.setItem('yumiqa_u',{_js_u});P.localStorage.setItem('yumiqa_fp',{_js_fp});}}catch(e){{}}"
              f"{_save_last_js}"
              f"try{{var AA=window.AndroidAuth||P.AndroidAuth||(window.top&&window.top.AndroidAuth);if(AA){{AA.saveAuth({_js_tok});}}}}catch(e){{}}"
              )
    elif clear:
        js = (f"var P=window.parent;"
              f"try{{P.localStorage.removeItem('{LOGIN_COOKIE}');P.localStorage.removeItem('yumiqa_u');P.localStorage.removeItem('yumiqa_fp');}}catch(e){{}}"
              f"try{{P.document.cookie='{LOGIN_COOKIE}=; path=/; max-age=0; SameSite=Lax';}}catch(e){{}}"
              f"try{{var AA=window.AndroidAuth||P.AndroidAuth||(window.top&&window.top.AndroidAuth);if(AA){{AA.clearAuth();}}}}catch(e){{}}"
              )
    else:
        js = "var P=window.parent;"
    if set_theme in THEME_CHOICES:
        theme_value = {"自動": "auto", "ライト": "light", "ダーク": "dark"}[set_theme]
        js += (
            f"try{{var tc='{UI_THEME_COOKIE}='+{json.dumps(theme_value)}+'; path=/; max-age=31536000; SameSite=Lax';"
            "if(P.location.protocol==='https:'){tc+='; Secure';}P.document.cookie=tc;}catch(e){}"
        )
    with st.container(key="cookie_sync_slot"):
        components.html(f"<script>{js}</script>", height=0)

def _restore_login_js():
    """リロード直後：localStorageにトークンまたはフィンガープリントがあれば、URLパラメータで渡して自動ログインさせる。"""
    js = (
        f"try{{var P=window.parent;"
        # まずトークンで復元を試みる
        f"var t=P.localStorage.getItem('{LOGIN_COOKIE}');"
        f"var u_name=P.localStorage.getItem('yumiqa_u');"
        f"var fp=P.localStorage.getItem('yumiqa_fp');"
        f"var url=new URL(P.location.href);"
        f"if(t&&!url.searchParams.get('auth')){{url.searchParams.set('auth',t);P.location.replace(url.toString());}}"
        # トークンがなければフィンガープリント（app再起動後の自動ログイン用）
        f"else if(!t&&u_name&&fp&&!url.searchParams.get('yumiqa_u')){{url.searchParams.set('yumiqa_u',u_name);url.searchParams.set('yumiqa_fp',fp);P.location.replace(url.toString());}}"
        f"}}catch(e){{}}"
    )
    with st.container(key="cookie_sync_slot"):
        components.html(f"<script>{js}</script>", height=0)

def _query_login_token() -> str:
    try:
        v = st.query_params.get("auth", "") or st.query_params.get("_kt", "")
        return v if isinstance(v, str) else (v[0] if v else "")
    except Exception:
        return ""

def _query_fingerprint() -> tuple[str, str]:
    """URLパラメータからフィンガープリント認証情報を取得"""
    try:
        u = st.query_params.get("yumiqa_u", "")
        fp = st.query_params.get("yumiqa_fp", "")
        u = u if isinstance(u, str) else (u[0] if u else "")
        fp = fp if isinstance(fp, str) else (fp[0] if fp else "")
        return u, fp
    except Exception:
        return "", ""

def _complete_login(username: str, guest: bool = False, issue_token: bool = True):
    """ログイン成功時の共通処理。URLパラメータにトークンを保持しリロード時も維持。"""
    user_clean = username.strip().lower()
    auth_theme = st.session_state.pop("_auth_theme_override", None)
    if issue_token:
        tok = issue_login_token(user_clean, is_guest=guest)
        st.session_state["_cookie_set"] = tok
        st.query_params.pop("auth", None)
        st.query_params.pop("_kt", None)
    st.session_state.authenticated = True
    st.session_state.is_guest = guest
    st.session_state.logged_in_user = user_clean
    st.session_state.ui_theme = auth_theme if auth_theme in THEME_CHOICES else load_ui_theme(user_clean)
    save_ui_theme()
    st.session_state.sb_font_size_choice = load_user_font_size(user_clean)
    st.session_state.font_size_choice = st.session_state.sb_font_size_choice
    for k in ("current_session_id", "messages", "auth_mode", "app_view"):
        st.session_state.pop(k, None)
    st.rerun()

def _set_auth_mode(mode: str):
    st.session_state["auth_mode"] = mode

def _save_auth_ui_theme():
    theme = st.session_state.get("auth_ui_theme", "自動")
    if theme not in THEME_CHOICES:
        st.error("テーマを選び直してください。")
        return
    st.session_state["_auth_theme_override"] = theme
    st.session_state.ui_theme = theme
    save_ui_theme()

_AUTH_CSS = """
<style>
/* ---------- ログイン／新規登録：ChatGPT風（白地・中央カード・大きな角丸入力・黒の主ボタン） ---------- */
.st-key-auth_top {
    position: fixed; top: 22px; right: 48px; z-index: 20;
    display: flex !important; flex-direction: row !important; align-items: center !important;
    gap: 14px !important; width: auto !important;
}
.st-key-auth_top [data-testid="stElementContainer"] { width: auto !important; }
.st-key-auth_top .st-key-auth_ui_theme {
    width: 116px !important; min-width: 116px !important; flex: 0 0 116px !important;
}
.auth-top-text { font-size: 12px; color: var(--ink-secondary); white-space: nowrap; }
.st-key-auth_switch_top button {
    min-height: 44px !important; padding: 0 22px !important; border-radius: 12px !important;
    border: 1px solid var(--border-subtle) !important; background: var(--canvas) !important; box-shadow: none !important;
}
.st-key-auth_switch_top button p { font-size: 13px !important; font-weight: 500 !important; color: var(--ink-primary) !important; }
.st-key-auth_switch_top button:hover { background: var(--surface-1) !important; }

/* 入力欄：ChatGPTのように大きめの角丸・細い枠線 */
.st-key-login_card label p { font-size: 13px !important; font-weight: 500 !important; color: var(--ink-primary) !important; }
.st-key-login_card [data-testid="stTextInputRootElement"] {
    border: 1px solid var(--border-subtle) !important; border-radius: 12px !important;
    background: var(--canvas) !important; min-height: 48px !important; box-shadow: none !important; overflow: hidden;
}
.st-key-login_card [data-testid="stTextInputRootElement"]:focus-within { border-color: var(--ink-primary) !important; }
.st-key-login_card div[data-baseweb="input"], .st-key-login_card div[data-baseweb="base-input"] {
    background: transparent !important; border: 0 !important; min-height: 46px !important; box-shadow: none !important;
}
.st-key-login_card input { font-size: 15px !important; }

/* ボタン：主ボタンは黒の角丸、それ以外は白の枠線ボタン */
.st-key-login_card [data-testid="stBaseButton-primary"],
.st-key-login_card [data-testid="stBaseButton-primaryFormSubmit"] {
    background: var(--ink-primary) !important; border: 0 !important; border-radius: 12px !important;
    min-height: 48px !important; box-shadow: none !important;
}
.st-key-login_card [data-testid="stBaseButton-primary"] p,
.st-key-login_card [data-testid="stBaseButton-primaryFormSubmit"] p { color: var(--canvas) !important; font-size: 15px !important; font-weight: 500 !important; }
.st-key-login_card [data-testid="stBaseButton-primary"]:disabled,
.st-key-login_card [data-testid="stBaseButton-primaryFormSubmit"]:disabled { opacity: 0.32 !important; }
.st-key-login_card [data-testid="stBaseButton-secondary"] {
    background: var(--canvas) !important; border: 1px solid var(--border-subtle) !important;
    border-radius: 12px !important; min-height: 48px !important; box-shadow: none !important;
}
.st-key-login_card [data-testid="stBaseButton-secondary"] p { font-size: 14px !important; font-weight: 500 !important; color: var(--ink-primary) !important; }
.st-key-login_card [data-testid="stBaseButton-secondary"]:hover { background: var(--surface-1) !important; }
.st-key-login_card [data-testid="stBaseButton-secondary"]:disabled { opacity: 0.4 !important; }

/* ワンクリックログイン（ChatGPTの「Googleで続行」と同じ白い枠線ボタン） */
html body a#yumiqa-onetap-saved-btn {
    display: block; box-sizing: border-box; width: 100%; min-height: 48px; line-height: 46px; padding: 0 16px;
    text-align: center; text-decoration: none; border-radius: 12px !important;
    border: 1px solid var(--border-subtle) !important; background: var(--canvas) !important; color: var(--ink-primary) !important;
    font-size: 14px !important; font-weight: 500 !important; box-shadow: none !important;
}
html body a#yumiqa-onetap-saved-btn:hover { background: var(--surface-1) !important; }

/* 「または」の区切り線 */
.auth-or { display: flex; align-items: center; gap: 14px; margin: 16px 0 12px; color: var(--ink-muted); font-size: 12px; }
.auth-or::before, .auth-or::after { content: ""; flex: 1; height: 1px; background: var(--border-hairline); }

/* 「アカウントをお持ちでない方 新規登録」の行 */
.st-key-auth_alt {
    display: flex !important; flex-direction: row !important; justify-content: center !important; align-items: center !important;
    gap: 6px !important; margin-top: 6px;
}
.st-key-auth_alt [data-testid="stElementContainer"] { width: auto !important; }
.auth-alt-text { font-size: 12.5px; color: var(--ink-secondary); }
.st-key-auth_alt button p { font-size: 12.5px !important; font-weight: 600 !important; color: var(--ink-primary) !important; text-decoration: underline; }

/* 新規登録：規約の確認ブロック */
.auth-legal-head { font-size: 12.5px; line-height: 1.7; color: var(--ink-secondary); margin: 8px 0 8px; }
.auth-hint { font-size: 12px; color: var(--ink-muted); margin: -4px 0 8px; }
.auth-consent { text-align: center; font-size: 11.5px; line-height: 1.7; color: var(--ink-muted); margin: 14px 0 6px; }

/* 下部：利用規約・プライバシーポリシー（ページ末尾に配置。スクロールについてこない） */
.st-key-auth_footer {
    position: static; margin: 28px 0 24px;
    display: flex !important; flex-direction: row !important; justify-content: center !important; align-items: center !important; gap: 28px !important;
}
.st-key-auth_footer [data-testid="stElementContainer"] { width: auto !important; }
.st-key-login_show_terms button p, .st-key-login_show_privacy button p { font-size: 12px !important; }
@media (max-width: 640px) {
    .st-key-auth_top { right: 14px; top: 14px; }
    .auth-top-text { display: none; }
    .st-key-auth_footer { position: static; margin: 26px 0 24px; }
}
@media (max-width: 900px) {
    [data-testid="stMainBlockContainer"]:has(.login-wrap) {
        padding-top: calc(var(--device-safe-top, env(safe-area-inset-top, 0px)) + 20px) !important;
        padding-bottom: calc(var(--device-safe-bottom, env(safe-area-inset-bottom, 0px)) + 16px) !important;
    }
    [data-testid="stMainBlockContainer"]:has(.login-wrap) .login-wrap {
        margin: clamp(4px, 1vh, 8px) 0 12px !important;
    }
    [data-testid="stMainBlockContainer"]:has(.login-wrap) .st-key-login_card { padding: 16px !important; }
}
@media (min-width: 901px) {
    [data-testid="stMainBlockContainer"]:has(.login-wrap) { padding-top: 24px !important; }
    .login-wrap { margin: clamp(24px, 5vh, 48px) 0 16px !important; }
    .st-key-login_card { padding: 20px !important; }
}
@media (min-width: 901px) and (max-height: 820px) {
    [data-testid="stMainBlockContainer"]:has(.login-wrap) { padding-top: 0 !important; }
    .login-wrap { margin: -8px 0 0 !important; }
    .st-key-login_card { padding: 8px !important; }
    .st-key-login_card [data-testid="stTextInputRootElement"] { min-height: 44px !important; }
    .st-key-login_card div[data-baseweb="input"],
    .st-key-login_card div[data-baseweb="base-input"] { min-height: 42px !important; }
    .st-key-auth_footer { margin-top: 12px; margin-bottom: 12px; }
}
</style>
"""

def _render_login_form(slot=None):
    """ログイン：ワンクリックログイン（保存済みアカウント）＋ ユーザー名/パスワード"""
    _cookie_last_tok = ""
    try:
        _cookie_last_tok = st.context.cookies.get("yumiqa_last_tok", "") or ""
    except Exception:
        _cookie_last_tok = ""
    _saved_u, _saved_is_g = verify_login_token(_cookie_last_tok)
    _has_native_onetap = bool(_saved_u and not _saved_is_g)

    if _has_native_onetap:
        # サーバー側Cookieから有効なトークンを検出 → 本物のStreamlitボタンで即ログイン
        if st.button(f"「{_saved_u}」でワンクリックログイン", key="one_tap_saved_native",
                     icon=":material/bolt:", use_container_width=True):
            if slot is not None:
                slot.empty()
            _complete_login(_saved_u)
        st.markdown('<div class="auth-or"><span>または</span></div>', unsafe_allow_html=True)
    else:
        # Cookieがない場合（APK初回等）は localStorage のトークンを参照してワンクリックボタンを表示
        st.markdown("""
        <div id="yumiqa-onetap-saved-wrap" style="display:none; position:relative; z-index:100; pointer-events:auto;">
            <a id="yumiqa-onetap-saved-btn" href="#" target="_self">前回のアカウントでワンクリックログイン</a>
            <div class="auth-or"><span>または</span></div>
        </div>
        """, unsafe_allow_html=True)
        components.html("""
        <script>
        (function(){
            function getLS(k){
                try{ var v=window.parent.localStorage.getItem(k); if(v) return v; }catch(e){}
                try{ if(window.top&&window.top.localStorage){ var v2=window.top.localStorage.getItem(k); if(v2) return v2; } }catch(e){}
                return '';
            }
            function initSavedBtn(){
                try{
                    var P = window.parent;
                    var D = P.document;
                    var tok = getLS('yumiqa_last_tok') || getLS('kyudo_auth');
                    var u = getLS('yumiqa_last_u');
                    if(!tok || tok.indexOf('v2.') !== 0) return;
                    var wrap = D.getElementById('yumiqa-onetap-saved-wrap');
                    var btn = D.getElementById('yumiqa-onetap-saved-btn');
                    if(wrap && btn){
                        var uo = new URL(P.location.href);
                        uo.searchParams.delete('yumiqa_u');
                        uo.searchParams.delete('yumiqa_fp');
                        uo.searchParams.set('auth', tok);
                        btn.setAttribute('href', uo.toString());
                        if(u) btn.textContent = '「' + u + '」でワンクリックログイン';
                        wrap.style.display = 'block';
                    }
                }catch(e){}
            }
            initSavedBtn();
            setTimeout(initSavedBtn, 100);
            setTimeout(initSavedBtn, 400);
            setTimeout(initSavedBtn, 1000);
        })();
        </script>
        """, height=0)

    with st.form("login_form", clear_on_submit=False, border=False):
        uname = st.text_input("ユーザー名", placeholder="ユーザー名を入力")
        upass = st.text_input("パスワード", type="password", placeholder="パスワードを入力")
        submitted = st.form_submit_button("ログイン", use_container_width=True, type="primary")
    if submitted:
        _now_ts = time.time()
        _lock_until = float(st.session_state.get("_login_lock_until", 0.0) or 0.0)
        if _now_ts < _lock_until:
            _wait_sec = int(_lock_until - _now_ts) + 1
            st.error(f"ログイン試行回数が上限に達しました。あと {_wait_sec} 秒待ってから再試行してください。")
        elif uname and upass and authenticate_user(uname, upass):
            st.session_state.pop("_login_fail_count", None)
            st.session_state.pop("_login_lock_until", None)
            if slot is not None:
                slot.empty()
            _complete_login(uname)
        else:
            _fails = int(st.session_state.get("_login_fail_count", 0) or 0) + 1
            st.session_state["_login_fail_count"] = _fails
            if _fails >= 5:
                st.session_state["_login_lock_until"] = _now_ts + 60.0
                st.session_state["_login_fail_count"] = 0
                st.error("ログインに5回連続で失敗したため、セキュリティ保護のため60秒間ロックしました。")
            else:
                st.error("ユーザー名またはパスワードが正しくありません。")

    with st.container(key="auth_alt"):
        st.markdown('<span class="auth-alt-text">アカウントをお持ちでない方</span>', unsafe_allow_html=True)
        st.button("新規登録", key="goto_register", on_click=_set_auth_mode, args=("register",))

def _render_register_form(slot=None):
    """新規登録：利用規約・プライバシーポリシーを両方開いて確認 → 同意チェック → 作成、の順でしか進めない"""
    reg_name = st.text_input("ユーザー名", placeholder="英数字3文字以上", key="reg_name_val")
    reg_disp = st.text_input("表示名（任意）", placeholder="表示名を入力", key="reg_disp_val")
    reg_pass1 = st.text_input("パスワード", type="password", placeholder="6文字以上で入力", key="reg_pass1_val")
    reg_pass2 = st.text_input("パスワード（確認）", type="password", placeholder="もう一度入力", key="reg_pass2_val")

    _read_t = bool(st.session_state.get("_read_terms"))
    _read_p = bool(st.session_state.get("_read_privacy"))
    _read_all = _read_t and _read_p

    st.markdown(
        '<div class="auth-legal-head">アカウント作成の前に、下の2つを開いて内容をご確認ください。'
        '各画面の「確認して閉じる」を押すと、同意のチェックができるようになります。</div>',
        unsafe_allow_html=True,
    )
    _c1, _c2 = st.columns(2)
    with _c1:
        if st.button(("✓ 利用規約（確認済み）" if _read_t else "利用規約を読む"), key="reg_open_terms", use_container_width=True):
            show_terms_dialog()
    with _c2:
        if st.button(("✓ プライバシー（確認済み）" if _read_p else "プライバシーポリシーを読む"), key="reg_open_privacy", use_container_width=True):
            show_privacy_dialog()

    agree_legal = st.checkbox(
        "利用規約とプライバシーポリシーに同意します。",
        value=False,
        key="reg_agree_legal",
        disabled=not _read_all,
    )
    can_submit = bool(_read_all and agree_legal)

    if st.button("アカウントを作成", key="reg_submit", type="primary", use_container_width=True, disabled=not can_submit):
        if not (st.session_state.get("_read_terms") and st.session_state.get("_read_privacy")):
            st.error("利用規約とプライバシーポリシーの両方を開いて、内容をご確認ください。")
        elif not agree_legal:
            st.error("同意のチェックを入れてください。")
        elif not reg_name or not reg_pass1:
            st.error("ユーザー名とパスワードを入力してください。")
        elif reg_pass1 != reg_pass2:
            st.error("パスワードが一致しません。")
        else:
            ok, msg = register_user(reg_name, reg_pass1, reg_disp)
            if ok:
                if slot is not None:
                    slot.empty()
                _complete_login(reg_name)
            else:
                st.error(msg)

    with st.container(key="auth_alt"):
        st.markdown('<span class="auth-alt-text">すでにアカウントをお持ちの方</span>', unsafe_allow_html=True)
        st.button("ログイン", key="goto_login", on_click=_set_auth_mode, args=("login",))

def render_login_screen(slot=None):
    mode = st.session_state.get("auth_mode", "login")
    is_login = (mode == "login")
    st.markdown(_AUTH_CSS, unsafe_allow_html=True)
    st.session_state["auth_ui_theme"] = st.session_state.get("_auth_theme_override", st.session_state.get("ui_theme", "自動"))

    # 右上：ログイン⇄新規登録の切り替え
    with st.container(key="auth_top"):
        st.selectbox(
            "表示テーマ",
            THEME_CHOICES,
            key="auth_ui_theme",
            on_change=_save_auth_ui_theme,
            label_visibility="collapsed",
        )
        st.markdown(
            f'<span class="auth-top-text">{"はじめてご利用ですか？" if is_login else "アカウントをお持ちですか？"}</span>',
            unsafe_allow_html=True,
        )
        st.button("新規登録" if is_login else "ログイン", key="auth_switch_top",
                  on_click=_set_auth_mode, args=("register" if is_login else "login",))

    _, col_center, _ = st.columns([1, 1.5, 1])
    with col_center:
        _title = "おかえりなさい" if is_login else "あなたの毎日に、AIを。"
        _sub = "ログインして、会話の続きをはじめましょう。" if is_login else "アカウントを作成して、会話をはじめましょう。"
        st.markdown(f"""
        <div class="login-brand">YUMIQA</div>
        <div class="login-wrap">
            <div class="login-title">{_title}</div>
            <div class="login-subtitle">{_sub}</div>
        </div>
        """, unsafe_allow_html=True)

        with st.container(key="login_card"):
            if is_login:
                _render_login_form(slot)
            else:
                _render_register_form(slot)

            if st.button(f"ログインせずに使う（チャット{GUEST_CHAT_LIMIT}回まで・ファイル送信不可）", key="guest_login", use_container_width=True):
                if slot is not None:
                    slot.empty()
                _complete_login(f"guest_{secrets.token_hex(4)}", guest=True)

        if is_login:
            st.markdown(
                '<div class="auth-consent">ログイン・ゲスト利用により、本サービスの利用規約およびプライバシーポリシーに同意したものとみなします。</div>',
                unsafe_allow_html=True,
            )

        st.markdown("""
        <div style="text-align: center; margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--border-hairline);">
            <a href="/app/static/YUMIQA.apk" download="YUMIQA.apk" style="display: inline-flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; color: var(--link); text-decoration: none; padding: 8px 16px; border-radius: 999px; background: var(--surface-1); border: 1px solid var(--border-subtle);">
                📲 Android専用アプリ（APK）をダウンロード
            </a>
            <div style="font-size: 11px; color: var(--ink-muted); margin-top: 6px;">
                ※ストア申請不要で直接スマホにインストールできます
            </div>
            <div style="font-size: 11px; color: var(--ink-muted); margin-top: 4px;">
                🍎 iPhoneの方：Safariの共有ボタン →「ホーム画面に追加」でアプリとして使えます
            </div>
        </div>
        """, unsafe_allow_html=True)

    # 下部：利用規約・プライバシーポリシー（ChatGPTと同じ位置）
    with st.container(key="auth_footer"):
        if st.button("利用規約", key="login_show_terms"):
            show_terms_dialog()
        if st.button("プライバシーポリシー", key="login_show_privacy"):
            show_privacy_dialog()


# ==================== 認証状態チェック（未ログインならログイン画面を表示） ====================
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
    # 1) URLパラメータ or Cookie のトークンで復元
    _tok = _query_login_token() or _browser_login_cookie()
    _auto_user, _auto_guest = verify_login_token(_tok)
    if _auto_user:
        st.session_state.authenticated = True
        st.session_state.is_guest = _auto_guest
        st.session_state.logged_in_user = _auto_user
        st.session_state.ui_theme = load_ui_theme(_auto_user)
        save_ui_theme()
        st.session_state.sb_font_size_choice = load_user_font_size(_auto_user)
        st.session_state.font_size_choice = st.session_state.sb_font_size_choice
        st.query_params.pop("auth", None)
        st.query_params.pop("_kt", None)
    else:
        # 2) app再起動後にトークンが失効した場合：フィンガープリントで自動ログイン（パスワード不要）
        _fp_u, _fp_val = _query_fingerprint()
        if _fp_u and _fp_val and verify_credential_fingerprint(_fp_u, _fp_val):
            # フィンガープリントが一致 → 新トークンを発行して自動ログイン
            _new_tok = issue_login_token(_fp_u, is_guest=False)
            st.session_state["_cookie_set"] = _new_tok
            st.query_params.pop("auth", None)
            st.query_params.pop("_kt", None)
            # URLからフィンガープリントパラメータを除去
            st.query_params.pop("yumiqa_u", None)
            st.query_params.pop("yumiqa_fp", None)
            st.session_state.authenticated = True
            st.session_state.is_guest = False
            st.session_state.logged_in_user = _fp_u
            st.session_state.ui_theme = load_ui_theme(_fp_u)
            save_ui_theme()
            st.session_state.sb_font_size_choice = load_user_font_size(_fp_u)
            st.session_state.font_size_choice = st.session_state.sb_font_size_choice
        elif "auth" in st.query_params or "_kt" in st.query_params:
            st.query_params.clear()
        elif not _browser_login_cookie():
            st.session_state["_restore_pending"] = True  # localStorage から復元を試みる

_flush_cookie_js()
if st.session_state.pop("_restore_pending", False):
    _restore_login_js()
if not st.session_state.authenticated:
    login_slot = st.empty()
    with login_slot.container():
        render_login_screen(login_slot)
    st.stop()
if "logged_in_user" not in st.session_state or not st.session_state.logged_in_user:
    st.session_state.logged_in_user = "archer"

if not st.session_state.get("is_guest"):
    sync_user_cloud_data(st.session_state.logged_in_user)

# セッション状態の先行初期化（ログインユーザー専用履歴を保持）
if "current_session_id" not in st.session_state:
    existing_sessions = get_all_sessions()
    if existing_sessions:
        latest = existing_sessions[0]
        st.session_state.current_session_id = latest["id"]
        loaded = load_session_messages(latest["id"])
        st.session_state.messages = loaded if loaded is not None else []
    else:
        new_id = f"session_{int(time.time())}"
        st.session_state.current_session_id = new_id
        st.session_state.messages = []

# 選択キャラの保存・復元（ユーザーが変えるまで同じキャラを維持。リロードや新規チャットでも保持）
def _char_pref_path() -> str:
    user = st.session_state.get("logged_in_user", "default")
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sidebar_items")
    return user_data_file(d, user, "_char.json")

def _load_saved_char():
    try:
        with open(_char_pref_path(), "r", encoding="utf-8") as fp:
            name = json.load(fp).get("char")
        return name if name in CHARACTERS else None
    except Exception:
        return None

def _save_char(name: str):
    try:
        with open(_char_pref_path(), "w", encoding="utf-8") as fp:
            json.dump({"char": name}, fp, ensure_ascii=False)
    except Exception:
        pass
    _cur_u = st.session_state.get("logged_in_user", "default")
    _sb_upsert_user_data(_cur_u, "char", "", {"char": name})

if st.session_state.get("current_selected_char") not in CHARACTERS:
    st.session_state.current_selected_char = _load_saved_char() or list(CHARACTERS.keys())[0]

# キャラクター安全切り替え関数（ウェルカムボードは維持し、選択モデルのみ切り替え）
def switch_ai_character(new_char: str):
    if new_char in CHARACTERS:
        st.session_state.current_selected_char = new_char
        _save_char(new_char)

# ==================== サイドバーのピン留め／プロジェクト（ユーザーが自由に追加・編集・削除） ====================
def _sidebar_items_path() -> str:
    user = st.session_state.get("logged_in_user", "default")
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sidebar_items")
    return user_data_file(d, user)

def load_sidebar_items(kind: str) -> list:
    """kind は 'pins'。初期状態は空。旧「プロジェクト」項目があればピン留めへ移行する。"""
    try:
        with open(_sidebar_items_path(), "r", encoding="utf-8") as fp:
            data = json.load(fp)
        if not isinstance(data, dict):
            return []
        items = data.get(kind, [])
        items = items if isinstance(items, list) else []
        legacy = data.get("projects", [])
        if kind == "pins" and isinstance(legacy, list) and legacy:
            items = items + legacy
            data["pins"], data["projects"] = items, []
            with open(_sidebar_items_path(), "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False, indent=2)
        return items
    except Exception:
        return []

def save_sidebar_items(kind: str, items: list):
    path = _sidebar_items_path()
    try:
        with open(path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    data[kind] = items
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
    _cur_u = st.session_state.get("logged_in_user", "default")
    _sb_upsert_user_data(_cur_u, "sidebar", "", data)

def _use_sidebar_item(it: dict):
    """ピン留め項目を押したときの処理（コールバック。追加の再実行なしで即座に質問が走る）。"""
    st.session_state["app_view"] = "chat"
    if it.get("session_id"):
        loaded = load_session_messages(it["session_id"])
        if loaded is not None:
            st.session_state.current_session_id = it["session_id"]
            st.session_state.messages = loaded
    else:
        st.session_state["sidebar_prompt"] = it.get("prompt") or it["label"]

def _open_session(session_id: str):
    """履歴の行をタップしたときの処理（コールバック）。
    以前は「ボタン→手動でst.rerun()」「選択中かどうかでボタンのキーを変更」という作りで、
    タップの直後に履歴が一瞬1件増えて消える原因になっていた。コールバック＋固定キーに変更。"""
    st.session_state["app_view"] = "chat"
    if session_id == st.session_state.get("current_session_id"):
        return
    loaded = load_session_messages(session_id)
    if loaded is not None:
        st.session_state.current_session_id = session_id
        st.session_state.messages = loaded

def _set_quick_prompt(text: str):
    st.session_state["sidebar_prompt"] = text

def _toggle_session_pin(sess: dict, is_pinned: bool):
    pins = load_sidebar_items("pins")
    if is_pinned:
        pins = [x for x in pins if x.get("session_id") != sess["id"]]
    else:
        pins.append({"id": f"{int(time.time() * 1000)}", "label": sess["title"], "session_id": sess["id"]})
    save_sidebar_items("pins", pins)

def render_custom_sidebar_section(kind: str, title: str, item_icon: str):
    all_items = load_sidebar_items(kind)
    # 履歴からのピン留め（session_idあり）のみ表示。項目が無ければ欄ごと非表示
    items = [x for x in all_items if x.get("session_id")]
    if not items:
        return
    st.markdown(f"<div class='sb-section-label'>{title}</div>", unsafe_allow_html=True)

    for it in items:
        c_use, c_opt = st.columns([0.82, 0.18])
        with c_use:
            st.button(it["label"], key=f"{kind}_use_{it['id']}", icon=item_icon, use_container_width=True,
                      on_click=_use_sidebar_item, args=(it,))
        with c_opt:
            with st.popover("···", use_container_width=True):
                new_label = st.text_input("名前", value=it["label"], key=f"{kind}_ren_{it['id']}")
                new_prompt = it.get("prompt", "")
                if not it.get("session_id"):
                    new_prompt = st.text_area("送信する質問（空なら名前をそのまま送信）", value=it.get("prompt", ""),
                                              height=90, key=f"{kind}_prm_{it['id']}")
                if st.button("保存", key=f"{kind}_save_{it['id']}", use_container_width=True):
                    it["label"] = new_label.strip() or it["label"]
                    it["prompt"] = new_prompt.strip()
                    save_sidebar_items(kind, all_items)
                    st.rerun()
                if st.button("削除", key=f"{kind}_del_{it['id']}", icon=":material/delete:", use_container_width=True):
                    save_sidebar_items(kind, [x for x in all_items if x["id"] != it["id"]])
                    st.rerun()

_HIST_PAGE = 10  # 履歴を一度に表示する件数

def _hist_show_more():
    st.session_state.hist_show_n = int(st.session_state.get("hist_show_n", _HIST_PAGE)) + _HIST_PAGE

def _hist_show_less():
    st.session_state.hist_show_n = _HIST_PAGE

def _open_settings(section: str = "account"):
    st.session_state["app_view"] = "settings"
    if section:
        st.session_state["settings_section"] = section

def _close_settings():
    st.session_state["app_view"] = "chat"

def _select_settings_section(section: str):
    st.session_state["app_view"] = "settings"
    st.session_state["settings_section"] = section

def _perform_logout():
    cur_tok = _query_login_token() or _browser_login_cookie()
    revoke_login_token(cur_tok)
    if "auth" in st.query_params:
        del st.query_params["auth"]
    if "_kt" in st.query_params:
        del st.query_params["_kt"]
    st.session_state["_cookie_clear"] = True
    st.session_state["app_view"] = "chat"
    st.session_state.authenticated = False
    st.session_state.is_guest = False
    st.session_state.logged_in_user = ""
    st.session_state.font_size_choice = "大きめ (18px)"
    st.session_state.messages = []
    st.session_state.pop("_sb_synced_user", None)
    if "current_session_id" in st.session_state:
        del st.session_state["current_session_id"]

_SETTINGS_NAV_GROUPS = [
    ("アカウント", [
        ("account", "アカウント", ":material/person:"),
        ("security", "セキュリティと引き継ぎ", ":material/shield:"),
    ]),
    ("アプリ", [
        ("general", "一般", ":material/tune:"),
        ("appearance", "外観・文字サイズ", ":material/light_mode:"),
        ("personalize", "パーソナライズ", ":material/auto_awesome:"),
    ]),
    ("データとプライバシー", [
        ("chats", "会話と履歴", ":material/chat_bubble_outline:"),
        ("data", "データコントロール", ":material/storage:"),
    ]),
    ("サポート", [
        ("feedback", "フィードバック・ご要望", ":material/feedback:"),
    ]),
]

_SETTINGS_CSS = """
<style>
/* ---------- 設定画面（ChatGPT 2カラム設定準拠） ---------- */
.st-key-settings_page { max-width: 720px; margin: 0 auto; padding-bottom: 80px; }
.set-title { font-size: 24px; font-weight: 600; color: var(--ink-heading); margin: 12px 0 4px; letter-spacing: 0; }
.set-sub { font-size: 13px; color: var(--ink-secondary); margin-bottom: 14px; }
.set-sec { font-size: 14px; font-weight: 600; color: var(--ink-heading); margin: 26px 0 6px; padding-bottom: 8px; border-bottom: 1px solid var(--border-hairline); }
.set-row {
    display: flex; justify-content: space-between; align-items: center; gap: 16px;
    padding: 15px 0; border-bottom: 1px solid var(--border-hairline); font-size: 14px; color: var(--ink-primary);
}
.set-row .set-row-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.set-row .set-row-label { font-size: 14px; color: var(--ink-primary); font-weight: 500; }
.set-row .set-row-desc { font-size: 12.5px; color: var(--ink-secondary); }
.set-row .set-value { font-size: 13.5px; color: var(--ink-primary); text-align: right; word-break: break-all; flex-shrink: 0; }
.st-key-settings_page hr { border: 0 !important; border-top: 1px solid var(--border-hairline) !important; margin: 14px 0 !important; }

/* タブ：下線だけのシンプルな見た目 */
.st-key-settings_page [data-baseweb="tab-list"] { gap: 22px; border-bottom: 1px solid var(--border-hairline); }
.st-key-settings_page [data-baseweb="tab"] { padding: 10px 0 !important; background: transparent !important; height: auto !important; }
.st-key-settings_page [data-baseweb="tab"] p { font-size: 14px !important; font-weight: 500 !important; color: var(--ink-secondary) !important; }
.st-key-settings_page [data-baseweb="tab"][aria-selected="true"] p { color: var(--ink-primary) !important; }
.st-key-settings_page [data-baseweb="tab-highlight"] { background: var(--ink-primary) !important; height: 2px !important; }
.st-key-settings_page [data-baseweb="tab-border"] { display: none !important; }

/* 入力欄・セレクト：角丸12px・細い枠線 */
.st-key-settings_page [data-testid="stTextInputRootElement"],
.st-key-settings_page [data-testid="stTextAreaRootElement"],
.st-key-settings_page div[data-baseweb="select"] > div {
    border: 1px solid var(--border-subtle) !important; border-radius: 12px !important;
    background: var(--canvas) !important; box-shadow: none !important;
}
.st-key-settings_page div[data-baseweb="input"], .st-key-settings_page div[data-baseweb="base-input"],
.st-key-settings_page div[data-baseweb="textarea"] { background: transparent !important; border: 0 !important; box-shadow: none !important; }
.st-key-settings_page [data-testid="stTextInputRootElement"]:focus-within,
.st-key-settings_page [data-testid="stTextAreaRootElement"]:focus-within { border-color: var(--ink-primary) !important; }
.st-key-settings_page label p { font-size: 13px !important; font-weight: 500 !important; color: var(--ink-primary) !important; }

/* ボタン：白の枠線ボタン／黒の主ボタン */
.st-key-settings_page [data-testid="stBaseButton-secondary"],
.st-key-settings_page [data-testid="stDownloadButton"] button {
    background: var(--canvas) !important; border: 1px solid var(--border-subtle) !important;
    border-radius: 12px !important; min-height: 40px !important; box-shadow: none !important;
}
.st-key-settings_page [data-testid="stBaseButton-secondary"] p,
.st-key-settings_page [data-testid="stDownloadButton"] button p { font-size: 13px !important; font-weight: 500 !important; color: var(--ink-primary) !important; }
.st-key-settings_page [data-testid="stBaseButton-secondary"]:hover { background: var(--surface-1) !important; }
.st-key-settings_page [data-testid="stBaseButton-primary"] {
    background: var(--ink-primary) !important; border: 0 !important; border-radius: 12px !important; min-height: 40px !important; box-shadow: none !important;
}
.st-key-settings_page [data-testid="stBaseButton-primary"] p { color: var(--canvas) !important; font-size: 13px !important; font-weight: 500 !important; }

/* 危険操作ボタン（薄い赤ピル） */
.st-key-settings_page .st-key-set_logout_danger button,
.st-key-settings_page .st-key-btn_wipe_all_history button {
    background: rgba(220, 38, 38, 0.10) !important;
    border: 1px solid rgba(220, 38, 38, 0.28) !important;
    border-radius: 999px !important;
    min-height: 36px !important;
    padding: 0 18px !important;
}
.st-key-settings_page .st-key-set_logout_danger button p,
.st-key-settings_page .st-key-btn_wipe_all_history button p {
    color: var(--accent-red) !important;
    font-weight: 600 !important;
}
.st-key-settings_page .st-key-set_logout_danger button:hover,
.st-key-settings_page .st-key-btn_wipe_all_history button:hover {
    background: rgba(220, 38, 38, 0.16) !important;
}

/* トグル／チェック：ラベルを左、スイッチを右に（行ごとに区切り線） */
.st-key-settings_page [data-testid="stToggle"] label,
.st-key-settings_page [data-testid="stCheckbox"] label {
    flex-direction: row-reverse !important; justify-content: space-between !important;
    width: 100% !important; padding: 14px 0 !important; border-bottom: 1px solid var(--border-hairline);
}

/* 戻る・ログアウト（モバイル用に設定画面上部にも配置） */
.st-key-settings_back button {
    min-height: 32px !important; padding: 0 !important; background: transparent !important;
    border: 0 !important; box-shadow: none !important; justify-content: flex-start !important;
}
.st-key-settings_back button p { font-size: 13px !important; color: var(--ink-secondary) !important; }
.st-key-settings_back button:hover p { color: var(--ink-primary) !important; }
</style>
"""

def render_settings_page():
    """左の設定ナビゲーションで選んだカテゴリを、ChatGPT風の白地・行区切りレイアウトで表示する"""
    st.markdown(_SETTINGS_CSS, unsafe_allow_html=True)
    cur_user = st.session_state.get("logged_in_user", "default")
    _is_guest = bool(st.session_state.get("is_guest"))
    try:
        _disp = (load_users().get(cur_user, {}) or {}).get("display_name") or cur_user
    except Exception:
        _disp = cur_user
    if _is_guest:
        _disp = "ゲスト"

    _sec = st.session_state.get("settings_section", "account")
    _valid_secs = {item[0] for _, items in _SETTINGS_NAV_GROUPS for item in items}
    if _sec not in _valid_secs:
        _sec = "account"
        st.session_state["settings_section"] = _sec

    with st.container(key="settings_page"):
        if _sec == "account":
            _acc_kind = "ゲスト（一時利用）" if _is_guest else ("クラウド自動保存（登録済み）" if is_supabase_enabled() else "ローカル保存（登録済み）")
            _cur_rank = get_user_rank(cur_user)
            _cur_title = get_user_title(cur_user)
            st.markdown('<div class="set-title">アカウント</div><div class="set-sub">アカウント情報を確認できます</div>', unsafe_allow_html=True)
            st.markdown('<div class="set-sec">詳細</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="set-row"><div class="set-row-main"><div class="set-row-label">表示名</div><div class="set-row-desc">チャットやカルテに表示される名前</div></div><span class="set-value">{html.escape(str(_disp))}</span></div>'
                f'<div class="set-row"><div class="set-row-main"><div class="set-row-label">ユーザー名（ID）</div><div class="set-row-desc">YUMIQA で使用する固有のログインID</div></div><span class="set-value">{html.escape(str(cur_user))}</span></div>'
                f'<div class="set-row"><div class="set-row-main"><div class="set-row-label">保存方式・状態</div><div class="set-row-desc">会話履歴とカルテの保存先</div></div><span class="set-value">{html.escape(_acc_kind)}</span></div>'
                f'<div class="set-row"><div class="set-row-main"><div class="set-row-label">段位・称号</div><div class="set-row-desc">AI指導時に参照される現在の段位</div></div><span class="set-value">{html.escape(str(_cur_rank))} / {html.escape(str(_cur_title))}</span></div>',
                unsafe_allow_html=True,
            )
            st.markdown('<div class="set-sec">利用規約・プライバシーポリシー</div>', unsafe_allow_html=True)
            _sb_legal_c1, _sb_legal_c2 = st.columns(2)
            with _sb_legal_c1:
                if st.button("利用規約", key="sb_show_terms", use_container_width=True):
                    show_terms_dialog()
            with _sb_legal_c2:
                if st.button("プライバシーポリシー", key="sb_show_privacy", use_container_width=True):
                    show_privacy_dialog()

            st.markdown('<div class="set-sec">セッション管理</div>', unsafe_allow_html=True)
            _col_lo_l, _col_lo_r = st.columns([0.72, 0.28])
            with _col_lo_l:
                st.markdown('<div style="padding:6px 0;"><div style="font-size:14px;font-weight:500;color:var(--ink-primary);">ログアウト</div><div style="font-size:12.5px;color:var(--ink-secondary);">現在のアカウントからログアウトしてログイン画面へ戻ります</div></div>', unsafe_allow_html=True)
            with _col_lo_r:
                st.button("ログアウト", key="set_logout_danger", use_container_width=True, on_click=_perform_logout)

        elif _sec == "security":
            st.markdown('<div class="set-title">セキュリティと引き継ぎ</div><div class="set-sub">クラウド同期・他端末からのログインURL・パスワード設定</div>', unsafe_allow_html=True)
            _cur_login_u = st.session_state.get("logged_in_user", "")
            if not _cur_login_u or _is_guest:
                st.info("現在ゲストモードで利用中です。会話履歴のクラウド引き継ぎやパスワード設定を使うには、一度ログアウトしてアカウントを作成してください。")
            else:
                st.markdown('<div class="set-sec">クラウド同期</div>', unsafe_allow_html=True)
                if is_supabase_enabled():
                    st.caption(f"🟢 クラウド自動保存中（ID: `{_cur_login_u}`）")
                    if st.button("最新の履歴を同期", use_container_width=True, key="btn_sync_cloud_now"):
                        _sync_ok = sync_user_cloud_data(_cur_login_u, force=True)
                        if _sync_ok:
                            _reloaded = load_session_messages(st.session_state.get("current_session_id", ""))
                            if _reloaded is not None:
                                st.session_state.messages = _reloaded
                            st.toast("クラウドから最新の会話・設定を同期しました！")
                            st.rerun()
                        else:
                            st.error("クラウド同期に失敗しました。端末内の履歴は保持されています。")
                else:
                    st.caption(f"🟡 ローカル保存モード（ID: `{_cur_login_u}`）")
                    st.warning("クラウド同期未設定のため、サーバー再起動や再デプロイ後の履歴復元は保証されません。")

                st.markdown('<div class="set-sec">他の端末へ引き継ぎ</div>', unsafe_allow_html=True)
                _share_tok = _query_login_token() or issue_login_token(_cur_login_u, is_guest=False)
                _share_url = f"https://aikyudo-6d3n8m5yhzqubjdnr4bbax.streamlit.app/?auth={_share_tok}"
                st.caption("下のURLを別スマホ・PCで開くと、手入力なしで同じアカウント＆履歴に入れます。")
                st.code(_share_url, language=None)

                st.markdown('<div class="set-sec">パスワード設定・変更</div>', unsafe_allow_html=True)
                st.caption("別端末からIDとパスワードでログインしたい場合は、ここでパスワードを設定・更新してください。")
                _new_pw1 = st.text_input("新しいパスワード（6文字以上）", type="password", key="pop_new_pw1")
                _new_pw2 = st.text_input("確認用にもう一度入力", type="password", key="pop_new_pw2")
                if st.button("パスワードを更新する", use_container_width=True, key="btn_update_pw_pop"):
                    if _new_pw1 != _new_pw2:
                        st.error("確認用のパスワードが一致しません。")
                    else:
                        _ok_pw, _msg_pw = update_user_password(_cur_login_u, _new_pw1)
                        if _ok_pw:
                            st.success(_msg_pw)
                        else:
                            st.error(_msg_pw)

        elif _sec == "general":
            st.markdown('<div class="set-title">一般</div><div class="set-sub">AIの動作・記憶・回答の長さを調整します</div>', unsafe_allow_html=True)
            st.markdown('<div class="set-sec">AIの動作</div>', unsafe_allow_html=True)
            _us = load_user_settings(cur_user)
            st.session_state["sb_set_mem"] = _us["memory_enabled"]
            st.session_state["sb_set_auto"] = _us["auto_learn"]
            st.session_state["sb_set_ref"] = _us["ref_history"]
            st.session_state["sb_set_style"] = _us["answer_style"]
            st.toggle("メモリーを使う", key="sb_set_mem", on_change=_on_user_setting_change,
                      help="OFFにすると、AIはカルテ（段位・称号を含む）を参照しません。記録は消えません")
            st.toggle("会話から自動で覚える", key="sb_set_auto", on_change=_on_user_setting_change,
                      disabled=not _us["memory_enabled"],
                      help="ONにすると、弓力や段位などをチャットから自動でカルテに追加します")
            st.toggle("過去の会話を参照する", key="sb_set_ref", on_change=_on_user_setting_change,
                      help="最近の相談テーマをAIに伝えて、これまでの流れを踏まえた回答にします")
            st.radio("回答の長さ", ANSWER_STYLES, key="sb_set_style", on_change=_on_user_setting_change, horizontal=True)
            st.caption("これらの設定と、AIが覚えた内容は、あなたのアカウントだけに保存されます。")

        elif _sec == "appearance":
            st.markdown('<div class="set-title">外観・文字サイズ</div><div class="set-sub">画面の配色テーマと文字の大きさを変更できます</div>', unsafe_allow_html=True)
            st.markdown('<div class="set-sec">表示設定</div>', unsafe_allow_html=True)
            st.radio("表示テーマ", THEME_CHOICES, key="ui_theme", horizontal=True, on_change=save_ui_theme)
            _saved_fs = st.session_state.get("sb_font_size_choice") or load_user_font_size(cur_user)
            _fs_idx = FONT_SIZE_OPTIONS.index(_saved_fs) if _saved_fs in FONT_SIZE_OPTIONS else 1
            st.radio(
                "文字の大きさ:",
                options=FONT_SIZE_OPTIONS,
                index=_fs_idx,
                key="sb_font_size_choice",
                on_change=save_user_font_size,
            )

        elif _sec == "personalize":
            st.markdown('<div class="set-title">パーソナライズ</div><div class="set-sub">射手カルテ・AIが覚えた情報・カスタム指示を設定します</div>', unsafe_allow_html=True)
            st.markdown('<div class="set-sec">射手カルテ（段位・称号・記憶）</div>', unsafe_allow_html=True)
            st.caption("AIが対話から覚えた情報です。")
            if not load_user_settings(cur_user)["memory_enabled"]:
                st.warning("メモリーがOFFです。AIはカルテを参照しません（「一般」タブで変更できます）。")
            _cur_rank = get_user_rank(cur_user)
            _rank_opts = [c for c in RANK_CHOICES if c != RANK_UNSET]
            if _cur_rank != RANK_UNSET and _cur_rank not in _rank_opts:
                _rank_opts.append(_cur_rank)
            st.session_state["sb_rank_select"] = None if _cur_rank == RANK_UNSET else _cur_rank
            _pick_one("あなたの段位", _rank_opts, "sb_rank_select", _on_rank_change,
                      "タップして選択（もう一度タップで未設定）。選んだ段位はAIが覚えて、レベルに合わせた指導をします")
            _cur_title = get_user_title(cur_user)
            _title_opts = [c for c in TITLE_CHOICES if c != RANK_UNSET]
            if _cur_title != RANK_UNSET and _cur_title not in _title_opts:
                _title_opts.append(_cur_title)
            st.session_state["sb_title_select"] = None if _cur_title == RANK_UNSET else _cur_title
            _pick_one("あなたの称号", _title_opts, "sb_title_select", _on_title_change,
                      "錬士・教士・範士。タップして選択（もう一度タップで未設定）。AIが覚えて指導に反映します")
            user_notes = load_user_memory(cur_user)
            if user_notes:
                for idx, note in enumerate(user_notes):
                    col_n1, col_n2 = st.columns([0.85, 0.15])
                    with col_n1:
                        st.markdown(f"<div style='font-size: 13px; padding: 6px 10px; background: var(--surface-3); border-radius: 8px; margin-bottom: 4px; color: var(--ink-primary); white-space: pre-wrap; word-break: break-word;'>📌 {html.escape(str(note))}</div>", unsafe_allow_html=True)
                    with col_n2:
                        if st.button("✕", key=f"del_mem_p_{idx}", help="削除"):
                            remove_user_memory_item(cur_user, idx)
                            st.rerun()
                if st.button("すべての記憶を消去", use_container_width=True, key="clear_all_mem_p"):
                    clear_all_user_memory(cur_user)
                    st.rerun()
            else:
                st.info("記憶はまだありません。")

            st.text_area("追加する情報:", key="new_mem_pop", height=140,
                         placeholder="例:\n弓力14kg、直心II\n参段審査に向けて会の伸びを練習中\n早気が出やすい\n\n（改行すると、1行ずつ別の記憶として追加されます）")
            st.button("記憶を追加", use_container_width=True, key="add_mem_pop_btn", on_click=_add_memory_from_input)

            st.markdown('<div class="set-sec">AIへの指示（カスタム指示）</div>', unsafe_allow_html=True)
            st.caption("AIへの前提知識や希望スタイル")
            cur_ci = load_custom_instructions(cur_user)
            ci_prof = st.text_area("あなた自身について:", value=cur_ci.get("profile", ""), height=80, key="ci_p_pop")
            ci_p = st.text_area("AIの応答スタイル:", value=cur_ci.get("response_pref", ""), height=80, key="ci_r_pop")
            if st.button("指示を保存", use_container_width=True, key="save_ci_pop"):
                save_custom_instructions(cur_user, ci_prof, ci_p)
                st.success("保存しました！")
                time.sleep(0.3)
                st.rerun()

        elif _sec == "chats":
            st.markdown('<div class="set-title">会話と履歴</div><div class="set-sub">現在開いている会話のエクスポートを行えます</div>', unsafe_allow_html=True)
            st.markdown('<div class="set-sec">会話のエクスポート</div>', unsafe_allow_html=True)
            if "messages" in st.session_state and st.session_state.messages:
                export_txt = export_session_to_text(st.session_state.messages)
                st.download_button(
                    label="現在の会話をテキストで保存",
                    data=export_txt,
                    file_name=f"弓道AIチャット_{time.strftime('%Y%m%d_%H%M')}.txt",
                    mime="text/plain",
                    use_container_width=True,
                )
            else:
                st.info("現在表示中の会話にメッセージがありません。チャットを開いた状態で再度お試しください。")

        elif _sec == "data":
            st.markdown('<div class="set-title">データコントロール</div><div class="set-sub">会話履歴の削除やアップロードメディアの取り扱い</div>', unsafe_allow_html=True)
            st.markdown('<div class="set-sec">メディアの保護</div>', unsafe_allow_html=True)
            st.markdown("""
            <div style="background-color: transparent; border: 1px dashed var(--border-strong); border-radius: 10px; padding: 12px 14px; font-size: 13px; color: var(--ink-secondary); margin-top: 6px;">
                🛡️ アップロードされた動画・画像はAI解析直後にサーバーおよび一時領域から完全シュレッダー抹消されます。
            </div>
            """, unsafe_allow_html=True)
            st.markdown('<div class="set-sec">履歴の一括削除</div>', unsafe_allow_html=True)
            confirm_wipe = st.checkbox("すべての履歴を削除することを確認しました", key="confirm_wipe_all_history")
            if st.button("履歴をすべて削除", icon=":material/delete_sweep:", use_container_width=True,
                         key="btn_wipe_all_history", disabled=not confirm_wipe):
                for _s in get_all_sessions():
                    delete_session(_s["id"])
                st.session_state.current_session_id = f"session_{int(time.time())}"
                st.session_state.messages = []
                st.session_state.pop("confirm_wipe_all_history", None)
                st.rerun()

        elif _sec == "feedback":
            st.markdown('<div class="set-title">フィードバック・ご要望</div><div class="set-sub">不具合の報告、改善のご要望、射形解析へのご意見を開発者へ直接お届けします</div>', unsafe_allow_html=True)
            with st.form("user_feedback_form", clear_on_submit=True):
                _fb_cat = st.selectbox(
                    "種別",
                    ["機能のご要望", "バグ・不具合の報告", "射形解析・精度について", "その他"],
                    key="fb_form_category",
                )
                _fb_msg = st.text_area(
                    "内容（最大2000文字）",
                    placeholder="例：動画の〇〇の部分をもっと詳しく見たい、□□の画面で文字が見づらい など",
                    height=140,
                    max_chars=2000,
                    key="fb_form_message",
                )
                _fb_contact = st.text_input(
                    "返信先・お名前（任意）",
                    placeholder="返信が必要な場合のみメールアドレス等をご記入ください",
                    max_chars=120,
                    key="fb_form_contact",
                )
                _fb_submitted = st.form_submit_button("開発者へ送信する", type="primary", use_container_width=True)
            if _fb_submitted:
                if not (_fb_msg or "").strip():
                    st.warning("内容をご入力ください。")
                else:
                    _cur_u = "ゲスト" if st.session_state.get("is_guest") else (st.session_state.get("logged_in_user") or "guest")
                    _res = submit_user_feedback(_cur_u, _fb_cat, _fb_msg, _fb_contact)
                    if _res.get("ok"):
                        st.success("フィードバックを開発者へ送信しました。ご協力ありがとうございます！")
                    else:
                        st.error("送信に失敗しました。時間をおいて再度お試しください。")

            st.markdown('<div class="set-sec">開発者用受信箱</div>', unsafe_allow_html=True)
            _cur_admin_u = "" if st.session_state.get("is_guest") else (st.session_state.get("logged_in_user") or "")
            if _is_feedback_admin(_cur_admin_u):
                _inbox = load_user_feedback_inbox(limit=100)
                st.caption(f"受信件数: **{len(_inbox)}件**（クラウド＋ローカル統合）")
                if _inbox:
                    _md_export = "\n".join(
                        f"## [{e.get('category', 'その他')}] {e.get('created_at', '')} — {e.get('username', 'guest')}\n"
                        + (f"- 連絡先: {e.get('contact')}\n" if e.get("contact") else "")
                        + f"\n{e.get('message', '')}\n\n---\n"
                        for e in _inbox
                    )
                    st.download_button(
                        "受信箱をMarkdownで保存",
                        data=_md_export,
                        file_name=f"yumiqa_feedback_{time.strftime('%Y%m%d')}.md",
                        mime="text/markdown",
                        use_container_width=True,
                        key="btn_dl_feedback_md",
                    )
                    for idx_fb, item in enumerate(_inbox[:30]):
                        with st.expander(f"[{item.get('category', 'その他')}] {item.get('created_at', '')} — {item.get('username', 'guest')}", expanded=(idx_fb < 3)):
                            if item.get("contact"):
                                st.caption(f"連絡先: {item.get('contact')}")
                            st.write(item.get("message", ""))
                else:
                    st.info("まだユーザーからのフィードバックはありません。")
            else:
                _admin_pw = _get_secret_or_env("ADMIN_PASSWORD")
                if _admin_pw:
                    _pw_in = st.text_input("管理者パスワードで受信箱を開く", type="password", key="admin_fb_pw_input")
                    if st.button("受信箱を開く", key="btn_unlock_admin_fb"):
                        import hmac
                        if hmac.compare_digest((_pw_in or "").strip(), _admin_pw):
                            st.session_state["_admin_feedback_unlocked"] = True
                            st.rerun()
                        else:
                            st.error("パスワードが一致しません。")
                else:
                    st.caption("※ 管理者向け：環境変数または `secrets.toml` に `ADMIN_USERNAMES` または `ADMIN_PASSWORD` を設定すると、この画面から全ユーザーのフィードバック一覧を確認できます（ローカル実行時は `logs/user_feedback_inbox.md` にも自動保存されます）。")


# ==================== 射形動画・写真の撮影ガイド & このAIでできることダイアログ ====================
@st.dialog("📹 射形動画・写真の撮影のコツ＆診断手順")
def show_video_diagnosis_guide():
    st.markdown("""
    #### 📱 AIが綺麗に分析できる撮影のコツ
    
    1. **おすすめの撮影アングル（前からの撮影が最も正確です！）**
       - **射手正面（前からの撮影・一番おすすめ）**: 左右の肩の水平度、両腕の張り合い、手の内、三重十文字・矢の水平バランスまで最も正確に解析できます。
       - **的正面（真横・勝手側）**: 胴造りの反り屈みや前後の奥行き確認に適しています。
       - **2視点同時アップロード**: 「射手正面」と「的正面（または真上）」の2ファイルを同時に添付すると、AI＋骨格計測が前後・左右・上下をステレオ統合して高精度3D再現します。
    
    2. **カメラの高さと距離**
       - **高さ**: 射手の腰〜胸の高さ（三脚や台に置くのがベスト）
       - **距離**: 足踏みから本弭・末弭（弓の上下端）まで全身がしっかり画面内に収まる距離（約3〜4m）
    
    3. **撮影範囲**
       - **足踏み〜残心**まで、または**打起し〜残心**の1射分（約15〜30秒）
       - 通常動画でもスロー動画でも対応しています。
    
    ---
    #### 🚀 診断・送信の手順
    1. チャット下の入力欄にある **「＋」ボタン** をタップ
    2. 撮影した動画（MP4/MOV）または写真を選択して添付
    3. 「離れのブレを見てほしい」「肩の収まりを見てほしい」など気になる点を添えて送信
    4. AIが**3D立体骨格アライメント**と**筋活動バランス**を自動解析して助言します！
    """)
    if st.button("閉じる", type="primary", use_container_width=True):
        st.rerun()

@st.dialog("✨ このAIでできること", width="large")
def show_capabilities_dialog():
    t_an, t_goal, t_lib, t_bio = st.tabs(["📹 射形解析", "🎯 稽古目標", "📖 射法八節", "🔬 生体力学"])
    with t_an:
        st.markdown("**射形動画・写真の3D解析**")
        st.caption("画面下の入力欄の「＋」から動画や写真（MP4/PNG等）を添付して送信すると、AIが3D骨格アライメントと筋肉活動バランスを立体解析します。動画撮影の際は、前（射手正面）からの撮影の方がより正確に解析できます。")
        if st.button("📹 撮影のコツ・手順を詳しく見る", key="cap_open_vid_guide", use_container_width=True):
            show_video_diagnosis_guide()
    with t_goal:
        st.markdown("**稽古目標**")
        st.caption("目標を保存すると、AIがそれを把握した上で指導してくれます。")
        _goal_user = st.session_state.get("logged_in_user", "default")
        _existing_goals = [n for n in load_user_memory(_goal_user) if n.startswith("稽古目標:")]
        _current_goal = _existing_goals[0].replace("稽古目標:", "").strip() if _existing_goals else ""
        _new_goal = st.text_input("今日の稽古目標", value=_current_goal, placeholder="例: 会で3秒伸び合う", key="sb_sched_goal")
        if st.button("目標を保存してAIに記憶させる", key="sb_save_sched", use_container_width=True, type="primary"):
            if _new_goal.strip():
                _notes = load_user_memory(_goal_user)
                _notes = [n for n in _notes if not n.startswith("稽古目標:")]
                _notes.append(f"稽古目標: {_new_goal.strip()}")
                save_user_memory(_goal_user, _notes)
                st.success(f"「{_new_goal.strip()}」をAIの記憶に保存しました！次のチャットから反映されます。")
            else:
                st.warning("目標を入力してください。")
    with t_lib:
        st.markdown("""
        <div style='font-size: 13px; color: var(--ink-secondary); line-height: 1.95;'>
        <b>1. 足踏み</b> : 両足を開く基本の土台<br>
        <b>2. 胴造り</b> : 丹田に息を沈め姿勢を正す<br>
        <b>3. 弓構え</b> : 取懸け・手の内・物見を整える<br>
        <b>4. 打起し</b> : 静かに頭上へ持ち上げる<br>
        <b>5. 引分け</b> : 左右均等に押し引き開く<br>
        <b>6. 会</b> : 狙いと伸び合いの極致<br>
        <b>7. 離れ</b> : 伸び合いの極まりで放たれる<br>
        <b>8. 残心</b> : 姿勢と精神を保つ
        </div>
        """, unsafe_allow_html=True)
    with t_bio:
        st.markdown("**弓道生体力学エンジン**")
        st.caption("筑波大・日本武道学会等の筋電図（EMG）・重心動揺・角見トルク力学知見エンジンと最新の学術論文検索が常時有効化されています。")
    if st.button("閉じる", key="cap_dlg_close", use_container_width=True):
        st.rerun()

# ==================== 弓道AI道場 ナビゲーション（ChatGPT スタイル：チャット／設定 切替） ====================
def _render_settings_sidebar():
    """設定画面表示中（app_view == 'settings'）の左サイドバー：ChatGPT風カテゴリナビ"""
    _cur_sec = st.session_state.get("settings_section", "account")
    _cur_user = st.session_state.get("logged_in_user", "default")
    _is_guest = bool(st.session_state.get("is_guest"))
    try:
        _disp = (load_users().get(_cur_user, {}) or {}).get("display_name") or _cur_user
    except Exception:
        _disp = _cur_user
    if _is_guest:
        _disp = "ゲスト"
    _initial = (str(_disp).strip()[:1] or "U").upper()

    st.markdown(
        '<style>'
        '#kyudo-sidebar-brand { display: none !important; }'
        'section[data-testid="stSidebar"] .st-key-settings_back_sb button,'
        'section[data-testid="stSidebar"] .st-key-settings_back_sb button > div {'
        '  justify-content: flex-start !important; width: 100% !important; text-align: left !important;'
        '}'
        'section[data-testid="stSidebar"] .st-key-settings_back_sb button {'
        '  background: transparent !important; border: 0 !important;'
        '  box-shadow: none !important; min-height: 36px !important; padding: 0 8px !important; color: var(--ink-primary) !important;'
        '}'
        'section[data-testid="stSidebar"] .st-key-settings_back_sb button p { font-size: 14px !important; font-weight: 500 !important; color: var(--ink-primary) !important; }'
        'section[data-testid="stSidebar"] .st-key-settings_nav_search [data-testid="stTextInputRootElement"] {'
        '  border: 1px solid var(--border-subtle) !important; border-radius: 999px !important;'
        '  background: var(--canvas) !important; min-height: 36px !important;'
        '}'
        '.sb-settings-group { font-size: 11.5px; font-weight: 600; color: var(--ink-muted); padding: 14px 10px 4px; }'
        'section[data-testid="stSidebar"] [class*="st-key-set_nav_"] button,'
        'section[data-testid="stSidebar"] [class*="st-key-set_nav_"] button > div {'
        '  justify-content: flex-start !important; width: 100% !important; text-align: left !important;'
        '}'
        'section[data-testid="stSidebar"] [class*="st-key-set_nav_"] button {'
        '  border: 0 !important; box-shadow: none !important;'
        '  border-radius: 9px !important; min-height: 36px !important; padding: 0 10px !important;'
        '  background: transparent !important; color: var(--ink-row) !important;'
        '}'
        'section[data-testid="stSidebar"] [class*="st-key-set_nav_"] button p { font-size: 13.5px !important; font-weight: 400 !important; }'
        'section[data-testid="stSidebar"] [class*="st-key-set_nav_"] button:hover { background: var(--surface-2) !important; }'
        f'section[data-testid="stSidebar"] .st-key-set_nav_{_cur_sec} button {{ background: var(--surface-3) !important; color: var(--ink-primary) !important; }}'
        f'section[data-testid="stSidebar"] .st-key-set_nav_{_cur_sec} button p {{ font-weight: 500 !important; }}'
        '</style>',
        unsafe_allow_html=True,
    )

    st.button("アプリに戻る", key="settings_back_sb", icon=":material/arrow_back:", use_container_width=True, on_click=_close_settings)
    _sq = st.text_input("検索", key="settings_nav_search", placeholder="検索", label_visibility="collapsed").strip().lower()

    if not _sq or _sq in "プロフィール" or _sq in str(_disp).lower():
        st.markdown('<div class="sb-settings-group">プロフィール</div>', unsafe_allow_html=True)
        st.button(f"{_initial}  {_disp}", key="set_nav_profile", use_container_width=True,
                  on_click=_select_settings_section, args=("account",))

    for _grp_label, _grp_items in _SETTINGS_NAV_GROUPS:
        _matched = [
            (_k, _lbl, _ico) for (_k, _lbl, _ico) in _grp_items
            if not _sq or (_sq in _lbl.lower()) or (_sq in _grp_label.lower())
        ]
        if not _matched:
            continue
        st.markdown(f'<div class="sb-settings-group">{html.escape(_grp_label)}</div>', unsafe_allow_html=True)
        for _sec_key, _sec_label, _sec_icon in _matched:
            st.button(
                _sec_label,
                key=f"set_nav_{_sec_key}",
                icon=_sec_icon,
                use_container_width=True,
                on_click=_select_settings_section,
                args=(_sec_key,),
            )


def _render_chat_sidebar():
    """通常時の左サイドバー（検索・ピン留め・履歴・最下部アカウントメニュー）"""
    # ── ブランドヘッダー（YUMIQA アイコン + YUMIQA｜AI弓道分析）：JSでサイドバーヘッダーに移動 ───
    _sb_yumiqa_b64 = get_asset_base64("yumiqa_icon.png")
    _sb_img_src = f"data:image/png;base64,{_sb_yumiqa_b64}" if _sb_yumiqa_b64 else "/app/static/icon-192.png"
    st.markdown(f"""
    <div id="kyudo-sidebar-brand" style="display: flex; align-items: center; gap: 8px; padding: 6px 4px 14px 4px;">
        <div style="width: 24px; height: 24px; display: flex; align-items: center; justify-content: center; flex-shrink: 0;">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
                <circle cx="12" cy="12" r="9.5"></circle>
                <circle cx="12" cy="12" r="5.5"></circle>
                <circle cx="12" cy="12" r="2" fill="#9A3F35" stroke="none"></circle>
            </svg>
        </div>
        <div>
            <div class="sb-brand-name">YUMIQA</div>
            <span class="sb-brand-tag">AI弓道分析</span>
        </div>
    </div>
    <script>
    (function kyudoBrandMount() {{
        function moveBrand() {{
            var brand = document.getElementById('kyudo-sidebar-brand');
            var header = document.querySelector('[data-testid="stSidebarHeader"]');
            if (!brand || !header) return false;
            if (header.contains(brand)) return true;
            var collapseBtn = header.querySelector('[data-testid="stSidebarCollapseButton"]');
            // ヘッダーの先頭（✕ボタンの左横）に移動
            if (collapseBtn) {{
                header.insertBefore(brand, collapseBtn);
            }} else {{
                header.prepend(brand);
            }}
            // インラインスタイルをリセット（CSSで制御）
            brand.style.cssText = '';
            // 元の UserContent 内に残る wrapper の余白を詰める
            var uc = document.querySelector('[data-testid="stSidebarUserContent"]');
            if (uc) {{
                var firstEl = uc.firstElementChild;
                if (firstEl) {{
                    firstEl.style.marginTop = '0';
                    firstEl.style.paddingTop = '0';
                }}
            }}
            return true;
        }}
        // 即時実行 → 失敗したらリトライ
        if (!moveBrand()) {{
            [50, 150, 300, 600, 1000].forEach(function(d) {{ setTimeout(moveBrand, d); }});
        }}
        // Streamlit の再レンダリング後も維持する MutationObserver
        var obs = new MutationObserver(function(mutations) {{
            var brand = document.getElementById('kyudo-sidebar-brand');
            var header = document.querySelector('[data-testid="stSidebarHeader"]');
            if (brand && header && !header.contains(brand)) {{
                moveBrand();
            }}
        }});
        var target = document.querySelector('[data-testid="stSidebar"]') || document.body;
        obs.observe(target, {{ childList: true, subtree: true }});
    }})();
    </script>
    """, unsafe_allow_html=True)

    # ── 新規相談ボタン ──────────────────────────────────────────
    if st.button("新しい相談", key="sidebar_new_chat_btn", icon=":material/add:", use_container_width=True, help="⌘K / Ctrl+Shift+O"):
        new_id = f"session_{int(time.time())}"
        st.session_state.current_session_id = new_id
        st.session_state.messages = []
        st.session_state["app_view"] = "chat"
        st.rerun()

    # ── ピン留め：履歴からピン留めしたチャットがある時だけ表示 ──
    render_custom_sidebar_section("pins", "ピン留め", ":material/push_pin:")

    # ── 履歴（今日／昨日／過去7日間／それ以前）：各行にピン留めボタン ──────
    all_sess = get_all_sessions()
    if all_sess:
        cur_id = st.session_state.get("current_session_id", all_sess[0]["id"])
        pinned_ids = {x.get("session_id") for x in load_sidebar_items("pins") if x.get("session_id")}

        _q = st.text_input("過去の相談を検索...", key="sidebar_search_chats", placeholder="過去の相談を検索...", label_visibility="collapsed")
        if _q.strip():
            _shown = [x for x in all_sess if _q.strip().lower() in x["title"].lower()]
            if not _shown:
                st.caption("一致するチャットがありません")
        else:
            # 履歴が増えすぎないよう、最初は10件だけ表示し「もっと見る」で10件ずつ追加表示する
            _hist_n = max(_HIST_PAGE, int(st.session_state.get("hist_show_n", _HIST_PAGE)))
            _shown = all_sess[:_hist_n]

        # 選択中の履歴の強調は、キーを変えずにCSSだけで行う（余計な要素を増やさないよう最初の見出しに同梱）
        _act_style = ""
        if st.session_state.get("app_view", "chat") == "chat":
            _act_cls = "st-key-" + re.sub(r"[^A-Za-z0-9_-]", "-", f"sess_btn_{cur_id}")
            _act_style = (
                '<style>section[data-testid="stSidebar"] .' + _act_cls + ' button{background:var(--surface-3) !important;color:var(--ink-primary) !important;}'
                'section[data-testid="stSidebar"] .' + _act_cls + ' button p{font-weight:500 !important;}</style>'
            )
        _first_group = True
        for group_name, group_items in group_sessions_by_date(_shown).items():
            st.markdown(f"{_act_style if _first_group else ''}<div class='sb-section-label'>{group_name}</div>", unsafe_allow_html=True)
            _first_group = False

            for sess in group_items:
                is_active = (sess["id"] == cur_id)
                is_pinned = sess["id"] in pinned_ids
                col_btn, col_opt = st.columns([0.84, 0.16])

                with col_btn:
                    # キーは常に固定。選択中かどうかでキーを変えると、タップ直後に履歴が増えて消える原因になる
                    st.button(sess['title'], key=f"sess_btn_{sess['id']}", use_container_width=True,
                              on_click=_open_session, args=(sess["id"],))
                    # 右クリックメニュー用（画面には表示しない）
                    st.button("unpin" if is_pinned else "pin", key=f"hist_pin_{sess['id']}",
                              on_click=_toggle_session_pin, args=(sess, is_pinned))

                with col_opt:
                    with st.popover("···", use_container_width=True):
                        st.caption("チャット設定")
                        rename_val = st.text_input("タイトル変更", value=sess["title"], key=f"ren_{sess['id']}")
                        if st.button("ピン留めを外す" if is_pinned else "ピン留めする", key=f"b_pin_{sess['id']}",
                                     icon=":material/push_pin:", use_container_width=True):
                            _toggle_session_pin(sess, is_pinned)
                            st.rerun()
                        if st.button("変更保存", key=f"b_ren_{sess['id']}", use_container_width=True):
                            rename_session(sess["id"], rename_val)
                            _pins = load_sidebar_items("pins")
                            for x in _pins:
                                if x.get("session_id") == sess["id"] and rename_val.strip():
                                    x["label"] = rename_val.strip()
                            save_sidebar_items("pins", _pins)
                            st.rerun()
                        if st.button("このチャットを削除", key=f"b_del_{sess['id']}", icon=":material/delete:", use_container_width=True):
                            delete_session(sess["id"])
                            save_sidebar_items("pins", [x for x in load_sidebar_items("pins") if x.get("session_id") != sess["id"]])
                            if is_active:
                                remains = get_all_sessions()
                                if remains:
                                    st.session_state.current_session_id = remains[0]["id"]
                                    st.session_state.messages = load_session_messages(remains[0]["id"]) or []
                                else:
                                    new_id = f"session_{int(time.time())}"
                                    st.session_state.current_session_id = new_id
                                    st.session_state.messages = []
                            st.rerun()

        # ── 「もっと見る」／「表示を減らす」（検索中は全件表示なので出さない） ──
        if not _q.strip():
            _remaining = len(all_sess) - len(_shown)
            if _remaining > 0:
                st.button(f"もっと見る（残り{_remaining}件）", key="hist_show_more", icon=":material/expand_more:",
                          use_container_width=True, on_click=_hist_show_more)
            elif len(all_sess) > _HIST_PAGE:
                st.button("表示を減らす", key="hist_show_less", icon=":material/expand_less:",
                          use_container_width=True, on_click=_hist_show_less)

    # ── 最下部固定：アカウントバー＆ポップオーバーメニュー（ChatGPTスタイル） ──
    cur_user = st.session_state.get("logged_in_user", "default")
    _is_guest = bool(st.session_state.get("is_guest"))
    try:
        _disp_raw = (load_users().get(cur_user, {}) or {}).get("display_name") or cur_user
    except Exception:
        _disp_raw = cur_user
    disp_name = "ゲスト" if _is_guest else (_disp_raw if _disp_raw and _disp_raw != "default" else "archer")
    _initial = (str(disp_name).strip()[:1] or "U").upper()
    _safe_init = re.sub(r"[^0-9A-Za-zぁ-んァ-ヶ一-龥]", "", _initial)[:1] or "Y"
    _acc_sub = "ゲスト（一時利用）" if _is_guest else ("クラウド自動保存" if is_supabase_enabled() else "ローカル保存")
    _acc_short = "ゲスト" if _is_guest else ("クラウド保存" if is_supabase_enabled() else "ローカル保存")

    st.markdown(
        '<style>'
        'section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopoverButton"]::before,'
        'section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopover"] button::before {'
        f'  content: "{_safe_init}";'
        '  width: 30px; height: 30px; border-radius: 9999px;'
        '  background: var(--shu); color: var(--on-accent);'
        '  display: inline-flex; align-items: center; justify-content: center;'
        '  font-size: 12.5px; font-weight: 700; flex-shrink: 0; margin-right: 10px;'
        '}'
        'section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"],'
        'section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopover"] button [data-testid="stMarkdownContainer"] {'
        '  display: flex !important; flex-direction: column !important; align-items: flex-start !important;'
        '  text-align: left !important; line-height: 1.25 !important;'
        '}'
        'section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"]::after,'
        'section[data-testid="stSidebar"] .st-key-sb_account [data-testid="stPopover"] button [data-testid="stMarkdownContainer"]::after {'
        f'  content: "{_acc_short}";'
        '  font-size: 11px; font-weight: 400; color: var(--ink-muted); margin-top: 2px; line-height: 1.2;'
        '}'
        '</style>',
        unsafe_allow_html=True,
    )
    with st.container(key="sb_account"):
        with st.popover(f"{disp_name}", use_container_width=True):
            st.markdown(
                f'<div class="sb-acc-head">'
                f'<div class="sb-acc-avatar">{html.escape(_initial)}</div>'
                f'<div><div class="sb-acc-name">{html.escape(str(disp_name))}</div>'
                f'<div class="sb-acc-sub">{html.escape(_acc_sub)}</div></div>'
                f'</div>'
                f'<div class="sb-acc-sep"></div>',
                unsafe_allow_html=True,
            )
            if st.button("動画撮影のコツ", key="acc_menu_video_guide", icon=":material/videocam:", use_container_width=True):
                show_video_diagnosis_guide()
            if st.button("このAIでできること", key="acc_menu_capabilities", icon=":material/auto_awesome:", use_container_width=True):
                show_capabilities_dialog()
            st.button("設定", key="acc_menu_settings", icon=":material/settings:", use_container_width=True, on_click=_open_settings)
            st.button("フィードバック・ご要望", key="acc_menu_feedback", icon=":material/feedback:", use_container_width=True, on_click=_select_settings_section, args=("feedback",))
            st.markdown('<div class="sb-acc-sep"></div>', unsafe_allow_html=True)
            if st.button("利用規約", key="acc_menu_terms", icon=":material/description:", use_container_width=True):
                show_terms_dialog()
            if st.button("プライバシーポリシー", key="acc_menu_privacy", icon=":material/privacy_tip:", use_container_width=True):
                show_privacy_dialog()
            st.markdown('<div class="sb-acc-sep"></div>', unsafe_allow_html=True)
            st.button("ログアウト", key="acc_menu_logout", icon=":material/logout:", use_container_width=True, on_click=_perform_logout)


with st.sidebar:
    if st.session_state.get("app_view") == "settings":
        _render_settings_sidebar()
    else:
        _render_chat_sidebar()

# ==================== サイドバーの右クリックメニュー（履歴・ピン留め・プロジェクト） ====================
# Streamlit には右クリックメニューの機能がないため、親ページに小さなJSを1回だけ注入し、
# 右クリックされた行の「ピン」ボタン／「···」ボタンを代わりに押す方式で実現する。
_CTX_MENU_JS = r"""
(function () {
  if (document.getElementById('kyudo-ctx-script-v3')) return;
  var marker = document.createElement('meta'); marker.id = 'kyudo-ctx-script-v3'; document.head.appendChild(marker);

  var st = document.createElement('style');
  st.textContent = [
    '#kyudo-ctx{position:fixed;z-index:2147483647;display:none;min-width:190px;padding:6px;',
    'background:var(--surface-2,#fff);color:var(--ink-primary,#0d0d0d);border:1px solid var(--border-subtle,rgba(0,0,0,.12));',
    'border-radius:12px;box-shadow:var(--shadow-lg,0 18px 48px -14px rgba(0,0,0,.25));font-family:var(--font-sans,sans-serif);font-size:13.5px;}',
    '#kyudo-ctx button{display:block;width:100%;text-align:left;padding:8px 12px;border:0;border-radius:8px;background:transparent;',
    'color:inherit;font:inherit;cursor:pointer;}',
    '#kyudo-ctx button:hover{background:var(--surface-3,#ececec);}'
  ].join('');
  document.head.appendChild(st);

  var old = document.getElementById('kyudo-ctx'); if (old) old.remove();
  var menu = document.createElement('div'); menu.id = 'kyudo-ctx'; document.body.appendChild(menu);
  function hide() { menu.style.display = 'none'; menu.innerHTML = ''; }
  function addItem(label, fn) {
    var b = document.createElement('button'); b.textContent = label;
    b.addEventListener('click', function (ev) { ev.stopPropagation(); hide(); setTimeout(fn, 0); });
    menu.appendChild(b);
  }

  document.addEventListener('contextmenu', function (e) {
    var sel = '[class*="st-key-sess_btn_"],[class*="st-key-sess_active_"],[class*="st-key-pins_use_"]';
    var row = e.target.closest ? e.target.closest(sel) : null;
    if (!row) { hide(); return; }
    var block = row.closest('[data-testid="stHorizontalBlock"]');
    if (!block) return;
    var moreBtn = block.querySelector('[data-testid="stPopover"] button');
    var pinBtn = block.querySelector('[class*="st-key-hist_pin_"] button');
    e.preventDefault();
    menu.innerHTML = '';
    if (pinBtn) {
      var pinned = (pinBtn.textContent || '').indexOf('unpin') !== -1;
      addItem(pinned ? 'ピン留めを外す' : 'ピン留めする', function () { pinBtn.click(); });
    }
    if (moreBtn) {
      var isHist = !!pinBtn;
      addItem(isHist ? '名前を変更・削除…' : '編集・削除…', function () { moreBtn.click(); });
    }
    if (!menu.children.length) return;
    menu.style.display = 'block';
    var x = Math.min(e.clientX, window.innerWidth - menu.offsetWidth - 8);
    var y = Math.min(e.clientY, window.innerHeight - menu.offsetHeight - 8);
    menu.style.left = Math.max(8, x) + 'px'; menu.style.top = Math.max(8, y) + 'px';
  }, true);

  /* ---- キーボードショートカット（ChatGPT / Claude と同じ操作感） ---- */
  function focusInput() {
    var t = document.querySelector('[data-testid="stChatInput"] textarea');
    if (t) t.focus();
  }
  function isTyping(el) {
    if (!el) return false;
    var tag = (el.tagName || '').toLowerCase();
    return tag === 'input' || tag === 'textarea' || el.isContentEditable;
  }
  document.addEventListener('keydown', function (ev) {
    var mod = ev.ctrlKey || ev.metaKey;
    var k = (ev.key || '').toLowerCase();
    if (mod && ev.shiftKey && k === 'o') {            /* 新しいチャット */
      ev.preventDefault();
      var nb = document.querySelector('.st-key-sidebar_new_chat_btn button');
      if (nb) nb.click();
      setTimeout(focusInput, 500);
    } else if (mod && !ev.shiftKey && k === 'k') {   /* チャット検索 */
      var si = document.querySelector('.st-key-sidebar_search_chats input');
      if (si) { ev.preventDefault(); si.focus(); si.select(); }
    } else if (ev.shiftKey && k === 'escape') {      /* 入力欄へ戻る */
      ev.preventDefault(); focusInput();
    } else if (k === '/' && !mod && !ev.altKey && !isTyping(ev.target)) {
      ev.preventDefault(); focusInput();
    }
  });
  /* PC（マウス操作）のときだけ、開いた直後に入力欄へフォーカス（スマホではキーボードが勝手に出ないように） */
  if (window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
    setTimeout(focusInput, 700);
  }

  /* 下部バッジ非表示化に伴い持ち上げ不要（常に下部へ詰める） */
  document.documentElement.classList.remove('kyudo-lift');

  /* 最後の行が入力欄の真上に来るように、本文の下余白を入力欄の実測の高さに合わせる */
  function updateBottomPad() {
    var b = document.querySelector('[data-testid="stBottom"]');
    if (!b) return;
    var pos = getComputedStyle(b).position;
    var pad = (pos === 'fixed' || pos === 'absolute') ? Math.ceil(b.getBoundingClientRect().height) + 20 : 24;
    document.documentElement.style.setProperty('--kyudo-main-pad', pad + 'px');
  }
  updateBottomPad();
  window.addEventListener('resize', updateBottomPad);
  setInterval(updateBottomPad, 800);

  /* ソフトウェアキーボード追従：キーボード表示時に入力欄を持ち上げて常に見えるようにする */
  /* ソフトウェアキーボード追従：カクつきゼロのシルキースムーズ処理 */
  var isAndroidApp = !!window.AndroidAuth;
  var rafId = null;

  function handleKeyboard() {
    // APK環境ではOSネイティブのadjustResizeがWebView全体を滑らかに縮小するため、JSの二重変形によるカクつきを防ぐ
    if (isAndroidApp) return;

    var b = document.querySelector('[data-testid="stBottom"]');
    if (!b) return;

    if (window.visualViewport) {
      if (rafId) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(function () {
        var offset = window.innerHeight - window.visualViewport.height;
        if (offset > 70) {
          b.style.setProperty('transform', 'translateY(-' + Math.round(offset) + 'px)', 'important');
        } else {
          b.style.setProperty('transform', 'none', 'important');
        }
      });
    }
  }

  if (window.visualViewport) {
    window.visualViewport.addEventListener('resize', handleKeyboard);
    window.visualViewport.addEventListener('scroll', handleKeyboard);
  }
  document.addEventListener('focusin', function (e) {
    if (e.target && (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT')) {
      handleKeyboard();
    }
  });
  document.addEventListener('focusout', function (e) {
    if (e.target && (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT')) {
      setTimeout(function () {
        var b = document.querySelector('[data-testid="stBottom"]');
        if (b) b.style.setProperty('transform', 'none', 'important');
      }, 100);
    }
  });

  document.addEventListener('click', hide, true);
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') hide(); });
  window.addEventListener('scroll', hide, true);
  window.addEventListener('resize', hide);
})();
"""

def _with_thinking(gen, slot):
    """最初のチャンクが届くまで「考え中…」を出し、届いたら消す。"""
    first = True
    for chunk in gen:
        if first:
            slot.empty()
            first = False
        yield chunk
    if first:
        slot.empty()

def render_sidebar_context_menu():
    loader = (
        "<script>(function(){try{var d=window.parent.document;"
        "var s=d.createElement('script');s.textContent=" + json.dumps(_CTX_MENU_JS).replace("</", "<\\/") + ";"
        "d.head.appendChild(s);}catch(e){console.warn('context menu unavailable',e);}})();</script>"
    )
    # components.html は非推奨のため、st.iframe があればそちらを優先（旧バージョンはフォールバック）
    try:
        with st.container(key="sb_ctx_iframe_slot"):
            if hasattr(st, "iframe"):
                st.iframe(loader, height=1)
            else:
                components.html(loader, height=0)
    except Exception:
        pass

render_sidebar_context_menu()

# 設定ページ（SVG「AI chat — 設定」準拠）：開いているときはチャット本体を描画せずにここで終了
if st.session_state.get("app_view") == "settings":
    render_settings_page()
    st.stop()

# APIキーの安全な読み込み
env_api_key = os.environ.get("GEMINI_API_KEY", "")
if not env_api_key:
    try:
        if hasattr(st, "secrets") and "GEMINI_API_KEY" in st.secrets:
            env_api_key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
if not env_api_key:
    local_sec = os.path.join(os.path.dirname(__file__), ".streamlit", "secrets.toml")
    if os.path.exists(local_sec):
        try:
            with open(local_sec, "r", encoding="utf-8") as sf:
                for line in sf:
                    if "GEMINI_API_KEY" in line and "=" in line:
                        env_api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                        break
        except Exception:
            pass
active_api_key = env_api_key

# ==================== 現在の指導陣（選択UIはサイドバーの「新しいチャット」の下） ====================
cur_char_val = st.session_state.get("current_selected_char", list(CHARACTERS.keys())[0])
short_char_name = cur_char_val.split("（")[0]

selected_char = st.session_state.get("current_selected_char", list(CHARACTERS.keys())[0])
char_info = CHARACTERS[selected_char]
st.markdown("<div style='margin-bottom: 16px;'></div>", unsafe_allow_html=True)

def _build_chat_prompt(user_input: str, char_name: str, is_regenerate: bool, research_ctx: dict | None) -> str:
    """学術調査・ブラウザ調査・蓄積学習知見・射手メモリを統合したチャットプロンプトを構築する"""
    current_char = CHARACTERS[char_name]
    system_instruction = current_char["prompt"]

    contents = []
    for m in st.session_state.messages[-6:]:
        if m["role"] == "user":
            contents.append(f"user: {m['content']}")
        else:
            past_char = m.get("char", char_name)
            if past_char != char_name:
                contents.append(f"model: （参考：{past_char}による過去の回答）{m['content']}")
            else:
                contents.append(f"model: {m['content']}")
    contents.append(f"user: {user_input}")

    char_switch_note = ""
    last_asst = next((m for m in reversed(st.session_state.messages) if m["role"] == "assistant"), None)
    if last_asst and last_asst.get("char", char_name) != char_name:
        char_switch_note = (
            f"\n\n【⚠️ キャラクター切替】\n"
            f"先ほどまでは「{last_asst.get('char')}」が対応していましたが、"
            f"今からあなた「{char_name}」が担当します。\n"
            f"あなた自身のキャラクター設定・口調・視点で必ず回答してください。"
            f"前のキャラクターの話し方や表現を引き継がないこと。\n"
        )

    memory_section = build_memory_prompt_section(st.session_state.get("logged_in_user", "default"))
    custom_instructions = build_custom_instructions_prompt(st.session_state.get("logged_in_user", "default"))

    regen_instruction = ""
    if is_regenerate:
        regen_instruction = (
            "\n\n【★別の角度からの再生成リクエスト】\n"
            "射手から『別の視点・アプローチから再指導してほしい』とリクエストされました。\n"
            "先ほどとは異なる着眼点（例: 呼吸や丹田の意識、別の関節・身体部位の連動、心構え、道場ですぐ試せる別の練習ドリルなど）から、"
            "射手に新しい気づきを与える新鮮な切り口で温かくアドバイスしてください。\n"
        )

    feedback_hint = build_learning_feedback_hint()
    research_hint = build_learned_research_hint(research_ctx)
    return (
        f"{research_hint}"
        f"【弓道の科学的論文・生体力学研究文献知見（補足知識ベース）】\n"
        f"{KYUDO_SCIENTIFIC_EVIDENCE}\n\n"
        f"{feedback_hint}"
        f"{memory_section}"
        f"{custom_instructions}"
        f"{char_switch_note}"
        f"{regen_instruction}"
        f"【設定・役割（上記で調査した学術論文・Web知見を根拠にしつつ、生体力学・骨格アライメントの説明は身体の専門知識がない人にも直感的にわかる日常の言葉に言い換えて回答してください。弓道用語はそのまま使ってかまいません）】\n"
        f"{system_instruction}\n\n"
        f"{custom_instructions}"
        f"{memory_section}"
        f"【会話内容】\n" + "\n".join(contents)
    )


# 応答生成関数（テキスト用）
def generate_response(user_input: str, char_name: str, api_key: str, is_regenerate: bool = False) -> str:
    model_candidates = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"]
    if api_key:
        try:
            client = _create_gemini_client(api_key)
            research_ctx = _research_kyudo_for_query(user_input)
            prompt_text = _build_chat_prompt(user_input, char_name, is_regenerate, research_ctx)

            response_text = None
            last_err = None
            seen_urls = set()
            extra_web_sources = []
            extra_queries = []
            temp_setting = 0.85 if is_regenerate else 0.7
            for m_name in model_candidates:
                for use_search in (True, False):
                    try:
                        response = client.models.generate_content(
                            model=m_name,
                            contents=prompt_text,
                            config=_build_search_config(temperature=temp_setting, use_search=use_search),
                        )
                        _collect_grounding_from_response(response, seen_urls, extra_web_sources, extra_queries)
                        if response.text:
                            response_text = response.text
                            break
                    except Exception as e:
                        last_err = e
                        continue
                if response_text:
                    break

            if response_text:
                sources_md = _finalize_research_context(
                    research_ctx, extra_web_sources, extra_queries, user_input, response_text, "chat", char_name
                )
                return response_text + sources_md
            elif last_err:
                raise last_err
        except Exception as e:
            research_ctx = _research_kyudo_for_query(user_input)
            fallback_ans = get_local_response(user_input, char_name)
            sources_md = _finalize_research_context(
                research_ctx, [], [], user_input, fallback_ans, "chat", char_name
            )
            return f"⚠️ Gemini API呼び出し中にエラーが発生しました: {str(e)}\n\n（以下は知識ベースからの参考回答です）\n\n" + fallback_ans + sources_md

    research_ctx = _research_kyudo_for_query(user_input)
    fallback_ans = get_local_response(user_input, char_name)
    sources_md = _finalize_research_context(
        research_ctx, [], [], user_input, fallback_ans, "chat", char_name
    )
    return fallback_ans + sources_md


def _yield_typewriter_chunks(text: str, chunk_size: int = 4, delay: float = 0.015):
    for start in range(0, len(text), chunk_size):
        yield text[start:start + chunk_size]
        if start + chunk_size < len(text):
            time.sleep(delay)


def generate_response_stream(
    user_input: str,
    char_name: str,
    api_key: str,
    is_regenerate: bool = False,
    research_out: dict | None = None,
    status_slot=None,
):
    """ChatGPT風：リアルタイムに文字が流れるストリーミング応答ジェネレーター"""
    model_candidates = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"]
    if not api_key:
        if status_slot is not None:
            try:
                status_slot.caption("🔎 学術論文を調査中…")
            except Exception:
                pass
        research_ctx = _research_kyudo_for_query(user_input)
        local_ans = get_local_response(user_input, char_name)
        if is_regenerate:
            local_ans = f"（別の視点からのアドバイス）\n{local_ans}\n\n呼吸のリズムと身体の軸の意識を変えて稽古を重ねてみてください。"
        sources_md = _finalize_research_context(
            research_ctx, [], [], user_input, local_ans, "chat", char_name, research_out=research_out
        )
        yield from _yield_typewriter_chunks(local_ans)
        if sources_md:
            yield sources_md
        return

    research_ctx = {}
    try:
        client = _create_gemini_client(api_key)
        if status_slot is not None:
            try:
                status_slot.caption("🔎 弓道の学術論文・Web根拠を調査中…")
            except Exception:
                pass
        research_ctx = _research_kyudo_for_query(user_input)
        if status_slot is not None:
            try:
                status_slot.caption("考え中…")
            except Exception:
                pass

        prompt_text = _build_chat_prompt(user_input, char_name, is_regenerate, research_ctx)
        temp_setting = 0.88 if is_regenerate else 0.7
        last_err = None
        for m_name in model_candidates:
            for use_search in (True, False):
                text_buffer = []
                full_text_parts = []
                candidate_had_text = False
                seen_urls = set()
                extra_web_sources = []
                extra_queries = []
                try:
                    response = client.models.generate_content_stream(
                        model=m_name,
                        contents=prompt_text,
                        config=_build_search_config(temperature=temp_setting, use_search=use_search),
                    )
                    buffered_length = 0
                    last_yield = time.monotonic()
                    for chunk in response:
                        _collect_grounding_from_response(chunk, seen_urls, extra_web_sources, extra_queries)
                        if chunk.text:
                            candidate_had_text = True
                            text_buffer.append(chunk.text)
                            full_text_parts.append(chunk.text)
                            buffered_length += len(chunk.text)
                            now = time.monotonic()
                            if buffered_length >= 6 or now - last_yield >= 0.02:
                                yield "".join(text_buffer)
                                text_buffer.clear()
                                buffered_length = 0
                                last_yield = now
                    if candidate_had_text:
                        if text_buffer:
                            yield "".join(text_buffer)
                        sources_md = _finalize_research_context(
                            research_ctx,
                            extra_web_sources,
                            extra_queries,
                            user_input,
                            "".join(full_text_parts),
                            "chat",
                            char_name,
                            research_out=research_out,
                        )
                        if sources_md:
                            yield sources_md
                        return
                    last_err = RuntimeError("Geminiから回答が返されませんでした。")
                except Exception as e:
                    if text_buffer:
                        yield "".join(text_buffer)
                    if candidate_had_text:
                        _finalize_research_context(
                            research_ctx,
                            extra_web_sources,
                            extra_queries,
                            user_input,
                            "".join(full_text_parts),
                            "chat",
                            char_name,
                            research_out=research_out,
                        )
                        yield f"\n\n⚠️ 回答の途中でGeminiとの通信が途切れました: {e}"
                        return
                    last_err = e

        if last_err:
            yield f"⚠️ Geminiで回答を生成できなかったため、ローカル参考回答を表示します。原因: {last_err}\n\n"
        local_ans = get_local_response(user_input, char_name)
        sources_md = _finalize_research_context(
            research_ctx, [], [], user_input, local_ans, "chat", char_name, research_out=research_out
        )
        yield from _yield_typewriter_chunks(local_ans)
        if sources_md:
            yield sources_md
    except Exception as e:
        if not research_ctx:
            research_ctx = _research_kyudo_for_query(user_input)
        sources_md = _finalize_research_context(
            research_ctx, [], [], user_input, "", "chat", char_name, research_out=research_out
        )
        yield f"⚠️ 応答ストリーミング中にエラーが発生しました: {str(e)}"
        if sources_md:
            yield sources_md


def get_local_response(user_input: str, char_name: str) -> str:
    for kw, resp_dict in LOCAL_RESPONSES.items():
        if kw in user_input:
            return resp_dict.get(char_name, resp_dict["師範（無幻先生）"])
            
    if char_name == "師範（無幻先生）":
        return f"うむ、『{user_input}』についてじゃな。弓道においては、技の巧拙を追う前にまず己の姿勢と呼吸を見つめ直すことが肝要じゃ。胴造り（背筋を伸ばし体幹を安定させること）がぐらついておらぬか、肩が上がっておらぬか。教本の基本体を思い起こし、澄ました心で一本一本を大切に引きなされ。"
    elif char_name == "弓道部の先輩（葵先輩）":
        return f"『{user_input}』の相談だね！それ、私も部活で練習してるときにすごく考えたことあるよ。最初は焦らず、素引きや巻藁（近くの藁の的）でゆっくり自分の体の感覚を確かめてみるのがオススメ！一緒に一歩ずつステップアップしていこうね！"
    else:
        return f"入力パラメータ『{user_input}』を受領。解析の結果、運動連鎖における体幹の安定性および肩甲胸郭関節（肩甲骨まわり）の可動域が当該事象に寄与している可能性が高いと推定されます。矢束（引き尺の長さ）の均等性と左右の筋出力バランスを再確認することを推奨します。"

# ==================== 3D立体骨格＆筋肉活動可視化関数（Linear Cyber Dark スタイル） ====================
def create_muscle_radar_chart(muscle_scores: dict):
    _short_labels = {
        "首肩の脱力(僧帽筋)": "首肩の脱力<br>(僧帽筋)",
        "背中の引き込み(広背筋)": "背中の引き込み<br>(広背筋)",
        "胸郭の広がり(深呼吸)": "胸郭の広がり<br>(深呼吸)",
        "体幹・丹田の安定": "体幹・丹田<br>の安定",
        "手の内の柔らかさ": "手の内の<br>柔らかさ",
        "十文字の伸び合い": "十文字の<br>伸び合い",
    }
    categories = [_short_labels.get(str(k), str(k)) for k in muscle_scores.keys()]
    values = [max(0.0, min(100.0, float(v))) for v in muscle_scores.values()]

    # レーダーチャートを閉じるために先頭要素を末尾に追加
    categories_closed = categories + [categories[0]]
    values_closed = values + [values[0]]

    benchmark_values = [85] * len(categories_closed)
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=benchmark_values,
        theta=categories_closed,
        fill='none',
        line=dict(color='rgba(16, 185, 129, 0.78)', width=2, dash='dash'),
        name='熟練者EMG研究基準（目安85）'
    ))
    fig.add_trace(go.Scatterpolar(
        r=values_closed,
        theta=categories_closed,
        fill='toself',
        fillcolor='rgba(91, 132, 196, 0.22)',
        line=dict(color='#5b84c4', width=2.5),
        marker=dict(size=6, color='#5b84c4'),
        name='今回の推定筋活動バランス'
    ))

    fig.update_layout(
        dragmode=False,
        polar=dict(
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                autorange=False,
                tickvals=[20, 40, 60, 80, 100],
                tickfont=dict(size=10, color='rgba(120,113,108,0.95)'),
                gridcolor='rgba(120,113,108,0.25)',
                linecolor='rgba(120,113,108,0.25)'
            ),
            angularaxis=dict(
                rotation=90,
                direction='clockwise',
                tickfont=dict(size=10.5, color='rgba(120,113,108,1)'),
                gridcolor='rgba(120,113,108,0.25)',
                linecolor='rgba(120,113,108,0.25)'
            ),
            bgcolor='rgba(0,0,0,0)'
        ),
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=68, r=68, t=58, b=38),
        height=370,
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.08,
            xanchor="center",
            x=0.5,
            font=dict(size=11)
        )
    )
    return fig

def create_3d_kyudo_skeleton(posture_params: dict, view_mode: str = "front"):
    # 傾きパラメータの取得（外れ値で骨格が破綻しないよう安全範囲にクランプ）
    tilt_pitch = max(-15.0, min(15.0, float(posture_params.get("trunk_tilt_pitch", 0.0) or 0.0)))
    tilt_roll = max(-15.0, min(15.0, float(posture_params.get("trunk_tilt_roll", 0.0) or 0.0)))
    elbow_offset = max(-0.18, min(0.18, float(posture_params.get("shoulder_draw_level", 0.0) or 0.0) * 0.02))

    # 人によって骨格・身長・肩幅・腕の長さが違うため体格パラメータを反映
    height_scale = max(0.80, min(1.25, float(posture_params.get("height_scale", 1.0) or 1.0)))
    shoulder_width_scale = max(0.80, min(1.25, float(posture_params.get("shoulder_width_scale", 1.0) or 1.0)))
    arm_scale = max(0.80, min(1.25, 1.0 + float(posture_params.get("draw_length_ratio", 0.0) or 0.0) * 0.003))

    # 上からの視点（俯瞰）で重要になる前後ズレのパラメータ
    torikake_depth = max(-0.20, min(0.20, float(posture_params.get("torikake_depth", 0.0) or 0.0) * 0.02))
    elbow_back_depth = max(-0.20, min(0.20, float(posture_params.get("elbow_back_depth", 0.0) or 0.0) * 0.02))
    oshide_angle_y = max(-0.20, min(0.20, float(posture_params.get("oshide_angle_y", 0.0) or 0.0) * 0.02))

    # -----------------------------------------------------------
    # 3Dキーポイント座標系: x=左右(+右), y=前後(-が射手の前面/的方向), z=天地
    # カメラは y マイナス側（射手正面斜め）から見ている
    # 動画観察: 取りかけは耳〜頬の横・顔面と同じ奥行き(y≈0)
    #           妻手肘は肩の斜め後方(y≈+0.20)に張り出す
    # -----------------------------------------------------------
    kuchiwari_z = 1.56 * height_scale
    l_wrist_pos = [0.95 * arm_scale, oshide_angle_y, kuchiwari_z]
    r_wrist_pos = [-0.18 * shoulder_width_scale, torikake_depth, kuchiwari_z]

    # 口割: 矢（L_Wrist〜R_Wrist）の直線上に乗るようにx=0.0での位置を算出（zは水平維持）
    t_kw = l_wrist_pos[0] / (l_wrist_pos[0] - r_wrist_pos[0]) if (l_wrist_pos[0] - r_wrist_pos[0]) != 0 else 0.84
    kw_y = l_wrist_pos[1] + t_kw * (r_wrist_pos[1] - l_wrist_pos[1])
    kw_z = l_wrist_pos[2] + t_kw * (r_wrist_pos[2] - l_wrist_pos[2])

    # 実測MediaPipe 3Dキーポイントがある場合はそのまま実測骨格を描画（従来チャット履歴は下のテンプレートで互換維持）
    _req_joint_keys = (
        "Head", "Neck", "Chest", "Pelvis",
        "L_Shoulder", "L_Elbow", "L_Wrist",
        "R_Shoulder", "R_Elbow", "R_Wrist",
        "L_Hip", "L_Foot", "R_Hip", "R_Foot",
        "Bow_Top", "Bow_Bottom", "Kuchiwari",
    )
    _measured = posture_params.get("measured_joints_3d")
    if isinstance(_measured, dict) and all(
        isinstance(_measured.get(jk), (list, tuple)) and len(_measured[jk]) == 3
        for jk in _req_joint_keys
    ):
        joints = {jk: [float(v) for v in _measured[jk]] for jk in _req_joint_keys}
    else:
        joints = {
            "Head": [0.0 + tilt_roll*0.01, 0.0 + tilt_pitch*0.01, 1.70 * height_scale],
            "Neck": [0.0 + tilt_roll*0.008, 0.0 + tilt_pitch*0.008, 1.50 * height_scale],
            "Chest": [0.0 + tilt_roll*0.005, 0.0 + tilt_pitch*0.005, 1.35 * height_scale],
            "Pelvis": [0.0, 0.0, 0.95 * height_scale],
            # 押手（左腕：弓を押す側・矢の高さに合わせて水平に伸ばす）
            "L_Shoulder": [0.22 * shoulder_width_scale, 0.0, 1.45 * height_scale],
            "L_Elbow": [0.58 * arm_scale, oshide_angle_y * 0.5, 1.51 * height_scale],
            "L_Wrist": l_wrist_pos,
            # 妻手（右腕：弦を引く側・会・口割と同じ高さで水平に引き込む）
            "R_Shoulder": [-0.22 * shoulder_width_scale, 0.0, 1.45 * height_scale],
            "R_Elbow": [-0.55 * arm_scale, 0.12 + elbow_back_depth, (1.47 + elbow_offset) * height_scale],
            "R_Wrist": r_wrist_pos,
            # 下半身（足踏み・胴造り）
            "L_Hip": [0.14 * shoulder_width_scale, 0.0, 0.90 * height_scale],
            "L_Foot": [0.46 * height_scale, 0.0, 0.0],
            "R_Hip": [-0.14 * shoulder_width_scale, 0.0, 0.90 * height_scale],
            "R_Foot": [-0.46 * height_scale, 0.0, 0.0],
            # 弓の上下末端（握り位置L_Wristの上が長く、下がやや短い和弓比率）
            "Bow_Top": [0.95 * arm_scale, oshide_angle_y, 2.30 * height_scale],
            "Bow_Bottom": [0.95 * arm_scale, oshide_angle_y, 0.25 * height_scale],
            # 口割: 矢が上唇〜人中に触れる基準点（矢は地面と平行）
            "Kuchiwari": [0.0, round(kw_y, 3), round(kw_z, 3)]
        }
    
    # 理想の「会」（正面：三重十文字 / 真上：第4のねらい）基準骨格の取得
    _ideal_raw = posture_params.get("ideal_joints_3d")
    if isinstance(_ideal_raw, dict) and all(
        isinstance(_ideal_raw.get(jk), (list, tuple)) and len(_ideal_raw[jk]) == 3
        for jk in _req_joint_keys
    ):
        ideal_joints = {jk: [float(v) for v in _ideal_raw[jk]] for jk in _req_joint_keys}
    else:
        _hs, _sw, _am = height_scale, shoulder_width_scale, arm_scale
        _az, _ay = 1.53 * _hs, -0.10
        ideal_joints = {
            "Head": [0.0, 0.0, round(1.68 * _hs, 3)],
            "Neck": [0.0, 0.0, round(1.50 * _hs, 3)],
            "Chest": [0.0, 0.0, round(1.42 * _hs, 3)],
            "Pelvis": [0.0, 0.0, round(0.90 * _hs, 3)],
            "L_Shoulder": [round(0.21 * _sw, 3), 0.0, round(1.42 * _hs, 3)],
            "L_Elbow": [round(0.56 * _am, 3), -0.05, round(1.48 * _hs, 3)],
            "L_Wrist": [round(0.90 * _am, 3), _ay, round(_az, 3)],
            "R_Shoulder": [round(-0.21 * _sw, 3), 0.0, round(1.42 * _hs, 3)],
            "R_Elbow": [round(-0.56 * _am, 3), 0.08, round(1.49 * _hs, 3)],
            "R_Wrist": [round(-0.18 * _sw, 3), _ay, round(_az + 0.005 * _hs, 3)],
            "L_Hip": [round(0.13 * _sw, 3), 0.0, round(0.88 * _hs, 3)],
            "L_Foot": [round(0.44 * _hs, 3), 0.0, 0.0],
            "R_Hip": [round(-0.13 * _sw, 3), 0.0, round(0.88 * _hs, 3)],
            "R_Foot": [round(-0.44 * _hs, 3), 0.0, 0.0],
            "Bow_Top": [round(0.86 * _am, 3), _ay, round(2.32 * _hs, 3)],
            "Bow_Bottom": [round(0.80 * _am, 3), _ay, round(0.42 * _hs, 3)],
            "Kuchiwari": [0.0, _ay, round(_az + 0.003 * _hs, 3)],
        }

    # 3D座標の異常値・NaNサニタイズ（外れ値で頭上へ棒が突き抜ける等の描画破綻を防止）
    for _jk in _req_joint_keys:
        _pt = joints.get(_jk)
        _ipt = ideal_joints[_jk]
        if not isinstance(_pt, (list, tuple)) or len(_pt) != 3 or any(not math.isfinite(float(v)) for v in _pt):
            joints[_jk] = list(_ipt)
        else:
            _z_lo = 1.60 * height_scale if _jk == "Bow_Top" else (0.50 * height_scale if _jk in ("L_Wrist", "R_Wrist", "Kuchiwari") else 0.0)
            _z_hi = 2.55 * height_scale if _jk == "Bow_Top" else (0.90 * height_scale if _jk == "Bow_Bottom" else 2.05 * height_scale)
            joints[_jk] = [
                round(max(-1.25, min(1.25, float(_pt[0]))), 3),
                round(max(-0.55, min(0.55, float(_pt[1]))), 3),
                round(max(_z_lo, min(_z_hi, float(_pt[2]))), 3),
            ]

    # 会の横基準線（矢筋ライン・理想の会シルエットの上肢）の高さを動画の矢と同じ高さに揃える
    _arrow_z_meas = round((joints["L_Wrist"][2] + joints["R_Wrist"][2]) * 0.5, 3)
    _ideal_arrow_z = (ideal_joints["L_Wrist"][2] + ideal_joints["R_Wrist"][2]) * 0.5
    _dz_ideal = _arrow_z_meas - _ideal_arrow_z
    for _ak in ("L_Wrist", "R_Wrist", "Kuchiwari", "L_Elbow", "R_Elbow", "Bow_Top", "Bow_Bottom"):
        ideal_joints[_ak] = [
            ideal_joints[_ak][0],
            ideal_joints[_ak][1],
            round(ideal_joints[_ak][2] + _dz_ideal, 3),
        ]

    def _bow_curve_pts(bow_bot, grip, bow_top, bulge_x: float = 0.14):
        pts = []
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            # 握り(grip)から下弭(bow_bot)
            p = [bow_bot[i] * (1.0 - t) + grip[i] * t for i in range(3)]
            p[0] += bulge_x * 0.75 * math.sin(math.pi * t)
            pts.append(p)
        for t in (0.25, 0.5, 0.75, 1.0):
            # 握り(grip)から上弭(bow_top)
            p = [grip[i] * (1.0 - t) + bow_top[i] * t for i in range(3)]
            p[0] += bulge_x * math.sin(math.pi * t)
            pts.append(p)
        return pts

    # 骨格リンク定義（和弓は曲線トレースで描画するため除く）
    bones = [
        ("Head", "Neck", "#f43f5e", 5),
        ("Neck", "Chest", "#7a8c82", 6),
        ("Chest", "Pelvis", "#7a8c82", 7),
        # 押手リンク
        ("Chest", "L_Shoulder", "#7a8c82", 5),
        ("L_Shoulder", "L_Elbow", "#5b84c4", 5.5),
        ("L_Elbow", "L_Wrist", "#5b84c4", 5.5),
        # 妻手リンク
        ("Chest", "R_Shoulder", "#7a8c82", 5),
        ("R_Shoulder", "R_Elbow", "#c58b3a", 5.5),
        ("R_Elbow", "R_Wrist", "#c58b3a", 5.5),
        # 下半身リンク
        ("Pelvis", "L_Hip", "#7a8c82", 5),
        ("L_Hip", "L_Foot", "#7a8c82", 5),
        ("Pelvis", "R_Hip", "#7a8c82", 5),
        ("R_Hip", "R_Foot", "#7a8c82", 5),
        # 矢（L_Wrist から 口割 → R_Wrist への水平ベクトル）
        ("L_Wrist", "Kuchiwari", "#b8912f", 4),
        ("Kuchiwari", "R_Wrist", "#b8912f", 4),
        # 弦（Bow_Top -> R_Wrist -> Bow_Bottom）
        ("Bow_Top", "R_Wrist", "#a8a29e", 1.8),
        ("R_Wrist", "Bow_Bottom", "#a8a29e", 1.8),
    ]

    fig = go.Figure()

    # 1) 実測骨格ボーンの描画
    for start, end, color, width in bones:
        p1 = joints[start]
        p2 = joints[end]
        fig.add_trace(go.Scatter3d(
            x=[p1[0], p2[0]],
            y=[p1[1], p2[1]],
            z=[p1[2], p2[2]],
            mode='lines',
            line=dict(color=color, width=width),
            hoverinfo='none',
            showlegend=False
        ))

    # 和弓（曲線）を描画
    bow_pts = _bow_curve_pts(joints["Bow_Bottom"], joints["L_Wrist"], joints["Bow_Top"])
    fig.add_trace(go.Scatter3d(
        x=[p[0] for p in bow_pts],
        y=[p[1] for p in bow_pts],
        z=[p[2] for p in bow_pts],
        mode='lines',
        line=dict(color='#8a6bb0', width=4.5),
        hoverinfo='none',
        showlegend=False
    ))

    # 3) 関節ポイント（重なり防止のため文字ラベルは主要ランドマークのみ、全関節名はホバー表示）
    _hover_names = {
        "Head": "頭（中心）", "Neck": "頸", "Chest": "胸", "Pelvis": "丹田",
        "L_Shoulder": "押手肩", "L_Elbow": "押手肘", "L_Wrist": "角見(押手)",
        "R_Shoulder": "妻手肩", "R_Elbow": "妻手肘", "R_Wrist": "取懸け",
        "L_Hip": "左腰", "L_Foot": "左足", "R_Hip": "右腰", "R_Foot": "右足",
        "Bow_Top": "弓(本弭)", "Bow_Bottom": "弓(末弭)",
    }
    _visible_labels = {
        "Head": "頭", "L_Wrist": "押手", "R_Elbow": "妻手肘",
        "R_Wrist": "取懸け", "L_Foot": "左足", "R_Foot": "右足",
    }
    joint_keys_body = [k for k in joints.keys() if k != "Kuchiwari"]
    jx = [joints[k][0] for k in joint_keys_body]
    jy = [joints[k][1] for k in joint_keys_body]
    jz = [joints[k][2] for k in joint_keys_body]
    j_texts = [_visible_labels.get(k, "") for k in joint_keys_body]
    j_hovers = [_hover_names.get(k, k) for k in joint_keys_body]

    fig.add_trace(go.Scatter3d(
        x=jx, y=jy, z=jz,
        mode='markers+text',
        marker=dict(size=4.2, color='#2b4c7e'),
        text=j_texts,
        hovertext=j_hovers,
        textposition="top center",
        textfont=dict(size=9.5, color='rgba(120,113,108,0.95)'),
        hoverinfo='text',
        showlegend=False
    ))

    # 口割を専用マーカーで描画（赤系ダイヤモンド）
    kw = joints["Kuchiwari"]
    fig.add_trace(go.Scatter3d(
        x=[kw[0]], y=[kw[1]], z=[kw[2]],
        mode='markers+text',
        marker=dict(
            size=5.0,
            color='#e11d48',
            symbol='diamond',
            line=dict(color='#fff1f2', width=1)
        ),
        text=["口割"],
        textposition="middle right",
        textfont=dict(size=9.5, color='#e11d48', family='sans-serif'),
        hovertext="口割：矢が上唇〜人中に触れる基準点<br>毎回同じ高さに収めることで矢所が安定",
        hoverinfo='text',
        showlegend=True,
        name="口割（矢の高さ基準点）"
    ))
    
    # 真上（俯瞰）ビュー時は肩・矢筋の基準ライン（y=-0.10）、それ以外は三重十文字の鉛直基準軸
    if view_mode == "top":
        x_limit = max(1.1, 1.05 * arm_scale)
        fig.add_trace(go.Scatter3d(
            x=[-x_limit, x_limit],
            y=[-0.10, -0.10],
            z=[_arrow_z_meas, _arrow_z_meas],
            mode='lines',
            line=dict(color='rgba(148, 163, 184, 0.70)', width=2, dash='dot'),
            hoverinfo='none',
            showlegend=True,
            name="第4のねらい（矢筋基準線）"
        ))
    else:
        fig.add_trace(go.Scatter3d(
            x=[0.0, 0.0],
            y=[0.0, 0.0],
            z=[0.0, 1.85 * height_scale],
            mode='lines',
            line=dict(color='rgba(16, 185, 129, 0.45)', width=1.8, dash='dot'),
            hoverinfo='none',
            showlegend=True,
            name="三重十文字・鉛直基準軸"
        ))

    x_range_max = max(1.30, 1.18 * arm_scale, abs(joints["L_Wrist"][0]) + 0.25, abs(joints["R_Wrist"][0]) + 0.25)
    z_range_max = max(2.68, joints["Bow_Top"][2] + 0.25, ideal_joints["Bow_Top"][2] + 0.25)

    if view_mode == "top":
        camera_cfg = dict(
            eye=dict(x=0.0, y=-0.001, z=3.20),
            center=dict(x=0.0, y=0.0, z=0.0),
            up=dict(x=0.0, y=1.0, z=0.0)
        )
    elif view_mode == "left_side":
        # 押手側（的側 +X方向）から真横に見て、胴造りの反り・屈み・押手/弓の垂直線を確認
        camera_cfg = dict(
            eye=dict(x=2.85, y=0.0, z=0.18),
            center=dict(x=0.0, y=0.0, z=-0.05),
            up=dict(x=0.0, y=0.0, z=1.0)
        )
    elif view_mode == "right_side":
        # 妻手（勝手側 -X方向）から真横に見て、妻手肘の収まり・張り出し・取り懸けの奥行きを確認
        camera_cfg = dict(
            eye=dict(x=-2.85, y=0.0, z=0.18),
            center=dict(x=0.0, y=0.0, z=-0.05),
            up=dict(x=0.0, y=0.0, z=1.0)
        )
    else:
        camera_cfg = dict(
            eye=dict(x=0.0, y=-2.85, z=0.18),
            center=dict(x=0.0, y=0.0, z=-0.05),
            up=dict(x=0.0, y=0.0, z=1.0)
        )

    fig.update_layout(
        scene=dict(
            xaxis=dict(title='左右', range=[-x_range_max, x_range_max], backgroundcolor='rgba(0,0,0,0)', gridcolor='rgba(120,113,108,0.25)', linecolor='rgba(120,113,108,0.25)', color='rgba(120,113,108,0.95)'),
            yaxis=dict(title='前後', range=[-0.85, 0.85], backgroundcolor='rgba(0,0,0,0)', gridcolor='rgba(120,113,108,0.25)', linecolor='rgba(120,113,108,0.25)', color='rgba(120,113,108,0.95)'),
            zaxis=dict(title='天地', range=[-0.15, z_range_max], backgroundcolor='rgba(0,0,0,0)', gridcolor='rgba(120,113,108,0.25)', linecolor='rgba(120,113,108,0.25)', color='rgba(120,113,108,0.95)'),
            camera=camera_cfg,
            aspectmode='data'
        ),
        paper_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=5, r=5, t=30, b=5),
        height=420,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="center",
            x=0.5,
            font=dict(size=10)
        )
    )
    return fig

def _visible_analysis_chunks(response, raw_chunks):
    marker = "```json"
    pending = ""
    json_started = False

    for chunk in response:
        text = chunk.text
        if not text:
            continue
        raw_chunks.append(text)
        if json_started:
            continue

        pending += text
        marker_index = pending.find(marker)
        if marker_index >= 0:
            visible_text = pending[:marker_index]
            if visible_text:
                yield visible_text
            json_started = True
            continue

        safe_length = len(pending) - len(marker) + 1
        if safe_length > 0:
            yield pending[:safe_length]
            pending = pending[safe_length:]

    if not json_started and pending:
        yield pending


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
    "required": ["camera_angle", "visual_facts", "observed_strengths", "observed_issues", "search_keywords", "muscle_scores", "posture_3d"],
}


# 動画・画像分析関数
def analyze_media_file(uploaded_file, user_note: str, char_name: str, api_key: str, stream_output, research_out: dict | None = None):
    output = stream_output if stream_output is not None else st
    if not api_key:
        message = "⚠️ 動画・画像の本格分析にはGemini APIキーが必要です。サイドバーにAPIキーを設定してください。（現在設定されていれば自動で解析されます）"
        chunks = _yield_typewriter_chunks(message)
        write_stream = getattr(output, "write_stream", None)
        if callable(write_stream):
            write_stream(chunks)
        else:
            output.markdown("".join(chunks))
        return message, None, None

    files_list = list(uploaded_file) if isinstance(uploaded_file, (list, tuple)) else [uploaded_file]
    files_list = [f for f in files_list if f is not None][:2]
    if not files_list:
        return "⚠️ ファイルが添付されていません。", None, None

    client = _create_gemini_client(api_key)
    model_candidates = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"]
    research_query = f"弓道 射形 生体力学 {user_note}".strip() if (user_note or "").strip() else "弓道 射形 筋電図 重心 生体力学"
    research_ctx = {}

    tmp_paths: list[str] = []
    gemini_files: list[Any] = []
    video_exts = (".mp4", ".mov", ".avi", ".webm")
    try:
        # 0) 一時保存（処理後に必ず物理シュレッダー抹消）＆ MediaPipe Pose 実測解析 + キーフレーム抽出
        current_username = st.session_state.get("logged_in_user", "default")
        user_bio_profile = build_user_biomech_profile(current_username)
        bio_list: list[dict[str, Any]] = []
        with st.spinner("🧬 骨格座標・射法八節フェーズを実測中..."):
            for uf in files_list:
                file_ext = os.path.splitext(uf.name)[1].lower()
                with tempfile.NamedTemporaryFile(delete=False, suffix=file_ext) as tmp_file:
                    tmp_file.write(uf.getbuffer())
                    tmp_path = tmp_file.name
                tmp_paths.append(tmp_path)
                is_vid = file_ext in video_exts
                if kb is not None and kb.is_cv_pose_available():
                    bio_list.append(kb.extract_media_biomechanics(tmp_path, is_video=is_vid, user_profile=user_bio_profile))

        if len(bio_list) >= 2:
            bio_data = kb.fuse_dual_view_biomechanics(bio_list[0], bio_list[1], user_profile=user_bio_profile)
        elif len(bio_list) == 1:
            bio_data = bio_list[0]
        else:
            bio_data = {"available": False}

        # 1) Geminiにファイルをアップロード
        with st.spinner("ファイルをAI道場へアップロード中..."):
            for tmp_path in tmp_paths:
                gf = client.files.upload(file=tmp_path)
                while gf.state.name == "PROCESSING":
                    time.sleep(2)
                    gf = client.files.get(name=gf.name)
                if gf.state.name == "FAILED":
                    raise ValueError("動画の処理に失敗しました。別の形式や短めの動画をお試しください。")
                gemini_files.append(gf)

        memory_section = build_memory_prompt_section(st.session_state.get("logged_in_user", "default"))
        custom_instructions = build_custom_instructions_prompt(st.session_state.get("logged_in_user", "default"))
        feedback_hint = build_learning_feedback_hint()
        base_video_hint = build_video_learning_hint(None)

        # 実測された生体力学テレメトリをプロンプトへ渡す
        bio_telemetry_block = ""
        keyframe_parts: list[Any] = []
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
                    keyframe_parts.append(types.Part.from_bytes(data=kf["jpeg"], mime_type="image/jpeg"))
                except Exception:
                    pass

        # 2) フェーズ1: 構造化JSON観測（厳密採点ルーブリック＋response_schemaでバイアス除去）
        obs_data = None
        obs_prompt = f"""
あなたは弓道の生体力学（バイオメカニクス）解析エンジンです。提供された射形動画・画像（および添付の骨格オーバーレイキーフレーム）を厳密に観察し、必ず指定のJSONスキーマに従って出力してください。

【カメラ角度判定】
camera_angle は "front" / "side" / "top" / "oblique" のいずれか（真上・俯瞰撮影なら必ず "top"、2視点入力なら正面側を主角にする）。

【厳密採点ルーブリック（0〜100点・偏りや固定値出力禁止）】
- 90〜100点: 熟練・高段者レベル。上肢の余分な力みがなく背中の深層筋主導で伸び合い、離れ・残心が不動。
- 75〜89点: 概ね良好。基本軸は保たれているが、引分け終盤〜会に軽微な癖・力みが見られる。
- 60〜74点: 要改善。僧帽筋のすくみ、左右傾き、会の浅さ、手の内の握り込み等が明確に確認できる。
- 59点以下: 顕著な崩れ・強い表層筋優位・早気や大きな矢筋ブレが見られる。
※映像に映っていない要素（例：真横撮影での左右肩水平、正面撮影での真上矢筋前後ズレ）は無理に断定せず、実測テレメトリと整合する範囲で推定し、visual_facts に「見えた範囲と見えない範囲」を正直に書いてください。

{bio_telemetry_block}
{base_video_hint}
【射手からのコメント・気になっている点】
{user_note if user_note else "特になし（全体的な射形・筋肉の使い方を見てほしい）"}
"""
        obs_contents = [*gemini_files, *keyframe_parts, obs_prompt]
        with st.spinner("🎥 射形・骨格・筋活動を立体観察中..."):
            for m_name in model_candidates:
                for use_schema in (True, False):
                    try:
                        cfg = (
                            types.GenerateContentConfig(
                                temperature=0.0,
                                response_mime_type="application/json",
                                response_schema=_OBS_RESPONSE_SCHEMA,
                            )
                            if use_schema
                            else types.GenerateContentConfig(temperature=0.0)
                        )
                        obs_resp = client.models.generate_content(
                            model=m_name,
                            contents=obs_contents,
                            config=cfg,
                        )
                        obs_raw = (getattr(obs_resp, "text", None) or "").strip()
                        jm = re.search(r"```json\s*(\{.*?\})\s*```", obs_raw, re.DOTALL) or re.search(r"(\{.*\})", obs_raw, re.DOTALL)
                        if jm:
                            parsed_obs = json.loads(jm.group(1))
                            if isinstance(parsed_obs, dict) and isinstance(parsed_obs.get("muscle_scores"), dict):
                                obs_data = parsed_obs
                                break
                    except Exception:
                        continue
                if obs_data is not None:
                    break

        # 3) フェーズ2: 観察で見えた課題に応じて J-STAGE・CiNii・Google検索・蓄積学習データを必ず調査
        if obs_data is not None:
            research_query = _derive_video_research_query(user_note, obs_data)
        with st.spinner("🔎 観察した課題の学術論文・Web根拠を調査中..."):
            research_ctx = _research_kyudo_for_query(research_query)
        research_hint = build_learned_research_hint(research_ctx)
        video_learning_hint = build_video_learning_hint(obs_data)

        # 4) ハイブリッド統合（MediaPipe/MMPose物理実測 + Gemini視覚観察）＆個人ベースライン差分計算
        if kb is not None:
            muscle_data, posture_data = kb.fuse_with_gemini_scores(bio_data, obs_data, user_profile=user_bio_profile)
        else:
            muscle_data = obs_data.get("muscle_scores") if isinstance(obs_data, dict) else None
            posture_data = obs_data.get("posture_3d") if isinstance(obs_data, dict) else None

        personal_delta = build_personal_biomechanics_delta(muscle_data, posture_data, username=current_username)
        if isinstance(posture_data, dict):
            posture_data.setdefault("hayake_threshold_sec", user_bio_profile.get("hayake_threshold_sec", 1.3))
            if user_bio_profile.get("profile_label"):
                posture_data.setdefault("user_profile_label", user_bio_profile["profile_label"])
            if personal_delta:
                posture_data["personal_delta"] = personal_delta
        update_user_biomech_profile(current_username, muscle_data, posture_data)

        obs_summary_block = ""
        if isinstance(obs_data, dict) or bio_data.get("available"):
            _delta_txt = ""
            if personal_delta:
                _dparts = []
                if "relax_delta" in personal_delta:
                    _dparts.append(f"脱力 {personal_delta['relax_delta']:+.1f}pt")
                if "deep_delta" in personal_delta:
                    _dparts.append(f"広背筋 {personal_delta['deep_delta']:+.1f}pt")
                if "sway_delta_pct" in personal_delta:
                    _dparts.append(f"会のブレ {personal_delta['sway_delta_pct']:+.1f}%")
                if _dparts:
                    _src_lbl = "あなた自身の過去" if personal_delta.get("source") == "personal" else "過去蓄積"
                    _delta_txt = f"- {_src_lbl}({personal_delta.get('sample_count', 0)}件平均)との比較: " + " / ".join(_dparts) + "\n"
            _prof_lbl = (posture_data or {}).get("user_profile_label") or user_bio_profile.get("profile_label", "")
            _prof_txt = f"- 適用された個人最適化基準: {_prof_lbl}\n" if _prof_lbl else ""
            _score_directives = _build_muscle_score_directives(muscle_data)
            _dir_txt = (
                f"- 数値整合性確定フラグ（絶対遵守：良好項目を力み・崩れと否定しないこと）: {json.dumps(_score_directives, ensure_ascii=False)}\n"
                if _score_directives
                else ""
            )
            obs_summary_block = (
                f"\n【映像・画像の立体観察＋実測結果（事実データ）】\n"
                f"{_prof_txt}"
                f"- 検出カメラ角度: {(posture_data or {}).get('camera_angle', 'front')}（モード: {(posture_data or {}).get('fusion_mode', 'single')}）\n"
                f"- 見えた良い点: {', '.join(str(x) for x in ((obs_data or {}).get('observed_strengths') or []))}\n"
                f"- 見えた課題: {', '.join(str(x) for x in ((obs_data or {}).get('observed_issues') or []))}\n"
                f"- 動作観察メモ: {(obs_data or {}).get('visual_facts', '')}\n"
                f"- ハイブリッド筋活動スコア: {json.dumps(muscle_data, ensure_ascii=False)}\n"
                f"{_dir_txt}"
                f"- 3D姿勢数値(信頼度除外): {json.dumps({k: v for k, v in (posture_data or {}).items() if k not in ('measured_joints_3d', 'ideal_joints_3d', 'personal_delta', 'kai_frame_b64', 'kai_deviations')}, ensure_ascii=False)}\n"
                f"{bio_telemetry_block}{_delta_txt}"
            )

        json_output_rule = ""
        if obs_data is None and not bio_data.get("available"):
            json_output_rule = """

--------------------------------------------------
【必須出力：末尾に以下のJSONブロックを必ず記載してください】
推定した筋活動スコア（0〜100）と3D姿勢パラメータをJSONフォーマットで出力してください。
```json
{{
  "muscle_scores": {{
    "首肩の脱力(僧帽筋)": 0,
    "背中の引き込み(広背筋)": 0,
    "胸郭の広がり(深呼吸)": 0,
    "体幹・丹田の安定": 0,
    "手の内の柔らかさ": 0,
    "十文字の伸び合い": 0
  }},
  "posture_3d": {{
    "camera_angle": "front",
    "trunk_tilt_pitch": 0.0,
    "trunk_tilt_roll": 0.0,
    "shoulder_draw_level": 0.0,
    "height_scale": 1.0,
    "shoulder_width_scale": 1.0,
    "draw_length_ratio": 0.0,
    "torikake_depth": 0.0,
    "elbow_back_depth": 0.0,
    "oshide_angle_y": 0.0
  }}
}}
```"""

        analysis_prompt = f"""
あなたは弓道の指導者（{char_name}）として、提供された射形動画（または画像）の実測骨格データ・観察結果と今回調査した学術論文・Web根拠をもとに、詳細かつ温かいコーチング回答を作成してください。
生体力学・骨格・筋肉に関する説明（解剖学的な内容）は、身体の専門知識がない射手でも直感的にイメージできる日常の言葉に言い換えて伝えてください。弓道の専門用語（角見・会・離れ・胴造りなど）はそのまま使ってかまいません。

{obs_summary_block}
{research_hint}
{video_learning_hint}
{KYUDO_SCIENTIFIC_EVIDENCE}
{feedback_hint}
{memory_section}
{custom_instructions}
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
※「6. 📚【参考・引用根拠】」のような独立セクションや参考文献リスト・架空のURLは本文に出力しないでください（調査で得た実在論文・Web情報の出典一覧はシステムが末尾に自動付与します）。{json_output_rule}
"""
        if keyframe_parts:
            stream_contents = [*keyframe_parts, analysis_prompt]
        elif obs_data is not None:
            stream_contents = analysis_prompt
        else:
            stream_contents = [*gemini_files, analysis_prompt]

        res_text = None
        clean_text = ""
        last_err = None
        seen_urls = set()
        extra_web_sources = []
        extra_queries = []
        for m_name in model_candidates:
            for use_search in (True, False):
                raw_chunks = []
                seen_urls = set()
                extra_web_sources = []
                extra_queries = []
                try:
                    response = client.models.generate_content_stream(
                        model=m_name,
                        contents=stream_contents,
                        config=_build_search_config(use_search=use_search),
                    )
                    def _track_grounding(stream):
                        for ch in stream:
                            _collect_grounding_from_response(ch, seen_urls, extra_web_sources, extra_queries)
                            yield ch
                    visible_chunks = _visible_analysis_chunks(_track_grounding(response), raw_chunks)
                    write_stream = getattr(output, "write_stream", None)
                    if callable(write_stream):
                        clean_text = write_stream(visible_chunks).strip()
                    else:
                        clean_text = "".join(visible_chunks).strip()
                        if clean_text:
                            output.markdown(clean_text)
                    res_text = "".join(raw_chunks)
                    if res_text:
                        break
                except Exception as e:
                    if raw_chunks:
                        raise
                    last_err = e
            if res_text:
                break

        if not res_text and last_err:
            raise last_err
        if not res_text:
            raise RuntimeError("AIから分析結果が返されませんでした。")

        # フォールバック：末尾JSONブロックから数値抽出
        if not muscle_data or not posture_data:
            try:
                json_match = re.search(r'```json\s*(\{.*?\})\s*```', res_text, re.DOTALL)
                if json_match:
                    parsed_json = json.loads(json_match.group(1))
                    if not muscle_data:
                        muscle_data = parsed_json.get("muscle_scores")
                    if not posture_data:
                        posture_data = parsed_json.get("posture_3d")
                    if not clean_text:
                        clean_text = res_text.replace(json_match.group(0), "").strip()
            except (json.JSONDecodeError, TypeError):
                pass

        # 最終安全フォールバック
        if not muscle_data:
            muscle_data = {
                "首肩の脱力(僧帽筋)": 72,
                "背中の引き込み(広背筋)": 76,
                "胸郭の広がり(深呼吸)": 70,
                "体幹・丹田の安定": 78,
                "手の内の柔らかさ": 70,
                "十文字の伸び合い": 74,
            }
        if not posture_data:
            posture_data = {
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

        sources_md = _finalize_research_context(
            research_ctx,
            extra_web_sources,
            extra_queries,
            research_query,
            clean_text,
            "analyze",
            char_name,
            research_out=research_out,
        )
        save_video_learning_record(
            user_note=user_note,
            char_name=char_name,
            muscle_scores=muscle_data,
            posture_3d=posture_data,
            obs_data=obs_data,
            coaching_summary=clean_text,
            sources=(research_out or {}).get("all_sources") if isinstance(research_out, dict) else None,
        )
        if sources_md:
            clean_text = (clean_text + sources_md).strip()
            try:
                output.markdown(sources_md)
            except Exception:
                pass

        return clean_text, muscle_data, posture_data

    finally:
        # 【個人情報保護】すべての一時ファイルをゼロフィル＆乱数で物理シュレッダー抹消
        for tp in tmp_paths:
            if tp and os.path.exists(tp):
                secure_shred_file(tp)
        # 【個人情報保護】Googleクラウド側の一時ファイルもすべて即座に完全抹消
        for gf in gemini_files:
            if gf and client:
                try:
                    client.files.delete(name=gf.name)
                except Exception:
                    pass


def render_analysis_visualizations(muscle_data, posture_data, key_suffix, is_latest: bool = True):
    if not muscle_data or not posture_data:
        return
    if not is_latest:
        if not st.toggle("📊 この回の筋活動バランス・3D骨格を表示", value=False, key=f"show_hist_viz_{key_suffix}"):
            return

    st.markdown("#### 🧬 3D立体骨格アライメント ＆ 筋活動バランス")
    st.caption("📚 引用・解析基準（査読学術論文）：日本武道学会『武道学研究』（細谷・森1996、細谷・加賀2002、佐藤2010）／ 『スポーツ産業学研究』（細谷ら2002）／ 日本体育学会・日本機械学会（EMG・CoP研究）")

    _fusion_mode = str(posture_data.get("fusion_mode", "")).lower()
    _score_source = str(posture_data.get("score_source", "")).lower()
    _pose_engine = str(posture_data.get("pose_engine", "")).lower()
    _rel = posture_data.get("reliability") if isinstance(posture_data.get("reliability"), dict) else {}
    _has_measured_3d = isinstance(posture_data.get("measured_joints_3d"), dict)

    if "mmpose" in _pose_engine:
        _engine_title = "MMPose (RTMW3D-x 133点) ＋ AI生体力学ハイブリッド解析"
    elif _has_measured_3d:
        _engine_title = "MediaPipe 3D実測骨格 ＋ AI生体力学ハイブリッド解析"
    else:
        _engine_title = ""

    if _fusion_mode == "dual_view":
        _eng_sub = "MMPose 133点" if "mmpose" in _pose_engine else "3D骨格実測"
        st.success(f"🎥 **2視点ステレオ実測統合（正面＋側面/俯瞰 / {_eng_sub}）** — 全軸（前後・左右・上下）を実測骨格から3D構築しています（{_rel.get('confidence_label', '高信頼')}）。")
    elif _engine_title:
        _hakama_tag = " ／ 袴・下半身補間適用" if posture_data.get("hakama_interpolated") else ""
        st.info(f"🧬 **{_engine_title}**（{_rel.get('confidence_label', '実測＋推定')}{_hakama_tag}）")

    # 弓道バイオメカニクス指標サマリー
    _pitch = float(posture_data.get("trunk_tilt_pitch", 0.0))
    _roll = float(posture_data.get("trunk_tilt_roll", 0.0))
    _sh_lvl = float(posture_data.get("shoulder_draw_level", 0.0))
    _oshide_y = float(posture_data.get("oshide_angle_y", 0.0))
    _torikake_y = float(posture_data.get("torikake_depth", 0.0))
    _elbow_y = float(posture_data.get("elbow_back_depth", 0.0))

    if abs(_pitch) <= 2.0 and abs(_roll) <= 2.0:
        _axis_status = "垂直安定（母指球重心）"
    elif _pitch < -2.0:
        _axis_status = f"やや後傾傾向（{_pitch:+.1f}°）"
    elif _pitch > 2.0:
        _axis_status = f"やや前傾傾向（{_pitch:+.1f}°）"
    else:
        _axis_status = f"左右傾きあり（{_roll:+.1f}°）"

    _yaju_dev = max(abs(_oshide_y), abs(_torikake_y), abs(_elbow_y))
    if _yaju_dev <= 2.5 and abs(_sh_lvl) <= 2.5:
        _align_status = "矢筋・肩線 一直線調和"
    elif abs(_sh_lvl) > 2.5:
        _align_status = f"両肩・肘に上下差（{_sh_lvl:+.1f}）"
    else:
        _align_status = f"前後ラインにズレ傾向（差{_yaju_dev:.1f}）"

    _relax = float(muscle_data.get("首肩の脱力(僧帽筋)", 75))
    _deep = (float(muscle_data.get("背中の引き込み(広背筋)", 75)) + float(muscle_data.get("体幹・丹田の安定", 75))) / 2.0
    if _relax >= 75 and _deep >= 75:
        _emg_status = f"深層筋優位（脱力{_relax:.0f} / 深層{_deep:.0f}）"
    elif _relax < 70:
        _emg_status = f"表層(僧帽筋)やや力み（脱力{_relax:.0f}）"
    else:
        _emg_status = f"深層筋連動を強化中（深層{_deep:.0f}）"

    _pdelta = posture_data.get("personal_delta") if isinstance(posture_data.get("personal_delta"), dict) else {}
    _delta_pfx = "あなた平均比" if _pdelta.get("source") == "personal" else "過去平均比"
    _delta_axis = f"{_delta_pfx} 体幹 {_pdelta['core_delta']:+.1f}pt" if "core_delta" in _pdelta else (_rel.get("trunk_pitch") or None)
    _delta_align = f"会のブレ {_pdelta['sway_delta_pct']:+.1f}%" if "sway_delta_pct" in _pdelta else (_rel.get("depth_yaju") or None)
    _delta_emg = f"{_delta_pfx} 脱力 {_pdelta['relax_delta']:+.1f}pt" if "relax_delta" in _pdelta else None

    bio_c1, bio_c2, bio_c3 = st.columns(3)
    with bio_c1:
        st.metric("三重十文字・重心軸", _axis_status, delta=_delta_axis, delta_color="normal" if "core_delta" in _pdelta else "off")
    with bio_c2:
        st.metric("矢筋・肩線アライメント", _align_status, delta=_delta_align, delta_color="inverse" if "sway_delta_pct" in _pdelta else "off")
    with bio_c3:
        st.metric("EMG筋活動バランス", _emg_status, delta=_delta_emg)

    st.markdown("**🕸️ 筋活動バランス（脱力と深層筋連動）**")
    radar_fig = create_muscle_radar_chart(muscle_data)
    st.plotly_chart(
        radar_fig,
        use_container_width=True,
        key=f"radar_chart_{key_suffix}",
        config={"staticPlot": True, "displayModeBar": False},
    )

    _cam_angle = str(posture_data.get("camera_angle", "front")).lower()
    st.markdown("**🧍‍♂️ 3D立体骨格アライメント（360°回転可能）**")
    if _cam_angle == "top":
        st.info("🎥 検出アングル：**真上（俯瞰）撮影** — 矢筋・肩線・妻手肘の前後アライメントと胴造りの捻じれを重点解析しています。")
    _sk_mode_label = "実測3Dキーポイント反映モデル" if _has_measured_3d else "体格補正推定モデル"
    st.caption(f"{_sk_mode_label}です。グラフをドラッグして正面・真上・左右側面など好きな角度から確認できます。")

    _init_view = "top" if _cam_angle == "top" else "front"
    _skel_fig = create_3d_kyudo_skeleton(posture_data, view_mode=_init_view)
    _skel_fig.update_layout(height=360)
    st.markdown(
        """
        <style>
        @media (hover: none) and (pointer: coarse), (max-width: 768px) {
            [class*="st-key-skel_wrap_"] {
                padding-left: 26px !important;
                padding-right: 26px !important;
                touch-action: pan-y !important;
            }
            [class*="st-key-skel_wrap_"] .js-plotly-plot,
            [class*="st-key-skel_wrap_"] canvas {
                touch-action: pan-y !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    with st.container(key=f"skel_wrap_{key_suffix}"):
        st.plotly_chart(
            _skel_fig,
            use_container_width=True,
            key=f"skeleton_chart_{key_suffix}_{_init_view}",
            config={"scrollZoom": False},
        )
    components.html(
        """
        <script>
        (function(){
            try {
                var D = window.parent.document;
                var isTouch = window.parent.matchMedia("(hover: none) and (pointer: coarse)").matches || ('ontouchstart' in window.parent);
                if (!isTouch || D._yumiqa3dTouchInit) return;
                D._yumiqa3dTouchInit = true;
                D.addEventListener('touchstart', function(e) {
                    var wrap = e.target && e.target.closest ? e.target.closest('[class*="st-key-skel_wrap_"]') : null;
                    if (!wrap) {
                        D.querySelectorAll('[class*="st-key-skel_wrap_"] canvas').forEach(function(c){ c.style.pointerEvents = 'none'; });
                        return;
                    }
                    var cvs = wrap.querySelector('canvas');
                    if (cvs && cvs.style.pointerEvents === 'none') {
                        cvs.style.pointerEvents = 'auto';
                    }
                }, {passive: true, capture: true});
                D.addEventListener('scroll', function() {
                    D.querySelectorAll('[class*="st-key-skel_wrap_"] canvas').forEach(function(c){ c.style.pointerEvents = 'none'; });
                }, {passive: true, capture: true});
            } catch(e) {}
        })();
        </script>
        """,
        height=0,
    )
    st.divider()


# ==================== チャット統合型メイン画面 ====================

# ===== Figma ChatGPT UI Kit 準拠：上部ヘッダー（モデル選択ピル ＆ Get Plus ピル） =====
_cur_c_top = st.session_state.get("current_selected_char", list(CHARACTERS.keys())[0])
_cur_inf_top = CHARACTERS.get(_cur_c_top, list(CHARACTERS.values())[0])
with st.container(key="topbar"):
    tb_c_left, tb_c_center, tb_c_right = st.columns([0.42, 0.38, 0.20])
    with tb_c_left:
        with st.popover(f"**YUMIQA** ▾ {_cur_inf_top['icon']} {_cur_c_top.split('（')[0]}", use_container_width=False):
            st.caption("指導陣（AIモデル）を選択")
            for cname, c_info_item in CHARACTERS.items():
                st.button(
                    f"{'✓ ' if cname == _cur_c_top else '　 '}{c_info_item['icon']} {cname}",
                    key=f"top_sel_{cname}", use_container_width=True,
                    on_click=switch_ai_character, args=(cname,),
                )
                st.caption(c_info_item["desc"])
    with tb_c_center:
        st.markdown("""
        <div style="display: flex; justify-content: center; align-items: center; height: 100%;">
            <span class="figma-get-plus-pill">✦ YUMIQA Pro</span>
        </div>
        """, unsafe_allow_html=True)
    with tb_c_right:
        _top_help_action = st.menu_button(
            "?",
            options=["📜 利用規約", "🔒 プライバシーポリシー", "📹 動画診断ガイド"],
            key="top_help_menu",
            type="tertiary",
        )

if _top_help_action == "📜 利用規約":
    show_terms_dialog()
elif _top_help_action == "🔒 プライバシーポリシー":
    show_privacy_dialog()
elif _top_help_action == "📹 動画診断ガイド":
    show_video_diagnosis_guide()

# ユーザーメッセージがまだない場合はYUMIQAスタイルのウェルカム画面を表示
quick_prompt = st.session_state.pop("sidebar_prompt", None)  # サイドバーのピン留め／プロジェクトからの質問

welcome_slot = None
if not st.session_state.messages and not quick_prompt:
  welcome_slot = st.empty()
  with welcome_slot.container(key="welcome_wrap"):
    # ===== ウェルカム画面（Figma ChatGPT UI Kit node-id=665-2049 完全準拠） =====
    st.markdown(f"""
    <div class="welcome-hero">
        <div class="welcome-mato-badge" aria-hidden="true" style="padding:0;overflow:hidden;border:0;background:transparent;">
            <img src="{_YUMIQA_MATO_MARK_URI}" width="48" height="48" alt="" style="display:block;width:48px;height:48px;border-radius:9999px;" />
        </div>
        <h1 class="welcome-title">本日の稽古で気になる点はありますか？</h1>
        <p class="welcome-sub">弓道AI「YUMIQA」が射法八節・手の内・矢所の悩みに寄り添います。<br>練習動画や写真の解析、稽古の疑問をお気軽にご相談ください。</p>
    </div>
    """, unsafe_allow_html=True)

    # ===== Figma ChatGPT UI Kit 準拠：ピル型クイックプロンプトチップ群（5項目） =====
    chip_c1, chip_c2, chip_c3, chip_c4, chip_c5 = st.columns(5)
    with chip_c1:
        if st.button("💡 早気の改善", key="welcome_chip_1", use_container_width=True):
            st.session_state["sidebar_prompt"] = "早気（会が保てずすぐに離れてしまう）の根本的な原因と、道場で試せる改善ドリルを教えてください。"
            st.rerun()
    with chip_c2:
        if st.button("🏹 手の内・角見", key="welcome_chip_2", use_container_width=True):
            st.session_state["sidebar_prompt"] = "手の内（左手）の卵を包む柔らかさと、角見の的への正しい押し込み方について教えてください。"
            st.rerun()
    with chip_c3:
        if st.button("📐 三重十文字", key="welcome_chip_3", use_container_width=True):
            st.session_state["sidebar_prompt"] = "三重十文字（足底・腰・肩）と五重十文字のアライメントの整え方とチェックポイントを解説してください。"
            st.rerun()
    with chip_c4:
        if st.button("🧘 伸び合いと呼吸", key="welcome_chip_4", use_container_width=True):
            st.session_state["sidebar_prompt"] = "会における息合い（丹田への沈め方）と、左右均等に伸び合って自然に離れるコツを教えてください。"
            st.rerun()
    with chip_c5:
        if st.button("✨ 射形動画の確認", key="welcome_chip_5", use_container_width=True):
            st.session_state["sidebar_prompt"] = "自分の射形動画や写真から、離れや引き分けの癖を診断してもらいたいのですが、どこに注目すれば良いですか？"
            st.rerun()

    # ===== Figma ChatGPT UI Kit 準拠：下部リーガル表記 =====
    st.markdown("""
    <div class="welcome-legal-caption">
        YUMIQAを利用することで、利用規約に同意し、プライバシーポリシーを読んだものとみなされます。
    </div>
    """, unsafe_allow_html=True)

# 過去ログの表示（チャットタイムライン）
for idx, msg in enumerate(st.session_state.messages):
    with st.container(key=f"chat_msg_{idx}_{msg['role']}"):
        if msg["role"] == "user":
            with st.chat_message("user"):
                # 添付ファイルがある場合、ChatGPT風のコンパクトな保護カードで表示
                if "file_name" in msg:
                    f_name = msg.get("file_name", "射形動画.mp4")
                    f_size = msg.get("file_size", "")
                    icon = "🎬" if any(f_name.lower().endswith(ext) for ext in [".mp4", ".mov", ".avi", ".webm"]) else "🖼️"
                
                    st.markdown(f"""
                    <div class="file-attachment-card">
                        <span class="file-attachment-icon">{icon}</span>
                        <div class="file-attachment-details">
                            <span class="file-attachment-name">{html.escape(str(f_name))}</span>
                            <span class="file-attachment-meta" style="font-weight: 500;">
                                🛡️ 個人情報保護：分析完了後に完全抹消済（{f_size}）
                            </span>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                st.markdown(msg["content"])
        else:
            msg_char = msg.get("char", selected_char)
            c_info = CHARACTERS.get(msg_char, char_info)
            avatar_img = os.path.join(ASSETS_DIR, c_info.get("avatar_file", "")) if c_info.get("avatar_file") and os.path.exists(os.path.join(ASSETS_DIR, c_info.get("avatar_file", ""))) else c_info["icon"]
            with st.chat_message("assistant", avatar=avatar_img):
                pass  # character badge hidden per user request

                # ChatGPT風：メモリ更新バッジ通知
                if msg.get("memory_items"):
                    mem_tags = "、".join(msg["memory_items"])
                    st.markdown(f'<div class="memory-badge"><span>🧠</span><span>メモリを更新しました（{html.escape(str(mem_tags))}）</span></div>', unsafe_allow_html=True)

                # 3D立体骨格 ＆ 筋活動レーダーチャートがメッセージに含まれる場合（最新のみ即時表示・過去分は軽量トグル）
                if "muscle_data" in msg and "posture_data" in msg:
                    _last_viz_idx = max(
                        (i for i, m in enumerate(st.session_state.messages) if "muscle_data" in m and "posture_data" in m),
                        default=-1,
                    )
                    render_analysis_visualizations(
                        msg["muscle_data"], msg["posture_data"], idx, is_latest=(idx == _last_viz_idx)
                    )

                st.markdown(msg["content"])

                # ChatGPT風：アイコンのみのアクションバー（コピー／読み上げ）＋ 最新回答のみ再生成
                is_last_msg = (idx == len(st.session_state.messages) - 1)
                has_user_prompt = any(m["role"] == "user" for m in st.session_state.messages)
                if is_last_msg and has_user_prompt:
                    current_msg_char = msg.get("char", selected_char)
                    bar_cols = st.columns([0.12, 0.10, 0.78])
                    with bar_cols[0]:
                        render_chatgpt_toolbar(msg.get("content", ""))
                    with bar_cols[1]:
                        # 縦3点メニュー：再生成／別のキャラで再生成
                        with st.popover("", icon=":material/more_vert:", key=f"msg_more_{idx}"):
                            last_u_text = None
                            for prev_m in reversed(st.session_state.messages[:idx]):
                                if prev_m["role"] == "user":
                                    last_u_text = prev_m["content"]
                                    break
                            if st.button("再生成", key=f"btn_regen_{idx}", icon=":material/refresh:",
                                         help=f"{current_msg_char}の別の視点から回答を再生成", use_container_width=True):
                                if last_u_text:
                                    st.session_state.messages.pop()
                                    st.session_state.pending_regen = {"text": last_u_text, "char": current_msg_char}
                                    st.rerun()
                            other_chars = [c for c in CHARACTERS.keys() if c != current_msg_char]
                            if other_chars:
                                st.caption("別のキャラで再生成")
                                for oc in other_chars:
                                    oc_info = CHARACTERS[oc]
                                    _do_regen = st.button(f"{oc_info['icon']} {oc}", key=f"regen_char_{idx}_{oc}", use_container_width=True)
                                    st.caption(oc_info["desc"])
                                    if _do_regen and last_u_text:
                                        st.session_state.messages.pop()
                                        st.session_state.pending_regen = {"text": last_u_text, "char": oc}
                                        st.rerun()
                else:
                    render_chatgpt_toolbar(msg.get("content", ""))
                if msg.get("log_id"):
                    render_feedback_buttons(msg.get("log_id", ""), msg.get("feedback", ""), f"hist_{idx}")

if st.session_state.get("_fb_toast_msg"):
    st.toast(st.session_state.pop("_fb_toast_msg"))

# ==================== ChatGPT完全再現：再生成リアルタイム・ストリーミング描画 ====================
# ゲストは「再生成」も1回として数える（上限に達していれば実行しない）
if "pending_regen" in st.session_state and st.session_state.get("is_guest"):
    if guest_used_count() >= GUEST_CHAT_LIMIT:
        st.session_state.pop("pending_regen")
    else:
        guest_consume_one()

if "pending_regen" in st.session_state:
    p_info = st.session_state.pop("pending_regen")
    target_text = p_info["text"]
    target_char = p_info["char"]
    t_info = CHARACTERS.get(target_char, char_info)

    _regen_research = {}
    with st.container(key=f"chat_msg_{len(st.session_state.messages)}_assistant"):
        with st.chat_message("assistant", avatar=t_info["icon"]):
            pass  # character badge hidden per user request
            try:
                _think = st.empty()
                _think.caption("🔎 学術論文・Web根拠を調査中…")
                stream_gen = _with_thinking(
                    generate_response_stream(
                        target_text,
                        target_char,
                        active_api_key,
                        is_regenerate=True,
                        research_out=_regen_research,
                        status_slot=_think,
                    ),
                    _think,
                )
                full_reply = st.write_stream(stream_gen)
            except Exception as e:
                full_reply = f"⚠️ エラーが発生しました: {str(e)}"
                st.markdown(full_reply)
            render_chatgpt_toolbar(full_reply)
            _log_id_regen = f"regen_{st.session_state.get('current_session_id', 'x')}_{len(st.session_state.messages)}"
            render_feedback_buttons(_log_id_regen, "", f"live_regen_{len(st.session_state.messages)}")
    save_learning_log(
        log_id=_log_id_regen,
        mode="chat",
        char_name=target_char,
        query_summary=(target_text or "")[:180],
        sources=_regen_research.get("all_sources"),
        search_queries=_regen_research.get("search_queries"),
    )
    st.session_state.messages.append({
        "role": "assistant",
        "char": target_char,
        "content": full_reply,
        "log_id": _log_id_regen,
    })
    if "current_session_id" in st.session_state:
        save_current_session(st.session_state.current_session_id, st.session_state.messages)




# チャット入力欄（ChatGPT Web公式完全一致：プレースホルダー「ChatGPT に聞く」）
_is_guest = bool(st.session_state.get("is_guest"))
_guest_left = max(0, GUEST_CHAT_LIMIT - guest_used_count()) if _is_guest else None
_guest_locked = _is_guest and _guest_left == 0

_bottom_ctx = st.bottom if hasattr(st, "bottom") else st.container()
with _bottom_ctx:
    if _is_guest:
        if _guest_locked:
            st.info(f"ゲストのチャットは{GUEST_CHAT_LIMIT}回までです。続けるには、ログインまたは新規登録をしてください。")
            if st.button("ログイン・新規登録へ", key="guest_to_login", type="primary"):
                st.session_state.authenticated = False
                st.session_state.is_guest = False
                st.session_state.auth_mode = "register"
                st.rerun()

    if _is_guest:
        chat_submission = st.chat_input(
            placeholder="ログインするとチャットを続けられます" if _guest_locked else "射形・矢所・呼吸について相談する...",
            disabled=_guest_locked,
        )
    else:
        chat_submission = st.chat_input(
            placeholder="射形・矢所・呼吸について相談する（動画は前からの撮影がより正確です）...",
            accept_file="multiple",
            file_type=["mp4", "mov", "avi", "webm", "jpg", "jpeg", "png"]
        )

    # 入力欄から直接指導陣（AIキャラクター）を切り替えられるピルボタン（stChatInput直後に配置して下部ツールバー内に収納）
    if not _guest_locked:
        _cur_c_in = st.session_state.get("current_selected_char", list(CHARACTERS.keys())[0])
        _cur_inf_in = CHARACTERS.get(_cur_c_in, list(CHARACTERS.values())[0])

        with st.container(key="input_char_pill_row"):
            with st.popover(f"{_cur_inf_in['icon']} {_cur_c_in.split('（')[0]}", use_container_width=False):
                st.caption("指導陣（AIモデル）を選択")
                for cname, c_info_item in CHARACTERS.items():
                    st.button(
                        f"{'✓ ' if cname == _cur_c_in else '　 '}{c_info_item['icon']} {cname}",
                        key=f"input_sel_{cname}", use_container_width=True,
                        on_click=switch_ai_character, args=(cname,),
                    )
                    st.caption(c_info_item["desc"])

    # ゲストの残り回数の案内：入力欄の下に小さく表示（ウェルカム画面の文章と重ならないように）
    if _is_guest and not _guest_locked:
        with st.container(key="guest_note"):
            st.caption(f"ゲスト利用中：あと{_guest_left}回チャットできます（ファイルの送信はログイン後に使えます）")

# 注意書きは CSS（stBottomBlockContainer::before）で入力欄の直上に固定表示

# クイック質問チップまたは入力欄からの入力を判定（ChatInputValue対応・型安全抽出）
text_to_send = None
files_to_send = []

if quick_prompt:
    text_to_send = quick_prompt.strip()
elif chat_submission is not None:
    if isinstance(chat_submission, str):
        # accept_file=Falseのとき: strが返る
        text_to_send = chat_submission.strip()
        files_to_send = []
    else:
        # accept_file=Trueのとき: ChatInputValue dataclassが返る
        try:
            raw_text = chat_submission["text"] if "text" in chat_submission else ""
        except Exception:
            raw_text = ""
        text_to_send = raw_text.strip() if raw_text else ""
        try:
            raw_files = chat_submission["files"] if "files" in chat_submission else []
        except Exception:
            raw_files = []
        files_to_send = list(raw_files) if raw_files else []

if st.session_state.get("is_guest") and (text_to_send or files_to_send):
    files_to_send = []  # ゲストはファイル送信不可（念のためここでも遮断）
    if not text_to_send or guest_used_count() >= GUEST_CHAT_LIMIT:
        text_to_send = None
    else:
        guest_consume_one()

if text_to_send or files_to_send:
    # A. 動画・写真が添付されている場合（1ファイル単一視点／最大2ファイル2視点ステレオ統合）
    if files_to_send:
        attached_files = files_to_send[:2]
        attached_media = attached_files[0]
        _is_dual = len(attached_files) >= 2
        user_msg_text = text_to_send if text_to_send else (
            "🎥 2視点（ステレオ）で射形を立体解析してください。（筋肉の使い方と3D骨格バランス）"
            if _is_dual else "🎥 射形動画を分析してください。（筋肉の使い方と3D骨格バランス）"
        )
        file_names_joined = " ＋ ".join(f.name for f in attached_files)
        total_mb = round(sum(f.size for f in attached_files) / (1024 * 1024), 1)
        file_size_str = f"{total_mb} MB"

        if welcome_slot is not None:
            welcome_slot.empty()

        # ユーザー発言を履歴に追加＆即時描画
        st.session_state.messages.append({
            "role": "user",
            "content": user_msg_text,
            "file_name": file_names_joined,
            "file_size": file_size_str
        })
        with st.chat_message("user"):
            for af in attached_files:
                icon = "🎬" if any(af.name.lower().endswith(ext) for ext in [".mp4", ".mov", ".avi", ".webm"]) else "🖼️"
                af_mb = round(af.size / (1024 * 1024), 1)
                st.markdown(f"""
                <div class="file-attachment-card">
                    <span class="file-attachment-icon">{icon}</span>
                    <div class="file-attachment-details">
                        <span class="file-attachment-name">{html.escape(str(af.name))}</span>
                        <span class="file-attachment-meta" style="font-weight: 500;">
                            🛡️ 個人情報保護：分析完了後に完全抹消済（{af_mb} MB）
                        </span>
                    </div>
                </div>
                """, unsafe_allow_html=True)
            st.markdown(user_msg_text)
        if "current_session_id" in st.session_state:
            save_current_session(st.session_state.current_session_id, st.session_state.messages)

        # 動画・画像分析の回答も、同じ吹き出し内で生成しながら表示する
        c_info = CHARACTERS.get(selected_char, char_info)
        avatar_path = os.path.join(ASSETS_DIR, c_info.get("avatar_file", "")) if c_info.get("avatar_file") else ""
        analysis_avatar = avatar_path if avatar_path and os.path.exists(avatar_path) else c_info["icon"]
        muscle_data = None
        posture_data = None
        _analyze_research = {}
        with st.chat_message("assistant", avatar=analysis_avatar) as analysis_output:
            pass  # character badge hidden per user request
            try:
                analysis_text, muscle_data, posture_data = analyze_media_file(
                    attached_files, text_to_send, selected_char, active_api_key, analysis_output, research_out=_analyze_research
                )
                render_analysis_visualizations(
                    muscle_data, posture_data, f"live_{len(st.session_state.messages)}"
                )
            except Exception as e:
                analysis_text = f"⚠️ 分析中にエラーが発生しました: {str(e)}"
                st.error(analysis_text)
            render_chatgpt_toolbar(analysis_text)
            _log_id_analyze = f"analyze_{st.session_state.get('current_session_id', 'x')}_{len(st.session_state.messages)}"
            render_feedback_buttons(_log_id_analyze, "", f"live_analyze_{len(st.session_state.messages)}")
        _p3d_log = {k: v for k, v in posture_data.items() if k not in ("measured_joints_3d", "ideal_joints_3d")} if isinstance(posture_data, dict) else None
        save_learning_log(
            log_id=_log_id_analyze,
            mode="analyze",
            char_name=selected_char,
            query_summary=(text_to_send or "")[:180],
            muscle_scores=muscle_data if muscle_data else None,
            posture_3d=_p3d_log,
            sources=_analyze_research.get("all_sources"),
            search_queries=_analyze_research.get("search_queries"),
        )

        assistant_message = {
            "role": "assistant",
            "char": selected_char,
            "content": analysis_text,
            "log_id": _log_id_analyze,
        }
        if muscle_data and posture_data:
            assistant_message["muscle_data"] = muscle_data
            assistant_message["posture_data"] = posture_data
        st.session_state.messages.append(assistant_message)

        if "current_session_id" in st.session_state:
            save_current_session(st.session_state.current_session_id, st.session_state.messages)

    # B. 通常のテキスト質問の場合（ChatGPT風リアルタイム・ストリーミング）
    else:
        # 1) ユーザー発言を履歴に追加し、画面に即座に表示！
        st.session_state.messages.append({"role": "user", "content": text_to_send})
        if welcome_slot is not None:
            welcome_slot.empty()
        with st.chat_message("user"):
            st.markdown(text_to_send)
        if "current_session_id" in st.session_state:
            save_current_session(st.session_state.current_session_id, st.session_state.messages)

        # 2) 射手カルテの自動学習・タイトル生成は、回答のストリーミングと並行して裏で実行
        _cur_user = st.session_state.get("logged_in_user", "default")
        _is_first_q = sum(1 for m in st.session_state.messages if m["role"] == "user") == 1
        _pool = ThreadPoolExecutor(max_workers=2)
        mem_future = _pool.submit(auto_extract_and_save_memory, _cur_user, text_to_send, active_api_key) if active_api_key else None
        title_future = _pool.submit(generate_smart_title, text_to_send, active_api_key) if (_is_first_q and active_api_key) else None

        _avatar_path = os.path.join(ASSETS_DIR, char_info.get("avatar_file", "")) if char_info.get("avatar_file") else ""
        avatar_img_stream = _avatar_path if _avatar_path and os.path.exists(_avatar_path) else char_info["icon"]
        _chat_research = {}
        with st.chat_message("assistant", avatar=avatar_img_stream):
            pass  # character badge hidden per user request

            try:
                _think = st.empty()
                _think.caption("🔎 学術論文・Web根拠を調査中…")
                stream_gen = _with_thinking(
                    generate_response_stream(
                        text_to_send,
                        selected_char,
                        active_api_key,
                        research_out=_chat_research,
                        status_slot=_think,
                    ),
                    _think,
                )
                full_reply = st.write_stream(stream_gen)
            except Exception as e:
                full_reply = f"⚠️ エラーが発生しました: {str(e)}"
                st.markdown(full_reply)

            # バックグラウンド処理が完了済みの場合だけ結果を表示し、回答後の待ち時間を作らない
            new_mem_items = []
            if mem_future is not None and mem_future.done():
                try:
                    new_mem_items = mem_future.result() or []
                except Exception:
                    new_mem_items = []
            if new_mem_items:
                mem_tags = "、".join(new_mem_items)
                st.markdown(f'<div class="memory-badge"><span>🧠</span><span>メモリを更新しました（{html.escape(str(mem_tags))}）</span></div>', unsafe_allow_html=True)

            # アクションツールバー（コピー・読み上げ）
            render_chatgpt_toolbar(full_reply)
            _log_id_chat = f"chat_{st.session_state.get('current_session_id', 'x')}_{len(st.session_state.messages)}"
            render_feedback_buttons(_log_id_chat, "", f"live_chat_{len(st.session_state.messages)}")

        # 学習ログ（匿名統計）保存
        save_learning_log(
            log_id=_log_id_chat,
            mode="chat",
            char_name=selected_char,
            query_summary=text_to_send[:180],
            sources=_chat_research.get("all_sources"),
            search_queries=_chat_research.get("search_queries"),
        )

        asst_msg = {
            "role": "assistant",
            "char": selected_char,
            "content": full_reply,
            "log_id": _log_id_chat,
        }
        if new_mem_items:
            asst_msg["memory_items"] = new_mem_items
        st.session_state.messages.append(asst_msg)

        # 会話を即時自動保存（最初の質問なら、裏で生成していたスマートタイトルを使う）
        if "current_session_id" in st.session_state:
            smart_title = None
            if title_future is not None and title_future.done():
                try:
                    smart_title = title_future.result()
                except Exception:
                    smart_title = None
            save_current_session(st.session_state.current_session_id, st.session_state.messages, custom_title=smart_title)
        _pool.shutdown(wait=False)

if st.session_state.get("_history_sync_failed") or st.session_state.get("_history_cloud_save_failed"):
    st.warning("会話履歴は端末内に保存されていますが、クラウド同期に失敗しました。ネット接続を確認してください。")
