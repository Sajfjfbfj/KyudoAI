import React, { useEffect, useState } from 'react';
import { ArrowLeft, Bell, PanelLeft, Search, Shield, Sliders, Sun, Sparkles, Database, MessageSquare, User, LogOut, FileText } from 'lucide-react';
import { changePassword, confirmEmailVerification, deleteAllSessions, fetchEmailStatus, fetchRecoveryStatus, fetchSettings, issueRecoveryCode, requestEmailVerification, sendFeedback, updateCustomInstructions, updateMemory, updateSettings } from '../api';
import {
  ANNOUNCEMENTS,
  enableDeviceNotifications,
  getNotificationPermission,
  isDeviceNotifyEnabled,
  isNotificationSupported,
  markAllAnnouncementsRead,
  setDeviceNotifyEnabled,
} from '../announcements';
import { LEGAL_UPDATED, PRIVACY_SECTIONS, TERMS_SECTIONS } from '../legal';
import { AuthUser, UserSettings } from '../types';

interface SettingsViewProps {
  user: AuthUser;
  onBack: () => void;
  onLogout: () => void;
  onSettingsUpdated: (s: UserSettings) => void;
  onAllSessionsCleared: () => void;
}

const RANKS = ['無指定', '五級', '四級', '三級', '二級', '一級', '初段', '弐段', '参段', '四段', '五段', '六段', '七段', '八段'];
const TITLES = ['無指定', '錬士', '教士', '範士'];
const FONT_SIZES = ['標準 (16px)', '大きめ (18px)', '特大 (22px)'];
const THEMES = ['自動', 'ライト', 'ダーク'];

