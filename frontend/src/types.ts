export interface CharacterInfo {
  name: string;
  icon: string;
  desc: string;
  avatar_file: string;
}

export interface UserSettings {
  memory_enabled: boolean;
  auto_learn: boolean;
  ref_history: boolean;
  answer_style: string;
  rank: string;
  title: string;
  ui_theme: string;
  font_size: string;
}

export interface AuthUser {
  token: string;
  username: string;
  display_name: string;
  is_guest: boolean;
  settings: UserSettings;
  recovery_code?: string;
}

export interface SessionSummary {
  id: string;
  title: string;
  updated_at: string;
  message_count: number;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  char?: string;
  file_name?: string;
  file_size?: string;
  log_id?: string;
  muscle_data?: Record<string, number>;
  posture_data?: Record<string, any>;
  memory_items?: string[];
}
