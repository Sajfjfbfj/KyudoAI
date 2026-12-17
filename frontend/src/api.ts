import { AuthUser, CharacterInfo, ChatMessage, SessionSummary, UserSettings } from './types';

const DEFAULT_STREAMLIT_API_BASE = 'https://kyudoai.onrender.com';
const envApiBase = (import.meta.env.VITE_API_BASE || '').replace(/\/+$/, '');
const isStreamlitEmbed =
  typeof window !== 'undefined' &&
  (window.location.pathname.includes('/component/') ||
    window.location.hostname.endsWith('.streamlit.app'));
export const API_BASE = envApiBase || (isStreamlitEmbed ? DEFAULT_STREAMLIT_API_BASE : '');

export function backendUrl(path: string): string {
  return `${API_BASE}${path}`;
}

function authHeaders(token: string): Record<string, string> {
  return {
    Authorization: `Bearer ${token}`,
    'Content-Type': 'application/json',
  };
}

export async function fetchHealth(): Promise<{ ok: boolean; characters: CharacterInfo[] }> {
  const res = await fetch(backendUrl('/api/health'));
  return res.json();
}

export async function login(username: string, password: string): Promise<AuthUser> {
  const res = await fetch(backendUrl('/api/auth/login'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'ログインに失敗しました');
  return data;
}

export async function register(username: string, password: string, display_name: string): Promise<AuthUser> {
  const res = await fetch(backendUrl('/api/auth/register'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password, display_name }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || '新規登録に失敗しました');
  return data;
}

export async function guestLogin(): Promise<AuthUser> {
  const res = await fetch(backendUrl('/api/auth/guest'), { method: 'POST' });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'ゲストログインに失敗しました');
  return data;
}

export async function verifyToken(token: string): Promise<Omit<AuthUser, 'token'>> {
  const res = await fetch(backendUrl('/api/auth/verify'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'セッションが無効です');
  return data;
}

export async function fetchSessions(token: string): Promise<{ sessions: SessionSummary[]; pins: string[] }> {
  const res = await fetch(backendUrl('/api/sessions'), { headers: authHeaders(token) });
  if (!res.ok) throw new Error('履歴の取得に失敗しました');
  return res.json();
}

export async function fetchSessionMessages(token: string, sessionId: string): Promise<ChatMessage[]> {
  const res = await fetch(backendUrl(`/api/sessions/${encodeURIComponent(sessionId)}`), { headers: authHeaders(token) });
  if (!res.ok) return [];
  const data = await res.json();
  return data.messages || [];
}

export async function renameSession(token: string, sessionId: string, title: string): Promise<void> {
  await fetch(backendUrl(`/api/sessions/${encodeURIComponent(sessionId)}`), {
    method: 'PATCH',
    headers: authHeaders(token),
    body: JSON.stringify({ title }),
  });
}

export async function deleteSession(token: string, sessionId: string): Promise<void> {
  await fetch(backendUrl(`/api/sessions/${encodeURIComponent(sessionId)}`), {
    method: 'DELETE',
    headers: authHeaders(token),
  });
}

export async function deleteAllSessions(token: string): Promise<void> {
  await fetch(backendUrl('/api/sessions'), { method: 'DELETE', headers: authHeaders(token) });
}

export async function togglePin(token: string, sessionId: string, title: string): Promise<string[]> {
  const res = await fetch(backendUrl('/api/pins/toggle'), {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ session_id: sessionId, title }),
  });
  const data = await res.json();
  return data.pins || [];
}

export async function streamChat(
  token: string,
  sessionId: string,
  message: string,
  charName: string,
  isRegenerate: boolean,
  onToken: (text: string) => void,
  onDone: (payload: { session?: SessionSummary; log_id?: string; memory_items?: string[] }) => void,
): Promise<void> {
  const res = await fetch(backendUrl('/api/chat/stream'), {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ session_id: sessionId, message, char_name: charName, is_regenerate: isRegenerate }),
  });
  if (!res.ok || !res.body) throw new Error('チャット通信に失敗しました');
  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (value) buffer += decoder.decode(value, { stream: !done });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = done ? '' : (parts.pop() || '');
    for (const part of parts) {
      const line = part.trim();
      if (!line.startsWith('data:')) continue;
      try {
        const ev = JSON.parse(line.slice(5).trim());
        if (ev.type === 'token' && ev.text) onToken(ev.text);
        if (ev.type === 'done') onDone(ev);
      } catch {
        // ignore partial JSON
      }
    }
    if (done) break;
  }
}

export async function streamAnalyzeMedia(
  token: string,
  sessionId: string,
  charName: string,
  note: string,
  files: File[],
  onToken: (text: string) => void,
  onViz: (viz: {
    muscle_data: Record<string, number>;
    posture_data: Record<string, any>;
    kai_frame_b64?: string;
    kai_frame_t_sec?: number;
    kai_frames?: {
      index: number;
      start_t_sec: number;
      end_t_sec: number;
      release_t_sec: number;
      representative_t_sec: number;
      base64: string;
    }[];
  }) => void,
  onDone: (payload: { session?: SessionSummary; log_id?: string }) => void,
  clientBio?: unknown,
): Promise<void> {
  const form = new FormData();
  form.append('session_id', sessionId);
  form.append('char_name', charName);
  form.append('note', note);
  if (clientBio) {
    form.append('client_bio_json', JSON.stringify(clientBio));
  }
  files.forEach((file) => form.append('files', file));
  const res = await fetch(backendUrl('/api/analyze/stream'), {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });
  if (!res.ok || !res.body) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || '解析通信に失敗しました');
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let receivedDone = false;
  let receivedToken = false;
  while (true) {
    const { done, value } = await reader.read();
    if (value) buffer += decoder.decode(value, { stream: !done });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = done ? '' : (parts.pop() || '');
    for (const part of parts) {
      const line = part.trim();
      if (!line.startsWith('data:')) continue;
      try {
        const ev = JSON.parse(line.slice(5).trim());
        if (ev.type === 'token' && ev.text) {
          receivedToken = true;
          onToken(ev.text);
        }
        if (ev.type === 'viz') onViz(ev);
        if (ev.type === 'done') {
          receivedDone = true;
          onDone(ev);
        }
      } catch {
        // ignore
      }
    }
    if (done) break;
  }
  if (!receivedDone && !receivedToken) {
    throw new Error('解析通信が途中で切断されました。動画サイズを小さくするか、しばらく待ってから再度お試しください。');
  }
}

