import React, { useEffect, useState } from 'react';
import { guestLogin, login, register } from '../api';
import { AuthUser } from '../types';
import { LEGAL_UPDATED, PRIVACY_SECTIONS, TERMS_SECTIONS } from '../legal';

interface AuthViewProps {
  theme: string;
  onThemeChange: (t: string) => void;
  onSuccess: (user: AuthUser) => void;
  savedUser?: string | null;
  onOneTap?: () => void;
}

export const AuthView: React.FC<AuthViewProps> = ({ theme, onThemeChange, onSuccess, savedUser, onOneTap }) => {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [password2, setPassword2] = useState('');
  const [readTerms, setReadTerms] = useState(false);
  const [readPrivacy, setReadPrivacy] = useState(false);
  const [agreeLegal, setAgreeLegal] = useState(false);
  const [modalKind, setModalKind] = useState<'terms' | 'privacy' | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const isLogin = mode === 'login';

  useEffect(() => {
    if (!modalKind) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setModalKind(null);
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [modalKind]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const user = await login(username, password);
      onSuccess(user);
    } catch (err: any) {
      setError(err.message || 'ログインに失敗しました');
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (password !== password2) {
      setError('パスワードが一致しません。');
      return;
    }
    setLoading(true);
    try {
      const user = await register(username, password, displayName);
      onSuccess(user);
    } catch (err: any) {
      setError(err.message || '登録に失敗しました');
    } finally {
      setLoading(false);
    }
  };

  const handleGuest = async () => {
    setError('');
    setLoading(true);
    try {
      const user = await guestLogin();
      onSuccess(user);
    } catch (err: any) {
      setError(err.message || 'ゲストログインに失敗しました');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <header className="auth-header">
        <div className="auth-brand">YUMIQA chat</div>
        <div className="auth-header-right">
          <select
            className="field-input"
            style={{ width: 100, height: 36, marginBottom: 0, fontSize: 13 }}
            value={theme}
            onChange={(e) => onThemeChange(e.target.value)}
            aria-label="表示テーマ"
          >
            <option value="自動">自動</option>
            <option value="ライト">ライト</option>
            <option value="ダーク">ダーク</option>
          </select>
          <span style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>
            {isLogin ? 'はじめてご利用ですか？' : 'アカウントをお持ちですか？'}
          </span>
          <button
            type="button"
            className="btn-outline"
            style={{ height: 38 }}
            onClick={() => {
              setMode(isLogin ? 'register' : 'login');
              setError('');
            }}
          >
            {isLogin ? '新規登録' : 'ログイン'}
          </button>
        </div>
      </header>

      <main className="auth-box">
        <h1 className="auth-title">{isLogin ? 'おかえりなさい' : 'あなたの毎日に、AIを。'}</h1>
        <p className="auth-sub">
          {isLogin ? 'ログインして、会話の続きをはじめましょう。' : 'アカウントを作成して、会話をはじめましょう。'}
        </p>

        <div className="age-notice-banner" role="note">
          <div className="age-notice-title">⚠️ 18歳以上限定（18歳未満は利用できません）</div>
          <div className="age-notice-body">
            本サービスは Google Gemini API を利用しているため、Google の利用規約に基づき 18歳未満の方（アカウント登録・ゲスト利用を含む）はご利用いただけません。
          </div>
        </div>

        {error && (
          <div style={{ padding: '10px 12px', borderRadius: 10, background: 'var(--accent-red-soft)', color: 'var(--accent-red)', fontSize: 13, marginBottom: 14 }}>
            {error}
          </div>
        )}

        {isLogin ? (
          <>
            {savedUser && onOneTap && (
              <>
                <button type="button" className="btn-outline" style={{ width: '100%', height: 44 }} onClick={onOneTap}>
                  ⚡ 「{savedUser}」でワンクリックログイン
                </button>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12, margin: '14px 0', color: 'var(--ink-muted)', fontSize: 12 }}>
                  <span style={{ flex: 1, height: 1, background: 'var(--border-hairline)' }} />
                  <span>または</span>
                  <span style={{ flex: 1, height: 1, background: 'var(--border-hairline)' }} />
                </div>
              </>
            )}

            <form onSubmit={handleLogin}>
              <label className="field-label">ユーザー名</label>
              <input className="field-input" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="ユーザー名を入力" required />
              <label className="field-label">パスワード</label>
              <input className="field-input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="パスワードを入力" required />
              <button type="submit" className="btn-primary" disabled={loading}>
                {loading ? 'ログイン中...' : 'ログイン'}
              </button>
            </form>

            <div style={{ textAlign: 'center', margin: '14px 0 10px', fontSize: 12.5, color: 'var(--ink-secondary)' }}>
              アカウントをお持ちでない方{' '}
              <button type="button" className="link-btn" onClick={() => setMode('register')}>
                新規登録
              </button>
            </div>
          </>
        ) : (
          <form onSubmit={handleRegister}>
            <label className="field-label">ユーザー名</label>
            <input className="field-input" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="英数字3文字以上" required />
            <label className="field-label">表示名（任意）</label>
            <input className="field-input" value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="表示名を入力" />
            <label className="field-label">パスワード</label>
            <input className="field-input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="6文字以上で入力" required />
            <label className="field-label">パスワード（確認）</label>
            <input className="field-input" type="password" value={password2} onChange={(e) => setPassword2(e.target.value)} placeholder="もう一度入力" required />

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 10 }}>
              <button type="button" className="btn-outline" style={{ fontSize: 12 }} onClick={() => setModalKind('terms')}>
                {readTerms ? '✓ 利用規約（確認済）' : '利用規約を読む'}
              </button>
              <button type="button" className="btn-outline" style={{ fontSize: 12 }} onClick={() => setModalKind('privacy')}>
                {readPrivacy ? '✓ プライバシー（確認済）' : 'プライバシーポリシー'}
              </button>
            </div>

            <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12.5, marginBottom: 14, color: 'var(--ink-secondary)' }}>
              <input
                type="checkbox"
                checked={agreeLegal}
                disabled={!(readTerms && readPrivacy)}
                onChange={(e) => setAgreeLegal(e.target.checked)}
              />
              私は18歳以上であり、利用規約とプライバシーポリシーに同意します。
            </label>

            <button type="submit" className="btn-primary" disabled={loading || !(readTerms && readPrivacy && agreeLegal)}>
              アカウントを作成
            </button>

            <div style={{ textAlign: 'center', margin: '14px 0 10px', fontSize: 12.5, color: 'var(--ink-secondary)' }}>
              すでにアカウントをお持ちの方{' '}
              <button type="button" className="link-btn" onClick={() => setMode('login')}>
                ログイン
              </button>
            </div>
          </form>
        )}

        <button type="button" className="btn-outline" style={{ width: '100%', height: 42, fontSize: 13 }} onClick={handleGuest} disabled={loading}>
          ログインせずに使う（チャット3回まで・ファイル送信不可）
        </button>
      </main>

      <footer className="auth-footer">
        <button type="button" className="link-btn" style={{ fontWeight: 400, color: 'var(--ink-muted)', textDecoration: 'none' }} onClick={() => setModalKind('terms')}>
          利用規約
        </button>
        <button type="button" className="link-btn" style={{ fontWeight: 400, color: 'var(--ink-muted)', textDecoration: 'none' }} onClick={() => setModalKind('privacy')}>
          プライバシーポリシー
        </button>
      </footer>

      {modalKind && (
        <div className="modal-backdrop" onClick={() => setModalKind(null)}>
          <div
            className="modal-card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="legal-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 id="legal-modal-title" style={{ margin: '0 0 10px' }}>{modalKind === 'terms' ? '利用規約' : 'プライバシーポリシー'}</h3>
            <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginBottom: 8 }}>最終更新日：{LEGAL_UPDATED}</div>
            <div className="legal-modal-content" style={{ flex: 1, minHeight: 0, overflowY: 'auto', fontSize: 13, lineHeight: 1.75, color: 'var(--ink-secondary)', marginBottom: 16 }}>
              <div className="age-notice-banner" role="note">
                <div className="age-notice-title">⚠️ 18歳以上限定（18歳未満は利用できません）</div>
                <div className="age-notice-body">
                  本サービスは Google Gemini API を利用しているため、Google の Gemini API 追加利用規約に基づき 18歳未満の方はご利用いただけません。
                </div>
              </div>
              {(modalKind === 'terms' ? TERMS_SECTIONS : PRIVACY_SECTIONS).map((section) => (
                <section key={section.heading} style={{ marginBottom: 14 }}>
                  <h4 style={{ margin: '0 0 4px', fontSize: 13.5, color: 'var(--ink-primary)' }}>{section.heading}</h4>
                  {section.body.map((paragraph, i) => (
                    <p key={i} style={{ margin: '0 0 4px' }}>{paragraph}</p>
                  ))}
                </section>
              ))}
            </div>
            <button
              type="button"
              className="btn-primary"
              onClick={() => {
                if (modalKind === 'terms') setReadTerms(true);
                if (modalKind === 'privacy') setReadPrivacy(true);
                setModalKind(null);
              }}
            >
              確認して閉じる
            </button>
          </div>
        </div>
      )}
    </div>
  );
};