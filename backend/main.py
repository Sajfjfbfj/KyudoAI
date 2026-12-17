import json
import os
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend import core

app = FastAPI(title="YUMIQA API", version="1.0.0")

_cors_env = os.environ.get("CORS_ALLOW_ORIGINS", "").strip()
_allowed_origins = (
    [o.strip() for o in _cors_env.split(",") if o.strip()]
    if _cors_env
    else [
        "https://kyudo-ai-qf5m-brown.vercel.app",
        "https://kyudoai.onrender.com",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_origin_regex=r"^https://([a-zA-Z0-9-]+\.)*(vercel\.app|streamlit\.app)$|^http://(127\.0\.0\.1|localhost)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ValueError)
async def _value_error_handler(_request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})

if os.path.isdir(core.ASSETS_DIR):
    app.mount("/assets", StaticFiles(directory=core.ASSETS_DIR), name="assets")
if os.path.isdir(core.STATIC_DIR):
    app.mount("/static", StaticFiles(directory=core.STATIC_DIR), name="static")


def _resolve_user(authorization: Optional[str] = Header(default=None)) -> tuple[str, bool]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="認証が必要です。")
    tok = authorization.split(" ", 1)[1].strip()
    uname, is_guest = core.verify_login_token(tok)
    if not uname:
        raise HTTPException(status_code=401, detail="ログインセッションが無効です。")
    return uname, is_guest


class LoginReq(BaseModel):
    username: str
    password: str


class RegisterReq(BaseModel):
    username: str
    password: str
    display_name: str = ""


class TokenVerifyReq(BaseModel):
    token: str


class ChatStreamReq(BaseModel):
    session_id: str
    message: str
    char_name: str = "師範（無幻先生）"
    is_regenerate: bool = False


class RenameSessionReq(BaseModel):
    title: str


class PinReq(BaseModel):
    session_id: str
    title: str = ""


class SettingsUpdateReq(BaseModel):
    updates: dict[str, Any]


class MemoryUpdateReq(BaseModel):
    notes: list[str]


class CustomInstructionsReq(BaseModel):
    profile: str = ""
    response_pref: str = ""


class PasswordReq(BaseModel):
    new_password: str


class RecoveryIssueReq(BaseModel):
    current_password: str


class ResetPasswordReq(BaseModel):
    username: str
    recovery_code: str
    new_password: str


class RecoveryRequestReq(BaseModel):
    username: str
    contact: str
    note: str


class EmailVerifyRequestReq(BaseModel):
    email: str


class EmailVerifyConfirmReq(BaseModel):
    code: str


class ForgotSendReq(BaseModel):
    email: str


class ForgotResetReq(BaseModel):
    email: str
    code: str
    new_password: str


class FeedbackReq(BaseModel):
    category: str
    message: str
    contact: str = ""


class PlotlyVizReq(BaseModel):
    muscle_data: dict[str, Any]
    posture_data: dict[str, Any]
    view_mode: str = "front"
    show_ideal_reference: bool = False


@app.post("/api/viz/plotly")
def api_viz_plotly(req: PlotlyVizReq, user=Depends(_resolve_user)):
    if core.kv is None:
        raise HTTPException(status_code=503, detail="骨格・筋活動の描画機能を利用できません。")
    return core.build_plotly_charts(
        req.muscle_data,
        req.posture_data,
        req.view_mode,
        show_ideal_reference=req.show_ideal_reference,
    )


@app.get("/api/health")
def health():
    return {"ok": True, "characters": [
        {"name": k, "icon": v["icon"], "desc": v["desc"], "avatar_file": v["avatar_file"]}
        for k, v in core.CHARACTERS.items()
    ]}