export const SettingsView: React.FC<SettingsViewProps> = ({ user, onBack, onLogout, onSettingsUpdated, onAllSessionsCleared }) => {
  const [section, setSection] = useState('account');
  const [notifyEnabled, setNotifyEnabled] = useState(() => isDeviceNotifyEnabled());
  const [notifyPerm, setNotifyPerm] = useState(() => getNotificationPermission());
  const [hasRecovery, setHasRecovery] = useState(false);
  const [recoveryPw, setRecoveryPw] = useState('');
  const [issuedRecovery, setIssuedRecovery] = useState('');
  const [recoveryCopied, setRecoveryCopied] = useState(false);
  const [emailConfigured, setEmailConfigured] = useState(false);
  const [emailMasked, setEmailMasked] = useState('');
  const [emailVerified, setEmailVerified] = useState(false);
  const [emailInput, setEmailInput] = useState('');
  const [emailCodeInput, setEmailCodeInput] = useState('');
  const [emailSent, setEmailSent] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [query, setQuery] = useState('');
  const [settings, setSettings] = useState<UserSettings>(user.settings);
  const [memory, setMemory] = useState<string[]>([]);
  const [newMemory, setNewMemory] = useState('');
  const [ciProfile, setCiProfile] = useState('');
  const [ciResp, setCiResp] = useState('');
  const [supabaseOn, setSupabaseOn] = useState(false);
  const [pw1, setPw1] = useState('');
  const [pw2, setPw2] = useState('');
  const [fbCat, setFbCat] = useState('機能のご要望');
  const [fbMsg, setFbMsg] = useState('');
  const [fbContact, setFbContact] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    fetchSettings(user.token).then((res) => {
      if (res.settings) setSettings(res.settings);
      setMemory(res.memory || []);
      setCiProfile(res.custom_instructions?.profile || '');
      setCiResp(res.custom_instructions?.response_pref || '');
      setSupabaseOn(!!res.supabase_enabled);
    });
    if (!user.is_guest) {
      fetchRecoveryStatus(user.token).then((ok) => setHasRecovery(ok)).catch(() => {});
      fetchEmailStatus(user.token)
        .then((st) => {
          setEmailConfigured(st.email_configured);
          setEmailMasked(st.email_masked);
          setEmailVerified(st.email_verified);
        })
        .catch(() => {});
    }
  }, [user.token, user.is_guest]);

  const patchSetting = async (updates: Partial<UserSettings>) => {
    const next = { ...settings, ...updates };
    setSettings(next);
    onSettingsUpdated(next);
    await updateSettings(user.token, updates);
  };

  const navItems = [
    { key: 'account', label: 'アカウント', group: 'アカウント', icon: <User size={16} /> },
    { key: 'security', label: 'セキュリティと引き継ぎ', group: 'アカウント', icon: <Shield size={16} /> },
    { key: 'general', label: '一般', group: 'アプリ', icon: <Sliders size={16} /> },
    { key: 'appearance', label: '外観・文字サイズ', group: 'アプリ', icon: <Sun size={16} /> },
    { key: 'personalize', label: 'パーソナライズ', group: 'アプリ', icon: <Sparkles size={16} /> },
    { key: 'data', label: 'データコントロール', group: 'データ', icon: <Database size={16} /> },
    { key: 'announcements', label: 'お知らせ・更新情報', group: 'サポート', icon: <Bell size={16} /> },
    { key: 'feedback', label: 'フィードバック・ご要望', group: 'サポート', icon: <MessageSquare size={16} /> },
    { key: 'terms', label: '利用規約', group: 'サポート', icon: <FileText size={16} /> },
    { key: 'privacy', label: 'プライバシーポリシー', group: 'サポート', icon: <FileText size={16} /> },
  ].filter((it) => !query.trim() || it.label.toLowerCase().includes(query.toLowerCase()));

  return (
    <div className="app-shell">
      {sidebarOpen && <div className="sidebar-backdrop" onClick={() => setSidebarOpen(false)} aria-hidden="true" />}
      <aside className={`sidebar ${sidebarOpen ? '' : 'collapsed'}`}>
        <div className="sb-header">
          <div className="sb-brand">YUMIQA chat</div>
          <button type="button" className="icon-btn" onClick={() => setSidebarOpen(false)} title="メニューを閉じる">
            <PanelLeft size={16} />
          </button>
        </div>
        <button type="button" className="menu-item" style={{ marginBottom: 8, fontWeight: 500 }} onClick={onBack}>
          <ArrowLeft size={16} /> チャットに戻る
        </button>
        <div className="sb-search" style={{ background: 'var(--surface-2)', borderColor: 'var(--border-subtle)' }}>
          <Search size={14} color="var(--ink-muted)" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="設定を検索" />
        </div>
        <div className="sb-scroll">
          {navItems.map((it) => (
            <button
              key={it.key}
              type="button"
              className={`menu-item ${section === it.key ? 'active' : ''}`}
              style={{ background: section === it.key ? 'var(--primary-container)' : undefined, fontWeight: section === it.key ? 500 : 400 }}
              onClick={() => {
                setSection(it.key);
                setNotice('');
                if (window.innerWidth <= 768) setSidebarOpen(false);
              }}
            >
              {it.icon}
              <span>{it.label}</span>
            </button>
          ))}
        </div>
        <div className="sb-footer">
          <button type="button" className="menu-item danger" onClick={onLogout}>
            <LogOut size={16} /> ログアウト
          </button>
        </div>
      </aside>

      <main className="settings-main">
        {!sidebarOpen && (
          <div style={{ padding: '12px 16px 0' }}>
            <button type="button" className="icon-btn" onClick={() => setSidebarOpen(true)} title="メニューを開く">
              <PanelLeft size={16} />
            </button>
          </div>
        )}
        <div className="settings-container">
          {notice && (
            <div style={{ padding: '10px 14px', borderRadius: 10, background: 'var(--primary-container)', fontSize: 13, marginBottom: 16 }}>
              {notice}
            </div>
          )}

          {section === 'account' && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 4px' }}>アカウント</h1>
              <p style={{ fontSize: 13, color: 'var(--ink-secondary)', margin: '0 0 22px' }}>あなたに合った使い心地に。</p>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>表示名</div><div style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>チャットに表示される名前</div></div>
                <div>{user.display_name}</div>
              </div>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>ユーザー名（ID）</div></div>
                <div>{user.username}</div>
              </div>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>保存方式</div></div>
                <div>{user.is_guest ? 'ゲスト（一時利用）' : supabaseOn ? 'クラウド自動保存' : 'ローカル保存'}</div>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 28 }}>
                <button type="button" className="menu-item danger" style={{ width: 'auto' }} onClick={onLogout}>ログアウト</button>
                <button type="button" className="btn-outline" onClick={onBack}>チャットに戻る</button>
              </div>
            </>
          )}

          {section === 'security' && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 4px' }}>セキュリティと引き継ぎ</h1>
              <p style={{ fontSize: 13, color: 'var(--ink-secondary)', margin: '0 0 22px' }}>パスワードの変更を行えます。</p>
              {user.is_guest ? (
                <p style={{ fontSize: 13.5, color: 'var(--ink-secondary)' }}>ゲスト利用中はパスワード設定を行えません。</p>
              ) : (
                <>
                <h2 style={{ fontSize: 17, fontWeight: 600, margin: '0 0 6px' }}>メールアドレス登録（ID・パスワード忘れ用）</h2>
                <p style={{ fontSize: 12.5, color: 'var(--ink-secondary)', margin: '0 0 12px', lineHeight: 1.6 }}>
                  現在の登録：<strong>{emailVerified && emailMasked ? `${emailMasked}（認証済み）` : '未登録'}</strong>。登録しておくと、IDやパスワードを忘れた際にメールで再設定できます。
                </p>
                {!emailConfigured && (
                  <p style={{ fontSize: 12, color: 'var(--ink-muted)', margin: '0 0 12px' }}>
                    ※ 現在サーバー側のメール送信設定（SMTP）が未構成のため、下の「リカバリコード」をご活用ください。
                  </p>
                )}
                {emailConfigured && (
                  <div style={{ marginBottom: 8 }}>
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        try {
                          const msg = await requestEmailVerification(user.token, emailInput);
                          setEmailSent(true);
                          setNotice(msg);
                        } catch (err: any) {
                          setNotice(err.message);
                        }
                      }}
                    >
                      <label className="field-label">登録するメールアドレス</label>
                      <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
                        <input
                          className="field-input"
                          style={{ marginBottom: 0, flex: 1 }}
                          type="email"
                          value={emailInput}
                          onChange={(e) => setEmailInput(e.target.value)}
                          placeholder="example@mail.com"
                          required
                        />
                        <button type="submit" className="btn-outline" style={{ width: 'auto', padding: '0 14px', whiteSpace: 'nowrap' }}>
                          {emailSent ? '再送信' : '確認コード送信'}
                        </button>
                      </div>
                    </form>
                    {emailSent && (
                      <form
                        onSubmit={async (e) => {
                          e.preventDefault();
                          try {
                            const msg = await confirmEmailVerification(user.token, emailCodeInput);
                            setNotice(msg);
                            setEmailSent(false);
                            setEmailCodeInput('');
                            setEmailInput('');
                            const st = await fetchEmailStatus(user.token);
                            setEmailMasked(st.email_masked);
                            setEmailVerified(st.email_verified);
                          } catch (err: any) {
                            setNotice(err.message);
                          }
                        }}
                      >
                        <label className="field-label">メールに届いた6桁の確認コード</label>
                        <div style={{ display: 'flex', gap: 8 }}>
                          <input
                            className="field-input"
                            style={{ marginBottom: 0, flex: 1 }}
                            value={emailCodeInput}
                            onChange={(e) => setEmailCodeInput(e.target.value)}
                            placeholder="123456"
                            maxLength={6}
                            required
                          />
                          <button type="submit" className="btn-primary" style={{ width: 'auto', padding: '0 16px', whiteSpace: 'nowrap' }}>
                            認証して登録
                          </button>
                        </div>
                      </form>
                    )}
                  </div>
                )}

                <hr style={{ border: 0, borderTop: '1px solid var(--border-hairline)', margin: '26px 0' }} />

                <h2 style={{ fontSize: 17, fontWeight: 600, margin: '0 0 6px' }}>パスワードの変更</h2>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (pw1 !== pw2) return setNotice('確認用のパスワードが一致しません。');
                    try {
                      const msg = await changePassword(user.token, pw1);
                      setNotice(msg);
                      setPw1('');
                      setPw2('');
                    } catch (err: any) {
                      setNotice(err.message);
                    }
                  }}
                >
                  <label className="field-label">新しいパスワード（6文字以上）</label>
                  <input className="field-input" type="password" value={pw1} onChange={(e) => setPw1(e.target.value)} />
                  <label className="field-label">確認用にもう一度入力</label>
                  <input className="field-input" type="password" value={pw2} onChange={(e) => setPw2(e.target.value)} />
                  <button type="submit" className="btn-primary" style={{ width: 180 }}>パスワードを更新</button>
                </form>

                <hr style={{ border: 0, borderTop: '1px solid var(--border-hairline)', margin: '26px 0' }} />

                <h2 style={{ fontSize: 17, fontWeight: 600, margin: '0 0 6px' }}>リカバリコード（パスワード忘れ時の復旧用）</h2>
                <p style={{ fontSize: 12.5, color: 'var(--ink-secondary)', margin: '0 0 14px', lineHeight: 1.6 }}>
                  現在の状態：<strong>{hasRecovery ? '設定済み' : '未設定'}</strong>。パスワードを忘れた場合、このコードで再設定できます。再発行すると古いコードは無効になります。
                </p>

                {issuedRecovery && (
                  <div style={{ padding: '12px 14px', borderRadius: 10, background: 'var(--surface-1)', border: '1.5px solid var(--border-strong)', marginBottom: 14 }}>
                    <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginBottom: 4 }}>新しいリカバリコード（1回限り表示・必ず控えてください）</div>
                    <div style={{ fontFamily: 'monospace', fontSize: 15, fontWeight: 700, wordBreak: 'break-all', marginBottom: 8 }}>{issuedRecovery}</div>
                    <button
                      type="button"
                      className="btn-outline"
                      style={{ height: 32, fontSize: 12, padding: '0 12px' }}
                      onClick={async () => {
                        try {
                          await navigator.clipboard.writeText(issuedRecovery);
                          setRecoveryCopied(true);
                        } catch {
                          setRecoveryCopied(false);
                        }
                      }}
                    >
                      {recoveryCopied ? '✓ コピーしました' : 'コードをコピー'}
                    </button>
                  </div>
                )}

                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      const code = await issueRecoveryCode(user.token, recoveryPw);
                      setIssuedRecovery(code);
                      setHasRecovery(true);
                      setRecoveryCopied(false);
                      setRecoveryPw('');
                      setNotice('新しいリカバリコードを発行しました。必ず控えてください。');
                    } catch (err: any) {
                      setNotice(err.message);
                    }
                  }}
                >
                  <label className="field-label">本人確認のため現在のパスワードを入力</label>
                  <input
                    className="field-input"
                    type="password"
                    value={recoveryPw}
                    onChange={(e) => setRecoveryPw(e.target.value)}
                    placeholder="現在のパスワード"
                    required
                  />
                  <button type="submit" className="btn-outline" style={{ width: 220 }}>
                    {hasRecovery ? 'リカバリコードを再発行' : 'リカバリコードを発行'}
                  </button>
                </form>
                </>
              )}
            </>
          )}

          {section === 'general' && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 4px' }}>一般</h1>
              <p style={{ fontSize: 13, color: 'var(--ink-secondary)', margin: '0 0 22px' }}>AI の動作・記憶・回答の長さを調整します。</p>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>メモリーを使う</div><div style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>射手カルテをAIの回答に反映します</div></div>
                <input type="checkbox" checked={settings.memory_enabled} onChange={(e) => patchSetting({ memory_enabled: e.target.checked })} />
              </div>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>会話から自動で覚える</div></div>
                <input type="checkbox" checked={settings.auto_learn} onChange={(e) => patchSetting({ auto_learn: e.target.checked })} />
              </div>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>過去の会話を参照する</div></div>
                <input type="checkbox" checked={settings.ref_history} onChange={(e) => patchSetting({ ref_history: e.target.checked })} />
              </div>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>回答の長さ</div></div>
                <select className="field-input" style={{ width: 140, marginBottom: 0, height: 36 }} value={settings.answer_style} onChange={(e) => patchSetting({ answer_style: e.target.value })}>
                  {['簡潔', '標準', '詳しく'].map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
            </>
          )}

          {section === 'appearance' && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 4px' }}>外観・文字サイズ</h1>
              <p style={{ fontSize: 13, color: 'var(--ink-secondary)', margin: '0 0 22px' }}>画面の配色テーマと文字の大きさを変更できます。</p>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>外観</div></div>
                <select className="field-input" style={{ width: 150, marginBottom: 0, height: 36 }} value={settings.ui_theme} onChange={(e) => patchSetting({ ui_theme: e.target.value })}>
                  {THEMES.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </div>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>文字の大きさ</div></div>
                <select className="field-input" style={{ width: 170, marginBottom: 0, height: 36 }} value={settings.font_size} onChange={(e) => patchSetting({ font_size: e.target.value })}>
                  {FONT_SIZES.map((f) => <option key={f} value={f}>{f}</option>)}
                </select>
              </div>
            </>
          )}

          {section === 'personalize' && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 4px' }}>パーソナライズ</h1>
              <p style={{ fontSize: 13, color: 'var(--ink-secondary)', margin: '0 0 22px' }}>射手カルテとカスタム指示を設定します。</p>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>あなたの段位</div></div>
                <select className="field-input" style={{ width: 140, marginBottom: 0, height: 36 }} value={settings.rank} onChange={(e) => patchSetting({ rank: e.target.value })}>
                  {RANKS.map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
              </div>
              <div className="set-row">
                <div><div style={{ fontWeight: 500 }}>あなたの称号</div></div>
                <select className="field-input" style={{ width: 140, marginBottom: 0, height: 36 }} value={settings.title} onChange={(e) => patchSetting({ title: e.target.value })}>
                  {TITLES.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </div>

              <h3 style={{ fontSize: 14, marginTop: 24 }}>AIが覚えた情報（メモリー）</h3>
              <div style={{ display: 'grid', gap: 6, marginBottom: 10 }}>
                {memory.map((m, idx) => (
                  <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 12px', borderRadius: 8, background: 'var(--surface-1)', fontSize: 13 }}>
                    <span>📌 {m}</span>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={async () => {
                        const next = memory.filter((_, i) => i !== idx);
                        setMemory(next);
                        await updateMemory(user.token, next);
                      }}
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
              <div style={{ display: 'flex', gap: 8, marginBottom: 20 }}>
                <input className="field-input" style={{ marginBottom: 0 }} value={newMemory} onChange={(e) => setNewMemory(e.target.value)} placeholder="例：弓力14kg、直心II" />
                <button
                  type="button"
                  className="btn-outline"
                  onClick={async () => {
                    if (!newMemory.trim()) return;
                    const next = [...memory, newMemory.trim()];
                    setMemory(next);
                    setNewMemory('');
                    await updateMemory(user.token, next);
                  }}
                >
                  追加
                </button>
              </div>

              <h3 style={{ fontSize: 14 }}>カスタム指示</h3>
              <label className="field-label">あなた自身について</label>
              <textarea className="field-input" style={{ height: 76, padding: 10 }} value={ciProfile} onChange={(e) => setCiProfile(e.target.value)} />
              <label className="field-label">AIの応答スタイル</label>
              <textarea className="field-input" style={{ height: 76, padding: 10 }} value={ciResp} onChange={(e) => setCiResp(e.target.value)} />
              <button
                type="button"
                className="btn-primary"
                style={{ width: 160 }}
                onClick={async () => {
                  await updateCustomInstructions(user.token, ciProfile, ciResp);
                  setNotice('カスタム指示を保存しました。');
                }}
              >
                指示を保存
              </button>
            </>
          )}

          {section === 'data' && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 4px' }}>データコントロール</h1>
              <p style={{ fontSize: 13, color: 'var(--ink-secondary)', margin: '0 0 22px' }}>会話履歴の一括削除やメディア保護について。</p>
              <div style={{ padding: 14, borderRadius: 10, border: '1px dashed var(--border-strong)', fontSize: 13, color: 'var(--ink-secondary)', marginBottom: 20 }}>
                🛡️ アップロードされた動画・画像はAI解析直後にサーバーおよび一時領域から完全抹消されます。
              </div>
              <button
                type="button"
                className="btn-outline"
                style={{ color: 'var(--accent-red)', borderColor: 'var(--accent-red-soft)' }}
                onClick={async () => {
                  if (!confirm('すべての会話履歴を削除しますか？')) return;
                  await deleteAllSessions(user.token);
                  onAllSessionsCleared();
                  setNotice('すべての履歴を削除しました。');
                }}
              >
                履歴をすべて削除
              </button>
            </>
          )}

          {section === 'feedback' && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 4px' }}>フィードバック・ご要望</h1>
              <p style={{ fontSize: 13, color: 'var(--ink-secondary)', margin: '0 0 22px' }}>改善のご要望や不具合報告を送信できます。</p>
              <label className="field-label">種別</label>
              <select className="field-input" value={fbCat} onChange={(e) => setFbCat(e.target.value)}>
                <option value="機能のご要望">機能のご要望</option>
                <option value="バグ・不具合の報告">バグ・不具合の報告</option>
                <option value="射形解析・精度について">射形解析・精度について</option>
                <option value="その他">その他</option>
              </select>
              <label className="field-label">内容</label>
              <textarea className="field-input" style={{ height: 110, padding: 10 }} value={fbMsg} onChange={(e) => setFbMsg(e.target.value)} placeholder="内容をご記入ください" />
              <label className="field-label">返信先・お名前（任意）</label>
              <input className="field-input" value={fbContact} onChange={(e) => setFbContact(e.target.value)} placeholder="メールアドレス等（任意）" />
              <button
                type="button"
                className="btn-primary"
                style={{ width: 180 }}
                onClick={async () => {
                  if (!fbMsg.trim()) return;
                  try {
                    const res = await sendFeedback(user.token, fbCat, fbMsg, fbContact);
                    if (res.webhook_sent === false) {
                      const relay = await fetch('/api/discord', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                          category: fbCat,
                          username: user.username,
                          contact: fbContact,
                          message: fbMsg,
                        }),
                      }).then((r) => r.json()).catch(() => ({ ok: false }));
                      setFbMsg('');
                      if (relay.ok) {
                        setNotice('フィードバックを送信しました。ありがとうございます！');
                      } else {
                        setNotice(`保存はされましたが Discord 通知に失敗しました（${relay.detail || res.webhook_detail || '詳細不明'}）`);
                      }
                    } else {
                      setFbMsg('');
                      setNotice('フィードバックを送信しました。ありがとうございます！');
                    }
                  } catch (err: any) {
                    setNotice(`送信エラー: ${err.message}`);
                  }
                }}
              >
                開発者へ送信する
              </button>
            </>
          )}

          {section === 'announcements' && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 16px' }}>お知らせ・更新情報</h1>
              <div style={{ padding: '12px 14px', borderRadius: 12, background: 'var(--surface-1)', border: '1px solid var(--border-subtle)', marginBottom: 18, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                <div>
                  <div style={{ fontSize: 13.5, fontWeight: 600 }}>端末の通知バーで更新を受け取る</div>
                  <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 2 }}>
                    {notifyPerm === 'unsupported'
                      ? 'このブラウザは通知機能に対応していません'
                      : notifyPerm === 'denied'
                      ? 'ブラウザの設定で通知がブロックされています（設定から許可できます）'
                      : notifyEnabled
                      ? 'オン：新しいお知らせや更新があると端末の通知バーに表示されます'
                      : 'オフ：ボタンから更新通知を受け取れるようになります'}
                  </div>
                </div>
                {notifyPerm !== 'unsupported' && notifyPerm !== 'denied' && (
                  <button
                    type="button"
                    className={notifyEnabled ? 'btn-outline' : 'btn-primary'}
                    style={{ width: 'auto', height: 36, padding: '0 14px', fontSize: 12.5 }}
                    onClick={async () => {
                      if (!isNotificationSupported()) return;
                      if (notifyPerm !== 'granted') {
                        const res = await enableDeviceNotifications();
                        setNotifyPerm(res);
                        setNotifyEnabled(res === 'granted');
                      } else {
                        const next = !notifyEnabled;
                        setDeviceNotifyEnabled(next);
                        setNotifyEnabled(next);
                      }
                      markAllAnnouncementsRead();
                    }}
                  >
                    {notifyEnabled ? '通知をオフにする' : '通知をオンにする'}
                  </button>
                )}
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                {ANNOUNCEMENTS.map((item) => (
                  <article key={item.id} style={{ padding: '14px 16px', borderRadius: 12, border: '1px solid var(--border-subtle)', background: 'var(--surface-2)' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                      <span
                        style={{
                          fontSize: 11,
                          fontWeight: 700,
                          padding: '2px 8px',
                          borderRadius: 999,
                          background: item.category === '重要' ? 'var(--accent-red-soft)' : 'var(--primary-container)',
                          color: item.category === '重要' ? 'var(--accent-red)' : 'var(--ink-primary)',
                        }}
                      >
                        {item.category}
                      </span>
                      <span style={{ fontSize: 12, color: 'var(--ink-muted)' }}>{item.date}</span>
                    </div>
                    <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 6 }}>{item.title}</div>
                    {item.body.map((line, idx) => (
                      <p key={idx} style={{ margin: '0 0 4px', fontSize: 13, lineHeight: 1.65, color: 'var(--ink-secondary)' }}>
                        {line}
                      </p>
                    ))}
                  </article>
                ))}
              </div>
            </>
          )}

          {(section === 'terms' || section === 'privacy') && (
            <>
              <h1 style={{ fontSize: 24, fontWeight: 600, margin: '0 0 4px' }}>
                {section === 'terms' ? '利用規約' : 'プライバシーポリシー'}
              </h1>
              <p style={{ fontSize: 12.5, color: 'var(--ink-muted)', margin: '0 0 16px' }}>
                最終更新日：{LEGAL_UPDATED}
              </p>
              <div className="age-notice-banner" role="note">
                <div className="age-notice-title">⚠️ 18歳以上限定（18歳未満は利用できません）</div>
                <div className="age-notice-body">
                  本サービスは Google Gemini API を利用しているため、Google の Gemini API 追加利用規約に基づき 18歳未満の方はご利用いただけません。
                </div>
              </div>
              <div style={{ fontSize: 13.5, lineHeight: 1.8, color: 'var(--ink-secondary)' }}>
                {(section === 'terms' ? TERMS_SECTIONS : PRIVACY_SECTIONS).map((sec) => (
                  <section key={sec.heading} style={{ marginBottom: 18 }}>
                    <h2 style={{ margin: '0 0 6px', fontSize: 15, fontWeight: 600, color: 'var(--ink-primary)' }}>
                      {sec.heading}
                    </h2>
                    {sec.body.map((paragraph, i) => (
                      <p key={i} style={{ margin: '0 0 6px' }}>{paragraph}</p>
                    ))}
                  </section>
                ))}
              </div>
            </>
          )}
        </div>
      </main>
    </div>
  );
};
