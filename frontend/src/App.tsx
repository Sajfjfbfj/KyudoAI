import React, { useEffect, useMemo, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ArrowUp,
  Bell,
  ChevronDown,
  Copy,
  HelpCircle,
  LogOut,
  MoreHorizontal,
  PanelLeft,
  Paperclip,
  Pin,
  Plus,
  RefreshCw,
  Search,
  Settings,
  Sparkles,
  Trash2,
  Volume2,
} from 'lucide-react';
import {
  backendUrl,
  deleteSession,
  fetchHealth,
  fetchSessionMessages,
  fetchSessions,
  fetchSettings,
  renameSession,
  streamAnalyzeMedia,
  streamChat,
  togglePin,
  updateCustomInstructions,
  updateMemory,
  verifyToken,
} from './api';
import { AuthView } from './components/AuthView';
import { SettingsView } from './components/SettingsView';
import { VizPanel } from './components/VizPanel';
import { analyzeMediaInBrowser } from './poseAnalyzer';
import { OnboardingTour } from './components/OnboardingTour';
import {
  ANNOUNCEMENTS,
  enableDeviceNotifications,
  getNotificationPermission,
  getUnreadCount,
  isDeviceNotifyEnabled,
  isNotificationSupported,
  markAllAnnouncementsRead,
  notifyLatestAnnouncementIfNeeded,
  setDeviceNotifyEnabled,
} from './announcements';
import { AuthUser, CharacterInfo, ChatMessage, SessionSummary, UserSettings } from './types';

const TOKEN_KEY = 'yumiqa_spa_token';
const SAVED_TOKEN_KEY = 'yumiqa_spa_saved_token';
const SAVED_USER_KEY = 'yumiqa_spa_saved_user';
const TOUR_DONE_PREFIX = 'yumiqa_onboarding_done_v1_';

const QUICK_CHIPS = [
  { label: '💡 早気の改善', prompt: '早気（会が保てずすぐに離れてしまう）の根本的な原因と、道場で試せる改善ドリルを教えてください。' },
  { label: '🏹 手の内・角見', prompt: '手の内（左手）の卵を包む柔らかさと、角見の的への正しい押し込み方について教えてください。' },
  { label: '📐 三重十文字', prompt: '三重十文字（足底・腰・肩）と五重十文字のアライメントの整え方とチェックポイントを解説してください。' },
  { label: '🧘 伸び合いと呼吸', prompt: '会における息合い（丹田への沈め方）と、左右均等に伸び合って自然に離れるコツを教えてください。' },
  { label: '✨ 射形動画の確認', prompt: '自分の射形動画や写真から、離れや引き分けの癖を診断してもらいたいのですが、どこに注目すれば良いですか？' },
];

