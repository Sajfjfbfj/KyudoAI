export interface AnnouncementItem {
  id: string;
  date: string;
  category: '重要' | 'アップデート' | 'セキュリティ';
  title: string;
  body: string[];
}

export const ANNOUNCEMENTS: AnnouncementItem[] = [
  {
    id: '2026-12-17-account-recovery',
    date: '2026年12月17日',
    category: 'アップデート',
    title: 'ID・パスワードを忘れた場合の復旧機能（メール認証・リカバリコード）を追加しました',
    body: [
      '・設定 ＞「セキュリティと引き継ぎ」からメールアドレスを登録・認証できるようになりました。',
      '・ログイン画面の「ID・パスワードをお忘れですか？」から、登録メール宛にユーザー名（ID）と6桁の再設定コードを送信してパスワードを再設定できます。',
      '・新規登録時および設定画面で発行できる「リカバリコード」や、どちらも未登録の場合の「運営へ申請」フォームにも対応しました。',
      '・メールアドレスおよび復旧コードの取り扱いについて、利用規約・プライバシーポリシーを更新しました。',
    ],
  },
  {
    id: '2026-12-17-ui-unification-and-security',
    date: '2026年12月17日',
    category: 'アップデート',
    title: 'Streamlit 版の画面を Web 版と完全統一し、セキュリティをさらに強化しました',
    body: [
      '・Streamlit Cloud 版のすべての画面（ログイン・チャット・設定・お知らせ・使い方ガイド）を Web 版（Vercel）と同一の UI に統一しました。',
      '・静的ファイル配信のパス検証（パストラバーサル対策）および CORS 制御をさらに強化しました。',
    ],
  },
  {
    id: '2026-12-17-notifications',
    date: '2026年12月17日',
    category: 'アップデート',
    title: 'お知らせ機能と端末の通知バーへの更新通知に対応しました',
    body: [
      '・アプリ右上のベルアイコン（🔔）および設定画面の「お知らせ・更新情報」から、最新のアップデート内容をいつでも確認できるようになりました。',
      '・「端末の通知バーで更新を受け取る」をオンにすると、新しいお知らせやアプリ更新時に端末の通知バーへ通知が届きます。',
    ],
  },
  {
    id: '2026-12-17-age-and-security',
    date: '2026年12月17日',
    category: '重要',
    title: '利用規約の年齢制限（18歳以上限定）およびセキュリティを強化しました',
    body: [
      '・Google Gemini API 追加利用規約に基づき、本サービスの対象年齢を「18歳以上（18歳未満は利用不可）」へ改定しました。',
      '・セッション管理、ログイン試行回数制限、ファイルアップロード上限チェックなどのセキュリティ対策を強化しました。',
    ],
  },
];

const READ_KEY = 'yumiqa_read_announcements';
const NOTIFY_ENABLED_KEY = 'yumiqa_device_notify_enabled';
const LAST_NOTIFIED_ID_KEY = 'yumiqa_last_notified_announcement_id';

export function getReadAnnouncementIds(): string[] {
  try {
    const raw = localStorage.getItem(READ_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === 'string') : [];
  } catch {
    return [];
  }
}

export function markAllAnnouncementsRead(): void {
  try {
    localStorage.setItem(READ_KEY, JSON.stringify(ANNOUNCEMENTS.map((a) => a.id)));
  } catch {
    // ignore storage quota errors
  }
}

export function getUnreadCount(): number {
  const read = new Set(getReadAnnouncementIds());
  return ANNOUNCEMENTS.filter((a) => !read.has(a.id)).length;
}

export function isNotificationSupported(): boolean {
  return typeof window !== 'undefined' && 'Notification' in window;
}

export function getNotificationPermission(): NotificationPermission | 'unsupported' {
  if (!isNotificationSupported()) return 'unsupported';
  return Notification.permission;
}

export function isDeviceNotifyEnabled(): boolean {
  if (!isNotificationSupported() || Notification.permission !== 'granted') return false;
  try {
    return localStorage.getItem(NOTIFY_ENABLED_KEY) !== '0';
  } catch {
    return true;
  }
}

export function setDeviceNotifyEnabled(enabled: boolean): void {
  try {
    localStorage.setItem(NOTIFY_ENABLED_KEY, enabled ? '1' : '0');
  } catch {
    // ignore
  }
}

export async function showDeviceNotification(title: string, body: string, tag = 'yumiqa-update'): Promise<boolean> {
  if (!isNotificationSupported() || Notification.permission !== 'granted') return false;
  try {
    if ('serviceWorker' in navigator) {
      const reg = await Promise.race([
        navigator.serviceWorker.ready,
        new Promise<null>((resolve) => setTimeout(() => resolve(null), 1200)),
      ]);
      if (reg && 'showNotification' in reg) {
        await reg.showNotification(title, {
          body,
          icon: './icon-192.png',
          badge: './icon-192.png',
          tag,
        });
        return true;
      }
    }
    new Notification(title, {
      body,
      icon: './icon-192.png',
      tag,
    });
    return true;
  } catch {
    return false;
  }
}

export async function enableDeviceNotifications(): Promise<'granted' | 'denied' | 'default' | 'unsupported'> {
  if (!isNotificationSupported()) return 'unsupported';
  let perm = Notification.permission;
  if (perm === 'default') {
    perm = await Notification.requestPermission();
  }
  if (perm === 'granted') {
    setDeviceNotifyEnabled(true);
    const latest = ANNOUNCEMENTS[0];
    if (latest) {
      try {
        localStorage.setItem(LAST_NOTIFIED_ID_KEY, latest.id);
      } catch {
        // ignore
      }
      await showDeviceNotification(`YUMIQA 更新通知を有効にしました`, latest.title, 'yumiqa-welcome');
    }
  }
  return perm;
}

export async function notifyLatestAnnouncementIfNeeded(): Promise<void> {
  if (!isDeviceNotifyEnabled()) return;
  const latest = ANNOUNCEMENTS[0];
  if (!latest) return;
  try {
    const lastNotified = localStorage.getItem(LAST_NOTIFIED_ID_KEY);
    if (lastNotified === latest.id) return;
    const shown = await showDeviceNotification(
      `YUMIQA お知らせ（${latest.date}）`,
      latest.title,
      `yumiqa-${latest.id}`,
    );
    if (shown) {
      localStorage.setItem(LAST_NOTIFIED_ID_KEY, latest.id);
    }
  } catch {
    // ignore
  }
}
