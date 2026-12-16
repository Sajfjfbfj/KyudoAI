import React, { useEffect, useState } from 'react';

export interface TourStep {
  title: string;
  description: string;
  selector?: string;
}

const TOUR_STEPS: TourStep[] = [
  {
    title: '① 稽古の疑問をチャットで相談',
    description:
      '下の入力欄から、射法八節や離れ・会・矢所などの悩みを自由に質問できます。画面中央のクイックボタンからもすぐに相談を始められます。',
    selector: '[data-tour="composer"]',
  },
  {
    title: '② 動画・写真の射形解析',
    description:
      '「添付」ボタンから射形の動画や写真を送ると、AIが骨格推定とフォーム診断を行います。（全身が正面から大きく映る撮影が最も解析しやすいです）',
    selector: '[data-tour="attach-btn"]',
  },
  {
    title: '③ 指導キャラクターの切り替え',
    description:
      '師範・先輩など、相談相手をいつでも切り替えられます。目的に合わせて話し方やアドバイスの視点を変えられます。',
    selector: '[data-tour="char-btn"]',
  },
  {
    title: '④ パーソナライズ（射手カルテ）',
    description:
      '段位や使っている弓・よく出る癖などを登録しておくと、あなたの射に合わせた助言をしてくれます。',
    selector: '[data-tour="personalize-btn"]',
  },
  {
    title: '⑤ 履歴・設定・メニュー',
    description:
      '過去の相談履歴の検索やピン留め、テーマ・文字サイズなどの設定は左上のメニューから開けます。',
    selector: '[data-tour="menu-btn"], .sidebar',
  },
];

interface OnboardingTourProps {
  open: boolean;
  onFinish: () => void;
}

export const OnboardingTour: React.FC<OnboardingTourProps> = ({ open, onFinish }) => {
  const [stepIndex, setStepIndex] = useState(0);
  const [targetRect, setTargetRect] = useState<DOMRect | null>(null);

  useEffect(() => {
    if (open) setStepIndex(0);
  }, [open]);

  useEffect(() => {
    if (!open) return;

    const updateRect = () => {
      const step = TOUR_STEPS[stepIndex];
      if (!step?.selector) {
        setTargetRect(null);
        return;
      }
      const candidates = Array.from(document.querySelectorAll(step.selector));
      const el = candidates.find((node) => {
        const r = node.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
      });
      setTargetRect(el ? el.getBoundingClientRect() : null);
    };

    updateRect();
    window.addEventListener('resize', updateRect);
    window.addEventListener('scroll', updateRect, true);
    return () => {
      window.removeEventListener('resize', updateRect);
      window.removeEventListener('scroll', updateRect, true);
    };
  }, [open, stepIndex]);

  if (!open) return null;

  const step = TOUR_STEPS[stepIndex];
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === TOUR_STEPS.length - 1;

  // ターゲットの近く（上または下）にカードを配置し、画面外にはみ出さないように調整
  const vh = typeof window !== 'undefined' ? window.innerHeight : 800;
  const vw = typeof window !== 'undefined' ? window.innerWidth : 400;
  const cardWidth = Math.min(340, vw - 32);

  let cardStyle: React.CSSProperties = {
    position: 'fixed',
    left: '50%',
    top: '50%',
    transform: 'translate(-50%, -50%)',
    width: cardWidth,
    zIndex: 1002,
  };

  if (targetRect) {
    const pad = 12;
    const spaceBelow = vh - targetRect.bottom;
    const placeAbove = spaceBelow < 220 && targetRect.top > 220;
    const clampedLeft = Math.max(
      16,
      Math.min(targetRect.left + targetRect.width / 2 - cardWidth / 2, vw - cardWidth - 16),
    );
    cardStyle = {
      position: 'fixed',
      left: clampedLeft,
      width: cardWidth,
      zIndex: 1002,
      ...(placeAbove
        ? { bottom: Math.max(16, vh - targetRect.top + pad) }
        : { top: Math.min(vh - 220, targetRect.bottom + pad) }),
    };
  }

  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 1000 }} role="dialog" aria-modal="true" aria-label="使い方ガイド">
      {/* 暗転背景（ターゲットがある場合はスポットライト枠の影で暗転） */}
      {targetRect ? (
        <div
          onClick={onFinish}
          style={{
            position: 'fixed',
            top: Math.max(4, targetRect.top - 4),
            left: Math.max(4, targetRect.left - 4),
            width: targetRect.width + 8,
            height: targetRect.height + 8,
            borderRadius: 12,
            border: '2px solid #60a5fa',
            boxShadow: '0 0 0 9999px rgba(0, 0, 0, 0.58)',
            zIndex: 1001,
            pointerEvents: 'auto',
            transition: 'all 0.2s ease',
          }}
        />
      ) : (
        <div
          onClick={onFinish}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0, 0, 0, 0.58)',
            zIndex: 1001,
          }}
        />
      )}

      <div
        className="modal-card"
        style={{
          ...cardStyle,
          margin: 0,
          padding: '16px 18px',
          boxShadow: '0 12px 32px rgba(0, 0, 0, 0.35)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <span style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--ink-muted)' }}>
            使い方ガイド {stepIndex + 1} / {TOUR_STEPS.length}
          </span>
          <button
            type="button"
            className="link-btn"
            style={{ fontSize: 12, color: 'var(--ink-muted)', textDecoration: 'none' }}
            onClick={onFinish}
          >
            スキップ
          </button>
        </div>

        <h3 style={{ margin: '0 0 6px', fontSize: 15.5, fontWeight: 600 }}>{step.title}</h3>
        <p style={{ margin: '0 0 14px', fontSize: 13, lineHeight: 1.55, color: 'var(--ink-secondary)' }}>
          {step.description}
        </p>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
          <div style={{ display: 'flex', gap: 5 }}>
            {TOUR_STEPS.map((_, idx) => (
              <span
                key={idx}
                style={{
                  width: idx === stepIndex ? 16 : 6,
                  height: 6,
                  borderRadius: 999,
                  background: idx === stepIndex ? '#3b82f6' : 'var(--border-strong, rgba(128,128,128,0.35))',
                  transition: 'all 0.2s ease',
                }}
              />
            ))}
          </div>

          <div style={{ display: 'flex', gap: 8 }}>
            {!isFirst && (
              <button
                type="button"
                className="btn-outline"
                style={{ height: 32, padding: '0 12px', fontSize: 12.5 }}
                onClick={() => setStepIndex((i) => Math.max(0, i - 1))}
              >
                戻る
              </button>
            )}
            <button
              type="button"
              className="btn-primary"
              style={{ height: 32, padding: '0 14px', fontSize: 12.5 }}
              onClick={() => {
                if (isLast) onFinish();
                else setStepIndex((i) => i + 1);
              }}
            >
              {isLast ? 'はじめる' : '次へ'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