export function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [booting, setBooting] = useState(true);
  const [view, setView] = useState<'chat' | 'settings'>('chat');
  const [themeChoice, setThemeChoice] = useState<string>('自動');
  const [fontSizeChoice, setFontSizeChoice] = useState<string>('標準 (16px)');
  const [personalizeOpen, setPersonalizeOpen] = useState(false);
  const [pzMemory, setPzMemory] = useState<string[]>([]);
  const [pzNewMemory, setPzNewMemory] = useState('');
  const [pzProfile, setPzProfile] = useState('');
  const [pzPref, setPzPref] = useState('');
  const [pzSaving, setPzSaving] = useState(false);
  const [pzNotice, setPzNotice] = useState('');
  const [installPrompt, setInstallPrompt] = useState<any>(null);
  const [installDismissed, setInstallDismissed] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [announcementsOpen, setAnnouncementsOpen] = useState(false);
  const [unreadAnnouncements, setUnreadAnnouncements] = useState(() => getUnreadCount());
  const [notifyEnabled, setNotifyEnabled] = useState(() => isDeviceNotifyEnabled());
  const [notifyPerm, setNotifyPerm] = useState(() => getNotificationPermission());

  useEffect(() => {
    void notifyLatestAnnouncementIfNeeded();
  }, []);

  const openAnnouncementsModal = () => {
    markAllAnnouncementsRead();
    setUnreadAnnouncements(0);
    setNotifyPerm(getNotificationPermission());
    setNotifyEnabled(isDeviceNotifyEnabled());
    setAnnouncementsOpen(true);
  };

  const handleToggleDeviceNotify = async () => {
    if (!isNotificationSupported()) return;
    if (notifyPerm !== 'granted') {
      const res = await enableDeviceNotifications();
      setNotifyPerm(res);
      setNotifyEnabled(res === 'granted');
      return;
    }
    const next = !notifyEnabled;
    setDeviceNotifyEnabled(next);
    setNotifyEnabled(next);
  };

  const handleInstallApp = async () => {
    if (!installPrompt) return;
    setHelpOpen(false);
    installPrompt.prompt();
    await installPrompt.userChoice?.catch(() => {});
    setInstallPrompt(null);
  };
  const [characters, setCharacters] = useState<CharacterInfo[]>([]);
  const [selectedChar, setSelectedChar] = useState('師範（無幻先生）');

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [pins, setPins] = useState<string[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [currentSessionId, setCurrentSessionId] = useState(() => `session_${Math.floor(Date.now() / 1000)}`);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [liveKaiFrames, setLiveKaiFrames] = useState<{
    sessionId: string;
    assistantIndex: number;
    frames: {
      index: number;
      startTSec?: number;
      endTSec?: number;
      releaseTSec?: number;
      base64: string;
      tSec?: number;
    }[];
  } | null>(null);

  const [inputText, setInputText] = useState('');
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);
  const [attachmentNotice, setAttachmentNotice] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);

  const [topCharOpen, setTopCharOpen] = useState(false);
  const [bottomCharOpen, setBottomCharOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [sessionMenuId, setSessionMenuId] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  // テーマ適用
  useEffect(() => {
    const apply = () => {
      let resolved: 'light' | 'dark' = 'light';
      if (themeChoice === 'ダーク') resolved = 'dark';
      else if (themeChoice === 'ライト') resolved = 'light';
      else resolved = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
      document.documentElement.setAttribute('data-theme', resolved);
    };
    apply();
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, [themeChoice]);

  // 文字サイズ適用
  useEffect(() => {
    const match = String(fontSizeChoice || '').match(/(\d+)\s*px/i);
    const px = match ? `${match[1]}px` : '16px';
    document.documentElement.style.setProperty('--chat-font-size', px);
  }, [fontSizeChoice]);

  // PWAインストールプロンプト捕捉
  useEffect(() => {
    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e);
    };
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    return () => window.removeEventListener('beforeinstallprompt', onBeforeInstall);
  }, []);

  // ポップオーバーメニューの外側タップで閉じる
  useEffect(() => {
    if (!topCharOpen && !bottomCharOpen && !accountOpen && !helpOpen && sessionMenuId === null) return;
    const onPointerDown = (e: PointerEvent) => {
      const target = e.target as HTMLElement | null;
      if (target?.closest('[data-popover-root]')) return;
      setTopCharOpen(false);
      setBottomCharOpen(false);
      setAccountOpen(false);
      setHelpOpen(false);
      setSessionMenuId(null);
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [topCharOpen, bottomCharOpen, accountOpen, helpOpen, sessionMenuId]);

  // 初期ブート（キャラクター取得＋既存トークン復元）
  useEffect(() => {
    fetchHealth()
      .then((res) => {
        if (res.characters?.length) {
          setCharacters(res.characters);
          setSelectedChar(res.characters[0].name);
        }
      })
      .catch(() => {});

    const tok = localStorage.getItem(TOKEN_KEY);
    if (!tok) {
      setBooting(false);
      return;
    }
    verifyToken(tok)
      .then((u) => {
        const authUser: AuthUser = { ...u, token: tok };
        setUser(authUser);
        setThemeChoice(u.settings?.ui_theme || '自動');
        setFontSizeChoice(u.settings?.font_size || '標準 (16px)');
      })
      .catch(() => {
        localStorage.removeItem(TOKEN_KEY);
      })
      .finally(() => setBooting(false));
  }, []);

  // ログイン後にセッション一覧を取得＆初回ログイン時のみ機能ガイドを表示
  useEffect(() => {
    if (!user) return;
    fetchSessions(user.token)
      .then((res) => {
        setSessions(res.sessions || []);
        setPins(res.pins || []);
      })
      .catch(() => {});

    const tourKey = `${TOUR_DONE_PREFIX}${user.username || 'user'}`;
    if (!localStorage.getItem(tourKey)) {
      if (window.innerWidth <= 768) {
        setSidebarOpen(false);
      }
      setTourOpen(true);
    }
  }, [user]);

  const finishTour = () => {
    if (user) {
      localStorage.setItem(`${TOUR_DONE_PREFIX}${user.username || 'user'}`, '1');
    }
    setTourOpen(false);
  };

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isStreaming]);

  const handleAuthSuccess = (u: AuthUser) => {
    localStorage.setItem(TOKEN_KEY, u.token);
    if (!u.is_guest) {
      localStorage.setItem(SAVED_TOKEN_KEY, u.token);
      localStorage.setItem(SAVED_USER_KEY, u.display_name || u.username);
    }
    setThemeChoice(u.settings?.ui_theme || '自動');
    setFontSizeChoice(u.settings?.font_size || '標準 (16px)');
    setUser(u);
    setView('chat');
    setMessages([]);
    setCurrentSessionId(`session_${Math.floor(Date.now() / 1000)}`);
  };

  const handleOneTap = async () => {
    const savedTok = localStorage.getItem(SAVED_TOKEN_KEY);
    if (!savedTok) return;
    try {
      const u = await verifyToken(savedTok);
      handleAuthSuccess({ ...u, token: savedTok });
    } catch {
      localStorage.removeItem(SAVED_TOKEN_KEY);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem(TOKEN_KEY);
    setUser(null);
    setMessages([]);
    setSessions([]);
    setAccountOpen(false);
    setView('chat');
  };

  const openSession = async (sid: string) => {
    if (!user) return;
    setCurrentSessionId(sid);
    setView('chat');
    const msgs = await fetchSessionMessages(user.token, sid);
    setMessages(msgs);
  };

  const startNewChat = () => {
    setCurrentSessionId(`session_${Math.floor(Date.now() / 1000)}`);
    setMessages([]);
    setView('chat');
  };

  const sendMessage = async (overrideText?: string, isRegen = false) => {
    if (!user || isStreaming) return;
    const text = (overrideText ?? inputText).trim();
    if (!text && pendingFiles.length === 0) return;

    const filesToSend = pendingFiles;
    if (!overrideText) setInputText('');
    setPendingFiles([]);
    setAttachmentNotice('');
    setIsStreaming(true);

    if (filesToSend.length) {
      const userMsg: ChatMessage = {
        role: 'user',
        content: text || '射形動画・写真を分析してください。',
        file_name: filesToSend.map((file) => file.name).join(' / '),
        file_size: filesToSend.map((file) => `${(file.size / (1024 * 1024)).toFixed(1)} MB`).join(' / '),
      };
      setLiveKaiFrames(null);
      const assistantIndex = messages.length + 1;
      setMessages((prev) => [...prev, userMsg, { role: 'assistant', char: selectedChar, content: '' }]);
      try {
        const clientBio = await analyzeMediaInBrowser(filesToSend);
        await streamAnalyzeMedia(
          user.token,
          currentSessionId,
          selectedChar,
          text,
          filesToSend,
          (tok) => {
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === 'assistant') {
                copy[copy.length - 1] = { ...last, content: last.content + tok };
              }
              return copy;
            });
          },
          (viz) => {
            if (viz.kai_frames?.length) {
              setLiveKaiFrames({
                sessionId: currentSessionId,
                assistantIndex,
                frames: viz.kai_frames.map((frame) => ({
                  index: frame.index,
                  startTSec: frame.start_t_sec,
                  endTSec: frame.end_t_sec,
                  releaseTSec: frame.release_t_sec,
                  base64: frame.base64,
                  tSec: frame.representative_t_sec,
                })),
              });
            } else if (viz.kai_frame_b64) {
              setLiveKaiFrames({
                sessionId: currentSessionId,
                assistantIndex,
                frames: [{ index: 1, base64: viz.kai_frame_b64, tSec: viz.kai_frame_t_sec }],
              });
            }
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === 'assistant') {
                copy[copy.length - 1] = { ...last, muscle_data: viz.muscle_data, posture_data: viz.posture_data };
              }
              return copy;
            });
          },
          (done) => {
            if (done.session) {
              setSessions((prev) => [done.session!, ...prev.filter((s) => s.id !== done.session!.id)]);
            }
          },
          clientBio,
        );
      } catch (err: any) {
        setMessages((prev) => {
          const copy = [...prev];
          copy[copy.length - 1] = { role: 'assistant', char: selectedChar, content: `⚠️ ${err.message}` };
          return copy;
        });
      } finally {
        setIsStreaming(false);
      }
      return;
    }

    if (!isRegen) {
      setMessages((prev) => [...prev, { role: 'user', content: text }, { role: 'assistant', char: selectedChar, content: '' }]);
    } else {
      setMessages((prev) => [...prev.slice(0, -1), { role: 'assistant', char: selectedChar, content: '' }]);
    }

    try {
      await streamChat(
        user.token,
        currentSessionId,
        text,
        selectedChar,
        isRegen,
        (tok) => {
          setMessages((prev) => {
            const copy = [...prev];
            const last = copy[copy.length - 1];
            if (last && last.role === 'assistant') {
              copy[copy.length - 1] = { ...last, content: last.content + tok };
            }
            return copy;
          });
        },
        (done) => {
          if (done.session) {
            setSessions((prev) => [done.session!, ...prev.filter((s) => s.id !== done.session!.id)]);
          }
          if (done.memory_items?.length) {
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === 'assistant') {
                copy[copy.length - 1] = { ...last, memory_items: done.memory_items };
              }
              return copy;
            });
          }
        },
      );
    } catch (err: any) {
      setMessages((prev) => {
        const copy = [...prev];
        copy[copy.length - 1] = { role: 'assistant', char: selectedChar, content: `⚠️ ${err.message}` };
        return copy;
      });
    } finally {
      setIsStreaming(false);
    }
  };

  const openPersonalizeModal = async () => {
    if (!user) return;
    setPzNotice('');
    setPersonalizeOpen(true);
    try {
      const res = await fetchSettings(user.token);
      setPzMemory(res.memory || []);
      setPzProfile(res.custom_instructions?.profile || '');
      setPzPref(res.custom_instructions?.response_pref || '');
    } catch {
      // ignore
    }
  };

  const savePersonalizeFromChat = async () => {
    if (!user) return;
    setPzSaving(true);
    try {
      const nextMemory = pzNewMemory.trim() ? [...pzMemory, pzNewMemory.trim()] : pzMemory;
      if (pzNewMemory.trim()) {
        setPzMemory(nextMemory);
        setPzNewMemory('');
      }
      await updateMemory(user.token, nextMemory);
      await updateCustomInstructions(user.token, pzProfile, pzPref);
      setPzNotice('パーソナライズを保存しました');
      setTimeout(() => setPersonalizeOpen(false), 600);
    } finally {
      setPzSaving(false);
    }
  };

  const filteredSessions = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return q ? sessions.filter((s) => s.title.toLowerCase().includes(q)) : sessions;
  }, [sessions, searchQuery]);

  const charMeta = characters.find((c) => c.name === selectedChar) || characters[0];
  const shortChar = selectedChar.split('（')[0];

  if (booting) {
    return <div style={{ height: '100dvh', background: 'var(--canvas)' }} />;
  }

  if (!user) {
    return (
      <AuthView
        theme={themeChoice}
        onThemeChange={setThemeChoice}
        onSuccess={handleAuthSuccess}
        savedUser={localStorage.getItem(SAVED_USER_KEY)}
        onOneTap={localStorage.getItem(SAVED_TOKEN_KEY) ? handleOneTap : undefined}
      />
    );
  }

  if (view === 'settings') {
    return (
      <SettingsView
        user={user}
        onBack={() => setView('chat')}
        onLogout={handleLogout}
        onSettingsUpdated={(s: UserSettings) => {
          setThemeChoice(s.ui_theme || '自動');
          setFontSizeChoice(s.font_size || '標準 (16px)');
          setUser({ ...user, settings: s });
        }}
        onAllSessionsCleared={() => {
          setSessions([]);
          startNewChat();
        }}
      />
    );
  }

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

        <button type="button" className="sb-new-btn" onClick={startNewChat}>
          <Plus size={16} />
          <span>新しい相談</span>
        </button>

        <div className="sb-search">
          <Search size={14} color="var(--ink-muted)" />
          <input value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} placeholder="過去の相談を検索..." />
        </div>

        <div className="sb-scroll">
          {pins.length > 0 && (
            <>
              <div className="sb-group-label">ピン留め</div>
              {sessions
                .filter((s) => pins.includes(s.id))
                .map((s) => (
                  <div key={`pin-${s.id}`} className={`sb-item ${s.id === currentSessionId ? 'active' : ''}`}>
                    <span className="sb-item-title" onClick={() => openSession(s.id)}>📌 {s.title}</span>
                  </div>
                ))}
            </>
          )}

          <div className="sb-group-label">最近のチャット</div>
          {filteredSessions.map((s) => (
            <div key={s.id} className={`sb-item ${s.id === currentSessionId ? 'active' : ''}`} data-popover-root>
              <span className="sb-item-title" onClick={() => openSession(s.id)}>{s.title}</span>
              <button
                type="button"
                className="icon-btn"
                style={{ width: 26, height: 26 }}
                onClick={() => setSessionMenuId(sessionMenuId === s.id ? null : s.id)}
              >
                <MoreHorizontal size={14} />
              </button>
              {sessionMenuId === s.id && (
                <div className="popover-menu" style={{ right: 0, top: 34, minWidth: 160 }}>
                  <button
                    type="button"
                    className="menu-item"
                    onClick={async () => {
                      const nextPins = await togglePin(user.token, s.id, s.title);
                      setPins(nextPins);
                      setSessionMenuId(null);
                    }}
                  >
                    <Pin size={14} /> {pins.includes(s.id) ? 'ピン留めを外す' : 'ピン留めする'}
                  </button>
                  <button
                    type="button"
                    className="menu-item"
                    onClick={async () => {
                      const nextTitle = prompt('新しいタイトル', s.title);
                      if (nextTitle && nextTitle.trim()) {
                        await renameSession(user.token, s.id, nextTitle.trim());
                        setSessions((prev) => prev.map((x) => (x.id === s.id ? { ...x, title: nextTitle.trim() } : x)));
                      }
                      setSessionMenuId(null);
                    }}
                  >
                    タイトル変更
                  </button>
                  <button
                    type="button"
                    className="menu-item danger"
                    onClick={async () => {
                      await deleteSession(user.token, s.id);
                      setSessions((prev) => prev.filter((x) => x.id !== s.id));
                      if (s.id === currentSessionId) startNewChat();
                      setSessionMenuId(null);
                    }}
                  >
                    <Trash2 size={14} /> 削除
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>

        <div className="sb-footer" data-popover-root>
          {accountOpen && (
            <div className="popover-menu" style={{ bottom: 54, left: 0, width: '100%' }}>
              <button type="button" className="menu-item" onClick={() => { setView('settings'); setAccountOpen(false); }}>
                <Settings size={15} /> 設定
              </button>
              <button type="button" className="menu-item danger" onClick={handleLogout}>
                <LogOut size={15} /> ログアウト
              </button>
            </div>
          )}
          <button type="button" className="sb-account-btn" onClick={() => setAccountOpen(!accountOpen)}>
            <div className="sb-avatar">{(user.display_name || 'U').slice(0, 1).toUpperCase()}</div>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 13.5, fontWeight: 500 }}>{user.display_name}</div>
              <div style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{user.is_guest ? 'ゲスト' : 'ログイン中'}</div>
            </div>
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            {!sidebarOpen && (
              <button type="button" className="icon-btn" data-tour="menu-btn" onClick={() => setSidebarOpen(true)} title="メニューを開く">
                <PanelLeft size={16} />
              </button>
            )}
            <div className="model-pill" data-popover-root>
              <button type="button" className="model-pill-btn" onClick={() => setTopCharOpen(!topCharOpen)}>
                <span>YUMIQA · {shortChar}</span>
                <ChevronDown size={14} color="var(--ink-muted)" />
              </button>
              {topCharOpen && (
                <div className="popover-menu" style={{ top: 40, left: 0, width: 290 }}>
                  {characters.map((c) => (
                    <button
                      key={c.name}
                      type="button"
                      className="menu-item"
                      style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 2 }}
                      onClick={() => {
                        setSelectedChar(c.name);
                        setTopCharOpen(false);
                      }}
                    >
                      <span style={{ fontWeight: c.name === selectedChar ? 600 : 500 }}>
                        {c.name === selectedChar ? '✓ ' : ''}{c.icon} {c.name}
                      </span>
                      <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>{c.desc}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 6, position: 'relative' }} data-popover-root>
            <button
              type="button"
              className="icon-btn"
              style={{ position: 'relative' }}
              onClick={openAnnouncementsModal}
              title="お知らせ・更新情報"
              aria-label="お知らせ・更新情報"
            >
              <Bell size={17} />
              {unreadAnnouncements > 0 && (
                <span
                  style={{
                    position: 'absolute',
                    top: 3,
                    right: 3,
                    minWidth: 14,
                    height: 14,
                    padding: '0 3px',
                    borderRadius: 999,
                    background: 'var(--accent-red)',
                    color: '#fff',
                    fontSize: 10,
                    fontWeight: 700,
                    lineHeight: '14px',
                    textAlign: 'center',
                  }}
                >
                  {unreadAnnouncements}
                </span>
              )}
            </button>
            <button type="button" className="icon-btn" onClick={() => setHelpOpen(!helpOpen)} title="ヘルプ">
              <HelpCircle size={17} />
            </button>
            {helpOpen && (
              <div className="popover-menu" style={{ top: 38, right: 0, minWidth: 190 }}>
                {installPrompt && (
                  <button
                    type="button"
                    className="menu-item"
                    onClick={() => void handleInstallApp()}
                  >
                    📲 ホーム画面に追加
                  </button>
                )}
                <button type="button" className="menu-item" onClick={() => { setHelpOpen(false); openAnnouncementsModal(); }}>🔔 お知らせ・更新情報</button>
                <button type="button" className="menu-item" onClick={() => { setHelpOpen(false); void openPersonalizeModal(); }}>パーソナライズ</button>
                <button type="button" className="menu-item" onClick={() => { setHelpOpen(false); if (window.innerWidth <= 768) setSidebarOpen(false); setTourOpen(true); }}>📖 使い方ガイド</button>
                <button type="button" className="menu-item" onClick={() => { setView('settings'); setHelpOpen(false); }}>設定を開く</button>
              </div>
            )}
          </div>
        </header>

        {installPrompt && !installDismissed && (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
              padding: '8px 14px',
              background: 'var(--bg-subtle, rgba(16, 29, 53, 0.08))',
              borderBottom: '1px solid var(--border-subtle, rgba(128, 128, 128, 0.2))',
              fontSize: 13,
            }}
          >
            <span>📲 ホーム画面に追加してWebアプリとして使えます</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
              <button
                type="button"
                className="btn-primary"
                style={{ padding: '4px 10px', fontSize: 12, height: 'auto' }}
                onClick={() => void handleInstallApp()}
              >
                追加
              </button>
              <button
                type="button"
                className="icon-btn"
                aria-label="閉じる"
                onClick={() => setInstallDismissed(true)}
                style={{ width: 24, height: 24, fontSize: 14 }}
              >
                ×
              </button>
            </div>
          </div>
        )}

        <div className="chat-scroll" ref={scrollRef}>
          {messages.length === 0 ? (
            <div className="welcome-center">
              <h1 className="welcome-title">本日の稽古で気になる点はありますか？</h1>
              <p className="welcome-sub">射法八節の疑問も、動画の射形分析も。気軽に話しかけてください。</p>
              <div className="chip-row">
                {QUICK_CHIPS.map((c) => (
                  <button key={c.label} type="button" className="chip-btn" onClick={() => sendMessage(c.prompt)}>
                    {c.label}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="messages-wrap">
              {messages.map((m, idx) =>
                m.role === 'user' ? (
                  <div key={idx} className="msg-user">
                    {m.file_name && (
                      <div style={{ fontSize: 12.5, color: 'var(--ink-secondary)', marginBottom: 6 }}>
                        🎬 {m.file_name} ({m.file_size}) — 🛡️ 解析後に完全抹消
                      </div>
                    )}
                    {m.content}
                  </div>
                ) : (
                  <div key={idx} className="msg-assistant">
                    <img
                      className="msg-avatar"
                      src={backendUrl(`/assets/${characters.find((c) => c.name === m.char)?.avatar_file || charMeta?.avatar_file || 'avatar_master.jpg'}`)}
                      alt=""
                    />
                    <div className="msg-body">
                      <VizPanel
                        token={user.token}
                        muscleData={m.muscle_data}
                        postureData={m.posture_data}
                        kaiFrames={
                          liveKaiFrames?.sessionId === currentSessionId
                            && liveKaiFrames.assistantIndex === idx
                            ? liveKaiFrames.frames
                            : undefined
                        }
                        isLatest={idx === messages.length - 1}
                      />
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content || (isStreaming ? '考えています…' : '')}</ReactMarkdown>
                      {m.memory_items && m.memory_items.length > 0 && (
                        <div style={{ marginTop: 8, padding: '6px 10px', borderRadius: 8, background: 'var(--primary-container)', fontSize: 12, color: 'var(--ink-secondary)' }}>
                          🧠 パーソナライズに記録しました: {m.memory_items.join(' / ')}
                        </div>
                      )}
                      {!isStreaming && m.content && (
                        <div className="msg-actions">
                          <button type="button" className="icon-btn" title="コピー" onClick={() => navigator.clipboard.writeText(m.content)}>
                            <Copy size={14} />
                          </button>
                          <button
                            type="button"
                            className="icon-btn"
                            title="読み上げ"
                            onClick={() => {
                              window.speechSynthesis.cancel();
                              const utt = new SpeechSynthesisUtterance(m.content);
                              utt.lang = 'ja-JP';
                              window.speechSynthesis.speak(utt);
                            }}
                          >
                            <Volume2 size={14} />
                          </button>
                          {idx === messages.length - 1 && (
                            <button
                              type="button"
                              className="icon-btn"
                              title="再生成"
                              onClick={() => {
                                const lastUser = [...messages].reverse().find((x) => x.role === 'user');
                                if (lastUser) sendMessage(lastUser.content, true);
                              }}
                            >
                              <RefreshCw size={14} />
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                ),
              )}
            </div>
          )}
        </div>

        <div className="composer-dock">
          <div className="composer-inner">
            <div className="composer-card" data-tour="composer">
              {pendingFiles.length > 0 && (
                <>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
                    {pendingFiles.map((file, index) => (
                      <div key={`${file.name}-${index}`} style={{ display: 'inline-flex', alignItems: 'center', gap: 8, padding: '4px 10px', borderRadius: 8, background: 'var(--surface-1)', fontSize: 12 }}>
                        <span>📎 {file.name}</span>
                        <button type="button" className="icon-btn" style={{ width: 20, height: 20 }} onClick={() => setPendingFiles((prev) => prev.filter((_, fileIndex) => fileIndex !== index))}>✕</button>
                      </div>
                    ))}
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginBottom: 8 }}>
                    💡 動画解析の注意：射手の全身が<strong>正面</strong>から大きく映る撮影だと、より正確に解析しやすくなります。
                  </div>
                </>
              )}
              {attachmentNotice && (
                <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 8 }}>{attachmentNotice}</div>
              )}
              <textarea
                className="composer-textarea"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    sendMessage();
                  }
                }}
                placeholder="射形・矢所・呼吸について相談する（動画・写真も添付できます）..."
              />
              <div className="composer-toolbar">
                <div className="composer-left">
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".mp4,.mov,.avi,.webm,.jpg,.jpeg,.png"
                    style={{ display: 'none' }}
                    multiple
                    onChange={(e) => {
                      const selected = Array.from(e.target.files || []);
                      if (selected.length > 2) setAttachmentNotice('一度に添付できるファイルは2件までです。先頭の2件を選択しました。');
                      else setAttachmentNotice('');
                      if (selected.length) setPendingFiles(selected.slice(0, 2));
                      e.target.value = '';
                    }}
                  />
                  <button
                    type="button"
                    className="attach-btn"
                    data-tour="attach-btn"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={user.is_guest}
                    title={user.is_guest ? 'ファイル添付はログイン後に利用できます' : '動画・写真を最大2件添付できます'}
                  >
                    <Paperclip size={14} />
                    <span>添付</span>
                  </button>
                  <button
                    type="button"
                    className="attach-btn"
                    data-tour="personalize-btn"
                    onClick={() => void openPersonalizeModal()}
                    disabled={user.is_guest}
                    title={user.is_guest ? 'パーソナライズはログイン後に利用できます' : 'チャット画面からパーソナライズを設定'}
                  >
                    <Sparkles size={14} />
                    <span>パーソナライズ</span>
                  </button>
                </div>

                <div className="composer-right" data-popover-root>
                  <button type="button" className="persona-btn" data-tour="char-btn" onClick={() => setBottomCharOpen(!bottomCharOpen)}>
                    <span>{charMeta?.icon} {shortChar}</span>
                    <ChevronDown size={13} />
                  </button>
                  {bottomCharOpen && (
                    <div className="popover-menu" style={{ bottom: 42, right: 44, width: 260 }}>
                      {characters.map((c) => (
                        <button
                          key={c.name}
                          type="button"
                          className="menu-item"
                          onClick={() => {
                            setSelectedChar(c.name);
                            setBottomCharOpen(false);
                          }}
                        >
                          <span>{c.icon} {c.name}</span>
                        </button>
                      ))}
                    </div>
                  )}
                  <button
                    type="button"
                    className="send-btn"
                    disabled={isStreaming || (!inputText.trim() && pendingFiles.length === 0)}
                    onClick={() => sendMessage()}
                    aria-label="送信"
                  >
                    <ArrowUp size={18} />
                  </button>
                </div>
              </div>
            </div>
            <div className="composer-hint">YUMIQAの助言は稽古の参考情報です。道場の先生・師範のご指導もあわせてご確認ください。（動画解析は正面からの撮影が最も解析しやすくなります）</div>
          </div>
        </div>
      </div>

      {personalizeOpen && (
        <div className="modal-backdrop" onClick={() => setPersonalizeOpen(false)}>
          <div className="modal-card" role="dialog" aria-modal="true" aria-label="パーソナライズ設定" style={{ maxWidth: 520, width: '92%' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <h3 style={{ margin: 0, fontSize: 17 }}>✨ パーソナライズ（チャット連携）</h3>
              <button type="button" className="icon-btn" onClick={() => setPersonalizeOpen(false)} aria-label="閉じる">✕</button>
            </div>
            <p style={{ margin: '0 0 12px', fontSize: 12.5, color: 'var(--ink-secondary)' }}>
              チャットで「覚えておいて：〇〇」「今後は〇〇で答えて」と話しかけても自動保存されます。ここで直接編集もできます。
            </p>

            {pzNotice && (
              <div style={{ padding: '8px 12px', borderRadius: 8, background: 'var(--primary-container)', fontSize: 12.5, marginBottom: 10 }}>
                {pzNotice}
              </div>
            )}

            <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>射手カルテ（メモリー）</div>
            <div style={{ display: 'flex', gap: 6, marginBottom: 8 }}>
              <input
                className="field-input"
                style={{ marginBottom: 0, flex: 1 }}
                value={pzNewMemory}
                onChange={(e) => setPzNewMemory(e.target.value)}
                placeholder="例: 弓力13kg / 左利き / 早気を直したい"
              />
              <button
                type="button"
                className="btn-outline"
                onClick={() => {
                  if (!pzNewMemory.trim()) return;
                  setPzMemory((prev) => [...prev, pzNewMemory.trim()]);
                  setPzNewMemory('');
                }}
              >
                追加
              </button>
            </div>
            {pzMemory.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 12, maxHeight: 110, overflowY: 'auto' }}>
                {pzMemory.map((item, idx) => (
                  <span key={idx} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '4px 10px', borderRadius: 999, background: 'var(--surface-2)', fontSize: 12 }}>
                    {item}
                    <button
                      type="button"
                      style={{ border: 'none', background: 'transparent', cursor: 'pointer', color: 'var(--ink-muted)', padding: 0 }}
                      onClick={() => setPzMemory((prev) => prev.filter((_, i) => i !== idx))}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}

            <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>自分のプロフィール・状況</div>
            <textarea
              className="field-input"
              style={{ minHeight: 62, padding: 10, marginBottom: 10 }}
              value={pzProfile}
              onChange={(e) => setPzProfile(e.target.value)}
              placeholder="例: 弓道歴3年、参段を目指しています"
            />

            <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>AIへの回答スタイル指定</div>
            <textarea
              className="field-input"
              style={{ minHeight: 62, padding: 10, marginBottom: 14 }}
              value={pzPref}
              onChange={(e) => setPzPref(e.target.value)}
              placeholder="例: 箇条書きで簡潔に、専門用語はやさしく説明してほしい"
            />

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn-outline" onClick={() => setPersonalizeOpen(false)}>キャンセル</button>
              <button type="button" className="btn-primary" style={{ width: 'auto', padding: '0 18px' }} disabled={pzSaving} onClick={() => void savePersonalizeFromChat()}>
                {pzSaving ? '保存中…' : '保存する'}
              </button>
            </div>
          </div>
        </div>
      )}

      {announcementsOpen && (
        <div className="modal-backdrop" onClick={() => setAnnouncementsOpen(false)}>
          <div className="modal-card" role="dialog" aria-modal="true" aria-label="お知らせ・更新情報" style={{ maxWidth: 540, width: '92%' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <h3 style={{ margin: 0, fontSize: 17 }}>🔔 お知らせ・更新情報</h3>
              <button type="button" className="icon-btn" onClick={() => setAnnouncementsOpen(false)} aria-label="閉じる">✕</button>
            </div>

            <div style={{ padding: '10px 12px', borderRadius: 10, background: 'var(--surface-1)', border: '1px solid var(--border-subtle)', marginBottom: 14, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
              <div style={{ fontSize: 12.5 }}>
                <div style={{ fontWeight: 600 }}>端末の通知バーで更新を受け取る</div>
                <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)' }}>
                  {notifyPerm === 'unsupported'
                    ? 'このブラウザは通知機能に対応していません'
                    : notifyPerm === 'denied'
                    ? 'ブラウザ設定で通知がブロックされています（設定から許可できます）'
                    : notifyEnabled
                    ? 'オン：新しいお知らせがあると端末の通知バーに表示されます'
                    : 'オフ：ボタンから更新通知を受け取れるようになります'}
                </div>
              </div>
              {notifyPerm !== 'unsupported' && notifyPerm !== 'denied' && (
                <button
                  type="button"
                  className={notifyEnabled ? 'btn-outline' : 'btn-primary'}
                  style={{ width: 'auto', height: 34, padding: '0 12px', fontSize: 12 }}
                  onClick={() => void handleToggleDeviceNotify()}
                >
                  {notifyEnabled ? '通知をオフにする' : '通知をオンにする'}
                </button>
              )}
            </div>

            <div className="legal-modal-content" style={{ flex: 1, minHeight: 0, overflowY: 'auto', maxHeight: '55vh', display: 'flex', flexDirection: 'column', gap: 12 }}>
              {ANNOUNCEMENTS.map((item) => (
                <article key={item.id} style={{ padding: '12px 14px', borderRadius: 10, border: '1px solid var(--border-subtle)', background: 'var(--surface-2)' }}>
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
                    <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>{item.date}</span>
                  </div>
                  <div style={{ fontSize: 13.5, fontWeight: 600, marginBottom: 6 }}>{item.title}</div>
                  {item.body.map((line, idx) => (
                    <p key={idx} style={{ margin: '0 0 4px', fontSize: 12.5, lineHeight: 1.6, color: 'var(--ink-secondary)' }}>
                      {line}
                    </p>
                  ))}
                </article>
              ))}
            </div>
          </div>
        </div>
      )}

      <OnboardingTour open={tourOpen} onFinish={finishTour} />
    </div>
  );
}
export default App;
