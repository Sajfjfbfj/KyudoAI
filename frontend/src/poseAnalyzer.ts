import { FilesetResolver, NormalizedLandmark, PoseLandmarker, PoseLandmarkerResult } from '@mediapipe/tasks-vision';

export interface ClientKaiSegment {
  index: number;
  start_t_sec: number;
  end_t_sec: number;
  release_t_sec: number;
  representative_t_sec: number;
  b64: string;
}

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
    measured_joints_3d?: Record<string, [number, number, number]>;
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
  kai_segments?: ClientKaiSegment[];
}

const WASM_CDN = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.4.0/wasm';
const MODEL_URL =
  'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task';

// MediaPipe 33-point indices
const IDX_NOSE = 0;
const IDX_L_EAR = 7;
const IDX_R_EAR = 8;
const IDX_MOUTH_L = 9;
const IDX_MOUTH_R = 10;
const IDX_L_SHOULDER = 11;
const IDX_R_SHOULDER = 12;
const IDX_L_ELBOW = 13;
const IDX_R_ELBOW = 14;
const IDX_L_WRIST = 15;
const IDX_R_WRIST = 16;
const IDX_L_HIP = 23;
const IDX_R_HIP = 24;
const IDX_L_ANKLE = 27;
const IDX_R_ANKLE = 28;

// kyudo_biomechanics.py thresholds
const KAI_RAISED_MIN_HEIGHT = 0.22;
const KAI_DRAW_LEVEL_TOLERANCE = 0.30;
const KAI_BOW_HAND_MIN_HEIGHT = -0.45;
const KAI_RELEASE_MIN_MOVE = 0.30;
const KAI_SETTLED_RADIUS_RATIO = 0.10;
const KAI_RELEASE_MIN_SPEED_SW_S = 0.60;
const KAI_RELEASE_MIN_ACCEL_SW_S2 = 2.0;

const POSE_CONNECTIONS: [number, number][] = [
  [11, 12],
  [11, 13], [13, 15],
  [12, 14], [14, 16],
  [11, 23], [12, 24],
  [23, 24],
  [23, 25], [25, 27],
  [24, 26], [26, 28],
];

type Vec3 = [number, number, number];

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

const clamp = (v: number, lo: number, hi: number): number => Math.max(lo, Math.min(hi, v));
const round1 = (v: number): number => Math.round(v * 10) / 10;
const round2 = (v: number): number => Math.round(v * 100) / 100;
const round3 = (v: number): number => Math.round(v * 1000) / 1000;