@app.post("/api/auth/login")
def api_login(req: LoginReq):
    if core.is_login_rate_limited(req.username):
        raise HTTPException(status_code=429, detail="ログイン試行回数が上限に達しました。しばらく待ってから再試行してください。")
    if not core.authenticate_user(req.username, req.password):
        core.record_login_failure(req.username)
        raise HTTPException(status_code=401, detail="ユーザー名またはパスワードが正しくありません。")
    core.clear_login_failures(req.username)
    uname = req.username.strip().lower()
    token = core.issue_login_token(uname, is_guest=False)
    return {
        "token": token,
        "username": uname,
        "display_name": core.get_user_display_name(uname),
        "is_guest": False,
        "settings": core.load_user_settings(uname),
    }


@app.post("/api/auth/register")
def api_register(req: RegisterReq):
    ok, msg = core.register_user(req.username, req.password, req.display_name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    uname = req.username.strip().lower()
    recovery_code = core.issue_recovery_code(uname)
    token = core.issue_login_token(uname, is_guest=False)
    return {
        "token": token,
        "username": uname,
        "display_name": core.get_user_display_name(uname),
        "is_guest": False,
        "settings": core.load_user_settings(uname),
        "recovery_code": recovery_code,
    }


@app.post("/api/auth/reset-password")
def api_reset_password(req: ResetPasswordReq):
    ok, msg, new_code, status_code = core.reset_password_with_recovery(
        req.username, req.recovery_code, req.new_password
    )
    if not ok:
        raise HTTPException(status_code=status_code, detail=msg)
    return {"ok": True, "message": msg, "recovery_code": new_code}


@app.post("/api/auth/recovery-request")
def api_recovery_request(req: RecoveryRequestReq, request: Request):
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    client_ip = xff or (request.client.host if request.client else "unknown")
    ok, msg, status_code = core.submit_password_recovery_request(
        client_ip, req.username, req.contact, req.note
    )
    if not ok:
        raise HTTPException(status_code=status_code, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/auth/forgot/send")
def api_forgot_send(req: ForgotSendReq, request: Request):
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    client_ip = xff or (request.client.host if request.client else "unknown")
    ok, msg, status_code = core.request_email_password_reset(client_ip, req.email)
    if not ok:
        raise HTTPException(status_code=status_code, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/auth/forgot/reset")
def api_forgot_reset(req: ForgotResetReq):
    ok, msg, status_code = core.confirm_email_password_reset(req.email, req.code, req.new_password)
    if not ok:
        raise HTTPException(status_code=status_code, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/auth/guest")
def api_guest():
    guest_u = f"guest_{secrets.token_hex(4)}"
    token = core.issue_login_token(guest_u, is_guest=True)
    return {
        "token": token,
        "username": guest_u,
        "display_name": "ゲスト",
        "is_guest": True,
        "settings": core.load_user_settings(guest_u),
    }


@app.post("/api/auth/verify")
def api_verify(req: TokenVerifyReq):
    uname, is_guest = core.verify_login_token(req.token)
    if not uname:
        raise HTTPException(status_code=401, detail="トークンが無効です。")
    return {
        "username": uname,
        "display_name": "ゲスト" if is_guest else core.get_user_display_name(uname),
        "is_guest": is_guest,
        "settings": core.load_user_settings(uname),
    }


@app.get("/api/sessions")
def api_sessions(user=Depends(_resolve_user)):
    uname, _ = user
    return {
        "sessions": core.get_all_sessions(uname),
        "pins": core.load_pins(uname),
    }


@app.get("/api/sessions/{session_id}")
def api_get_session(session_id: str, user=Depends(_resolve_user)):
    uname, _ = user
    return {"id": session_id, "messages": core.load_session_messages(uname, session_id)}


@app.patch("/api/sessions/{session_id}")
def api_rename_session(session_id: str, req: RenameSessionReq, user=Depends(_resolve_user)):
    uname, _ = user
    core.rename_session(uname, session_id, req.title)
    return {"ok": True}


@app.delete("/api/sessions/{session_id}")
def api_delete_session(session_id: str, user=Depends(_resolve_user)):
    uname, _ = user
    core.delete_session(uname, session_id)
    return {"ok": True}


@app.delete("/api/sessions")
def api_delete_all_sessions(user=Depends(_resolve_user)):
    uname, _ = user
    core.delete_all_sessions(uname)
    return {"ok": True}


@app.post("/api/pins/toggle")
def api_toggle_pin(req: PinReq, user=Depends(_resolve_user)):
    uname, _ = user
    pins = core.toggle_pin(uname, req.session_id, req.title)
    return {"pins": pins}


@app.post("/api/chat/stream")
def api_chat_stream(req: ChatStreamReq, user=Depends(_resolve_user)):
    uname, is_guest = user
    if is_guest and not req.is_regenerate and not core.consume_guest_chat_quota(uname, limit=3):
        raise HTTPException(status_code=403, detail="ゲスト利用のチャット上限（3回）に達しました。続けて利用するにはログインまたは新規登録してください。")
    messages = core.load_session_messages(uname, req.session_id)
    if req.is_regenerate and messages and messages[-1].get("role") == "assistant":
        messages.pop()
    else:
        messages.append({"role": "user", "content": req.message})

    def event_gen():
        pool = ThreadPoolExecutor(max_workers=2)
        api_key = core.get_secret("GEMINI_API_KEY")
        first_question = not req.is_regenerate and sum(m.get("role") == "user" for m in messages) == 1
        explicit_personalize = any(
            kw in req.message
            for kw in ("覚えて", "記憶", "メモ", "カルテ", "パーソナライズ", "今後は", "これから")
        )
        memory_future = (
            pool.submit(core.auto_extract_and_save_memory, uname, req.message)
            if api_key and not req.is_regenerate
            else None
        )
        prefetched_memory: list[str] = []
        if explicit_personalize and memory_future is not None:
            try:
                prefetched_memory = memory_future.result(timeout=4.0) or []
            except Exception:
                prefetched_memory = []
        title_future = (
            pool.submit(core.generate_smart_title, req.message)
            if api_key and first_question
            else None
        )
        chunks = []
        research = {}
        try:
            for token in core.stream_chat_response(
                uname,
                req.char_name,
                req.message,
                messages[:-1],
                is_regenerate=req.is_regenerate,
                session_id=req.session_id,
                research_out=research,
            ):
                chunks.append(token)
                yield f"data: {json.dumps({'type': 'token', 'text': token}, ensure_ascii=False)}\n\n"
            full_reply = "".join(chunks).strip()
            log_id = f"chat_{req.session_id}_{len(messages)}"
            assistant_message: dict[str, Any] = {
                "role": "assistant",
                "char": req.char_name,
                "content": full_reply,
                "log_id": log_id,
            }
            memory_items: list[str] = list(prefetched_memory)
            if not memory_items and memory_future is not None:
                try:
                    memory_items = memory_future.result(timeout=1.5) or []
                except Exception:
                    memory_items = []
                if memory_items:
                    assistant_message["memory_items"] = memory_items
            messages.append(assistant_message)
            core.save_learning_log(
                log_id,
                "chat",
                req.char_name,
                req.message,
                research.get("all_sources"),
                research.get("search_queries"),
            )
            custom_title = title_future.result() if title_future is not None and title_future.done() else None
            saved = core.save_current_session(uname, req.session_id, messages, custom_title=custom_title)
            yield f"data: {json.dumps({'type': 'done', 'session': {'id': saved['id'], 'title': saved['title'], 'updated_at': saved['updated_at'], 'message_count': len(messages)}, 'log_id': log_id, 'memory_items': memory_items}, ensure_ascii=False)}\n\n"
        finally:
            pool.shutdown(wait=False)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.post("/api/analyze/stream")
async def api_analyze_stream(
    session_id: str = Form(...),
    char_name: str = Form("射技動作分析AI（KYUDO-ANALYST）"),
    note: str = Form(""),
    client_bio_json: Optional[str] = Form(default=None),
    files: list[UploadFile] = File(default=[]),
    file: Optional[UploadFile] = File(default=None),
    user=Depends(_resolve_user),
):
    uname, is_guest = user
    if is_guest:
        raise HTTPException(status_code=403, detail="ファイル解析はログイン後に利用できます。")
    uploads = files or ([file] if file is not None else [])
    if not uploads:
        raise HTTPException(status_code=400, detail="解析する動画または画像を添付してください。")
    if len(uploads) > 2:
        raise HTTPException(status_code=400, detail="一度に解析できるファイルは2件までです。")
    MAX_FILE_BYTES = 50 * 1024 * 1024
    MAX_TOTAL_BYTES = 100 * 1024 * 1024
    media_files = []
    file_names = []
    file_sizes = []
    total_bytes = 0
    for upload in uploads:
        chunks_buf = bytearray()
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            chunks_buf.extend(chunk)
            if len(chunks_buf) > MAX_FILE_BYTES:
                raise HTTPException(status_code=413, detail="1ファイルあたりの上限サイズ（50MB）を超えています。")
        file_bytes = bytes(chunks_buf)
        total_bytes += len(file_bytes)
        if total_bytes > MAX_TOTAL_BYTES:
            raise HTTPException(status_code=413, detail="アップロードファイルの合計サイズ上限（100MB）を超えています。")
        filename = os.path.basename(upload.filename or "video.mp4") or "video.mp4"
        media_files.append((file_bytes, filename))
        file_names.append(filename)
        file_sizes.append(f"{len(file_bytes) / (1024 * 1024):.1f} MB")

    messages = core.load_session_messages(uname, session_id)
    messages.append({
        "role": "user",
        "content": note or "射形動画・写真を分析してください。",
        "file_name": " / ".join(file_names),
        "file_size": " / ".join(file_sizes),
    })

    client_bio_data: Optional[dict[str, Any]] = None
    if client_bio_json:
        try:
            parsed_bio = json.loads(client_bio_json)
            if isinstance(parsed_bio, dict) and parsed_bio.get("available"):
                client_bio_data = parsed_bio
        except Exception:
            client_bio_data = None

    def event_gen():
        chunks = []
        viz: dict[str, Any] = {}
        research = {}
        try:
            for ev in core.analyze_media_stream(
                uname,
                char_name,
                note,
                media_files,
                research_out=research,
                client_bio_data=client_bio_data,
            ):
                if ev["type"] == "token":
                    chunks.append(ev["text"])
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                elif ev["type"] == "viz":
                    viz = ev
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        except Exception as e:
            err_text = f"⚠️ 解析中にエラーが発生しました: {e}"
            chunks.append(err_text)
            yield f"data: {json.dumps({'type': 'token', 'text': err_text}, ensure_ascii=False)}\n\n"
        full_reply = "".join(chunks).strip()
        log_id = f"analyze_{session_id}_{len(messages)}"
        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "char": char_name,
            "content": full_reply,
            "log_id": log_id,
        }
        if viz:
            assistant_msg["muscle_data"] = viz.get("muscle_data")
            assistant_msg["posture_data"] = viz.get("posture_data")
        messages.append(assistant_msg)
        core.save_learning_log(
            log_id,
            "analyze",
            char_name,
            note or "射形動画・写真を分析してください。",
            research.get("all_sources"),
            research.get("search_queries"),
            viz.get("muscle_data"),
            viz.get("posture_data"),
        )
        saved = core.save_current_session(uname, session_id, messages)
        yield f"data: {json.dumps({'type': 'done', 'session': {'id': saved['id'], 'title': saved['title'], 'updated_at': saved['updated_at'], 'message_count': len(messages)}, 'log_id': log_id}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.get("/api/settings")
def api_get_settings(user=Depends(_resolve_user)):
    uname, is_guest = user
    return {
        "settings": core.load_user_settings(uname),
        "memory": core.load_user_memory(uname),
        "custom_instructions": core.load_custom_instructions(uname),
        "supabase_enabled": core.is_supabase_enabled(),
        "is_guest": is_guest,
    }


@app.patch("/api/settings")
def api_update_settings(req: SettingsUpdateReq, user=Depends(_resolve_user)):
    uname, _ = user
    return {"settings": core.save_user_settings(uname, req.updates)}


@app.put("/api/memory")
def api_update_memory(req: MemoryUpdateReq, user=Depends(_resolve_user)):
    uname, _ = user
    return {"memory": core.save_user_memory(uname, req.notes)}


@app.put("/api/custom-instructions")
def api_update_ci(req: CustomInstructionsReq, user=Depends(_resolve_user)):
    uname, _ = user
    return {"custom_instructions": core.save_custom_instructions(uname, req.profile, req.response_pref)}


@app.post("/api/auth/password")
def api_change_password(req: PasswordReq, user=Depends(_resolve_user)):
    uname, is_guest = user
    if is_guest:
        raise HTTPException(status_code=403, detail="ゲストはパスワードを変更できません。")
    ok, msg = core.update_user_password(uname, req.new_password)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@app.get("/api/auth/recovery-status")
def api_recovery_status(user=Depends(_resolve_user)):
    uname, is_guest = user
    if is_guest:
        return {"has_recovery_code": False}
    return {"has_recovery_code": core.has_recovery_code(uname)}


@app.get("/api/auth/email-status")
def api_email_status(user=Depends(_resolve_user)):
    uname, _ = user
    return core.get_user_email_status(uname)


@app.post("/api/auth/email/request-verify")
def api_email_request_verify(req: EmailVerifyRequestReq, user=Depends(_resolve_user)):
    uname, _ = user
    ok, msg, status_code = core.request_email_verification(uname, req.email)
    if not ok:
        raise HTTPException(status_code=status_code, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/auth/email/confirm-verify")
def api_email_confirm_verify(req: EmailVerifyConfirmReq, user=Depends(_resolve_user)):
    uname, _ = user
    ok, msg, status_code = core.confirm_email_verification(uname, req.code)
    if not ok:
        raise HTTPException(status_code=status_code, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/auth/recovery-code")
def api_issue_recovery_code(req: RecoveryIssueReq, user=Depends(_resolve_user)):
    uname, is_guest = user
    if is_guest:
        raise HTTPException(status_code=403, detail="ゲストはリカバリコードを発行できません。")
    if core.is_login_rate_limited(uname):
        raise HTTPException(status_code=429, detail="試行回数が上限に達しました。しばらく待ってから再試行してください。")
    if not core.authenticate_user(uname, req.current_password):
        core.record_login_failure(uname)
        raise HTTPException(status_code=401, detail="現在のパスワードが正しくありません。")
    core.clear_login_failures(uname)
    code = core.issue_recovery_code(uname)
    return {"ok": True, "recovery_code": code}


@app.post("/api/feedback")
def api_feedback(req: FeedbackReq, user=Depends(_resolve_user)):
    uname, _ = user
    return core.submit_user_feedback(uname, req.category, req.message, req.contact)


# 本番ビルド済みフロントエンド配信（frontend/dist がある場合）
FRONTEND_DIST = os.path.join(core.BASE_DIR, "frontend", "dist")
if os.path.isdir(FRONTEND_DIST):
    _FRONTEND_DIST_REAL = os.path.realpath(FRONTEND_DIST)
    _app_assets_dir = os.path.join(FRONTEND_DIST, "app-assets")
    if os.path.isdir(_app_assets_dir):
        app.mount("/app-assets", StaticFiles(directory=_app_assets_dir), name="app-assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path:
            target = os.path.realpath(os.path.join(_FRONTEND_DIST_REAL, full_path))
            if target.startswith(_FRONTEND_DIST_REAL + os.sep) and os.path.isfile(target):
                headers = {"Cache-Control": "no-cache"} if target.endswith(".html") else None
                return FileResponse(target, headers=headers)
        return FileResponse(
            os.path.join(_FRONTEND_DIST_REAL, "index.html"),
            headers={"Cache-Control": "no-cache"},
        )
