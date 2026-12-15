import { FilesetResolver, PoseLandmarker, PoseLandmarkerResult } from '@mediapipe/tasks-vision';

export interface ClientBioPayload {
  available: boolean;
  is_video: boolean;
  pose_engine: string;
  camera_angle: 'front' | 'side' | 'top' | 'oblique';
  frames_analyzed: number;
  posture_3d: {
    trunk_tilt_pitch: number;
    trunk_tilt_roll: number;
    shoulder_draw_level: number;
    height_scale: number;
    shoulder_width_scale: number;
    draw_length_ratio: number;
    torikake_depth: number;
    elbow_back_depth: number;
    oshide_angle_y: number;
    reliability: {
      confidence_label: string;
      trunk_pitch: string;
      trunk_roll: string;
      shoulder_level: string;
      depth_yaju: string;
    };
  };
  measured_metrics: {
    pose_engine: string;
    kai_duration_sec: number;
    hayake_warning: boolean;
    kai_sway_cm: number;
    shrug_drop_pct: number;
    hakama_interpolated: boolean;
  };
  physical_scores: Record<string, number>;
  keyframes_b64: string[];
  kai_frame_b64?: string;
  kai_frame_t_sec?: number;
}

const WASM_CDN = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.4.0/wasm';
const MODEL_URL =
  'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task';

const POSE_CONNECTIONS: [number, number][] = [
  [11, 12], // shoulders
  [11, 13], [13, 15], // left arm
  [12, 14], [14, 16], // right arm
  [11, 23], [12, 24], // torso
  [23, 24], // hips
  [23, 25], [25, 27], // left leg
  [24, 26], [26, 28], // right leg
];

let cachedLandmarker: PoseLandmarker | null = null;

async function getPoseLandmarker(): Promise<PoseLandmarker> {
  if (cachedLandmarker) return cachedLandmarker;
  const vision = await FilesetResolver.forVisionTasks(WASM_CDN);
  try {
    cachedLandmarker = await PoseLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetPath: MODEL_URL, delegate: 'GPU' },
      runningMode: 'IMAGE',
      numPoses: 1,
    });
  } catch {
    cachedLandmarker = await PoseLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetPath: MODEL_URL, delegate: 'CPU' },
      runningMode: 'IMAGE',
      numPoses: 1,
    });
  }
  return cachedLandmarker;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function round1(v: number): number {
  return Math.round(v * 10) / 10;
}

function round2(v: number): number {
  return Math.round(v * 100) / 100;
}