const add3 = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub3 = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const scale3 = (a: Vec3, s: number): Vec3 => [a[0] * s, a[1] * s, a[2] * s];
const norm3 = (a: Vec3): number => Math.hypot(a[0], a[1], a[2]);
const dist3 = (a: Vec3, b: Vec3): number => norm3(sub3(a, b));
const mid3 = (a: Vec3, b: Vec3): Vec3 => [(a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5];

function median(arr: number[]): number {
  if (!arr.length) return 0;
  const s = [...arr].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 === 1 ? s[m] : (s[m - 1] + s[m]) * 0.5;
}

function medianVec3(arr: Vec3[]): Vec3 {
  return [
    median(arr.map((v) => v[0])),
    median(arr.map((v) => v[1])),
    median(arr.map((v) => v[2])),
  ];
}

// One Euro Filter (ported from kyudo_biomechanics.py _one_euro_filter)
function oneEuroFilter(values: Vec3[], timestamps: number[], minCutoff = 1.0, beta = 1.0, dCutoff = 1.0): Vec3[] {
  if (values.length <= 1) return values.map((v) => [...v] as Vec3);
  const alpha = (cutoff: number, dt: number): number => {
    const tau = 1.0 / (2.0 * Math.PI * cutoff);
    return 1.0 / (1.0 + tau / dt);
  };
  const out: Vec3[] = [[...values[0]]];
  let filtDeriv: Vec3 = [0, 0, 0];
  let prevRaw: Vec3 = [...values[0]];
  let prevT = timestamps[0];
  for (let i = 1; i < values.length; i++) {
    const raw = values[i];
    const dt = Math.max(1e-3, timestamps[i] - prevT);
    const deriv = scale3(sub3(raw, prevRaw), 1 / dt);
    const da = alpha(dCutoff, dt);
    filtDeriv = add3(filtDeriv, scale3(sub3(deriv, filtDeriv), da));
    const cutoff = minCutoff + beta * norm3(filtDeriv);
    const va = alpha(cutoff, dt);
    const prevF = out[out.length - 1];
    out.push(add3(prevF, scale3(sub3(raw, prevF), va)));
    prevRaw = raw;
    prevT = timestamps[i];
  }
  return out;
}

function drawSkeletonOverlay(ctx: CanvasRenderingContext2D, w: number, h: number, lm: NormalizedLandmark[]): void {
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

function detectCameraAngleFrom2d(lms: NormalizedLandmark[]): 'front' | 'side' | 'top' | 'oblique' {
  const ls = lms[IDX_L_SHOULDER];
  const rs = lms[IDX_R_SHOULDER];
  const lh = lms[IDX_L_HIP];
  const rh = lms[IDX_R_HIP];
  const shDx = Math.abs(ls.x - rs.x);
  const shMidY = (ls.y + rs.y) * 0.5;
  const hipMidY = (lh.y + rh.y) * 0.5;
  const torsoDy = Math.abs(hipMidY - shMidY);
  if (torsoDy < 0.08 && shDx > 0.12) return 'top';
  if (shDx < 0.08) return 'side';
  if (shDx >= 0.16) return 'front';
  return 'oblique';
}

interface Observation {
  t: number;
  lms2d: NormalizedLandmark[];
  wlms: Vec3[]; // 33 world landmarks in MediaPipe coords
  vis: number[];
  jpegB64: string;
}

function alignBodyYaw(
  raw: Record<string, Vec3>,
  vis: Record<string, number>,
  cameraAngle: string,
): Record<string, Vec3> {
  const shVec = sub3(raw.L_Shoulder, raw.R_Shoulder);
  let axisVec: Vec3 = [...shVec];
  if ((vis.L_Hip ?? 0) >= 0.3 && (vis.R_Hip ?? 0) >= 0.3) {
    const hipVec = sub3(raw.L_Hip, raw.R_Hip);
    if (shVec[0] * hipVec[0] + shVec[1] * hipVec[1] > 0) {
      axisVec = add3(scale3(shVec, 0.65), scale3(hipVec, 0.35));
    }
  }
  if (Math.hypot(axisVec[0], axisVec[1]) < 0.12) {
    const arrVec = sub3(raw.L_Wrist, raw.R_Wrist);
    if (Math.hypot(arrVec[0], arrVec[1]) > 0.15) {
      axisVec = arrVec;
    }
  }
  const aligned: Record<string, Vec3> = {};
  if (Math.hypot(axisVec[0], axisVec[1]) > 1e-4) {
    let theta = Math.atan2(axisVec[1], axisVec[0]);
    if (cameraAngle === 'front') {
      const maxRad = (55 * Math.PI) / 180;
      theta = clamp(theta, -maxRad, maxRad);
    }
    const c = Math.cos(-theta);
    const s = Math.sin(-theta);
    for (const [k, v] of Object.entries(raw)) {
      aligned[k] = [c * v[0] - s * v[1], s * v[0] + c * v[1], v[2]];
    }
  } else {
    for (const [k, v] of Object.entries(raw)) {
      aligned[k] = [...v] as Vec3;
    }
  }
  const lwX = aligned.L_Wrist[0];
  const rwX = aligned.R_Wrist[0];
  if (lwX < rwX - 0.08 || (Math.abs(lwX - rwX) <= 0.08 && aligned.L_Shoulder[0] < aligned.R_Shoulder[0])) {
    for (const k of Object.keys(aligned)) {
      aligned[k] = [-aligned[k][0], -aligned[k][1], aligned[k][2]];
    }
  }
  return aligned;
}

function worldToYumiqaJoints(obs: Observation, cameraAngle: string): {
  joints: Record<string, Vec3>;
  meta: Record<string, number | boolean>;
} {
  const mpMap: Record<string, number> = {
    Nose: IDX_NOSE,
    L_Ear: IDX_L_EAR,
    R_Ear: IDX_R_EAR,
    L_Shoulder: IDX_L_SHOULDER,
    R_Shoulder: IDX_R_SHOULDER,
    L_Elbow: IDX_L_ELBOW,
    R_Elbow: IDX_R_ELBOW,
    L_Wrist: IDX_L_WRIST,
    R_Wrist: IDX_R_WRIST,
    L_Hip: IDX_L_HIP,
    R_Hip: IDX_R_HIP,
    L_Ankle: IDX_L_ANKLE,
    R_Ankle: IDX_R_ANKLE,
  };
  const raw: Record<string, Vec3> = {};
  const vis: Record<string, number> = {};
  for (const [name, idx] of Object.entries(mpMap)) {
    const p = obs.wlms[idx];
    raw[name] = [p[0], p[2], -p[1]];
    vis[name] = obs.vis[idx] ?? 0.5;
  }

  const aligned = alignBodyYaw(raw, vis, cameraAngle);
  let hakamaInterpolated = false;
  const hipsVisible = (vis.L_Hip ?? 0) >= 0.42 && (vis.R_Hip ?? 0) >= 0.42;
  const anklesVisible = (vis.L_Ankle ?? 0) >= 0.38 && (vis.R_Ankle ?? 0) >= 0.38;

  const shMid = mid3(aligned.L_Shoulder, aligned.R_Shoulder);
  const shWidth = Math.max(0.28, Math.abs(aligned.L_Shoulder[0] - aligned.R_Shoulder[0]));

  if (!hipsVisible) {
    hakamaInterpolated = true;
    const torsoLen = 0.5 * (shWidth / 0.42);
    const pelvisEst: Vec3 = [shMid[0], shMid[1], shMid[2] - torsoLen];
    aligned.L_Hip = [pelvisEst[0] + 0.32 * shWidth, pelvisEst[1], pelvisEst[2] - 0.04];
    aligned.R_Hip = [pelvisEst[0] - 0.32 * shWidth, pelvisEst[1], pelvisEst[2] - 0.04];
  }
  const hipMid = mid3(aligned.L_Hip, aligned.R_Hip);

  if (!anklesVisible) {
    hakamaInterpolated = true;
    const legLen = Math.max(0.84, dist3(shMid, hipMid) * 1.85);
    const footSpread = Math.max(0.42, shWidth * 1.05);
    aligned.L_Ankle = [hipMid[0] + footSpread, hipMid[1], hipMid[2] - legLen];
    aligned.R_Ankle = [hipMid[0] - footSpread, hipMid[1], hipMid[2] - legLen];
  }

  const origin: Vec3 = [hipMid[0], hipMid[1], Math.min(aligned.L_Ankle[2], aligned.R_Ankle[2])];
  const shifted: Record<string, Vec3> = {};
  for (const [k, v] of Object.entries(aligned)) shifted[k] = sub3(v, origin);

  const earMidSh = mid3(shifted.L_Ear, shifted.R_Ear);
  const estHeight = Math.max(1.28, earMidSh[2] + 0.14);
  const scale = clamp(1.68 / estHeight, 0.85, 1.2);
  const scaled: Record<string, Vec3> = {};
  for (const [k, v] of Object.entries(shifted)) scaled[k] = scale3(v, scale);

  const shMidS = mid3(scaled.L_Shoulder, scaled.R_Shoulder);
  const hipMidS = mid3(scaled.L_Hip, scaled.R_Hip);
  const earMidS = mid3(scaled.L_Ear, scaled.R_Ear);

  const chestS = add3(scale3(hipMidS, 0.3), scale3(shMidS, 0.7));
  const neckS: Vec3 = [shMidS[0], shMidS[1] * 0.75 + chestS[1] * 0.25, shMidS[2] + 0.09 * scale];
  const headDx = clamp(earMidS[0] - neckS[0], -0.08, 0.08);
  const headDy = clamp((earMidS[1] - neckS[1]) * 0.45, -0.05, 0.05);
  const headZ = Math.max(earMidS[2] + 0.07 * scale, neckS[2] + 0.19 * scale);
  const headS: Vec3 = [neckS[0] + headDx, neckS[1] + headDy, headZ];

  const lWristS = scaled.L_Wrist;
  const rWristS = scaled.R_Wrist;
  const dxWr = lWristS[0] - rWristS[0];
  const tKw = Math.abs(dxWr) > 1e-4 ? clamp((0 - rWristS[0]) / dxWr, 0, 1) : 0.25;
  const kuchiwariS = add3(rWristS, scale3(sub3(lWristS, rWristS), tKw));

  const bowHScale = clamp(headS[2] / 1.7, 0.85, 1.2);
  const bowTopS: Vec3 = [lWristS[0], lWristS[1], lWristS[2] + 0.82 * bowHScale];
  const bowBotS: Vec3 = [lWristS[0], lWristS[1], lWristS[2] - 1.25 * bowHScale];

  const r3 = (v: Vec3): Vec3 => [round3(v[0]), round3(v[1]), round3(v[2])];
  const joints: Record<string, Vec3> = {
    Head: r3(headS),
    Neck: r3(neckS),
    Chest: r3(chestS),
    Pelvis: r3(hipMidS),
    L_Shoulder: r3(scaled.L_Shoulder),
    L_Elbow: r3(scaled.L_Elbow),
    L_Wrist: r3(lWristS),
    R_Shoulder: r3(scaled.R_Shoulder),
    R_Elbow: r3(scaled.R_Elbow),
    R_Wrist: r3(rWristS),
    L_Hip: r3(scaled.L_Hip),
    L_Foot: r3([scaled.L_Ankle[0], clamp(scaled.L_Ankle[1], -0.06, 0.06), scaled.L_Ankle[2]]),
    R_Hip: r3(scaled.R_Hip),
    R_Foot: r3([scaled.R_Ankle[0], clamp(scaled.R_Ankle[1], -0.06, 0.06), scaled.R_Ankle[2]]),
    Bow_Top: r3(bowTopS),
    Bow_Bottom: r3(bowBotS),
    Kuchiwari: r3(kuchiwariS),
  };

  // 単眼カメラ（特に正面撮影）の奥行き(Y)バイアスによる体幹の前傾見えを補正
  if (cameraAngle === 'front' || cameraAngle === 'oblique') {
    const yDamp = cameraAngle === 'front' ? 0.2 : 0.55;
    const pelvisY = joints.Pelvis[1];
    const shYOffset = ((joints.L_Shoulder[1] + joints.R_Shoulder[1]) * 0.5 - pelvisY) * (1 - yDamp);
    for (const k of ['Chest', 'Neck', 'Head', 'L_Shoulder', 'R_Shoulder', 'L_Elbow', 'R_Elbow', 'L_Wrist', 'R_Wrist', 'Kuchiwari', 'Bow_Top', 'Bow_Bottom']) {
      joints[k] = [joints[k][0], round3(joints[k][1] - shYOffset), joints[k][2]];
    }
  }

  // _enforce_bone_length_and_2d_consistency (ported from kyudo_biomechanics.py)
  const s = clamp(scale, 0.78, 1.25);
  const constrainLink = (pKey: string, cKey: string, targetLen: number, defaultSign: number) => {
    const p = joints[pKey];
    const c = joints[cKey];
    if (!p || !c) return;
    const dx = c[0] - p[0];
    const dz = c[2] - p[2];
    const dyRaw = c[1] - p[1];
    const dyGeo = Math.sqrt(Math.max(0, targetLen * targetLen - (dx * dx + dz * dz)));
    const sign = dyRaw > 0.015 ? 1.0 : dyRaw < -0.015 ? -1.0 : defaultSign;
    const dyNew = sign * (Math.abs(dyRaw) * 0.35 + dyGeo * 0.65);
    joints[cKey] = [round3(c[0]), round3(clamp(p[1] + dyNew, -0.55, 0.55)), round3(c[2])];
  };
  constrainLink('L_Shoulder', 'L_Elbow', 0.29 * s, -1.0);
  constrainLink('L_Elbow', 'L_Wrist', 0.25 * s, -1.0);
  constrainLink('R_Shoulder', 'R_Elbow', 0.29 * s, 1.0);
  constrainLink('R_Elbow', 'R_Wrist', 0.25 * s, -1.0);
  const lwC = joints.L_Wrist;
  const rwC = joints.R_Wrist;
  const dxWrC = lwC[0] - rwC[0];
  const tKwC = Math.abs(dxWrC) > 1e-4 ? clamp((0 - rwC[0]) / dxWrC, 0, 1) : 0.25;
  joints.Kuchiwari = [
    round3(rwC[0] + tKwC * (lwC[0] - rwC[0])),
    round3(rwC[1] + tKwC * (lwC[1] - rwC[1])),
    round3(rwC[2] + tKwC * (lwC[2] - rwC[2])),
  ];
  joints.Bow_Top = [round3(lwC[0]), round3(lwC[1]), joints.Bow_Top[2]];
  joints.Bow_Bottom = [round3(lwC[0]), round3(lwC[1]), joints.Bow_Bottom[2]];

  const adjShMidY = (joints.L_Shoulder[1] + joints.R_Shoulder[1]) * 0.5;
  const adjShMidZ = (joints.L_Shoulder[2] + joints.R_Shoulder[2]) * 0.5;
  const adjTorsoZ = Math.max(0.15, adjShMidZ - joints.Pelvis[2]);
  const adjTorsoX = (joints.L_Shoulder[0] + joints.R_Shoulder[0]) * 0.5 - joints.Pelvis[0];
  const adjTorsoY = adjShMidY - joints.Pelvis[1];
  let rollDeg = (Math.atan2(adjTorsoX, adjTorsoZ) * 180) / Math.PI;
  let pitchDeg = (Math.atan2(-adjTorsoY, adjTorsoZ) * 180) / Math.PI;

  const shDiffZ = scaled.L_Shoulder[2] - scaled.R_Shoulder[2];
  const elbowDiffZ = scaled.R_Elbow[2] - scaled.L_Elbow[2];
  let shoulderDrawLevel = clamp(elbowDiffZ * 25 + shDiffZ * 15, -10, 10);

  const earShRatio = ((dist3(scaled.L_Ear, scaled.L_Shoulder) + dist3(scaled.R_Ear, scaled.R_Shoulder)) * 0.5) / Math.max(0.25, adjTorsoZ);
  const shLineY = (joints.L_Shoulder[1] + joints.R_Shoulder[1]) * 0.5;
  const oshideYCm = (joints.L_Wrist[1] - shLineY) * 100;
  const torikakeYCm = (joints.R_Wrist[1] - shLineY) * 100;
  const elbowBackCm = (joints.R_Elbow[1] - shLineY - 0.12) * 100;

  const ls2 = obs.lms2d[IDX_L_SHOULDER];
  const rs2 = obs.lms2d[IDX_R_SHOULDER];
  const lh2 = obs.lms2d[IDX_L_HIP];
  const rh2 = obs.lms2d[IDX_R_HIP];
  if (cameraAngle === 'front') {
    const dx2 = ls2.x - rs2.x;
    if (Math.abs(dx2) > 0.05) {
      const sh2Angle = (Math.atan2(ls2.y - rs2.y, Math.abs(dx2)) * 180) / Math.PI;
      shoulderDrawLevel = clamp(-sh2Angle * 0.7 + elbowDiffZ * 12, -10, 10);
    }
    const shM2x = (ls2.x + rs2.x) * 0.5;
    const shM2y = (ls2.y + rs2.y) * 0.5;
    const hpM2x = (lh2.x + rh2.x) * 0.5;
    const hpM2y = (lh2.y + rh2.y) * 0.5;
    const dyT2 = Math.max(0.05, hpM2y - shM2y);
    rollDeg = (Math.atan2(shM2x - hpM2x, dyT2) * 180) / Math.PI;
  } else if (cameraAngle === 'side') {
    const shM2x = (ls2.x + rs2.x) * 0.5;
    const shM2y = (ls2.y + rs2.y) * 0.5;
    const hpM2x = (lh2.x + rh2.x) * 0.5;
    const hpM2y = (lh2.y + rh2.y) * 0.5;
    const dyT2 = Math.max(0.05, hpM2y - shM2y);
    pitchDeg = (Math.atan2(Math.abs(shM2x - hpM2x) * (shM2x > hpM2x ? 1 : -1), dyT2) * 180) / Math.PI;
  }

  const wristSpan = dist3(lWristS, rWristS);
  const shSpanS = Math.max(0.28, dist3(scaled.L_Shoulder, scaled.R_Shoulder));
  const drawRatio = clamp((wristSpan / shSpanS - 2.65) * 14, -20, 20);

  return {
    joints,
    meta: {
      trunk_tilt_pitch: round2(clamp(pitchDeg, -20, 20)),
      trunk_tilt_roll: round2(clamp(rollDeg, -20, 20)),
      shoulder_draw_level: round2(shoulderDrawLevel),
      height_scale: round3(clamp(headS[2] / 1.7, 0.82, 1.22)),
      shoulder_width_scale: round3(clamp(shSpanS / 0.44, 0.82, 1.22)),
      draw_length_ratio: round2(drawRatio),
      torikake_depth: round2(clamp(torikakeYCm * 0.35, -10, 10)),
      elbow_back_depth: round2(clamp(elbowBackCm * 0.35, -10, 10)),
      oshide_angle_y: round2(clamp(oshideYCm * 0.35, -10, 10)),
      ear_shoulder_ratio: round3(earShRatio),
      hakama_interpolated: hakamaInterpolated,
    },
  };
}

interface KaiFeature {
  drawHeight: number;
  bowHeight: number;
  drawWristRel: Vec3;
  drawLengthRatio: number;
}

function kaiPoseFeatures(obs: Observation): KaiFeature | null {
  const w = obs.wlms;
  const mouth = mid3(w[IDX_MOUTH_L], w[IDX_MOUTH_R]);
  const shMid = mid3(w[IDX_L_SHOULDER], w[IDX_R_SHOULDER]);
  const hipMid = mid3(w[IDX_L_HIP], w[IDX_R_HIP]);
  const torso = dist3(shMid, hipMid);
  if (torso <= 1e-4) return null;
  const lw = w[IDX_L_WRIST];
  const rw = w[IDX_R_WRIST];
  return {
    drawHeight: (mouth[1] - rw[1]) / torso,
    bowHeight: (mouth[1] - lw[1]) / torso,
    drawWristRel: scale3(sub3(rw, shMid), 1 / torso),
    drawLengthRatio: dist3(lw, rw) / torso,
  };
}

function detectReleasePeaks(observations: Observation[]): { index: number; tSec: number; speed: number; accel: number }[] {
  if (observations.length < 3) return [];
  const track: Vec3[] = [];
  const timestamps: number[] = [];
  for (const ob of observations) {
    const ls = ob.wlms[IDX_L_SHOULDER];
    const rs = ob.wlms[IDX_R_SHOULDER];
    const rw = ob.wlms[IDX_R_WRIST];
    const shMid = mid3(ls, rs);
    const shW = Math.max(0.18, dist3(ls, rs));
    track.push(scale3(sub3(rw, shMid), 1 / shW));
    timestamps.push(ob.t);
  }
  const speeds = new Array(track.length).fill(0);
  const accels = new Array(track.length).fill(0);
  for (let i = 1; i < track.length; i++) {
    const dt = Math.max(1e-3, timestamps[i] - timestamps[i - 1]);
    speeds[i] = dist3(track[i], track[i - 1]) / dt;
    if (i >= 2) {
      const sdt = Math.max(1e-3, (timestamps[i] - timestamps[i - 2]) * 0.5);
      accels[i] = Math.abs(speeds[i] - speeds[i - 1]) / sdt;
    }
  }
  const spMed = median(speeds.slice(1));
  const spMad = median(speeds.slice(1).map((v) => Math.abs(v - spMed)));
  const acMed = median(accels.slice(2));
  const acMad = median(accels.slice(2).map((v) => Math.abs(v - acMed)));
  const spThr = Math.max(KAI_RELEASE_MIN_SPEED_SW_S, spMed + 4 * spMad);
  const acThr = Math.max(KAI_RELEASE_MIN_ACCEL_SW_S2, acMed + 4 * acMad);

  const peaks: { index: number; tSec: number; speed: number; accel: number }[] = [];
  for (let i = 2; i < track.length - 1; i++) {
    const strength = Math.min(speeds[i] / spThr, accels[i] / acThr);
    if (
      speeds[i] >= spThr &&
      accels[i] >= acThr &&
      strength >= speeds[i - 1] / Math.max(spThr, 1e-3) &&
      strength >= speeds[i + 1] / Math.max(spThr, 1e-3)
    ) {
      peaks.push({ index: i, tSec: timestamps[i], speed: speeds[i], accel: accels[i] });
    }
  }
  return peaks;
}

interface InternalSegment {
  startIdx: number;
  endIdx: number;
  frameIndices: number[];
  releaseIdx: number;
  repIdx: number;
  releaseConfirmed: boolean;
  durationSec: number;
  drawLengthRatio: number;
}

function detectKaiSegments(observations: Observation[]): InternalSegment[] {
  const times = observations.map((o) => o.t);
  const feats = observations.map((o) => kaiPoseFeatures(o));

  // 1) Try release-peak anchored detection (kyudo_biomechanics.py)
  const releasePeaks = detectReleasePeaks(observations);
  const validRatios = feats.filter((f): f is KaiFeature => f !== null).map((f) => f.drawLengthRatio);
  if (releasePeaks.length > 0 && validRatios.length > 0) {
    const maxR = Math.max(...validRatios);
    const thr = maxR * 0.88;
    const qualifies = feats.map((f) => f !== null && f.drawLengthRatio >= thr);
    const segs: InternalSegment[] = [];
    for (const peak of releasePeaks) {
      const rIdx = peak.index;
      const targetIdx = Math.max(0, rIdx - 2);
      const anchors: number[] = [];
      for (let i = 0; i < rIdx; i++) {
        if (qualifies[i] && Math.abs(times[i] - times[targetIdx]) <= 0.45) anchors.push(i);
      }
      if (!anchors.length) continue;
      const endIdx = anchors.reduce((a, b) => (Math.abs(a - targetIdx) <= Math.abs(b - targetIdx) ? a : b));
      let startIdx = endIdx;
      while (startIdx > 0 && qualifies[startIdx - 1]) startIdx--;
      const stable: number[] = [];
      for (let i = startIdx; i <= endIdx; i++) stable.push(i);
      if (stable.length < 2 || times[endIdx] - times[startIdx] < 0.1) continue;
      const repIdx = stable.reduce((a, b) =>
        (feats[a]?.drawLengthRatio ?? 0) >= (feats[b]?.drawLengthRatio ?? 0) ? a : b,
      );
      segs.push({
        startIdx,
        endIdx,
        frameIndices: stable,
        releaseIdx: rIdx,
        repIdx,
        releaseConfirmed: true,
        durationSec: round1(times[endIdx] - times[startIdx]),
        drawLengthRatio: round2(feats[repIdx]?.drawLengthRatio ?? 0),
      });
    }
    if (segs.length > 0) return segs;
  }

  // 2) Drawn-sequence fallback (打起し -> 引分け -> 離れ)
  const valid = feats.map((f, i) => (f ? i : -1)).filter((i) => i >= 0);
  const raised: number[][] = [];
  for (const i of valid) {
    const f = feats[i]!;
    if (Math.min(f.drawHeight, f.bowHeight) < KAI_RAISED_MIN_HEIGHT) continue;
    if (raised.length && times[i] - times[raised[raised.length - 1][raised[raised.length - 1].length - 1]] <= 1.0) {
      raised[raised.length - 1].push(i);
    } else {
      raised.push([i]);
    }
  }
  const pos = (i: number, pool: number[]): Vec3 =>
    medianVec3(pool.filter((j) => Math.abs(times[j] - times[i]) <= 0.25).map((j) => feats[j]!.drawWristRel));

  const segs: InternalSegment[] = [];
  for (let k = 0; k < raised.length; k++) {
    const group = raised[k];
    const limit = k + 1 < raised.length ? raised[k + 1][0] : observations.length;
    const drawn: number[] = [];
    let releaseIdx: number | null = null;
    for (const i of valid) {
      if (i <= group[group.length - 1] || i >= limit) continue;
      const f = feats[i]!;
      if (drawn.length) {
        const before = medianVec3(drawn.slice(-3).map((j) => feats[j]!.drawWristRel));
        const upcoming = valid.filter((j) => j >= i && j < limit).slice(0, 3);
        const after = medianVec3(upcoming.map((j) => feats[j]!.drawWristRel));
        const moved = dist3(f.drawWristRel, before);
        if (Math.min(moved, dist3(after, before)) >= KAI_RELEASE_MIN_MOVE) {
          releaseIdx = i;
          break;
        }
        if (f.bowHeight < KAI_BOW_HAND_MIN_HEIGHT) break;
        drawn.push(i);
      } else if (Math.abs(f.drawHeight) <= KAI_DRAW_LEVEL_TOLERANCE && f.bowHeight >= KAI_BOW_HAND_MIN_HEIGHT) {
        drawn.push(i);
      }
    }
    if (!drawn.length) continue;
    const end = drawn[drawn.length - 1];
    const finalP = medianVec3(drawn.filter((i) => times[end] - times[i] <= 0.5).map((i) => feats[i]!.drawWristRel));
    let first = drawn.length - 1;
    while (first > 0 && dist3(pos(drawn[first - 1], drawn), finalP) <= KAI_SETTLED_RADIUS_RATIO) first--;
    const frames = drawn.slice(first);
    const repPool = frames.slice(Math.floor(frames.length / 2));
    const rep = repPool.reduce((a, b) =>
      dist3(feats[a]!.drawWristRel, pos(a, frames)) <= dist3(feats[b]!.drawWristRel, pos(b, frames)) ? a : b,
    );
    const releaseAt = releaseIdx ?? Math.min(observations.length - 1, end + 1);
    segs.push({
      startIdx: frames[0],
      endIdx: end,
      frameIndices: frames,
      releaseIdx: releaseAt,
      repIdx: rep,
      releaseConfirmed: releaseIdx !== null,
      durationSec: round1(times[end] - times[frames[0]]),
      drawLengthRatio: round2(feats[rep]?.drawLengthRatio ?? 0),
    });
  }
  if (segs.length > 0) return segs;

  // 3) Fallback: max drawLengthRatio window
  if (valid.length === 0) return [];
  const maxIdx = valid.reduce((a, b) => ((feats[a]?.drawLengthRatio ?? 0) >= (feats[b]?.drawLengthRatio ?? 0) ? a : b));
  const maxR = feats[maxIdx]!.drawLengthRatio;
  const stable = valid.filter((i) => (feats[i]?.drawLengthRatio ?? 0) >= maxR * 0.88);
  const startIdx = stable[0] ?? maxIdx;
  const endIdx = stable[stable.length - 1] ?? maxIdx;
  return [
    {
      startIdx,
      endIdx,
      frameIndices: stable.length ? stable : [maxIdx],
      releaseIdx: Math.min(observations.length - 1, endIdx + 1),
      repIdx: maxIdx,
      releaseConfirmed: false,
      durationSec: round1(Math.max(0.4, times[endIdx] - times[startIdx])),
      drawLengthRatio: round2(maxR),
    },
  ];
}

function buildPayloadFromObservations(observations: Observation[], isVideo: boolean): ClientBioPayload {
  // Smooth 3D world landmarks with One Euro Filter across time
  if (isVideo && observations.length >= 3) {
    const ts = observations.map((o) => o.t);
    for (let lmIdx = 0; lmIdx < 33; lmIdx++) {
      const series = observations.map((o) => o.wlms[lmIdx]);
      const smoothed = oneEuroFilter(series, ts, 1.0, 1.0, 1.0);
      for (let f = 0; f < observations.length; f++) {
        observations[f].wlms[lmIdx] = smoothed[f];
      }
    }
  }

  const segments = isVideo ? detectKaiSegments(observations) : [];
  const primarySeg = segments.length
    ? segments.reduce((a, b) => {
        if (a.releaseConfirmed !== b.releaseConfirmed) return a.releaseConfirmed ? a : b;
        if (a.durationSec !== b.durationSec) return a.durationSec >= b.durationSec ? a : b;
        return a.drawLengthRatio >= b.drawLengthRatio ? a : b;
      })
    : null;

  const repIdx = primarySeg ? primarySeg.repIdx : 0;
  const kaiIndices = primarySeg ? primarySeg.frameIndices : [0];
  const repObs = observations[repIdx];
  const cameraAngle = detectCameraAngleFrom2d(repObs.lms2d);

  const finalized = kaiIndices.map((idx) => worldToYumiqaJoints(observations[idx], cameraAngle));
  const repJoints = worldToYumiqaJoints(repObs, cameraAngle);
  const meta = { ...repJoints.meta };

  if (finalized.length >= 2) {
    const keys = [
      'trunk_tilt_pitch',
      'trunk_tilt_roll',
      'shoulder_draw_level',
      'height_scale',
      'shoulder_width_scale',
      'draw_length_ratio',
      'torikake_depth',
      'elbow_back_depth',
      'oshide_angle_y',
    ] as const;
    for (const k of keys) {
      meta[k] = round2(median(finalized.map((f) => Number(f.meta[k]))));
    }
  }

  const kaiDurationSec = primarySeg ? primarySeg.durationSec : 0;
  let swayCm = 0;
  if (kaiIndices.length >= 2) {
    const rwXs = kaiIndices.map((i) => observations[i].wlms[IDX_R_WRIST][0]);
    const rwYs = kaiIndices.map((i) => observations[i].wlms[IDX_R_WRIST][1]);
    const shW = Math.max(0.25, dist3(observations[repIdx].wlms[IDX_L_SHOULDER], observations[repIdx].wlms[IDX_R_SHOULDER]));
    swayCm = round1((Math.hypot(Math.max(...rwXs) - Math.min(...rwXs), Math.max(...rwYs) - Math.min(...rwYs)) / shW) * 38);
  }

  const startEarRatio = Number(worldToYumiqaJoints(observations[0], cameraAngle).meta.ear_shoulder_ratio || 0.3);
  const kaiEarRatio = Number(meta.ear_shoulder_ratio || startEarRatio);
  const shrugDropPct = round1(((startEarRatio - kaiEarRatio) / Math.max(0.05, startEarRatio)) * 100);

  const pitchPenalty = Math.min(20, Math.abs(Number(meta.trunk_tilt_pitch)) * 1.4);
  const rollPenalty = Math.min(20, Math.abs(Number(meta.trunk_tilt_roll)) * 1.8);
  const levelPenalty = Math.min(20, Math.abs(Number(meta.shoulder_draw_level)) * 2.2);
  const shrugPenalty = shrugDropPct > 10 ? Math.min(18, (shrugDropPct - 10) * 0.8) : 0;
  const hayakePenalty = isVideo && kaiDurationSec > 0 && kaiDurationSec < 2.5 ? 12 : 0;

  const baseCore = clamp(Math.round(86 - (pitchPenalty + rollPenalty) * 0.6), 45, 95);
  const baseRelax = clamp(Math.round(85 - shrugPenalty - levelPenalty * 0.5), 45, 95);
  const baseNobiai = clamp(Math.round(84 - hayakePenalty - levelPenalty * 0.4), 45, 95);

  const keyIndices = primarySeg
    ? Array.from(new Set([0, Math.floor(primarySeg.startIdx / 2), primarySeg.repIdx, primarySeg.releaseIdx])).slice(0, 4)
    : [0];

  const kaiSegmentsOut: ClientKaiSegment[] = segments.map((s, idx) => ({
    index: idx + 1,
    start_t_sec: round1(observations[s.startIdx].t),
    end_t_sec: round1(observations[s.endIdx].t),
    release_t_sec: round1(observations[s.releaseIdx].t),
    representative_t_sec: round1(observations[s.repIdx].t),
    b64: observations[s.repIdx].jpegB64,
  }));

  return {
    available: true,
    is_video: isVideo,
    pose_engine: 'mediapipe_browser',
    camera_angle: cameraAngle,
    frames_analyzed: observations.length,
    posture_3d: {
      trunk_tilt_pitch: Number(meta.trunk_tilt_pitch),
      trunk_tilt_roll: Number(meta.trunk_tilt_roll),
      shoulder_draw_level: Number(meta.shoulder_draw_level),
      height_scale: Number(meta.height_scale),
      shoulder_width_scale: Number(meta.shoulder_width_scale),
      draw_length_ratio: Number(meta.draw_length_ratio),
      torikake_depth: Number(meta.torikake_depth),
      elbow_back_depth: Number(meta.elbow_back_depth),
      oshide_angle_y: Number(meta.oshide_angle_y),
      measured_joints_3d: repJoints.joints,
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
      kai_duration_sec: kaiDurationSec,
      hayake_warning: isVideo && kaiDurationSec > 0 && kaiDurationSec < 2.5,
      kai_sway_cm: swayCm,
      shrug_drop_pct: shrugDropPct,
      hakama_interpolated: Boolean(meta.hakama_interpolated),
    },
    physical_scores: {
      '首肩の脱力(僧帽筋)': baseRelax,
      '背中の引き込み(広背筋)': clamp(baseRelax + 2, 45, 95),
      '胸郭の広がり(深呼吸)': clamp(baseNobiai - 1, 45, 95),
      '体幹・丹田の安定': baseCore,
      '手の内の柔らかさ': 72,
      '十文字の伸び合い': baseNobiai,
    },
    keyframes_b64: keyIndices.map((idx) => observations[idx]?.jpegB64 || '').filter(Boolean),
    kai_frame_b64: isVideo ? repObs.jpegB64 : undefined,
    kai_frame_t_sec: isVideo ? round1(repObs.t) : undefined,
    kai_segments: kaiSegmentsOut.length ? kaiSegmentsOut : undefined,
  };
}

function toObservation(
  res: PoseLandmarkerResult,
  canvas: HTMLCanvasElement,
  ctx: CanvasRenderingContext2D,
  tSec: number,
): Observation | null {
  const lm = res.landmarks?.[0];
  if (!lm || lm.length < 29) return null;
  const wlm = res.worldLandmarks?.[0] || lm;
  drawSkeletonOverlay(ctx, canvas.width, canvas.height, lm);
  const jpegB64 = (canvas.toDataURL('image/jpeg', 0.72).split(',')[1] || '');
  return {
    t: tSec,
    lms2d: lm,
    wlms: wlm.map((p) => [p.x, p.y, p.z] as Vec3),
    vis: lm.map((p) => p.visibility ?? 0.5),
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
    const obs = toObservation(landmarker.detect(canvas), canvas, ctx, 0);
    if (!obs) return null;
    return buildPayloadFromObservations([obs], false);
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
    const sampleCount = Math.min(32, Math.max(8, Math.round(duration * 2.5)));
    const scale = Math.min(1, 560 / (video.videoWidth || 560));
    const w = Math.max(64, Math.round((video.videoWidth || 560) * scale));
    const h = Math.max(64, Math.round((video.videoHeight || 360) * scale));

    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;

    const observations: Observation[] = [];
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
      const obs = toObservation(landmarker.detect(canvas), canvas, ctx, t);
      if (obs) observations.push(obs);
    }

    if (observations.length === 0) return null;
    return buildPayloadFromObservations(observations, true);
  } finally {
    URL.revokeObjectURL(url);
  }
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
