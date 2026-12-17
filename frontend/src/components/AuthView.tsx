import React, { useEffect, useState } from 'react';
import {
  guestLogin,
  login,
  register,
  resetPasswordWithEmailCode,
  resetPasswordWithRecovery,
  sendForgotEmail,
  submitRecoveryRequest,
} from '../api';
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
  const [mode, setMode] = useState<'login' | 'register' | 'reset'>('login');
  const [username, setUsername] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [password2, setPassword2] = useState('');
  const [recoveryCodeInput, setRecoveryCodeInput] = useState('');
  const [issuedRecoveryCode, setIssuedRecoveryCode] = useState('');
  const [pendingUser, setPendingUser] = useState<AuthUser | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);
  const [resetDoneMsg, setResetDoneMsg] = useState('');
  const [resetTab, setResetTab] = useState<'email' | 'code' | 'request'>('email');
  const [forgotEmail, setForgotEmail] = useState('');
  const [forgotStep, setForgotStep] = useState<'send' | 'verify' | 'done'>('send');
  const [forgotCode, setForgotCode] = useState('');
  const [forgotMsg, setForgotMsg] = useState('');
  const [reqContact, setReqContact] = useState('');
  const [reqNote, setReqNote] = useState('');
  const [reqDoneMsg, setReqDoneMsg] = useState('');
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
      if (user.recovery_code) {
        setIssuedRecoveryCode(user.recovery_code);
        setCopiedCode(false);
        setPendingUser(user);
      } else {
        onSuccess(user);
      }
    } catch (err: any) {
      setError(err.message || '登録に失敗しました');
    } finally {
      setLoading(false);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setResetDoneMsg('');
    if (password !== password2) {
      setError('新しいパスワードが一致しません。');
      return;
    }
    setLoading(true);
    try {
      const res = await resetPasswordWithRecovery(username, recoveryCodeInput, password);
      setIssuedRecoveryCode(res.recovery_code);
      setCopiedCode(false);
      setResetDoneMsg(res.message);
      setPassword('');
      setPassword2('');
      setRecoveryCodeInput('');
    } catch (err: any) {
      setError(err.message || 'パスワードの再設定に失敗しました');
    } finally {
      setLoading(false);
    }
  };

  const handleForgotSend = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setForgotMsg('');
    setLoading(true);
    try {
      const msg = await sendForgotEmail(forgotEmail);
      setForgotMsg(msg);
      setForgotStep('verify');
    } catch (err: any) {
      setError(err.message || 'メールの送信に失敗しました');
    } finally {
      setLoading(false);
    }
  };

  const handleForgotReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (password !== password2) {
      setError('新しいパスワードが一致しません。');
      return;
    }
    setLoading(true);
    try {
      const msg = await resetPasswordWithEmailCode(forgotEmail, forgotCode, password);
      setForgotMsg(msg);
      setForgotStep('done');
      setPassword('');
      setPassword2('');
      setForgotCode('');
    } catch (err: any) {
      setError(err.message || 'パスワードの再設定に失敗しました');
    } finally {
      setLoading(false);
    }
  };

  const handleRecoveryRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setReqDoneMsg('');
    setLoading(true);
    try {
      const msg = await submitRecoveryRequest(username, reqContact, reqNote);
      setReqDoneMsg(msg);
      setReqContact('');
      setReqNote('');
    } catch (err: any) {
      setError(err.message || '申請の送信に失敗しました');
    } finally {
      setLoading(false);
    }
  };

  const copyRecoveryCode = async () => {
    if (!issuedRecoveryCode) return;
    try {
      await navigator.clipboard.writeText(issuedRecoveryCode);
      setCopiedCode(true);
    } catch {
      setCopiedCode(false);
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
        {pendingUser && issuedRecoveryCode ? (
          <div>
            <h1 className="auth-title">アカウントを作成しました</h1>
            <p className="auth-sub">パスワードを忘れたときの復旧用「リカバリコード」です。再表示できないため、必ず控えてください。</p>
            <div style={{ padding: '14px', borderRadius: 10, background: 'var(--surface-1)', border: '1.5px solid var(--border-strong)', marginBottom: 14, textAlign: 'center' }}>
              <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginBottom: 6 }}>リカバリコード（1回限り表示）</div>
              <div style={{ fontFamily: 'monospace', fontSize: 16, fontWeight: 700, letterSpacing: '0.04em', wordBreak: 'break-all' }}>
                {issuedRecoveryCode}
              </div>
            </div>
            <button type="button" className="btn-outline" style={{ width: '100%', marginBottom: 10 }} onClick={() => void copyRecoveryCode()}>
              {copiedCode ? '✓ コピーしました' : 'リカバリコードをコピー'}
            </button>
            <button type="button" className="btn-primary" onClick={() => onSuccess(pendingUser)}>
              控えました・チャットを始める
            </button>
          </div>
        ) : (
        <>
        <h1 className="auth-title">
          {mode === 'login' ? 'おかえりなさい' : mode === 'register' ? 'あなたの毎日に、AIを。' : 'ID・パスワードをお忘れですか？'}
        </h1>
        <p className="auth-sub">
          {mode === 'login'
            ? 'ログインして、会話の続きをはじめましょう。'
            : mode === 'register'
            ? 'アカウントを作成して、会話をはじめましょう。'
            : '登録メールアドレス宛にユーザー名（ID）と再設定コードを送信します。'}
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

            <div style={{ textAlign: 'center', margin: '12px 0 6px', fontSize: 12.5, color: 'var(--ink-secondary)' }}>
              <button
                type="button"
                className="link-btn"
                onClick={() => {
                  setMode('reset');
                  setResetTab('email');
                  setForgotStep('send');
                  setForgotMsg('');
                  setError('');
                  setIssuedRecoveryCode('');
                  setResetDoneMsg('');
                }}
              >
                ID・パスワードをお忘れですか？
              </button>
            </div>

            <div style={{ textAlign: 'center', margin: '6px 0 10px', fontSize: 12.5, color: 'var(--ink-secondary)' }}>
              アカウントをお持ちでない方{' '}
              <button type="button" className="link-btn" onClick={() => setMode('register')}>
                新規登録
              </button>
            </div>
          </>
        ) : mode === 'register' ? (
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
        ) : (
          <div>
            {resetDoneMsg && issuedRecoveryCode ? (
              <div>
                <div style={{ padding: '10px 12px', borderRadius: 10, background: 'var(--primary-container)', fontSize: 13, marginBottom: 12 }}>
                  {resetDoneMsg}
                </div>
                <div style={{ padding: '14px', borderRadius: 10, background: 'var(--surface-1)', border: '1.5px solid var(--border-strong)', marginBottom: 12, textAlign: 'center' }}>
                  <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginBottom: 6 }}>新しいリカバリコード（古いコードは無効になりました）</div>
                  <div style={{ fontFamily: 'monospace', fontSize: 15.5, fontWeight: 700, letterSpacing: '0.04em', wordBreak: 'break-all' }}>
                    {issuedRecoveryCode}
                  </div>
                </div>
                <button type="button" className="btn-outline" style={{ width: '100%', marginBottom: 10 }} onClick={() => void copyRecoveryCode()}>
                  {copiedCode ? '✓ コピーしました' : '新しいコードをコピー'}
                </button>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => {
                    setMode('login');
                    setIssuedRecoveryCode('');
                    setResetDoneMsg('');
                    setError('');
                  }}
                >
                  ログイン画面へ戻る
                </button>
              </div>
            ) : (
              <div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 6, marginBottom: 14 }}>
                  <button
                    type="button"
                    className={resetTab === 'email' ? 'btn-primary' : 'btn-outline'}
                    style={{ height: 34, fontSize: 11.5, padding: '0 6px' }}
                    onClick={() => { setResetTab('email'); setError(''); setReqDoneMsg(''); }}
                  >
                    メールで確認
                  </button>
                  <button
                    type="button"
                    className={resetTab === 'code' ? 'btn-primary' : 'btn-outline'}
                    style={{ height: 34, fontSize: 11.5, padding: '0 6px' }}
                    onClick={() => { setResetTab('code'); setError(''); setReqDoneMsg(''); }}
                  >
                    リカバリコード
                  </button>
                  <button
                    type="button"
                    className={resetTab === 'request' ? 'btn-primary' : 'btn-outline'}
                    style={{ height: 34, fontSize: 11.5, padding: '0 6px' }}
                    onClick={() => { setResetTab('request'); setError(''); setReqDoneMsg(''); }}
                  >
                    運営へ申請
                  </button>
                </div>

                {resetTab === 'email' ? (
                  forgotStep === 'done' ? (
                    <div>
                      <div style={{ padding: '12px 14px', borderRadius: 10, background: 'var(--primary-container)', fontSize: 13, lineHeight: 1.6, marginBottom: 12 }}>
                        {forgotMsg}
                      </div>
                      <button
                        type="button"
                        className="btn-primary"
                        onClick={() => {
                          setMode('login');
                          setForgotStep('send');
                          setForgotMsg('');
                          setError('');
                        }}
                      >
                        ログイン画面へ戻る
                      </button>
                    </div>
                  ) : forgotStep === 'verify' ? (
                    <form onSubmit={handleForgotReset}>
                      {forgotMsg && (
                        <div style={{ padding: '10px 12px', borderRadius: 10, background: 'var(--primary-container)', fontSize: 12.5, lineHeight: 1.6, marginBottom: 12 }}>
                          {forgotMsg}
                        </div>
                      )}
                      <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginBottom: 10, lineHeight: 1.5 }}>
                        メール内にユーザー名（ID）が記載されています。IDだけ忘れた場合はこのままログイン画面へ戻れます。パスワードも変更する場合は6桁コードを入力してください。
                      </div>
                      <label className="field-label">メールに届いた6桁コード</label>
                      <input
                        className="field-input"
                        value={forgotCode}
                        onChange={(e) => setForgotCode(e.target.value)}
                        placeholder="123456"
                        maxLength={6}
                        required
                      />
                      <label className="field-label">新しいパスワード</label>
                      <input className="field-input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="6文字以上で入力" required />
                      <label className="field-label">新しいパスワード（確認）</label>
                      <input className="field-input" type="password" value={password2} onChange={(e) => setPassword2(e.target.value)} placeholder="もう一度入力" required />
                      <button type="submit" className="btn-primary" disabled={loading}>
                        {loading ? '再設定中...' : 'パスワードを再設定する'}
                      </button>
                      <div style={{ textAlign: 'center', marginTop: 10, fontSize: 12 }}>
                        <button type="button" className="link-btn" onClick={() => { setForgotStep('send'); setError(''); }}>
                          別のメールアドレスでやり直す
                        </button>
                      </div>
                    </form>
                  ) : (
                    <form onSubmit={handleForgotSend}>
                      <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginBottom: 10, lineHeight: 1.6 }}>
                        設定画面で登録したメールアドレスを入力してください。ユーザー名（ID）と再設定用の6桁コードを送信します。
                      </div>
                      <label className="field-label">登録メールアドレス</label>
                      <input
                        className="field-input"
                        type="email"
                        value={forgotEmail}
                        onChange={(e) => setForgotEmail(e.target.value)}
                        placeholder="example@mail.com"
                        required
                      />
                      <button type="submit" className="btn-primary" disabled={loading}>
                        {loading ? '送信中...' : 'IDと6桁コードを送信'}
                      </button>
                    </form>
                  )
                ) : resetTab === 'code' ? (
                  <form onSubmit={handleResetPassword}>
                    <label className="field-label">ユーザー名</label>
                    <input className="field-input" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="登録したユーザー名" required />
                    <label className="field-label">リカバリコード</label>
                    <input
                      className="field-input"
                      value={recoveryCodeInput}
                      onChange={(e) => setRecoveryCodeInput(e.target.value)}
                      placeholder="YMQ-XXXXX-XXXXX-XXXXX-XXXXX"
                      required
                    />
                    <label className="field-label">新しいパスワード</label>
                    <input className="field-input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="6文字以上で入力" required />
                    <label className="field-label">新しいパスワード（確認）</label>
                    <input className="field-input" type="password" value={password2} onChange={(e) => setPassword2(e.target.value)} placeholder="もう一度入力" required />
                    <button type="submit" className="btn-primary" disabled={loading}>
                      {loading ? '再設定中...' : 'パスワードを再設定する'}
                    </button>
                  </form>
                ) : (
                  <div>
                    {reqDoneMsg ? (
                      <div style={{ padding: '12px 14px', borderRadius: 10, background: 'var(--primary-container)', fontSize: 13, lineHeight: 1.6, marginBottom: 12 }}>
                        {reqDoneMsg}
                      </div>
                    ) : (
                      <form onSubmit={handleRecoveryRequest}>
                        <div style={{ fontSize: 12, lineHeight: 1.6, color: 'var(--ink-secondary)', marginBottom: 10 }}>
                          リカバリコードを控えていない場合は、運営者へ復旧申請を送ることができます（本人確認ができない場合は新しいアカウントの作成をご利用ください）。
                        </div>
                        <label className="field-label">ユーザー名</label>
                        <input className="field-input" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="登録したユーザー名" required />
                        <label className="field-label">返信先の連絡先（メール・SNS ID等）</label>
                        <input className="field-input" value={reqContact} onChange={(e) => setReqContact(e.target.value)} placeholder="例: example@mail.com" maxLength={120} required />
                        <label className="field-label">本人確認の手がかり（10文字以上）</label>
                        <textarea
                          className="field-input"
                          style={{ minHeight: 74, padding: 10 }}
                          value={reqNote}
                          onChange={(e) => setReqNote(e.target.value)}
                          placeholder="登録時期・表示名・よく相談していた内容など、本人とわかる情報"
                          minLength={10}
                          maxLength={1000}
                          required
                        />
                        <button type="submit" className="btn-primary" disabled={loading}>
                          {loading ? '送信中...' : '運営者へ復旧を申請する'}
                        </button>
                      </form>
                    )}
                  </div>
                )}

                <div style={{ textAlign: 'center', margin: '14px 0 10px', fontSize: 12.5, color: 'var(--ink-secondary)' }}>
                  <button type="button" className="link-btn" onClick={() => { setMode('login'); setError(''); setReqDoneMsg(''); }}>
                    ログイン画面へ戻る
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        <button type="button" className="btn-outline" style={{ width: '100%', height: 42, fontSize: 13 }} onClick={handleGuest} disabled={loading}>
          ログインせずに使う（チャット3回まで・ファイル送信不可）
        </button>
        </>
        )}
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