function drawSkeletonOverlay(ctx: CanvasRenderingContext2D, w: number, h: number, res: PoseLandmarkerResult): void {
  const lm = res.landmarks?.[0];
  if (!lm || lm.length < 29) return;
  ctx.save();
  ctx.strokeStyle = 'rgba(0, 230, 160, 0.85)';
  ctx.lineWidth = Math.max(2, Math.round(w / 220));
  for (const [a, b] of POSE_CONNECTIONS) {
    const pa = lm[a];
    const pb = lm[b];
    if (!pa || !pb) continue;
    if ((pa.visibility ?? 1) < 0.25 || (pb.visibility ?? 1) < 0.25) continue;
    ctx.beginPath();
    ctx.moveTo(pa.x * w, pa.y * h);
    ctx.lineTo(pb.x * w, pb.y * h);
    ctx.stroke();
  }
  ctx.fillStyle = '#ffdf5e';
  for (const idx of [7, 8, 11, 12, 13, 14, 15, 16, 23, 24]) {
    const p = lm[idx];
    if (!p || (p.visibility ?? 1) < 0.25) continue;
    ctx.beginPath();
    ctx.arc(p.x * w, p.y * h, Math.max(3, Math.round(w / 160)), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

interface SampleFrame {
  tSec: number;
  wristSpan: number;
  shoulderWidth: number;
  trunkPitchDeg: number;
  trunkRollDeg: number;
  shoulderLevelDiff: number;
  earShoulderDist: number;
  oshideDepth: number;
  torikakeDepth: number;
  elbowBackDepth: number;
  midX: number;
  midY: number;
  jpegB64: string;
}

function extractFrameMetrics(
  canvas: HTMLCanvasElement,
  ctx: CanvasRenderingContext2D,
  res: PoseLandmarkerResult,
  tSec: number,
): SampleFrame | null {
  const lm = res.landmarks?.[0];
  if (!lm || lm.length < 25) return null;
  const wlm = res.worldLandmarks?.[0] || lm;

  const ls = lm[11];
  const rs = lm[12];
  const lw = lm[15];
  const rw = lm[16];
  const lh = lm[23];
  const rh = lm[24];
  const le = lm[7];
  const re = lm[8];

  const wls = wlm[11];
  const wrs = wlm[12];
  const wle = wlm[13];
  const wre = wlm[14];
  const wlw = wlm[15];
  const wrw = wlm[16];
  const wlh = wlm[23];
  const wrh = wlm[24];

  const shoulderWidth = Math.hypot(ls.x - rs.x, ls.y - rs.y) || 0.01;
  const wristSpan = Math.hypot(lw.x - rw.x, lw.y - rw.y);

  const midShoulderX = (wls.x + wrs.x) / 2;
  const midShoulderY = (wls.y + wrs.y) / 2;
  const midShoulderZ = (wls.z + wrs.z) / 2;
  const midHipX = (wlh.x + wrh.x) / 2;
  const midHipY = (wlh.y + wrh.y) / 2;
  const midHipZ = (wlh.z + wrh.z) / 2;

  const dx = midShoulderX - midHipX;
  const dy = midHipY - midShoulderY || 0.001; // positive upward
  const dz = midShoulderZ - midHipZ;

  const trunkRollDeg = (Math.atan2(dx, dy) * 180) / Math.PI;
  const trunkPitchDeg = (Math.atan2(-dz, dy) * 180) / Math.PI;
  const shoulderLevelDiff = (ls.y - rs.y) / shoulderWidth;

  const earShoulderDist =
    ((Math.hypot(le.x - ls.x, le.y - ls.y) + Math.hypot(re.x - rs.x, re.y - rs.y)) / 2) / shoulderWidth;

  const oshideDepth = wlw.z - wls.z;
  const torikakeDepth = wrw.z - wrs.z;
  const elbowBackDepth = wre.z - wrs.z;

  // Draw overlay on a copy or directly on canvas for keyframe JPEG
  drawSkeletonOverlay(ctx, canvas.width, canvas.height, res);
  const dataUrl = canvas.toDataURL('image/jpeg', 0.72);
  const jpegB64 = dataUrl.split(',')[1] || '';

  return {
    tSec,
    wristSpan,
    shoulderWidth,
    trunkPitchDeg,
    trunkRollDeg,
    shoulderLevelDiff,
    earShoulderDist,
    oshideDepth,
    torikakeDepth,
    elbowBackDepth,
    midX: (ls.x + rs.x) / 2,
    midY: (ls.y + rs.y) / 2,
    jpegB64,
  };
}

async function analyzeImageFile(file: File, landmarker: PoseLandmarker): Promise<ClientBioPayload | null> {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = reject;
      el.src = url;
    });
    const scale = Math.min(1, 640 / (img.naturalWidth || 640));
    const w = Math.max(64, Math.round((img.naturalWidth || 640) * scale));
    const h = Math.max(64, Math.round((img.naturalHeight || 480) * scale));
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.drawImage(img, 0, 0, w, h);
    const res = landmarker.detect(canvas);
    const sample = extractFrameMetrics(canvas, ctx, res, 0);
    if (!sample) return null;
    return buildBioPayload([sample], false);
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function analyzeVideoFile(file: File, landmarker: PoseLandmarker): Promise<ClientBioPayload | null> {
  const url = URL.createObjectURL(file);
  const video = document.createElement('video');
  video.muted = true;
  video.playsInline = true;
  video.preload = 'auto';
  video.src = url;

  try {
    await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('video metadata timeout')), 10000);
      video.onloadedmetadata = () => {
        clearTimeout(timer);
        resolve();
      };
      video.onerror = () => {
        clearTimeout(timer);
        reject(new Error('video load error'));
      };
    });

    const duration = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : 5;
    const sampleCount = Math.min(18, Math.max(6, Math.round(duration * 1.5)));
    const scale = Math.min(1, 560 / (video.videoWidth || 560));
    const w = Math.max(64, Math.round((video.videoWidth || 560) * scale));
    const h = Math.max(64, Math.round((video.videoHeight || 360) * scale));

    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;

    const samples: SampleFrame[] = [];
    for (let i = 0; i < sampleCount; i++) {
      const t = Math.min(duration - 0.05, (duration * (i + 0.5)) / sampleCount);
      await new Promise<void>((resolve) => {
        const timer = setTimeout(resolve, 1500);
        const onSeeked = () => {
          clearTimeout(timer);
          video.removeEventListener('seeked', onSeeked);
          resolve();
        };
        video.addEventListener('seeked', onSeeked);
        video.currentTime = Math.max(0, t);
      });
      ctx.drawImage(video, 0, 0, w, h);
      const res = landmarker.detect(canvas);
      const sample = extractFrameMetrics(canvas, ctx, res, t);
      if (sample) samples.push(sample);
    }

    if (samples.length === 0) return null;
    return buildBioPayload(samples, true);
  } finally {
    URL.revokeObjectURL(url);
  }
}

