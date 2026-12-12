import React, { useEffect, useRef, useState } from 'react';
import type Plotly from 'plotly.js-dist-min';
import { fetchPlotlyCharts } from '../api';

interface VizPanelProps {
  token: string;
  muscleData?: Record<string, number>;
  postureData?: Record<string, any>;
  kaiFrames?: {
    index: number;
    startTSec?: number;
    endTSec?: number;
    releaseTSec?: number;
    base64: string;
    tSec?: number;
  }[];
  isLatest?: boolean;
}

type ViewMode = 'front' | 'top' | 'left_side' | 'right_side';

const VIEW_OPTIONS: { mode: ViewMode; label: string }[] = [
  { mode: 'front', label: '正面' },
  { mode: 'top', label: '俯瞰' },
  { mode: 'left_side', label: '押手側' },
  { mode: 'right_side', label: '妻手側' },
];

// 実測3D骨格を作れなかった理由ごとの案内文（理由コードは backend/core.py の pose_unavailable_reason）
function skeletonUnavailableMessage(reason?: unknown): string {
  const code = typeof reason === 'string' ? reason : '';
  if (code === 'kai_not_detected') {
    return 'この動画では「会」（弓を引き切って静止している場面）を特定できず、実測の3D骨格を作れませんでした。'
      + '1射分（打起しから残心まで）を10〜15秒ほどに切り出し、射手の全身が正面または斜め前から大きく映る動画でお試しください。'
      + '真横や真上からの撮影では、会の判定が難しくなることがあります。AI視覚解析から作られる参考形状は動画の関節座標ではないため、骨格としては表示していません。';
  }
  if (code === 'no_pose_detected') {
    return '動画の中から射手の姿勢を検出できませんでした。射手の全身が大きく映り、人物の重なりや強い逆光がない動画で再解析してください。'
      + 'AI視覚解析から作られる参考形状は動画の関節座標ではないため、骨格としては表示していません。';
  }
  if (code === 'module_missing' || code === 'engine_unavailable' || code === 'cv_or_pose_unavailable') {
    return '現在、サーバー側で姿勢推定の機能を使えない状態のため、3D骨格を表示できません（動画に問題があるわけではありません）。'
      + 'お手数ですが、時間をおいて再度お試しいただくか、管理者にお知らせください。';
  }
  if (code === 'video_open_failed' || code === 'image_decode_failed' || code === 'no_frames') {
    return 'ファイルを読み込めず、3D骨格を作れませんでした。別の形式（MP4など）に変換するか、短めの動画で再解析してください。';
  }
  if (code === 'extract_exception' || code === 'fuse_error' || code.startsWith('extract_error')) {
    return '姿勢の解析中にエラーが起きたため、3D骨格を作れませんでした。動画が原因とは限らないので、時間をおいてもう一度お試しください。';
  }
  return 'この動画では会の実測3D骨格を取得できませんでした。AI視覚解析から作られる参考形状は動画の関節座標ではないため、骨格としては表示していません。'
    + '射手の全身が映り、人物の重なりや遮蔽が少ない動画で再解析してください。';
}

const signed = (value: number, digits = 1): string => `${value > 0 ? '+' : ''}${value.toFixed(digits)}`;