export async function fetchPlotlyCharts(
  token: string,
  muscleData: Record<string, number>,
  postureData: Record<string, any>,
  viewMode: string,
): Promise<{ radar: { data: unknown[]; layout: Record<string, unknown> }; skeleton: { data: unknown[]; layout: Record<string, unknown> } }> {
  const res = await fetch(backendUrl('/api/viz/plotly'), {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({
      muscle_data: muscleData,
      posture_data: postureData,
      view_mode: viewMode,
      show_ideal_reference: false,
    }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || '骨格・筋活動グラフの取得に失敗しました');
  if (!data.radar || !data.skeleton) throw new Error('骨格・筋活動グラフを作成できませんでした');
  return data;
}

export async function fetchSettings(token: string): Promise<{
  settings: UserSettings;
  memory: string[];
  custom_instructions: { profile: string; response_pref: string };
  supabase_enabled: boolean;
  is_guest: boolean;
}> {
  const res = await fetch(backendUrl('/api/settings'), { headers: authHeaders(token) });
  return res.json();
}

export async function updateSettings(token: string, updates: Partial<UserSettings>): Promise<UserSettings> {
  const res = await fetch(backendUrl('/api/settings'), {
    method: 'PATCH',
    headers: authHeaders(token),
    body: JSON.stringify({ updates }),
  });
  const data = await res.json();
  return data.settings;
}

export async function updateMemory(token: string, notes: string[]): Promise<string[]> {
  const res = await fetch(backendUrl('/api/memory'), {
    method: 'PUT',
    headers: authHeaders(token),
    body: JSON.stringify({ notes }),
  });
  const data = await res.json();
  return data.memory || [];
}

export async function updateCustomInstructions(token: string, profile: string, response_pref: string): Promise<void> {
  await fetch(backendUrl('/api/custom-instructions'), {
    method: 'PUT',
    headers: authHeaders(token),
    body: JSON.stringify({ profile, response_pref }),
  });
}

export async function changePassword(token: string, new_password: string): Promise<string> {
  const res = await fetch(backendUrl('/api/auth/password'), {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ new_password }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || '更新に失敗しました');
  return data.message;
}

export async function resetPasswordWithRecovery(
  username: string,
  recovery_code: string,
  new_password: string,
): Promise<{ ok: boolean; message: string; recovery_code: string }> {
  const res = await fetch(backendUrl('/api/auth/reset-password'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, recovery_code, new_password }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'パスワードの再設定に失敗しました');
  return data;
}

export async function fetchRecoveryStatus(token: string): Promise<boolean> {
  const res = await fetch(backendUrl('/api/auth/recovery-status'), { headers: authHeaders(token) });
  if (!res.ok) return false;
  const data = await res.json().catch(() => ({}));
  return Boolean(data.has_recovery_code);
}

export async function issueRecoveryCode(token: string, current_password: string): Promise<string> {
  const res = await fetch(backendUrl('/api/auth/recovery-code'), {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ current_password }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'リカバリコードの発行に失敗しました');
  return data.recovery_code;
}

export async function submitRecoveryRequest(
  username: string,
  contact: string,
  note: string,
): Promise<string> {
  const res = await fetch(backendUrl('/api/auth/recovery-request'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, contact, note }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || '申請の送信に失敗しました');
  return data.message;
}

export async function fetchEmailStatus(
  token: string,
): Promise<{ email_configured: boolean; email_masked: string; email_verified: boolean }> {
  const res = await fetch(backendUrl('/api/auth/email-status'), { headers: authHeaders(token) });
  if (!res.ok) return { email_configured: false, email_masked: '', email_verified: false };
  return res.json();
}

export async function requestEmailVerification(token: string, email: string): Promise<string> {
  const res = await fetch(backendUrl('/api/auth/email/request-verify'), {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ email }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || '確認コードの送信に失敗しました');
  return data.message;
}

export async function confirmEmailVerification(token: string, code: string): Promise<string> {
  const res = await fetch(backendUrl('/api/auth/email/confirm-verify'), {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ code }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'メール認証に失敗しました');
  return data.message;
}

export async function sendForgotEmail(email: string): Promise<string> {
  const res = await fetch(backendUrl('/api/auth/forgot/send'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || '送信に失敗しました');
  return data.message;
}

export async function resetPasswordWithEmailCode(
  email: string,
  code: string,
  new_password: string,
): Promise<string> {
  const res = await fetch(backendUrl('/api/auth/forgot/reset'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, code, new_password }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'パスワードの再設定に失敗しました');
  return data.message;
}

export async function sendFeedback(
  token: string,
  category: string,
  message: string,
  contact: string,
): Promise<{ ok: boolean; webhook_sent?: boolean; webhook_detail?: string }> {
  const res = await fetch(backendUrl('/api/feedback'), {
    method: 'POST',
    headers: authHeaders(token),
    body: JSON.stringify({ category, message, contact }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'フィードバックの送信に失敗しました');
  return data;
}