function buildBioPayload(samples: SampleFrame[], isVideo: boolean): ClientBioPayload {
  let kaiIdx = 0;
  for (let i = 1; i < samples.length; i++) {
    if (samples[i].wristSpan > samples[kaiIdx].wristSpan) kaiIdx = i;
  }
  const kai = samples[kaiIdx];
  const maxSpan = kai.wristSpan || 0.01;
  const kaiSamples = samples.filter((s) => s.wristSpan >= maxSpan * 0.88);

  let kaiDurationSec = 0;
  if (isVideo && kaiSamples.length >= 2) {
    kaiDurationSec = Math.max(0.4, kaiSamples[kaiSamples.length - 1].tSec - kaiSamples[0].tSec);
  } else if (isVideo) {
    kaiDurationSec = 0.8;
  }

  let swayCm = 0;
  if (kaiSamples.length >= 2) {
    const xs = kaiSamples.map((s) => s.midX);
    const ys = kaiSamples.map((s) => s.midY);
    const spanPx = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
    swayCm = round1((spanPx / (kai.shoulderWidth || 0.15)) * 38);
  }

  const startEar = samples[0].earShoulderDist || 0.3;
  const shrugDropPct = round1(((startEar - kai.earShoulderDist) / Math.max(0.05, startEar)) * 100);

  const cameraAngle: 'front' | 'side' | 'top' | 'oblique' =
    kai.shoulderWidth > 0.18 ? 'front' : kai.shoulderWidth < 0.09 ? 'side' : 'oblique';

  const pitchPenalty = Math.min(20, Math.abs(kai.trunkPitchDeg) * 1.4);
  const rollPenalty = Math.min(20, Math.abs(kai.trunkRollDeg) * 1.8);
  const levelPenalty = Math.min(20, Math.abs(kai.shoulderLevelDiff) * 45);
  const shrugPenalty = shrugDropPct > 10 ? Math.min(18, (shrugDropPct - 10) * 0.8) : 0;
  const hayakePenalty = isVideo && kaiDurationSec < 2.5 ? 12 : 0;

  const baseCore = clamp(Math.round(86 - (pitchPenalty + rollPenalty) * 0.6), 45, 95);
  const baseRelax = clamp(Math.round(85 - shrugPenalty - levelPenalty * 0.5), 45, 95);
  const baseNobiai = clamp(Math.round(84 - hayakePenalty - levelPenalty * 0.4), 45, 95);

  const keyIndices = Array.from(
    new Set([0, Math.floor(kaiIdx / 2), kaiIdx, Math.min(samples.length - 1, kaiIdx + 1)]),
  ).slice(0, 4);

  return {
    available: true,
    is_video: isVideo,
    pose_engine: 'mediapipe_browser',
    camera_angle: cameraAngle,
    frames_analyzed: samples.length,
    posture_3d: {
      trunk_tilt_pitch: round1(kai.trunkPitchDeg),
      trunk_tilt_roll: round1(kai.trunkRollDeg),
      shoulder_draw_level: round2(kai.shoulderLevelDiff * 10),
      height_scale: 1.0,
      shoulder_width_scale: 1.0,
      draw_length_ratio: round2(kai.wristSpan / (kai.shoulderWidth || 0.15)),
      torikake_depth: round2(kai.torikakeDepth * 10),
      elbow_back_depth: round2(kai.elbowBackDepth * 10),
      oshide_angle_y: round2(kai.oshideDepth * 10),
      reliability: {
        confidence_label: 'ブラウザMediaPipe実測',
        trunk_pitch: '実測',
        trunk_roll: '実測',
        shoulder_level: '実測',
        depth_yaju: '推定',
      },
    },
    measured_metrics: {
      pose_engine: 'mediapipe_browser',
      kai_duration_sec: round1(kaiDurationSec),
      hayake_warning: isVideo && kaiDurationSec > 0 && kaiDurationSec < 2.5,
      kai_sway_cm: swayCm,
      shrug_drop_pct: shrugDropPct,
      hakama_interpolated: false,
    },
    physical_scores: {
      '首肩の脱力(僧帽筋)': baseRelax,
      '背中の引き込み(広背筋)': clamp(baseRelax + 2, 45, 95),
      '胸郭の広がり(深呼吸)': clamp(baseNobiai - 1, 45, 95),
      '体幹・丹田の安定': baseCore,
      '手の内の柔らかさ': 72,
      '十文字の伸び合い': baseNobiai,
    },
    keyframes_b64: keyIndices.map((idx) => samples[idx].jpegB64).filter(Boolean),
    kai_frame_b64: isVideo ? kai.jpegB64 : undefined,
    kai_frame_t_sec: isVideo ? round1(kai.tSec) : undefined,
  };
}

export async function analyzeMediaInBrowser(files: File[]): Promise<ClientBioPayload | null> {
  if (!files.length) return null;
  try {
    const landmarker = await getPoseLandmarker();
    const first = files[0];
    const isVideo = first.type.startsWith('video/') || /\.(mp4|mov|avi|webm)$/i.test(first.name);
    if (isVideo) {
      return await analyzeVideoFile(first, landmarker);
    }
    return await analyzeImageFile(first, landmarker);
  } catch (err) {
    console.warn('Browser pose estimation skipped:', err);
    return null;
  }
}