export const VizPanel: React.FC<VizPanelProps> = ({
  token,
  muscleData,
  postureData,
  kaiFrames,
  isLatest = true,
}) => {
  const [open, setOpen] = useState(isLatest);
  const [viewMode, setViewMode] = useState<ViewMode>(
    postureData?.camera_angle === 'top' ? 'top' : 'front',
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const radarRef = useRef<HTMLDivElement | null>(null);
  const skeletonRef = useRef<HTMLDivElement | null>(null);
  const plotlyRef = useRef<typeof Plotly | null>(null);
  const hasMeasuredJoints = Boolean(postureData?.measured_joints_3d);

  useEffect(() => {
    setViewMode(postureData?.camera_angle === 'top' ? 'top' : 'front');
  }, [postureData?.camera_angle]);

  useEffect(() => {
    if (!open || !muscleData || !postureData) return;
    let active = true;
    setLoading(true);
    setError('');

    Promise.all([
      // 参考モデルの重ね表示は廃止（api側は4引数のまま）
      fetchPlotlyCharts(token, muscleData, postureData, viewMode),
      import('plotly.js-dist-min'),
    ])
      .then(async ([charts, plotlyModule]) => {
        if (!active || !radarRef.current) return;
        const plotly = plotlyModule.default;
        plotlyRef.current = plotly;
        const renderTasks = [
          plotly.react(
            radarRef.current,
            charts.radar.data as Plotly.Data[],
            charts.radar.layout as Partial<Plotly.Layout>,
            { displayModeBar: false, responsive: true },
          ),
        ];
        if (hasMeasuredJoints && skeletonRef.current) {
          renderTasks.push(
            plotly.react(
              skeletonRef.current,
              charts.skeleton.data as Plotly.Data[],
              charts.skeleton.layout as Partial<Plotly.Layout>,
              { displayModeBar: false, responsive: true, scrollZoom: false },
            ),
          );
        }
        await Promise.all(renderTasks);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : 'グラフの表示に失敗しました');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [open, token, muscleData, postureData, viewMode]);

  useEffect(() => () => {
    if (radarRef.current) plotlyRef.current?.purge(radarRef.current);
    if (skeletonRef.current) plotlyRef.current?.purge(skeletonRef.current);
  }, []);

  if (!muscleData || !postureData) return null;

  const pitch = Number(postureData.trunk_tilt_pitch) || 0;
  const roll = Number(postureData.trunk_tilt_roll) || 0;
  const shoulderLevel = Number(postureData.shoulder_draw_level) || 0;
  const depthDeviation = Math.max(
    Math.abs(Number(postureData.oshide_angle_y) || 0),
    Math.abs(Number(postureData.torikake_depth) || 0),
    Math.abs(Number(postureData.elbow_back_depth) || 0),
  );
  const relaxScore = Number(muscleData['首肩の脱力(僧帽筋)'] ?? 75);
  const deepScore = (
    Number(muscleData['背中の引き込み(広背筋)'] ?? 75)
    + Number(muscleData['体幹・丹田の安定'] ?? 75)
  ) / 2;
  const axisStatus = Math.abs(pitch) <= 2 && Math.abs(roll) <= 2
    ? '垂直安定'
    : pitch < -2
      ? `やや後傾 (${pitch.toFixed(1)}°)`
      : pitch > 2
        ? `やや前傾 (${pitch.toFixed(1)}°)`
        : `左右傾き (${roll.toFixed(1)}°)`;
  const alignmentStatus = depthDeviation <= 2.5 && Math.abs(shoulderLevel) <= 2.5
    ? '矢筋・肩線が調和'
    : Math.abs(shoulderLevel) > 2.5
      ? `肩・肘に上下差 (${shoulderLevel.toFixed(1)})`
      : `前後ラインにズレ (${depthDeviation.toFixed(1)})`;
  const muscleStatus = relaxScore >= 75 && deepScore >= 75
    ? `深層筋優位 (脱力${relaxScore.toFixed(0)} / 深層${deepScore.toFixed(0)})`
    : relaxScore < 70
      ? `首肩に力み傾向 (脱力${relaxScore.toFixed(0)})`
      : `深層筋連動を強化中 (${deepScore.toFixed(0)})`;
  const personalDelta = postureData.personal_delta || {};

  const kaiDeviations: Record<string, any> | null =
    postureData.kai_deviations && typeof postureData.kai_deviations === 'object'
      ? postureData.kai_deviations
      : null;
  const deviationFindings: string[] = Array.isArray(kaiDeviations?.findings)
    ? kaiDeviations!.findings.map((item: unknown) => String(item)).filter(Boolean)
    : [];
  const deviationItems: { label: string; value: number; unit: string }[] = [];
  if (kaiDeviations) {
    if (typeof kaiDeviations.arrow_tilt_deg === 'number') {
      deviationItems.push({ label: '矢の傾き', value: kaiDeviations.arrow_tilt_deg, unit: '°' });
    }
    if (typeof kaiDeviations.torikake_outward_cm === 'number') {
      deviationItems.push({ label: '取懸けのズレ', value: kaiDeviations.torikake_outward_cm, unit: ' cm' });
    }
    if (typeof kaiDeviations.mete_elbow_z_diff_cm === 'number') {
      deviationItems.push({ label: '妻手肘の高さ', value: kaiDeviations.mete_elbow_z_diff_cm, unit: ' cm' });
    }
    if (typeof kaiDeviations.shoulder_arrow_twist_deg === 'number') {
      deviationItems.push({ label: '肩線と矢筋のねじれ', value: kaiDeviations.shoulder_arrow_twist_deg, unit: '°' });
    }
  }

  const kuchiwariStatus = postureData.kuchiwari_alignment?.status;
  const kaiFallback = postureData.kai_fallback === true;
  const engine = String(postureData.pose_engine || '').toLowerCase();
  const engineLabel = engine.includes('mmpose')
    ? `MMPose 3D姿勢推定＋AI視覚解析${kaiFallback ? '（会区間限定モード）' : ''}`
    : hasMeasuredJoints
      ? 'MediaPipe 3D姿勢推定＋AI視覚解析'
      : '会の実測骨格なし（AI視覚解析のみ）';
  const kaiFrameNote = kaiFallback
    ? '厳密な離れピーク判定を満たさなかったため、会らしい最も安定した引き切り候補を限定モードで表示しています。離れ後のフレームではありません。'
    : kuchiwariStatus === 'thumb_base_near_mouth_estimate'
      ? 'MMPoseで妻手の親指付け根が口角に近いと推定。矢が口割に接していること自体は未確認です。'
      : kuchiwariStatus === 'arrow_line_near_mouth_estimate'
        ? '水平線分が口角付近を通り、妻手も近い候補です。線分が矢か、接触しているかは未確認です。'
        : kuchiwariStatus === 'thumb_base_not_near_mouth'
          ? '妻手の親指付け根が口角から離れており、会（口割）とは確認できていません。'
          : kuchiwariStatus === 'wrist_proxy_only'
            ? '指を直接検出できず、妻手首を代用した候補です。会（口割）とは確認できていません。'
            : '口割を判定できない姿勢候補です。矢が口角に接していること自体は未確認です。';

  return (
    <div style={{ margin: '10px 0 14px', border: '1px solid var(--border-hairline)', borderRadius: 14, padding: '12px 16px', background: 'var(--surface-1)' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
        <span style={{ fontSize: 13.5, fontWeight: 600 }}>🧬 3D立体骨格アライメント ＆ 筋活動バランス</span>
        <button
          className="btn-outline"
          style={{ height: 30, fontSize: 12, padding: '0 10px' }}
          onClick={() => {
            if (open) {
              if (radarRef.current) plotlyRef.current?.purge(radarRef.current);
              if (skeletonRef.current) plotlyRef.current?.purge(skeletonRef.current);
            }
            setOpen(!open);
          }}
        >
          {open ? '閉じる' : '表示する'}
        </button>
      </div>
      {open && (
        <div style={{ marginTop: 12 }}>
          <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', marginBottom: 10 }}>
            {engineLabel}
            {postureData.reliability?.confidence_label ? ` · ${postureData.reliability.confidence_label}` : ''}
            {postureData.user_profile_label ? ` · ${postureData.user_profile_label}` : ''}
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 8, marginBottom: 14 }}>
            {[
              ['三重十文字・重心軸', axisStatus, personalDelta.core_delta],
              ['矢筋・肩線アライメント', alignmentStatus, personalDelta.sway_delta_pct],
              ['EMG筋活動バランス', muscleStatus, personalDelta.relax_delta],
            ].map(([label, status, delta]) => (
              <div key={String(label)} style={{ border: '1px solid var(--border-hairline)', borderRadius: 10, padding: '9px 11px' }}>
                <div style={{ fontSize: 10.5, color: 'var(--ink-muted)' }}>{label}</div>
                <div style={{ fontSize: 12, fontWeight: 600, marginTop: 3 }}>{status}</div>
                {typeof delta === 'number' && (
                  <div style={{ fontSize: 10.5, color: 'var(--ink-secondary)', marginTop: 2 }}>
                    あなたの過去平均比 {delta > 0 ? '+' : ''}{delta}{label === '矢筋・肩線アライメント' ? '%' : 'pt'}
                  </div>
                )}
              </div>
            ))}
          </div>
          <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap', marginBottom: 8 }}>
            {VIEW_OPTIONS.map(({ mode, label }) => (
              <button
                key={mode}
                type="button"
                className="btn-outline"
                style={{
                  height: 28,
                  fontSize: 11.5,
                  padding: '0 10px',
                  borderColor: viewMode === mode ? 'var(--accent)' : undefined,
                }}
                onClick={() => setViewMode(mode)}
              >
                {label}
              </button>
            ))}
          </div>
          {kaiDeviations && (
            <div style={{ margin: '4px 0 12px', border: '1px solid var(--border-hairline)', borderRadius: 10, padding: '10px 12px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, alignItems: 'baseline', marginBottom: 8 }}>
                <div style={{ fontSize: 12.5, fontWeight: 700 }}>基準との数値比較</div>
                <div style={{ fontSize: 10.5, color: 'var(--ink-muted)' }}>推定値のため断定しないで確認</div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(145px, 1fr))', gap: 7, marginBottom: deviationFindings.length ? 8 : 0 }}>
                {deviationItems.map((item) => (
                  <div key={item.label} style={{ padding: '7px 8px', borderRadius: 8, background: 'var(--surface-2)' }}>
                    <div style={{ fontSize: 10, color: 'var(--ink-muted)' }}>{item.label}</div>
                    <div style={{ fontSize: 12.5, fontWeight: 700 }}>
                      {signed(item.value)}{item.unit}
                    </div>
                  </div>
                ))}
              </div>
              {deviationFindings.length > 0 && (
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 11.5, lineHeight: 1.65, color: 'var(--ink-secondary)' }}>
                  {deviationFindings.map((finding) => (
                    <li key={finding}>{finding}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {loading && <div style={{ fontSize: 12, color: 'var(--ink-muted)', padding: '8px 0' }}>骨格・筋活動グラフを作成しています…</div>}
          {error && <div role="alert" style={{ fontSize: 12, color: '#b42318', padding: '8px 0' }}>{error}</div>}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 12, alignItems: 'center' }}>
            <div ref={radarRef} aria-label="筋活動バランスのレーダーチャート" style={{ minWidth: 0, minHeight: 340 }} />
            <div style={{ minWidth: 0 }}>
              {hasMeasuredJoints ? (
                <div ref={skeletonRef} aria-label="3D骨格アライメント" style={{ minWidth: 0, minHeight: 360 }} />
              ) : (
                <div role="status" style={{ minHeight: 120, display: 'flex', alignItems: 'center', padding: 16, border: '1px solid var(--border-hairline)', borderRadius: 10, color: 'var(--ink-secondary)', fontSize: 12 }}>
                  {skeletonUnavailableMessage(postureData.pose_unavailable_reason)}
                </div>
              )}
              {kaiFrames?.map((frame) => (
                <figure key={frame.index} style={{ margin: '8px 0 0' }}>
                  <img
                    src={`data:image/jpeg;base64,${frame.base64}`}
                    alt={`動画から選んだ会候補 ${frame.index} のフレームに検出骨格を重ねた画像`}
                    style={{ display: 'block', width: '100%', maxHeight: 300, objectFit: 'contain', borderRadius: 8 }}
                  />
                  <figcaption style={{ fontSize: 11, color: 'var(--ink-muted)', marginTop: 4 }}>
                    会候補 #{frame.index}: {kaiFrameNote}
                    {typeof frame.startTSec === 'number' && typeof frame.endTSec === 'number'
                      ? `（会候補 ${frame.startTSec.toFixed(2)}〜${frame.endTSec.toFixed(2)}秒`
                      : ''}
                    {typeof frame.releaseTSec === 'number' ? `、離れ ${frame.releaseTSec.toFixed(2)}秒` : ''}
                    {typeof frame.startTSec === 'number' && typeof frame.endTSec === 'number' ? '）' : ''}
                    {typeof frame.tSec === 'number' ? `。代表フレーム ${frame.tSec.toFixed(2)}秒` : ''}
                    。画像はこの画面での一時表示のみで、履歴には保存されません。
                  </figcaption>
                </figure>
              ))}
            </div>
          </div>
          <div style={{ fontSize: 10.5, color: 'var(--ink-muted)', marginTop: 4 }}>
            {hasMeasuredJoints
              ? '骨格グラフは映像からの3D姿勢推定です。単眼動画では奥行きを実測できないため、会フレームの2D検出結果と合わせて確認してください。'
              : '姿勢スコアはAI視覚解析による参考値で、動画から得た実測関節座標ではありません。'}
          </div>
        </div>
      )}
    </div>
  );
};