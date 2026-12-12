"""
YUMIQA 弓道生体力学（バイオメカニクス）実測解析モジュール

MMPose（ONNX Runtime 版 `rtmlib.Wholebody3d` / RTMW3D-x 133点 + YOLOX-HumanArt）と
MediaPipe PoseLandmarker + OpenCV による動画・画像からの関節座標実測、
袴・道着オクルージョン補間、射法八節キーフレーム（打起し・会・離れ・残心）抽出、
One Euro Filterによる時系列平滑化、ハイブリッド筋活動スコアリング、
および 2視点（正面＋側面/俯瞰）3D座標統合を提供する。
"""

from __future__ import annotations

import math
import os
import threading
import time
import urllib.request
from types import SimpleNamespace
from typing import Any

import numpy as np

try:
    import cv2  # type: ignore
except Exception:  # pragma: no cover - optional runtime dependency fallback
    cv2 = None  # type: ignore

try:
    import mediapipe as mp  # type: ignore
    from mediapipe.tasks import python as _mp_python  # type: ignore
    from mediapipe.tasks.python import vision as _mp_vision  # type: ignore
except Exception:  # pragma: no cover - optional runtime dependency fallback
    mp = None  # type: ignore
    _mp_python = None  # type: ignore
    _mp_vision = None  # type: ignore

try:
    from rtmlib import Wholebody3d as _RtmWholebody3d  # type: ignore
except Exception:  # pragma: no cover - optional runtime dependency fallback
    _RtmWholebody3d = None  # type: ignore


_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_MODEL_PATH = os.path.join(_BASE_DIR, "assets", "models", "pose_landmarker_heavy.task")
_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task"
)

_MODEL_LOCK = threading.Lock()
_CACHED_MODEL_BYTES: bytes | None = None
_POSE_LANDMARK_CONFIDENCE_THRESHOLD = 0.45
_POSE_FILTER_MIN_CUTOFF = 1.0
_POSE_FILTER_BETA = 1.0
_POSE_FILTER_DERIVATIVE_CUTOFF = 1.0

_MMPOSE_LOCK = threading.Lock()
_CACHED_MMPOSE: Any = None
_MMPOSE_INIT_FAILED = False

# MediaPipe Pose 33点ランドマーク番号
_NOSE = 0
_L_EAR = 7
_R_EAR = 8
_MOUTH_L = 9
_MOUTH_R = 10
_L_SHOULDER = 11
_R_SHOULDER = 12
_L_ELBOW = 13
_R_ELBOW = 14
_L_WRIST = 15
_R_WRIST = 16
_L_HIP = 23
_R_HIP = 24
_L_KNEE = 25
_R_KNEE = 26
_L_ANKLE = 27
_R_ANKLE = 28

# MMPose COCO-WholeBody 133点ランドマーク番号
_MM_NOSE = 0
_MM_L_EAR = 3
_MM_R_EAR = 4
_MM_L_SHOULDER = 5
_MM_R_SHOULDER = 6
_MM_L_ELBOW = 7
_MM_R_ELBOW = 8
_MM_L_WRIST = 9
_MM_R_WRIST = 10
_MM_L_HIP = 11
_MM_R_HIP = 12
_MM_L_ANKLE = 15
_MM_R_ANKLE = 16
_MM_L_BIG_TOE = 17
_MM_L_HEEL = 19
_MM_R_BIG_TOE = 20
_MM_R_HEEL = 22
_MM_MOUTH_LEFT = 71  # COCO-WholeBody face keypoints: 23 + 48
_MM_MOUTH_RIGHT = 77  # COCO-WholeBody face keypoints: 23 + 54
_MM_L_HAND_START = 91   # 91..111 (21点: 91=手首根, 95=親指先, 103=中指先, 111=小指先)
_MM_R_HAND_START = 112  # 112..132 (21点)
_MM_HAND_RELATIVE_INDICES = {
    "wrist": 0,
    "thumb_cmc": 1,
    "thumb_mcp": 2,
    "thumb_ip": 3,
    "thumb_tip": 4,
    "index_mcp": 5,
    "index_pip": 6,
    "index_dip": 7,
    "index_tip": 8,
    "middle_mcp": 9,
    "middle_pip": 10,
    "middle_dip": 11,
    "middle_tip": 12,
    "ring_mcp": 13,
    "ring_pip": 14,
    "ring_dip": 15,
    "ring_tip": 16,
    "pinky_mcp": 17,
    "pinky_pip": 18,
    "pinky_dip": 19,
    "pinky_tip": 20,
}
_KUCHIWARI_MIN_LANDMARK_CONFIDENCE = 0.35
_KUCHIWARI_MAX_THUMB_MOUTH_SHOULDER_RATIO = 0.22
_KUCHIWARI_MAX_WRIST_PROXY_SHOULDER_RATIO = 0.55
_KUCHIWARI_MAX_ARROW_MOUTH_SHOULDER_RATIO = 0.12
# 射の順番と手の高さによる会の検出（距離は体幹長比）。撮影方向や会の長さに依存させない
_KAI_RAISED_MIN_HEIGHT = 0.22       # 打起し: 両手首が口よりこれ以上高い
_KAI_DRAW_LEVEL_TOLERANCE = 0.30    # 引分け完了: 妻手首が口の高さ付近
_KAI_BOW_HAND_MIN_HEIGHT = -0.45    # 弓手がこれより下がったら射の終わり
_KAI_RELEASE_MIN_MOVE = 0.30        # 離れ: 妻手が一気に移る距離（体幹長比）
_KAI_SETTLED_RADIUS_RATIO = 0.10    # 離れ直前の位置に収まっている範囲
_KAI_RELEASE_MIN_SPEED_SHOULDER_WIDTHS_S = 0.60
_KAI_RELEASE_MIN_ACCEL_SHOULDER_WIDTHS_S2 = 2.0
_VIDEO_SCAN_FPS = 10.0
_VIDEO_MAX_SCAN_FRAMES = 900
_VIDEO_MAX_SIDE_PX = 800
_KAI_ELBOW_REFERENCE_MIN_SCORE = 0.55
_KAI_ELBOW_VALID_MIN_SCORE = 0.45
_KAI_ELBOW_OUTLIER_MIN_SCORE = 0.35
_KAI_ELBOW_MIN_REFERENCE_FRAMES = 3
_KAI_ELBOW_BONE_LENGTH_TOLERANCE = 0.20
_KAI_ELBOW_SPATIAL_MARGIN_RATIO = 0.08
_KAI_ELBOW_REFERENCE_WINDOW_SEC = 3.0
_KAI_ELBOW_MAX_TEMPORAL_NEIGHBOR_FRAMES = 15
_MM_HAND_LANDMARK_INDICES = {
    side: {
        name: start + offset
        for name, offset in _MM_HAND_RELATIVE_INDICES.items()
    }
    for side, start in (("left", _MM_L_HAND_START), ("right", _MM_R_HAND_START))
}
_MM_HAND_MIN_SCORE = 0.30

MUSCLE_SCORE_KEYS = (
    "首肩の脱力(僧帽筋)",
    "背中の引き込み(広背筋)",
    "胸郭の広がり(深呼吸)",
    "体幹・丹田の安定",
    "手の内の柔らかさ",
    "十文字の伸び合い",
)


def is_mmpose_available() -> bool:
    """MMPose (rtmlib Wholebody3d / ONNX Runtime) が利用可能か返す"""
    return cv2 is not None and _RtmWholebody3d is not None


def is_mediapipe_available() -> bool:
    """OpenCV と MediaPipe Pose Tasks API が利用可能か返す"""
    return cv2 is not None and mp is not None and _mp_vision is not None


def is_cv_pose_available() -> bool:
    """MMPose または MediaPipe Pose のいずれかが利用可能か返す"""
    return is_mmpose_available() or is_mediapipe_available()


def _get_mmpose_wholebody3d():
    """MMPose Wholebody3d (RTMW3D-x) のシングルトンインスタンスを返す"""
    global _CACHED_MMPOSE, _MMPOSE_INIT_FAILED
    if _MMPOSE_INIT_FAILED or not is_mmpose_available():
        return None
    if _CACHED_MMPOSE is not None:
        return _CACHED_MMPOSE
    with _MMPOSE_LOCK:
        if _CACHED_MMPOSE is not None:
            return _CACHED_MMPOSE
        if _MMPOSE_INIT_FAILED:
            return None
        try:
            _CACHED_MMPOSE = _RtmWholebody3d(mode="balanced", backend="onnxruntime", device="cpu")
            return _CACHED_MMPOSE
        except Exception:
            _MMPOSE_INIT_FAILED = True
            return None


def _get_pose_model_bytes() -> bytes | None:
    """非ASCIIパス（日本語フォルダ）でも確実に読み込めるようメモリバッファでモデルを取得"""
    global _CACHED_MODEL_BYTES
    if _CACHED_MODEL_BYTES is not None:
        return _CACHED_MODEL_BYTES
    with _MODEL_LOCK:
        if _CACHED_MODEL_BYTES is not None:
            return _CACHED_MODEL_BYTES
        if not os.path.exists(_MODEL_PATH):
            try:
                os.makedirs(os.path.dirname(_MODEL_PATH), exist_ok=True)
                urllib.request.urlretrieve(_MODEL_URL, _MODEL_PATH)
            except Exception:
                return None
        try:
            with open(_MODEL_PATH, "rb") as f:
                _CACHED_MODEL_BYTES = f.read()
            return _CACHED_MODEL_BYTES
        except Exception:
            return None


def _create_pose_landmarker():
    if not is_mediapipe_available():
        return None
    model_bytes = _get_pose_model_bytes()
    if not model_bytes:
        return None
    options = _mp_vision.PoseLandmarkerOptions(
        base_options=_mp_python.BaseOptions(model_asset_buffer=model_bytes),
        running_mode=_mp_vision.RunningMode.IMAGE,
        num_poses=_MAX_POSES_PER_FRAME,
        min_pose_detection_confidence=0.45,
        min_pose_presence_confidence=0.45,
        min_tracking_confidence=0.45,
    )
    return _mp_vision.PoseLandmarker.create_from_options(options)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def _dist2d(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dist3d(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


def _lm_2d(lms: list[Any], idx: int) -> tuple[float, float, float]:
    lm = lms[idx]
    vis = float(getattr(lm, "visibility", 1.0) or 0.0)
    return float(lm.x), float(lm.y), vis


def _lm_3d(wlms: list[Any], idx: int) -> tuple[np.ndarray, float]:
    lm = wlms[idx]
    vis = float(getattr(lm, "visibility", 1.0) or 0.0)
    return np.array([float(lm.x), float(lm.y), float(lm.z)], dtype=np.float64), vis


def _detect_angle_from_points(
    ls: tuple[float, float, float],
    rs: tuple[float, float, float],
    lh: tuple[float, float, float],
    rh: tuple[float, float, float],
    la: tuple[float, float, float],
    ra: tuple[float, float, float],
    vis_thr: float = 0.4,
    norm_ref: float = 1.0,
) -> tuple[str, float]:
    """2D肩・腰・足首座標比率から撮影アングル（front / side / top / oblique）を判定"""
    sh_span_x = abs(ls[0] - rs[0]) / max(1e-4, norm_ref)
    sh_mid_y = (ls[1] + rs[1]) * 0.5
    if lh[2] >= vis_thr or rh[2] >= vis_thr:
        ref_y = (lh[1] + rh[1]) * 0.5
        torso_h = max(1e-4, abs(ref_y - sh_mid_y) / max(1e-4, norm_ref))
    elif la[2] >= vis_thr or ra[2] >= vis_thr:
        ref_y = (la[1] + ra[1]) * 0.5
        torso_h = max(1e-4, abs(ref_y - sh_mid_y) * 0.48 / max(1e-4, norm_ref))
    else:
        torso_h = max(1e-4, sh_span_x * 1.4)

    ratio = sh_span_x / torso_h
    if (torso_h < 0.09 and sh_span_x > 0.14) or (ratio > 1.45 and sh_span_x > 0.12):
        return "top", 0.78
    if ratio < 0.34:
        return "side", 0.85
    if ratio < 0.62:
        return "oblique", 0.75
    return "front", 0.88


def _detect_camera_angle_from_2d(lms: list[Any]) -> tuple[str, float]:
    return _detect_angle_from_points(
        _lm_2d(lms, _L_SHOULDER),
        _lm_2d(lms, _R_SHOULDER),
        _lm_2d(lms, _L_HIP),
        _lm_2d(lms, _R_HIP),
        _lm_2d(lms, _L_ANKLE),
        _lm_2d(lms, _R_ANKLE),
        vis_thr=0.4,
        norm_ref=1.0,
    )


def _enforce_bone_length_and_2d_consistency(
    joints: dict[str, list[float]],
    scale: float = 1.0,
    right_arm_length_ratios: tuple[float, float] | None = None,
) -> dict[str, list[float]]:
    """
    2D投影（X, Z）をそのまま維持しつつ、解剖学的な上腕・前腕の骨長制約を満たすよう
    奥行き（Y）を幾何学的に補正する（単眼動画の腕の伸縮・奥行き飛びを防止）。
    """
    out = {k: list(v) for k, v in joints.items()}
    s = _clamp(float(scale or 1.0), 0.78, 1.25)

    def _constrain_link(p_key: str, c_key: str, target_len: float, default_sign: float) -> None:
        if p_key not in out or c_key not in out:
            return
        px, py, pz = out[p_key]
        cx, cy, cz = out[c_key]
        dx = cx - px
        dz = cz - pz
        dy_raw = cy - py
        d_xz_sq = dx * dx + dz * dz
        dy_geo = math.sqrt(max(0.0, target_len * target_len - d_xz_sq))
        sign = 1.0 if dy_raw > 0.015 else (-1.0 if dy_raw < -0.015 else default_sign)
        dy_new = sign * (abs(dy_raw) * 0.35 + dy_geo * 0.65)
        out[c_key] = [round(cx, 3), round(_clamp(py + dy_new, -0.55, 0.55), 3), round(cz, 3)]

    _constrain_link("L_Shoulder", "L_Elbow", 0.29 * s, -1.0)
    _constrain_link("L_Elbow", "L_Wrist", 0.25 * s, -1.0)
    if right_arm_length_ratios and "L_Shoulder" in out and "R_Shoulder" in out:
        shoulder_width = _dist3d(
            np.asarray(out["L_Shoulder"], dtype=np.float64),
            np.asarray(out["R_Shoulder"], dtype=np.float64),
        )
        right_upper_length = right_arm_length_ratios[0] * shoulder_width
        right_forearm_length = right_arm_length_ratios[1] * shoulder_width
    else:
        right_upper_length = 0.29 * s
        right_forearm_length = 0.25 * s
    _constrain_link("R_Shoulder", "R_Elbow", right_upper_length, 1.0)
    _constrain_link("R_Elbow", "R_Wrist", right_forearm_length, -1.0)

    if "L_Wrist" in out and "R_Wrist" in out:
        lw = out["L_Wrist"]
        rw = out["R_Wrist"]
        dx_wr = lw[0] - rw[0]
        t_kw = _clamp((0.0 - rw[0]) / dx_wr, 0.0, 1.0) if abs(dx_wr) > 1e-4 else 0.25
        out["Kuchiwari"] = [
            round(rw[0] + t_kw * (lw[0] - rw[0]), 3),
            round(rw[1] + t_kw * (lw[1] - rw[1]), 3),
            round(rw[2] + t_kw * (lw[2] - rw[2]), 3),
        ]
        if "Bow_Top" in out:
            out["Bow_Top"] = [round(lw[0], 3), round(lw[1], 3), round(out["Bow_Top"][2], 3)]
        if "Bow_Bottom" in out:
            out["Bow_Bottom"] = [round(lw[0], 3), round(lw[1], 3), round(out["Bow_Bottom"][2], 3)]
    return out


def _finalize_joints_and_metrics(
    aligned: dict[str, np.ndarray],
    vis: dict[str, float],
    pts2d_norm: dict[str, tuple[float, float, float]],
    camera_angle: str,
    vis_thr_hip: float = 0.42,
    vis_thr_ank: float = 0.38,
    extra_metrics: dict[str, Any] | None = None,
    right_arm_length_ratios: tuple[float, float] | None = None,
) -> tuple[dict[str, list[float]], dict[str, Any]]:
    """
    共通3D座標系（+X=押手/左, -X=妻手/右, -Y=射手前面, +Y=背中側, +Z=上）の関節点群から、
    袴オクルージョン補間、猫背を防ぐ耳軸ベースの頸・頭部整列、和弓/矢/口割の付与、物理指標算出を行う。
    """
    hakama_interpolated = False
    hips_visible = (vis.get("L_Hip", 0.0) >= vis_thr_hip and vis.get("R_Hip", 0.0) >= vis_thr_hip)
    ankles_visible = (vis.get("L_Ankle", 0.0) >= vis_thr_ank and vis.get("R_Ankle", 0.0) >= vis_thr_ank)

    sh_mid = (aligned["L_Shoulder"] + aligned["R_Shoulder"]) * 0.5
    sh_width = max(0.28, abs(float(aligned["L_Shoulder"][0] - aligned["R_Shoulder"][0])))

    if not hips_visible:
        hakama_interpolated = True
        torso_len = 0.50 * (sh_width / 0.42)
        pelvis_est = sh_mid - np.array([0.0, 0.0, torso_len])
        aligned["L_Hip"] = pelvis_est + np.array([0.32 * sh_width, 0.0, -0.04])
        aligned["R_Hip"] = pelvis_est + np.array([-0.32 * sh_width, 0.0, -0.04])

    hip_mid = (aligned["L_Hip"] + aligned["R_Hip"]) * 0.5

    if not ankles_visible:
        hakama_interpolated = True
        leg_len = max(0.84, _dist3d(sh_mid, hip_mid) * 1.85)
        foot_spread = max(0.42, sh_width * 1.05)
        aligned["L_Ankle"] = np.array([hip_mid[0] + foot_spread, hip_mid[1], hip_mid[2] - leg_len])
        aligned["R_Ankle"] = np.array([hip_mid[0] - foot_spread, hip_mid[1], hip_mid[2] - leg_len])

    # 足元最低点 z=0.0, 腰X・Y中心=0.0 に平行移動
    origin = np.array(
        [hip_mid[0], hip_mid[1], min(float(aligned["L_Ankle"][2]), float(aligned["R_Ankle"][2]))],
        dtype=np.float64,
    )
    shifted = {k: val - origin for k, val in aligned.items()}

    # 解剖学的比率で全身スケール正規化（頭頂付近 ~1.68m）
    ear_mid_sh = (shifted["L_Ear"] + shifted["R_Ear"]) * 0.5
    est_height = max(1.28, float(ear_mid_sh[2]) + 0.14)
    scale = _clamp(1.68 / est_height, 0.85, 1.20)
    scaled = {k: val * scale for k, val in shifted.items()}

    sh_mid_s = (scaled["L_Shoulder"] + scaled["R_Shoulder"]) * 0.5
    hip_mid_s = (scaled["L_Hip"] + scaled["R_Hip"]) * 0.5
    ear_mid_s = (scaled["L_Ear"] + scaled["R_Ear"]) * 0.5

    # 【猫背/縮小防止】頭部は鼻（前面へ突出＆低い）ではなく両耳中点（環椎後頭関節軸）を基準に配置し、
    # 頸〜頭の高さを十分な解剖学的比率（肩中点+0.09m → 頭+0.19m）でまっすぐ伸ばす
    chest_s = hip_mid_s * 0.30 + sh_mid_s * 0.70
    neck_s = np.array([
        float(sh_mid_s[0]),
        float(sh_mid_s[1] * 0.75 + chest_s[1] * 0.25),
        float(sh_mid_s[2]) + 0.09 * scale,
    ], dtype=np.float64)
    # 頭部の過度な前方飛び出し（猫背見え）を抑えつつ、自然な傾斜は保持
    head_dx = _clamp(float(ear_mid_s[0] - neck_s[0]), -0.08, 0.08)
    head_dy = _clamp(float(ear_mid_s[1] - neck_s[1]) * 0.45, -0.05, 0.05)
    head_z = max(float(ear_mid_s[2]) + 0.07 * scale, float(neck_s[2]) + 0.19 * scale)
    head_s = np.array([float(neck_s[0]) + head_dx, float(neck_s[1]) + head_dy, head_z], dtype=np.float64)

    l_wrist_s = scaled["L_Wrist"]
    r_wrist_s = scaled["R_Wrist"]

    # 口割: 矢（L_Wrist〜R_Wrist）上で顔（x≈0）付近の点
    dx_wr = float(l_wrist_s[0] - r_wrist_s[0])
    t_kw = _clamp((0.0 - float(r_wrist_s[0])) / dx_wr, 0.0, 1.0) if abs(dx_wr) > 1e-4 else 0.25
    kuchiwari_s = r_wrist_s + t_kw * (l_wrist_s - r_wrist_s)

    bow_h_scale = _clamp(float(head_s[2]) / 1.70, 0.85, 1.20)
    bow_top_s = l_wrist_s + np.array([0.0, 0.0, 0.82 * bow_h_scale])
    bow_bot_s = l_wrist_s + np.array([0.0, 0.0, -1.25 * bow_h_scale])

    joints = {
        "Head": [round(float(x), 3) for x in head_s],
        "Neck": [round(float(x), 3) for x in neck_s],
        "Chest": [round(float(x), 3) for x in chest_s],
        "Pelvis": [round(float(x), 3) for x in hip_mid_s],
        "L_Shoulder": [round(float(x), 3) for x in scaled["L_Shoulder"]],
        "L_Elbow": [round(float(x), 3) for x in scaled["L_Elbow"]],
        "L_Wrist": [round(float(x), 3) for x in l_wrist_s],
        "R_Shoulder": [round(float(x), 3) for x in scaled["R_Shoulder"]],
        "R_Elbow": [round(float(x), 3) for x in scaled["R_Elbow"]],
        "R_Wrist": [round(float(x), 3) for x in r_wrist_s],
        "L_Hip": [round(float(x), 3) for x in scaled["L_Hip"]],
        "L_Foot": [round(float(x), 3) for x in scaled["L_Ankle"]],
        "R_Hip": [round(float(x), 3) for x in scaled["R_Hip"]],
        "R_Foot": [round(float(x), 3) for x in scaled["R_Ankle"]],
        "Bow_Top": [round(float(x), 3) for x in bow_top_s],
        "Bow_Bottom": [round(float(x), 3) for x in bow_bot_s],
        "Kuchiwari": [round(float(x), 3) for x in kuchiwari_s],
    }
    joints = _enforce_bone_length_and_2d_consistency(
        joints,
        scale=scale,
        right_arm_length_ratios=right_arm_length_ratios,
    )

    # 3D・2Dから物理パラメータ算出
    torso_vec = sh_mid_s - hip_mid_s
    torso_z = max(0.15, float(torso_vec[2]))
    roll_deg = math.degrees(math.atan2(float(torso_vec[0]), torso_z))
    pitch_deg = math.degrees(math.atan2(-float(torso_vec[1]), torso_z))

    sh_diff_z = float(scaled["L_Shoulder"][2] - scaled["R_Shoulder"][2])
    elbow_diff_z = float(scaled["R_Elbow"][2] - scaled["L_Elbow"][2])
    shoulder_draw_level = _clamp((elbow_diff_z * 25.0) + (sh_diff_z * 15.0), -10.0, 10.0)

    l_ear_sh = _dist3d(scaled["L_Ear"], scaled["L_Shoulder"])
    r_ear_sh = _dist3d(scaled["R_Ear"], scaled["R_Shoulder"])
    ear_sh_ratio = ((l_ear_sh + r_ear_sh) * 0.5) / max(0.25, torso_z)

    sh_line_y = float((scaled["L_Shoulder"][1] + scaled["R_Shoulder"][1]) * 0.5)
    oshide_y_cm = (float(l_wrist_s[1]) - sh_line_y) * 100.0
    torikake_y_cm = (float(r_wrist_s[1]) - sh_line_y) * 100.0
    elbow_back_cm = (float(scaled["R_Elbow"][1]) - sh_line_y - 0.12) * 100.0

    ls2 = pts2d_norm["L_Shoulder"]
    rs2 = pts2d_norm["R_Shoulder"]
    lh2 = pts2d_norm["L_Hip"]
    rh2 = pts2d_norm["R_Hip"]
    if camera_angle == "front":
        dx2 = ls2[0] - rs2[0]
        if abs(dx2) > 0.05:
            sh2_angle = math.degrees(math.atan2(ls2[1] - rs2[1], abs(dx2)))
            shoulder_draw_level = _clamp(-sh2_angle * 0.7 + elbow_diff_z * 12.0, -10.0, 10.0)
        sh_m2 = ((ls2[0] + rs2[0]) * 0.5, (ls2[1] + rs2[1]) * 0.5)
        hp_m2 = ((lh2[0] + rh2[0]) * 0.5, (lh2[1] + rh2[1]) * 0.5)
        dy_t2 = max(0.05, hp_m2[1] - sh_m2[1])
        roll_deg = math.degrees(math.atan2(sh_m2[0] - hp_m2[0], dy_t2))
    elif camera_angle == "side":
        sh_m2 = ((ls2[0] + rs2[0]) * 0.5, (ls2[1] + rs2[1]) * 0.5)
        hp_m2 = ((lh2[0] + rh2[0]) * 0.5, (lh2[1] + rh2[1]) * 0.5)
        dy_t2 = max(0.05, hp_m2[1] - sh_m2[1])
        pitch_deg = math.degrees(math.atan2(abs(sh_m2[0] - hp_m2[0]) * (1 if sh_m2[0] > hp_m2[0] else -1), dy_t2))

    wrist_span = _dist3d(l_wrist_s, r_wrist_s)
    sh_span_s = max(0.28, _dist3d(scaled["L_Shoulder"], scaled["R_Shoulder"]))
    draw_ratio = _clamp((wrist_span / sh_span_s - 2.65) * 14.0, -20.0, 20.0)

    meta: dict[str, Any] = {
        "trunk_tilt_pitch": round(_clamp(pitch_deg, -20.0, 20.0), 2),
        "trunk_tilt_roll": round(_clamp(roll_deg, -20.0, 20.0), 2),
        "shoulder_draw_level": round(shoulder_draw_level, 2),
        "height_scale": round(_clamp(float(head_s[2]) / 1.70, 0.82, 1.22), 3),
        "shoulder_width_scale": round(_clamp(sh_span_s / 0.44, 0.82, 1.22), 3),
        "draw_length_ratio": round(draw_ratio, 2),
        "torikake_depth": round(_clamp(torikake_y_cm * 0.35, -10.0, 10.0), 2),
        "elbow_back_depth": round(_clamp(elbow_back_cm * 0.35, -10.0, 10.0), 2),
        "oshide_angle_y": round(_clamp(oshide_y_cm * 0.35, -10.0, 10.0), 2),
        "ear_shoulder_ratio": round(ear_sh_ratio, 3),
        "wrist_span_norm": round(wrist_span / sh_span_s, 3),
        "hakama_interpolated": hakama_interpolated,
        "pose_visibility_avg": round(
            float(np.mean([vis.get(k, 0.0) for k in ("L_Shoulder", "R_Shoulder", "L_Elbow", "R_Elbow", "L_Wrist", "R_Wrist")])),
            3,
        ),
    }
    if extra_metrics:
        meta.update(extra_metrics)
    return joints, meta


def _align_body_yaw(
    raw: dict[str, np.ndarray],
    vis: dict[str, float],
    camera_angle: str,
) -> dict[str, np.ndarray]:
    """
    撮影角度が正面から斜め・真横にズレても骨格が破綻・反転しないよう、
    両肩ベクトルと両腰ベクトルの加重平均で体幹Yaw軸を安定整列し、
    押手(L_Wrist)が常に +X 方向となる向きに一貫化する。
    """
    sh_vec = raw["L_Shoulder"] - raw["R_Shoulder"]
    axis_vec = sh_vec.copy()
    if vis.get("L_Hip", 0.0) >= 0.30 and vis.get("R_Hip", 0.0) >= 0.30:
        hip_vec = raw["L_Hip"] - raw["R_Hip"]
        if float(np.dot(sh_vec[:2], hip_vec[:2])) > 0.0:
            axis_vec = 0.65 * sh_vec + 0.35 * hip_vec

    # 真横(side)等で両肩水平長が極端に小さい場合は、矢筋(R_Wrist -> L_Wrist)方向で +X 軸を補完
    if float(np.hypot(axis_vec[0], axis_vec[1])) < 0.12 and "L_Wrist" in raw and "R_Wrist" in raw:
        arr_vec = raw["L_Wrist"] - raw["R_Wrist"]
        if float(np.hypot(arr_vec[0], arr_vec[1])) > 0.15:
            axis_vec = arr_vec

    if math.hypot(float(axis_vec[0]), float(axis_vec[1])) > 1e-4:
        theta = math.atan2(float(axis_vec[1]), float(axis_vec[0]))
        if camera_angle == "front":
            max_rad = math.radians(55.0)
            theta = max(-max_rad, min(max_rad, theta))
        c, s = math.cos(-theta), math.sin(-theta)
        rot = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
        aligned = {k: rot @ val for k, val in raw.items()}
    else:
        aligned = {k: val.copy() for k, val in raw.items()}

    # 押手(L_Wrist)は常に的側(+X)にある。奥行きノイズ等で180度裏返った場合のみ補正
    lw_x = float(aligned["L_Wrist"][0])
    rw_x = float(aligned["R_Wrist"][0])
    if lw_x < rw_x - 0.08 or (abs(lw_x - rw_x) <= 0.08 and aligned["L_Shoulder"][0] < aligned["R_Shoulder"][0]):
        flip = np.array([-1.0, -1.0, 1.0], dtype=np.float64)
        aligned = {k: val * flip for k, val in aligned.items()}
    return aligned


def _world_to_yumiqa_joints(
    wlms: list[Any],
    lms2d: list[Any],
    camera_angle: str,
) -> tuple[dict[str, list[float]], dict[str, Any]]:
    """MediaPipe world_landmarks を YUMIQA 3D座標系に変換"""
    mp_map = {
        "Nose": _NOSE,
        "L_Ear": _L_EAR,
        "R_Ear": _R_EAR,
        "L_Shoulder": _L_SHOULDER,
        "R_Shoulder": _R_SHOULDER,
        "L_Elbow": _L_ELBOW,
        "R_Elbow": _R_ELBOW,
        "L_Wrist": _L_WRIST,
        "R_Wrist": _R_WRIST,
        "L_Hip": _L_HIP,
        "R_Hip": _R_HIP,
        "L_Ankle": _L_ANKLE,
        "R_Ankle": _R_ANKLE,
    }
    raw: dict[str, np.ndarray] = {}
    vis: dict[str, float] = {}
    pts2d: dict[str, tuple[float, float, float]] = {}
    for name, idx in mp_map.items():
        p, v = _lm_3d(wlms, idx)
        raw[name] = np.array([p[0], p[2], -p[1]], dtype=np.float64)
        vis[name] = v
        pts2d[name] = _lm_2d(lms2d, idx)

    aligned = _align_body_yaw(raw, vis, camera_angle)

    return _finalize_joints_and_metrics(aligned, vis, pts2d, camera_angle)


def _mmpose_to_yumiqa_joints(
    kpts3d: np.ndarray,
    kpts2d: np.ndarray,
    scores: np.ndarray,
    img_w: int,
    img_h: int,
    right_arm_length_ratios: tuple[float, float] | None = None,
) -> tuple[dict[str, list[float]], dict[str, Any], str]:
    """
    MMPose Wholebody3d (133点: COCO-WholeBody) 出力を YUMIQA 3D座標系に変換し、
    手の内（指の開き具合）や足（踵・つま先）などの詳細指標も抽出する。
    kpts2d: 画像ピクセル座標 (133, 2)
    kpts3d[:, 2]: カメラ向き相対奥行き m（+Zがカメラ手前、-Zが奥）
    """
    mm_map = {
        "Nose": _MM_NOSE,
        "L_Ear": _MM_L_EAR,
        "R_Ear": _MM_R_EAR,
        "L_Shoulder": _MM_L_SHOULDER,
        "R_Shoulder": _MM_R_SHOULDER,
        "L_Elbow": _MM_L_ELBOW,
        "R_Elbow": _MM_R_ELBOW,
        "L_Wrist": _MM_L_WRIST,
        "R_Wrist": _MM_R_WRIST,
        "L_Hip": _MM_L_HIP,
        "R_Hip": _MM_R_HIP,
        "L_Ankle": _MM_L_ANKLE,
        "R_Ankle": _MM_R_ANKLE,
    }
    pts2d_norm: dict[str, tuple[float, float, float]] = {}
    vis: dict[str, float] = {}
    for name, idx in mm_map.items():
        sc_v = float(scores[idx])
        vis[name] = sc_v
        pts2d_norm[name] = (float(kpts2d[idx, 0]) / max(1, img_w), float(kpts2d[idx, 1]) / max(1, img_h), sc_v)

    cam_angle, _ = _detect_angle_from_points(
        pts2d_norm["L_Shoulder"],
        pts2d_norm["R_Shoulder"],
        pts2d_norm["L_Hip"],
        pts2d_norm["R_Hip"],
        pts2d_norm["L_Ankle"],
        pts2d_norm["R_Ankle"],
        vis_thr=0.32,
        norm_ref=1.0,
    )

    # 画像ピクセル座標 (kpts2d) からメートルスケールへの等方変換係数を算出（斜め撮影でも縮まない縦長優先）
    sh_mid_2d = (kpts2d[_MM_L_SHOULDER] + kpts2d[_MM_R_SHOULDER]) * 0.5
    ank_mid_2d = (kpts2d[_MM_L_ANKLE] + kpts2d[_MM_R_ANKLE]) * 0.5
    hip_mid_2d = (kpts2d[_MM_L_HIP] + kpts2d[_MM_R_HIP]) * 0.5
    ear_mid_2d = (kpts2d[_MM_L_EAR] + kpts2d[_MM_R_EAR]) * 0.5
    if vis["L_Ankle"] >= 0.30 and vis["R_Ankle"] >= 0.30 and abs(float(ank_mid_2d[1] - sh_mid_2d[1])) > 40.0:
        px_per_m = abs(float(ank_mid_2d[1] - sh_mid_2d[1])) / 1.32
    elif vis["L_Hip"] >= 0.32 and vis["R_Hip"] >= 0.32 and abs(float(hip_mid_2d[1] - sh_mid_2d[1])) > 25.0:
        px_per_m = abs(float(hip_mid_2d[1] - sh_mid_2d[1])) / 0.50
    elif (vis["L_Ear"] >= 0.30 or vis["R_Ear"] >= 0.30) and abs(float(sh_mid_2d[1] - ear_mid_2d[1])) > 18.0:
        px_per_m = abs(float(sh_mid_2d[1] - ear_mid_2d[1])) / 0.24
    else:
        sh_px = max(35.0, float(np.linalg.norm(kpts2d[_MM_L_SHOULDER] - kpts2d[_MM_R_SHOULDER])))
        px_per_m = sh_px / 0.44
    m_per_px = 1.0 / max(20.0, px_per_m)

    # アングル別の3D座標復元（正面/斜め/背面・真横・真上俯瞰のすべてに対応）
    raw: dict[str, np.ndarray] = {}
    if cam_angle == "top":
        # 真上撮影: 画像(x, y)は水平面(X, Y)、Zは人体基準高さ＋相対奥行き
        sh_px = max(30.0, float(np.linalg.norm(kpts2d[_MM_L_SHOULDER] - kpts2d[_MM_R_SHOULDER])))
        top_m_per_px = 0.44 / sh_px
        default_z = {
            "Nose": 1.63, "L_Ear": 1.61, "R_Ear": 1.61,
            "L_Shoulder": 1.42, "R_Shoulder": 1.42,
            "L_Elbow": 1.48, "R_Elbow": 1.49,
            "L_Wrist": 1.53, "R_Wrist": 1.53,
            "L_Hip": 0.89, "R_Hip": 0.89,
            "L_Ankle": 0.0, "R_Ankle": 0.0,
        }
        sh_z_ref = float((kpts3d[_MM_L_SHOULDER, 2] + kpts3d[_MM_R_SHOULDER, 2]) * 0.5)
        for name, idx in mm_map.items():
            x_m = float(kpts2d[idx, 0]) * top_m_per_px
            y_m = float(kpts2d[idx, 1]) * top_m_per_px
            dz_rel = _clamp((sh_z_ref - float(kpts3d[idx, 2])) * 0.25, -0.15, 0.15)
            z_m = default_z.get(name, 1.0) + dz_rel
            raw[name] = np.array([x_m, y_m, z_m], dtype=np.float64)
    elif cam_angle == "side":
        # 真横撮影（的正面 / 勝手側）: 画像Xは射手の前後(Y)、画像Yは高さ(Z)、kpts3d[:,2]が左右(+X/-X)
        nose_dx = float(kpts2d[_MM_NOSE, 0] - hip_mid_2d[0])
        y_sign = -1.0 if nose_dx >= 0.0 else 1.0  # 顔が向いている方向を射手前面(-Y)へ
        for name, idx in mm_map.items():
            y_m = y_sign * float(kpts2d[idx, 0] - hip_mid_2d[0]) * m_per_px
            z_m = -float(kpts2d[idx, 1]) * m_per_px
            x_m = float(kpts3d[idx, 2]) * 0.85
            raw[name] = np.array([x_m, y_m, z_m], dtype=np.float64)
        # 真横で左右の肩幅が潰れている場合、解剖学的左右幅・矢筋方向を補完
        if abs(float(raw["L_Shoulder"][0] - raw["R_Shoulder"][0])) < 0.22:
            raw["L_Shoulder"][0] = 0.21
            raw["R_Shoulder"][0] = -0.21
            raw["L_Hip"][0] = 0.13
            raw["R_Hip"][0] = -0.13
            raw["L_Ankle"][0] = max(0.28, float(raw["L_Ankle"][0]))
            raw["R_Ankle"][0] = min(-0.28, float(raw["R_Ankle"][0]))
            if float(raw["L_Wrist"][0]) < 0.45:
                raw["L_Wrist"][0] = 0.88
            if float(raw["L_Elbow"][0]) < 0.25:
                raw["L_Elbow"][0] = 0.55
            if abs(float(raw["R_Wrist"][0])) > 0.35:
                raw["R_Wrist"][0] = -0.18
    else:
        # 正面 / 斜め / 背面: 画像X=左右(X), 画像Y=高さ(Z), kpts3d[:,2]=奥行き(Y)
        for name, idx in mm_map.items():
            x_m = float(kpts2d[idx, 0]) * m_per_px
            z_m = -float(kpts2d[idx, 1]) * m_per_px
            y_m = -float(kpts3d[idx, 2]) * 0.85
            raw[name] = np.array([x_m, y_m, z_m], dtype=np.float64)

    aligned = _align_body_yaw(raw, vis, cam_angle)

    # 斜め撮影で2D水平幅が遠近縮み(cosθ)している場合、Yaw整列後に肩幅が極端に狭い分だけX軸を自然比例へ復元
    sh_dx_aligned = abs(float(aligned["L_Shoulder"][0] - aligned["R_Shoulder"][0]))
    if cam_angle == "oblique" and 0.05 < sh_dx_aligned < 0.34:
        x_boost = _clamp(0.40 / sh_dx_aligned, 1.0, 1.85)
        sh_x_mid = (float(aligned["L_Shoulder"][0]) + float(aligned["R_Shoulder"][0])) * 0.5
        for k in aligned:
            aligned[k][0] = sh_x_mid + (aligned[k][0] - sh_x_mid) * x_boost

    # MMPose WholeBody 固有指標：押手の手の内（親指・中指・小指の広がり）＆足踏み重心（踵・つま先）
    extra: dict[str, Any] = {}
    lh_scores = scores[_MM_L_HAND_START : _MM_L_HAND_START + 21]
    if float(np.mean(lh_scores)) >= 0.30:
        lh_wrist = kpts2d[_MM_L_HAND_START]
        lh_thumb = kpts2d[_MM_L_HAND_START + 4]
        lh_mid = kpts2d[_MM_L_HAND_START + 12]
        lh_pinky = kpts2d[_MM_L_HAND_START + 20]
        palm_len = max(6.0, float(np.linalg.norm(lh_mid - lh_wrist)))
        thumb_mid_ratio = float(np.linalg.norm(lh_thumb - lh_mid)) / palm_len
        pinky_span_ratio = float(np.linalg.norm(lh_pinky - lh_wrist)) / palm_len
        # 手の内が丸く柔らかいと親指-中指適度な輪(0.35~0.75)を保ち、握り潰すと潰れる
        tenouchi_soft = _clamp(88.0 - abs(thumb_mid_ratio - 0.55) * 42.0 - max(0.0, 0.65 - pinky_span_ratio) * 20.0, 45.0, 95.0)
        extra["mmpose_tenouchi_score"] = round(tenouchi_soft, 1)

    if scores[_MM_L_HEEL] >= 0.25 and scores[_MM_L_BIG_TOE] >= 0.25:
        heel_y = (float(kpts2d[_MM_L_HEEL, 1]) + float(kpts2d[_MM_R_HEEL, 1])) * 0.5
        toe_y = (float(kpts2d[_MM_L_BIG_TOE, 1]) + float(kpts2d[_MM_R_BIG_TOE, 1])) * 0.5
        extra["foot_stance_px_diff"] = round(toe_y - heel_y, 1)

    joints, meta = _finalize_joints_and_metrics(
        aligned,
        vis,
        pts2d_norm,
        cam_angle,
        vis_thr_hip=0.35,
        vis_thr_ank=0.30,
        extra_metrics=extra,
        right_arm_length_ratios=right_arm_length_ratios,
    )
    return joints, meta, cam_angle


def _draw_skeleton_overlay_jpeg(
    frame_bgr: np.ndarray,
    label: str,
    mp_lms2d: list[Any] | None = None,
    mm_kpts2d: np.ndarray | None = None,
    mm_scores: np.ndarray | None = None,
    mm_corrected_indices: set[int] | None = None,
) -> bytes | None:
    """キーフレーム画像に検出骨格ライン（MMPose 133点優先 / MediaPipe 33点）とラベルを描画"""
    if cv2 is None or frame_bgr is None:
        return None
    img = frame_bgr.copy()
    h, w = img.shape[:2]
    max_w = 720
    scale = 1.0
    if w > max_w:
        scale = max_w / float(w)
        img = cv2.resize(img, (max_w, int(h * scale)))
        h, w = img.shape[:2]

    if mm_kpts2d is not None and mm_scores is not None:
        corrected_indices = mm_corrected_indices or set()

        def _mm_point_visible(idx: int) -> bool:
            return float(mm_scores[idx]) >= 0.28 or idx in corrected_indices

        pairs = (
            (_MM_L_SHOULDER, _MM_R_SHOULDER, (180, 220, 110)),
            (_MM_L_SHOULDER, _MM_L_ELBOW, (220, 140, 80)),
            (_MM_L_ELBOW, _MM_L_WRIST, (220, 140, 80)),
            (_MM_R_SHOULDER, _MM_R_ELBOW, (80, 165, 235)),
            (_MM_R_ELBOW, _MM_R_WRIST, (80, 165, 235)),
            (_MM_L_SHOULDER, _MM_L_HIP, (170, 180, 175)),
            (_MM_R_SHOULDER, _MM_R_HIP, (170, 180, 175)),
            (_MM_L_HIP, _MM_R_HIP, (170, 180, 175)),
            (_MM_L_HIP, _MM_L_ANKLE, (150, 160, 155)),
            (_MM_R_HIP, _MM_R_ANKLE, (150, 160, 155)),
            (_MM_L_WRIST, _MM_R_WRIST, (80, 210, 240)),
        )
        for i, j, col in pairs:
            if _mm_point_visible(i) and _mm_point_visible(j):
                p1 = (int(mm_kpts2d[i, 0] * scale), int(mm_kpts2d[i, 1] * scale))
                p2 = (int(mm_kpts2d[j, 0] * scale), int(mm_kpts2d[j, 1] * scale))
                cv2.line(img, p1, p2, col, 2)
        for idx in (_MM_L_EAR, _MM_R_EAR, _MM_L_SHOULDER, _MM_R_SHOULDER, _MM_L_ELBOW, _MM_R_ELBOW, _MM_L_WRIST, _MM_R_WRIST):
            if _mm_point_visible(idx):
                cv2.circle(img, (int(mm_kpts2d[idx, 0] * scale), int(mm_kpts2d[idx, 1] * scale)), 4, (60, 230, 160), -1)
        # 両手指先ポイントも表示（手の内・取り懸け確認用）
        for h_base in (_MM_L_HAND_START, _MM_R_HAND_START):
            for tip_off in (0, 4, 8, 12, 16, 20):
                hi = h_base + tip_off
                if float(mm_scores[hi]) >= 0.30:
                    cv2.circle(img, (int(mm_kpts2d[hi, 0] * scale), int(mm_kpts2d[hi, 1] * scale)), 2, (255, 210, 90), -1)
    elif mp_lms2d is not None:
        pairs = (
            (_L_SHOULDER, _R_SHOULDER, (180, 220, 110)),
            (_L_SHOULDER, _L_ELBOW, (220, 140, 80)),
            (_L_ELBOW, _L_WRIST, (220, 140, 80)),
            (_R_SHOULDER, _R_ELBOW, (80, 165, 235)),
            (_R_ELBOW, _R_WRIST, (80, 165, 235)),
            (_L_SHOULDER, _L_HIP, (170, 180, 175)),
            (_R_SHOULDER, _R_HIP, (170, 180, 175)),
            (_L_HIP, _R_HIP, (170, 180, 175)),
            (_L_WRIST, _R_WRIST, (80, 210, 240)),
        )
        for i, j, col in pairs:
            p1, p2 = mp_lms2d[i], mp_lms2d[j]
            if (getattr(p1, "visibility", 1.0) or 0.0) >= 0.3 and (getattr(p2, "visibility", 1.0) or 0.0) >= 0.3:
                cv2.line(img, (int(p1.x * w), int(p1.y * h)), (int(p2.x * w), int(p2.y * h)), col, 2)
        for idx in (_L_EAR, _R_EAR, _L_SHOULDER, _R_SHOULDER, _L_ELBOW, _R_ELBOW, _L_WRIST, _R_WRIST):
            pt = mp_lms2d[idx]
            if (getattr(pt, "visibility", 1.0) or 0.0) >= 0.3:
                cv2.circle(img, (int(pt.x * w), int(pt.y * h)), 4, (60, 230, 160), -1)

    cv2.rectangle(img, (8, 8), (240, 36), (20, 24, 22), -1)
    cv2.putText(img, label, (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (235, 245, 240), 2, cv2.LINE_AA)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    return bytes(buf) if ok else None


def _compute_reliability_map(camera_angle: str, fusion_mode: str, avg_vis: float) -> dict[str, str]:
    if fusion_mode == "dual_view":
        return {
            "trunk_pitch": "実測(2視点)",
            "trunk_roll": "実測(2視点)",
            "shoulder_level": "実測(2視点)",
            "depth_yaju": "実測(2視点)",
            "confidence_label": f"高（2視点統合 / 可視度 {avg_vis:.0%}）",
        }
    if camera_angle == "side":
        return {
            "trunk_pitch": "実測(的正面)",
            "trunk_roll": "参考推定",
            "shoulder_level": "参考推定",
            "depth_yaju": "実測(的正面)",
            "confidence_label": f"中〜高（的正面・前後軸実測 / 可視度 {avg_vis:.0%}）",
        }
    if camera_angle == "top":
        return {
            "trunk_pitch": "参考推定",
            "trunk_roll": "参考推定",
            "shoulder_level": "参考推定",
            "depth_yaju": "実測(俯瞰)",
            "confidence_label": f"中〜高（真上俯瞰・矢筋実測 / 可視度 {avg_vis:.0%}）",
        }
    if camera_angle == "oblique":
        return {
            "trunk_pitch": "実測(斜め)",
            "trunk_roll": "実測(斜め)",
            "shoulder_level": "実測(斜め)",
            "depth_yaju": "準実測(斜め)",
            "confidence_label": f"高（斜め3D全軸補完 / 可視度 {avg_vis:.0%}）",
        }
    return {
        "trunk_pitch": "参考推定",
        "trunk_roll": "実測(正面)",
        "shoulder_level": "実測(正面)",
        "depth_yaju": "参考推定",
        "confidence_label": f"中〜高（射手正面・左右上下実測 / 可視度 {avg_vis:.0%}）",
    }


def _unit_vector(vector: np.ndarray) -> np.ndarray | None:
    length = float(np.linalg.norm(vector))
    return vector / length if length > 1e-8 else None


def _mmpose_hand_frame_metrics(
    kpts3d: np.ndarray,
    scores: np.ndarray,
) -> tuple[dict[str, Any], dict[str, np.ndarray | None]]:
    """133点3D出力から片手の指標と右手の向きベクトルを算出する。"""
    frame: dict[str, Any] = {}
    right_orientation: dict[str, np.ndarray | None] = {
        "forearm_axis": None,
        "palm_normal": None,
    }

    for side, elbow_idx in (("left", _MM_L_ELBOW), ("right", _MM_R_ELBOW)):
        points = _MM_HAND_LANDMARK_INDICES[side]
        required = [
            elbow_idx,
            points["wrist"],
            points["index_mcp"],
            points["middle_mcp"],
            points["ring_mcp"],
            points["pinky_mcp"],
            points["thumb_tip"],
            points["index_tip"],
            points["middle_tip"],
            points["ring_tip"],
        ]
        confidence = min(float(scores[idx]) for idx in required)
        hand: dict[str, Any] = {
            "landmark_confidence": round(confidence, 3),
            "wrist_flexion_extension_deg": None,
            "thumb_tip_to_palm_ratio": None,
            "middle_tip_to_palm_ratio": None,
            "ring_tip_to_palm_ratio": None,
            "thumb_index_opening_ratio": None,
            "thumb_middle_opening_ratio": None,
        }

        if confidence >= _MM_HAND_MIN_SCORE:
            wrist = kpts3d[points["wrist"]]
            palm_length = float(np.linalg.norm(kpts3d[points["middle_mcp"]] - wrist))
            if palm_length > 1e-8:
                for finger in ("thumb", "middle", "ring"):
                    tip = kpts3d[points[f"{finger}_tip"]]
                    hand[f"{finger}_tip_to_palm_ratio"] = round(
                        float(np.linalg.norm(tip - wrist)) / palm_length,
                        4,
                    )
                thumb_tip = kpts3d[points["thumb_tip"]]
                hand["thumb_index_opening_ratio"] = round(
                    float(np.linalg.norm(thumb_tip - kpts3d[points["index_tip"]])) / palm_length,
                    4,
                )
                hand["thumb_middle_opening_ratio"] = round(
                    float(np.linalg.norm(thumb_tip - kpts3d[points["middle_tip"]])) / palm_length,
                    4,
                )

            forearm_axis = _unit_vector(wrist - kpts3d[elbow_idx])
            palm_axis = _unit_vector(kpts3d[points["middle_mcp"]] - wrist)
            palm_normal = _unit_vector(np.cross(
                kpts3d[points["index_mcp"]] - wrist,
                kpts3d[points["pinky_mcp"]] - wrist,
            ))
            if forearm_axis is not None and palm_axis is not None and palm_normal is not None:
                bend_cross = np.cross(forearm_axis, palm_axis)
                bend = math.degrees(math.atan2(
                    float(np.linalg.norm(bend_cross)),
                    float(np.dot(forearm_axis, palm_axis)),
                ))
                sign = 1.0 if float(np.dot(bend_cross, palm_normal)) >= 0.0 else -1.0
                hand["wrist_flexion_extension_deg"] = round(bend * sign, 2)

            if side == "right":
                right_orientation["forearm_axis"] = forearm_axis
                right_orientation["palm_normal"] = palm_normal
        frame[side] = hand

    return frame, right_orientation


def _build_mmpose_hand_analysis(
    observations: list[dict[str, Any]],
    kai_idx: int,
    hanare_idx: int,
) -> dict[str, Any] | None:
    """MMPoseフレーム結果から離れ前後の手指指標と時系列をまとめる。"""
    if not observations:
        return None

    timestamps = [float(ob["t"]) for ob in observations]
    metrics: list[dict[str, Any] | None] = []
    orientations: list[dict[str, np.ndarray | None] | None] = []
    for ob in observations:
        mm = ob.get("mm_res")
        if not mm or "k3" not in mm or "sc" not in mm:
            metrics.append(None)
            orientations.append(None)
            continue
        frame, orientation = _mmpose_hand_frame_metrics(mm["k3"], mm["sc"])
        metrics.append(frame)
        orientations.append(orientation)

    has_confident_hand = any(
        frame is not None
        and any(frame[side]["landmark_confidence"] >= _MM_HAND_MIN_SCORE for side in ("left", "right"))
        for frame in metrics
    )
    if not has_confident_hand:
        return None

    raw_opening = [
        frame["right"]["thumb_index_opening_ratio"] if frame is not None else None
        for frame in metrics
    ]
    confidence = [
        frame["right"]["landmark_confidence"] if frame is not None else 0.0
        for frame in metrics
    ]
    smooth_opening: list[float | None] = [None] * len(observations)
    if any(value is not None and score >= _MM_HAND_MIN_SCORE
           for value, score in zip(raw_opening, confidence)):
        series = [
            np.array([float(value or 0.0)], dtype=np.float64)
            for value in raw_opening
        ]
        clean = _interpolate_low_conf_series(
            series, confidence, timestamps, thr=_MM_HAND_MIN_SCORE,
        )
        filtered = _one_euro_filter(
            clean,
            timestamps,
            min_cutoff=_POSE_FILTER_MIN_CUTOFF,
            beta=_POSE_FILTER_BETA,
            derivative_cutoff=_POSE_FILTER_DERIVATIVE_CUTOFF,
        )
        smooth_opening = [float(value[0]) for value in filtered]

    velocity: list[float | None] = [None] * len(observations)
    acceleration: list[float | None] = [None] * len(observations)
    for idx in range(1, len(observations)):
        if (smooth_opening[idx] is None or smooth_opening[idx - 1] is None
                or confidence[idx] < _MM_HAND_MIN_SCORE
                or confidence[idx - 1] < _MM_HAND_MIN_SCORE):
            continue
        dt = max(1e-3, timestamps[idx] - timestamps[idx - 1])
        velocity[idx] = (smooth_opening[idx] - smooth_opening[idx - 1]) / dt
        if idx > 1 and velocity[idx - 1] is not None:
            previous_dt = max(1e-3, timestamps[idx - 1] - timestamps[idx - 2])
            acceleration[idx] = (
                velocity[idx] - velocity[idx - 1]
            ) / ((dt + previous_dt) * 0.5)

    valid_orientations = [
        idx for idx, orientation in enumerate(orientations)
        if orientation is not None
        and orientation["forearm_axis"] is not None
        and orientation["palm_normal"] is not None
        and confidence[idx] >= _MM_HAND_MIN_SCORE
    ]
    reference_idx = (
        kai_idx if kai_idx in valid_orientations
        else (valid_orientations[0] if valid_orientations else None)
    )
    wrist_return: list[float | None] = [None] * len(observations)
    if reference_idx is not None:
        reference = orientations[reference_idx]
        ref_axis = reference["forearm_axis"]
        ref_normal = reference["palm_normal"]
        for idx in valid_orientations:
            current = orientations[idx]
            axis = _unit_vector(ref_axis + current["forearm_axis"])
            if axis is None:
                axis = current["forearm_axis"]
            ref_projected = _unit_vector(ref_normal - np.dot(ref_normal, axis) * axis)
            cur_projected = _unit_vector(
                current["palm_normal"] - np.dot(current["palm_normal"], axis) * axis
            )
            if ref_projected is not None and cur_projected is not None:
                wrist_return[idx] = round(math.degrees(math.atan2(
                    float(np.dot(axis, np.cross(ref_projected, cur_projected))),
                    float(np.dot(ref_projected, cur_projected)),
                )), 2)

    frame_series: list[dict[str, Any]] = []
    for idx, frame in enumerate(metrics):
        left = frame["left"] if frame is not None else None
        right = dict(frame["right"]) if frame is not None else None
        if right is not None:
            is_confident = confidence[idx] >= _MM_HAND_MIN_SCORE
            right["thumb_index_opening_ratio"] = (
                round(smooth_opening[idx], 4)
                if is_confident and smooth_opening[idx] is not None else None
            )
            right["thumb_index_opening_velocity_ratio_s"] = (
                round(velocity[idx], 4) if velocity[idx] is not None else None
            )
            right["thumb_index_opening_acceleration_ratio_s2"] = (
                round(acceleration[idx], 4) if acceleration[idx] is not None else None
            )
            right["wrist_return_deg"] = wrist_return[idx]
            if (idx > 0 and wrist_return[idx] is not None and wrist_return[idx - 1] is not None
                    and is_confident and confidence[idx - 1] >= _MM_HAND_MIN_SCORE):
                dt = max(1e-3, timestamps[idx] - timestamps[idx - 1])
                angle_delta = (wrist_return[idx] - wrist_return[idx - 1] + 180.0) % 360.0 - 180.0
                right["wrist_return_velocity_deg_s"] = round(
                    angle_delta / dt, 2,
                )
            else:
                right["wrist_return_velocity_deg_s"] = None
        frame_series.append({
            "t_sec": round(timestamps[idx], 3),
            "left": left,
            "right": right,
        })

    kai_frame = frame_series[kai_idx] if 0 <= kai_idx < len(frame_series) else None
    hanare_frame = frame_series[hanare_idx] if 0 <= hanare_idx < len(frame_series) else None
    return {
        "available": True,
        "source": "MMPose Wholebody3d / RTMW3D-x",
        "angle_convention": "手首屈伸角の符号は人差し指側・小指側から定義した掌面法線基準。背屈/掌屈の方向は映像と併せて解釈。",
        "wrist_return_reference": "kai_frame",
        "wrist_return_metric_definition": "wrist_return_deg is palm/forearm orientation change relative to the kai frame, not wrist-position displacement or post-release return.",
        "sample_count": sum(frame is not None for frame in metrics),
        "kai_summary": kai_frame.get("left") if kai_frame else None,
        "hanare_summary": hanare_frame.get("right") if hanare_frame else None,
        "frames": frame_series,
    }


# ---- 複数人が映る動画で「会に入っている射手」を選ぶための処理 ----
_MAX_POSES_PER_FRAME = 4
_TRACK_MATCH_DIST = 0.18  # 正規化座標での人物追跡の許容移動量（約10fps走査前提）


def _draw_score_from_points(lw: np.ndarray, rw: np.ndarray, ls: np.ndarray, rs: np.ndarray,
                            lh: np.ndarray, rh: np.ndarray) -> tuple[float, float] | None:
    """弓を引いている姿勢らしさ(両手首の間隔/体幹長。両手首が腰より上のときのみ満点)と体幹長を返す"""
    sh_mid = (ls + rs) * 0.5
    hip_mid = (lh + rh) * 0.5
    torso = float(np.linalg.norm(sh_mid - hip_mid))
    if torso <= 1e-3:
        return None
    span = float(np.linalg.norm(lw - rw)) / torso
    raised = lw[1] < hip_mid[1] and rw[1] < hip_mid[1]
    return span * (1.0 if raised else 0.25), torso


def _mp_person_info(lms: list[Any], w: int, h: int) -> tuple[np.ndarray, float, float] | None:
    def pt(i: int) -> np.ndarray:
        return np.array([lms[i].x * w, lms[i].y * h], dtype=np.float64)

    try:
        ls, rs, lh, rh, lw, rw = (pt(i) for i in (_L_SHOULDER, _R_SHOULDER, _L_HIP, _R_HIP, _L_WRIST, _R_WRIST))
    except Exception:
        return None
    res = _draw_score_from_points(lw, rw, ls, rs, lh, rh)
    if res is None:
        return None
    score, torso = res
    anchor = np.array([(ls[0] + rs[0]) * 0.5 / max(1, w), (ls[1] + rs[1]) * 0.5 / max(1, h)])
    return anchor, score, torso / max(1, h)


def _select_shooter_observations(
    per_frame: list[tuple[float, np.ndarray, list[tuple[Any, Any]]]],
) -> list[dict[str, Any]]:
    """各フレームの全人物を簡易追跡し、弓を引く姿勢が最も強く現れる人物の系列だけを返す。
    一人だけの動画は従来どおり（その人物がそのまま選ばれる）。"""
    tracks: list[dict[str, Any]] = []
    for fi, (_t, frame, cands) in enumerate(per_frame):
        h, w = frame.shape[:2]
        infos = [_mp_person_info(c[0], w, h) for c in cands]
        used: set[int] = set()
        order = sorted(range(len(cands)), key=lambda i: -(infos[i][2] if infos[i] else 0.0))
        for ci in order:
            info = infos[ci]
            if info is None:
                continue
            anchor, score, size = info
            best_t, best_d = None, _TRACK_MATCH_DIST
            for ti, tr in enumerate(tracks):
                if ti in used:
                    continue
                d = float(np.linalg.norm(tr["last"] - anchor))
                if d < best_d:
                    best_t, best_d = ti, d
            if best_t is None:
                tracks.append({"last": anchor, "items": []})
                best_t = len(tracks) - 1
            used.add(best_t)
            tracks[best_t]["last"] = anchor
            tracks[best_t]["items"].append((fi, ci, score, size))
    if not tracks:
        return []

    min_len = max(3, int(0.15 * len(per_frame)))
    pool = [tr for tr in tracks if len(tr["items"]) >= min_len] or tracks

    def track_value(tr: dict[str, Any]) -> tuple[float, float]:
        scores = [it[2] for it in tr["items"]]
        draw = float(np.percentile(scores, 90)) if len(scores) >= 3 else float(np.mean(scores))
        size = float(np.mean([it[3] for it in tr["items"]]))
        return draw, size

    chosen = max(pool, key=track_value)
    if len(tracks) > 1:
        print(f"[shooter select] tracks={len(tracks)} chosen_len={len(chosen['items'])} "
              f"value={track_value(chosen)[0]:.2f}", flush=True)
    observations: list[dict[str, Any]] = []
    for fi, ci, _score, _size in chosen["items"]:
        t_sec, frame, cands = per_frame[fi]
        h, w = frame.shape[:2]
        info = _mp_person_info(cands[ci][0], w, h)
        observations.append({
            "t": t_sec,
            "frame": frame,
            "raw_mp_lms2d": cands[ci][0],
            "raw_mp_wlms": cands[ci][1],
            "anchor": info[0] if info else None,
        })
    return observations


def _pick_mmpose_person(kpts2d: Any, w: int, h: int, anchor: np.ndarray | None) -> int:
    """複数人のうち解析対象を選ぶ。anchor(正規化した肩中点)があればそれに最も近い人物、
    無ければ弓を引く姿勢が明確な人物、それも無ければ最大の人物。"""
    n = len(kpts2d)
    if anchor is not None:
        dists = []
        for pi in range(n):
            mid = (np.asarray(kpts2d[pi, _MM_L_SHOULDER][:2], dtype=np.float64)
                   + np.asarray(kpts2d[pi, _MM_R_SHOULDER][:2], dtype=np.float64)) * 0.5
            dists.append(float(np.linalg.norm(mid / np.array([max(1, w), max(1, h)]) - anchor)))
        return int(np.argmin(dists))
    best_i, best_area = 0, -1.0
    best_draw_i, best_draw = -1, 0.0
    for pi in range(n):
        k = kpts2d[pi]
        pts = [np.asarray(k[i][:2], dtype=np.float64) for i in
               (_MM_L_WRIST, _MM_R_WRIST, _MM_L_SHOULDER, _MM_R_SHOULDER, _MM_L_HIP, _MM_R_HIP)]
        res = _draw_score_from_points(*pts)
        if res is not None and res[0] > best_draw:
            best_draw_i, best_draw = pi, res[0]
        span = float(np.linalg.norm(k[_MM_L_SHOULDER] - k[_MM_R_SHOULDER]))
        torso = float(np.linalg.norm(k[_MM_L_SHOULDER] - k[_MM_L_HIP]))
        if span + torso > best_area:
            best_area, best_i = span + torso, pi
    return best_draw_i if best_draw_i >= 0 and best_draw >= 1.2 else best_i


def _run_mmpose_on_frame(wb: Any, frame_bgr: np.ndarray, anchor: np.ndarray | None = None) -> dict[str, Any] | None:
    """1フレームに MMPose Wholebody3d を適用して最大面積人物の骨格・メタデータを返す"""
    if wb is None or frame_bgr is None:
        return None
    h, w = frame_bgr.shape[:2]
    kpts3d, scores, _, kpts2d = wb(frame_bgr)
    if kpts3d is None or len(kpts3d) == 0:
        return None
    # 複数人写っている場合は、anchor（MediaPipeで選んだ射手の位置）に最も近い人物、無ければ弓を引く姿勢の人物を選ぶ
    best_i = _pick_mmpose_person(kpts2d, w, h, anchor) if len(kpts3d) > 1 else 0
    k3 = kpts3d[best_i]
    k2 = kpts2d[best_i]
    sc = scores[best_i]
    joints, meta, cam_ang = _mmpose_to_yumiqa_joints(k3, k2, sc, w, h)
    sh_y = float((k2[_MM_L_SHOULDER, 1] + k2[_MM_R_SHOULDER, 1]) * 0.5) / max(1, h)
    wr_y = float((k2[_MM_L_WRIST, 1] + k2[_MM_R_WRIST, 1]) * 0.5) / max(1, h)
    return {
        "k2": k2,
        "k3": k3,
        "sc": sc,
        "joints": joints,
        "meta": meta,
        "camera_angle": cam_ang,
        "wrist_rel_height": sh_y - wr_y,
    }


def _mmpose_right_arm_measurements(observation: dict[str, Any]) -> dict[str, float] | None:
    mm = observation.get("mm_res")
    if not isinstance(mm, dict):
        return None
    k2 = np.asarray(mm.get("k2"), dtype=np.float64)
    k3 = np.asarray(mm.get("k3"), dtype=np.float64)
    scores = np.asarray(mm.get("sc"), dtype=np.float64)
    required = (_MM_L_SHOULDER, _MM_R_SHOULDER, _MM_R_ELBOW, _MM_R_WRIST)
    if (
        k2.ndim != 2
        or k3.ndim != 2
        or scores.ndim != 1
        or k2.shape[1] < 2
        or k3.shape[1] < 3
        or max(required) >= min(len(k2), len(k3), len(scores))
    ):
        return None

    shoulder_width_2d = _dist2d(k2[_MM_L_SHOULDER], k2[_MM_R_SHOULDER])
    shoulder_width_3d = _dist3d(k3[_MM_L_SHOULDER], k3[_MM_R_SHOULDER])
    if shoulder_width_2d <= 1e-4 or shoulder_width_3d <= 1e-6:
        return None

    return {
        "confidence": float(np.min(scores[list(required)])),
        "shoulder_width_2d": shoulder_width_2d,
        "shoulder_width_3d": shoulder_width_3d,
        "draw_length_ratio": _dist2d(k2[_MM_L_WRIST], k2[_MM_R_WRIST]) / shoulder_width_2d,
        "upper_arm_ratio_2d": _dist2d(k2[_MM_R_SHOULDER], k2[_MM_R_ELBOW]) / shoulder_width_2d,
        "forearm_ratio_2d": _dist2d(k2[_MM_R_ELBOW], k2[_MM_R_WRIST]) / shoulder_width_2d,
        "upper_arm_ratio_3d": _dist3d(k3[_MM_R_SHOULDER], k3[_MM_R_ELBOW]) / shoulder_width_3d,
        "forearm_ratio_3d": _dist3d(k3[_MM_R_ELBOW], k3[_MM_R_WRIST]) / shoulder_width_3d,
    }


def _right_elbow_violates_spatial_prior(joints: dict[str, list[float]]) -> bool:
    required = ("L_Shoulder", "R_Shoulder", "R_Elbow", "R_Wrist")
    if any(key not in joints or len(joints[key]) != 3 for key in required):
        return False
    left_shoulder = np.asarray(joints["L_Shoulder"], dtype=np.float64)
    right_shoulder = np.asarray(joints["R_Shoulder"], dtype=np.float64)
    elbow = np.asarray(joints["R_Elbow"], dtype=np.float64)
    wrist = np.asarray(joints["R_Wrist"], dtype=np.float64)
    shoulder_mid = (left_shoulder + right_shoulder) * 0.5
    shoulder_width = _dist3d(left_shoulder, right_shoulder)
    if shoulder_width <= 1e-6:
        return False

    margin = shoulder_width * _KAI_ELBOW_SPATIAL_MARGIN_RATIO
    return (
        elbow[1] < right_shoulder[1] - margin
        or elbow[1] < wrist[1] - margin
        or elbow[0] > right_shoulder[0] + margin
    )


def _right_arm_bone_lengths_match(
    measurements: dict[str, float],
    references: dict[str, float],
) -> bool:
    return all(
        abs(measurements[key] / references[key] - 1.0) <= _KAI_ELBOW_BONE_LENGTH_TOLERANCE
        for key in references
        if references[key] > 1e-6
    )


def _solve_joint_position_on_bones(
    start: np.ndarray,
    end: np.ndarray,
    first_length: float,
    second_length: float,
    prior: np.ndarray,
) -> list[np.ndarray]:
    axis_vector = end - start
    distance = float(np.linalg.norm(axis_vector))
    if (
        distance <= 1e-8
        or distance > first_length + second_length
        or distance < abs(first_length - second_length)
    ):
        return []

    axis = axis_vector / distance
    along = (first_length ** 2 - second_length ** 2 + distance ** 2) / (2.0 * distance)
    radius = math.sqrt(max(0.0, first_length ** 2 - along ** 2))
    center = start + along * axis
    radial = prior - center
    radial -= float(np.dot(radial, axis)) * axis
    radial_length = float(np.linalg.norm(radial))
    if radial_length <= 1e-8:
        basis = np.zeros_like(axis)
        basis[int(np.argmin(np.abs(axis)))] = 1.0
        radial = np.cross(axis, basis) if len(axis) == 3 else np.array([-axis[1], axis[0]])
        radial_length = float(np.linalg.norm(radial))
    if radial_length <= 1e-8:
        return [center]
    offset = radial / radial_length * radius
    first = center + offset
    if radius <= 1e-8:
        return [first]
    return [first, center - offset]


def _correct_kai_right_elbows(
    observations: list[dict[str, Any]],
    kai_segments: list[dict[str, Any]],
) -> int:
    """Correct MMPose right-elbow outliers in both the skeleton and rendered 2D joints."""
    measurements = [_mmpose_right_arm_measurements(observation) for observation in observations]
    source_points: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for idx, observation in enumerate(observations):
        mm = observation.get("mm_res")
        if isinstance(mm, dict):
            source_points[idx] = (
                np.asarray(mm["k2"], dtype=np.float64).copy(),
                np.asarray(mm["k3"], dtype=np.float64).copy(),
            )

    corrected_count = 0
    ordered_segments = sorted(kai_segments, key=lambda segment: int(segment["start_idx"]))
    previous_release_idx = -1
    for segment in ordered_segments:
        start_idx = int(segment["start_idx"])
        end_idx = int(segment["end_idx"])
        release_idx = int(segment["release_idx"])
        shot_start_idx = previous_release_idx + 1
        window_start_time = float(observations[start_idx]["t"]) - _KAI_ELBOW_REFERENCE_WINDOW_SEC
        reference_indices = [
            idx
            for idx in range(max(shot_start_idx, 0), start_idx)
            if measurements[idx] is not None
            and float(observations[idx]["t"]) >= window_start_time
            and measurements[idx]["confidence"] >= _KAI_ELBOW_REFERENCE_MIN_SCORE
            and measurements[idx]["draw_length_ratio"]
            >= float(segment["draw_length_ratio"]) * 0.55
        ]
        if len(reference_indices) < _KAI_ELBOW_MIN_REFERENCE_FRAMES:
            reference_indices = [
                idx
                for idx in range(max(shot_start_idx, 0), start_idx)
                if measurements[idx] is not None
                and float(observations[idx]["t"]) >= window_start_time
                and measurements[idx]["confidence"] >= _KAI_ELBOW_REFERENCE_MIN_SCORE
            ]
        if len(reference_indices) < _KAI_ELBOW_MIN_REFERENCE_FRAMES:
            previous_release_idx = release_idx
            continue

        reference_keys = (
            "upper_arm_ratio_2d",
            "forearm_ratio_2d",
            "upper_arm_ratio_3d",
            "forearm_ratio_3d",
        )
        references = {
            key: float(np.median([measurements[idx][key] for idx in reference_indices]))
            for key in reference_keys
        }
        if any(value <= 1e-6 for value in references.values()):
            previous_release_idx = release_idx
            continue

        shot_end_idx = min(release_idx, len(observations) - 1)
        shot_indices = range(max(shot_start_idx, 0), shot_end_idx + 1)
        valid_indices = [
            idx
            for idx in shot_indices
            if measurements[idx] is not None
            and measurements[idx]["confidence"] >= _KAI_ELBOW_VALID_MIN_SCORE
            and _right_arm_bone_lengths_match(measurements[idx], references)
            and not _right_elbow_violates_spatial_prior(
                observations[idx]["mm_res"].get("joints", {})
            )
        ]
        segment_indices = segment.get("frame_indices") or list(range(start_idx, end_idx + 1))
        for idx in segment_indices:
            if idx < start_idx or idx > end_idx or measurements[idx] is None or idx not in source_points:
                continue
            current = measurements[idx]
            k2_source, k3_source = source_points[idx]
            mm = observations[idx]["mm_res"]
            spatial_violation = _right_elbow_violates_spatial_prior(mm.get("joints", {}))
            is_outlier = (
                current["confidence"] < _KAI_ELBOW_OUTLIER_MIN_SCORE
                or not _right_arm_bone_lengths_match(current, references)
                or spatial_violation
            )
            k2 = k2_source.copy()
            k3 = k3_source.copy()
            corrected = False

            if is_outlier:
                before = [candidate for candidate in valid_indices if candidate < idx]
                after = [candidate for candidate in valid_indices if candidate > idx]
                prior_k2 = k2[_MM_R_ELBOW].copy()
                prior_k3 = k3[_MM_R_ELBOW].copy()
                corrected_k2: np.ndarray | None = None
                corrected_k3: np.ndarray | None = None

                if (
                    before
                    and after
                    and idx - before[-1] <= _KAI_ELBOW_MAX_TEMPORAL_NEIGHBOR_FRAMES
                    and after[0] - idx <= _KAI_ELBOW_MAX_TEMPORAL_NEIGHBOR_FRAMES
                ):
                    left_idx, right_idx = before[-1], after[0]
                    left_t = float(observations[left_idx]["t"])
                    right_t = float(observations[right_idx]["t"])
                    ratio = (
                        (float(observations[idx]["t"]) - left_t) / (right_t - left_t)
                        if right_t > left_t
                        else 0.0
                    )
                    corrected_k2 = (
                        source_points[left_idx][0][_MM_R_ELBOW] * (1.0 - ratio)
                        + source_points[right_idx][0][_MM_R_ELBOW] * ratio
                    )
                    corrected_k3 = (
                        source_points[left_idx][1][_MM_R_ELBOW] * (1.0 - ratio)
                        + source_points[right_idx][1][_MM_R_ELBOW] * ratio
                    )
                elif before or after:
                    nearest = before[-1] if before else after[0]
                    if abs(nearest - idx) <= _KAI_ELBOW_MAX_TEMPORAL_NEIGHBOR_FRAMES:
                        corrected_k2 = source_points[nearest][0][_MM_R_ELBOW].copy()
                        corrected_k3 = source_points[nearest][1][_MM_R_ELBOW].copy()

                if corrected_k2 is None:
                    shoulder_width = current["shoulder_width_2d"]
                    candidates = _solve_joint_position_on_bones(
                        k2[_MM_R_SHOULDER],
                        k2[_MM_R_WRIST],
                        references["upper_arm_ratio_2d"] * shoulder_width,
                        references["forearm_ratio_2d"] * shoulder_width,
                        prior_k2,
                    )
                    if candidates:
                        corrected_k2 = min(
                            candidates,
                            key=lambda point: float(np.linalg.norm(point - prior_k2)),
                        )

                height, width = observations[idx]["frame"].shape[:2]
                if corrected_k3 is None:
                    shoulder_width = current["shoulder_width_3d"]
                    candidates = _solve_joint_position_on_bones(
                        k3[_MM_R_SHOULDER],
                        k3[_MM_R_WRIST],
                        references["upper_arm_ratio_3d"] * shoulder_width,
                        references["forearm_ratio_3d"] * shoulder_width,
                        prior_k3,
                    )
                    candidate_results: list[tuple[bool, float, np.ndarray]] = []
                    for point in candidates:
                        candidate_k3 = k3.copy()
                        candidate_k3[_MM_R_ELBOW] = point
                        candidate_joints, _, _ = _mmpose_to_yumiqa_joints(
                            candidate_k3,
                            k2,
                            np.asarray(mm["sc"], dtype=np.float64),
                            width,
                            height,
                            right_arm_length_ratios=(
                                references["upper_arm_ratio_3d"],
                                references["forearm_ratio_3d"],
                            ),
                        )
                        candidate_results.append((
                            _right_elbow_violates_spatial_prior(candidate_joints),
                            float(np.linalg.norm(point - prior_k3)),
                            point,
                        ))
                    if candidate_results:
                        corrected_k3 = min(candidate_results, key=lambda result: result[:2])[2]

                if corrected_k2 is None or corrected_k3 is None:
                    continue
                k2[_MM_R_ELBOW] = corrected_k2
                k3[_MM_R_ELBOW] = corrected_k3
                corrected = True

            if corrected:
                corrected_count += 1
            height, width = observations[idx]["frame"].shape[:2]
            joints, meta, camera_angle = _mmpose_to_yumiqa_joints(
                k3,
                k2,
                np.asarray(mm["sc"], dtype=np.float64),
                width,
                height,
                right_arm_length_ratios=(
                    references["upper_arm_ratio_3d"],
                    references["forearm_ratio_3d"],
                ),
            )
            mm.update({
                "k2": k2,
                "k3": k3,
                "joints": joints,
                "meta": meta,
                "camera_angle": camera_angle,
                "right_elbow_corrected": corrected,
            })
            observations[idx]["joints"] = joints
            observations[idx]["meta"].update(meta)
            observations[idx]["camera_angle"] = camera_angle

        previous_release_idx = release_idx
    return corrected_count


def _interpolate_low_conf_series(
    series: list[np.ndarray],
    vis_list: list[float],
    times: list[float],
    thr: float = 0.35,
) -> list[np.ndarray]:
    """
    信頼度（visibility/score）が thr 未満のフレーム座標を、前後の高信頼度フレームから
    時刻ベースで線形補間し、オクルージョン時のスパイクが平滑化に混入するのを防ぐ。
    """
    n = len(series)
    if n <= 1:
        return series
    valid_idxs = [i for i, v in enumerate(vis_list) if float(v) >= thr]
    if not valid_idxs:
        held = np.asarray(series[0], dtype=np.float64).copy()
        return [held.copy() for _ in series]
    if len(valid_idxs) == n:
        return series

    out = [np.asarray(p, dtype=np.float64).copy() for p in series]
    first_v = valid_idxs[0]
    last_v = valid_idxs[-1]
    for i in range(first_v):
        out[i] = out[first_v].copy()
    for i in range(last_v + 1, n):
        out[i] = out[last_v].copy()
    for pos in range(len(valid_idxs) - 1):
        i0, i1 = valid_idxs[pos], valid_idxs[pos + 1]
        if i1 - i0 <= 1:
            continue
        t0, t1 = float(times[i0]), float(times[i1])
        dt = max(1e-6, t1 - t0)
        p0, p1 = out[i0], out[i1]
        for j in range(i0 + 1, i1):
            alpha = (float(times[j]) - t0) / dt
            out[j] = p0 * (1.0 - alpha) + p1 * alpha
    return out


def _landmark_confidence(landmark: Any) -> float:
    confidence_values = []
    for name in ("visibility", "presence", "score"):
        value = getattr(landmark, name, None)
        if value is not None:
            confidence = float(value)
            if math.isfinite(confidence):
                confidence_values.append(_clamp(confidence, 0.0, 1.0))
    return min(confidence_values) if confidence_values else 1.0


def _smooth_landmark_sequence(
    landmark_frames: list[list[Any]],
    timestamps: list[float],
) -> list[list[Any]]:
    """補間と One Euro Filter をランドマーク系列の全座標へ適用する。"""
    if len(landmark_frames) != len(timestamps):
        raise ValueError("landmark_frames and timestamps must have the same length")
    if not landmark_frames:
        return []

    landmark_count = len(landmark_frames[0])
    if any(len(frame) != landmark_count for frame in landmark_frames):
        raise ValueError("all frames must contain the same number of landmarks")

    smoothed_frames: list[list[Any]] = [[] for _ in landmark_frames]
    for landmark_idx in range(landmark_count):
        track = [frame[landmark_idx] for frame in landmark_frames]
        coordinates = [
            np.array([float(lm.x), float(lm.y), float(lm.z)], dtype=np.float64)
            for lm in track
        ]
        confidences = [_landmark_confidence(lm) for lm in track]
        interpolated = _interpolate_low_conf_series(
            coordinates,
            confidences,
            timestamps,
            thr=_POSE_LANDMARK_CONFIDENCE_THRESHOLD,
        )
        filtered = _one_euro_filter(
            interpolated,
            timestamps,
            min_cutoff=_POSE_FILTER_MIN_CUTOFF,
            beta=_POSE_FILTER_BETA,
            derivative_cutoff=_POSE_FILTER_DERIVATIVE_CUTOFF,
        )
        for frame_idx, (lm, point) in enumerate(zip(track, filtered)):
            confidence = _landmark_confidence(lm)
            presence = getattr(lm, "presence", confidence)
            smoothed_frames[frame_idx].append(SimpleNamespace(
                x=float(point[0]),
                y=float(point[1]),
                z=float(point[2]),
                visibility=confidence,
                presence=float(presence) if presence is not None else confidence,
            ))
    return smoothed_frames


def _detect_bow_arrow_lines_2d(
    frame_bgr: np.ndarray,
    mouth_corners_px: list[tuple[float, float]] | None = None,
    shoulder_width_px: float | None = None,
) -> dict[str, Any]:
    """
    OpenCV (Canny + HoughLinesP) を用いて「会」フレーム上の和弓（垂直〜わずかな湾曲ライン）と
    矢（水平ライン）を補助検出し、骨格推定を補完する参考指標を返す。
    """
    if cv2 is None or frame_bgr is None:
        return {}
    try:
        h, w = frame_bgr.shape[:2]
        if h < 40 or w < 40:
            return {}
        scale = 480.0 / max(h, w)
        if scale < 1.0:
            small = cv2.resize(frame_bgr, (max(32, int(w * scale)), max(32, int(h * scale))))
        else:
            small = frame_bgr
        scale_x = small.shape[1] / max(1, w)
        scale_y = small.shape[0] / max(1, h)
        mouth_points = (
            [(x * scale_x, y * scale_y) for x, y in mouth_corners_px]
            if mouth_corners_px
            else []
        )
        shoulder_width_small = (
            float(shoulder_width_px) * (scale_x + scale_y) * 0.5
            if shoulder_width_px is not None
            else 0.0
        )
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 50, 150)
        min_len = max(24, int(min(small.shape[:2]) * 0.14))
        lines = cv2.HoughLinesP(edges, 1, math.pi / 180.0, threshold=36, minLineLength=min_len, maxLineGap=14)
        if lines is None:
            return {"bow_line_detected": False}
        horiz_angles: list[float] = []
        vert_count = 0
        mouth_line_ratios: list[float] = []
        for ln in np.asarray(lines).reshape(-1, 4):
            x1, y1, x2, y2 = float(ln[0]), float(ln[1]), float(ln[2]), float(ln[3])
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy)
            if length < min_len:
                continue
            ang = math.degrees(math.atan2(dy, dx))
            if abs(ang) > 90.0:
                ang = ang - 180.0 if ang > 0 else ang + 180.0
            if abs(ang) <= 15.0:
                horiz_angles.append(ang)
                if mouth_points and shoulder_width_small > 1.0:
                    start = np.array([x1, y1], dtype=np.float64)
                    end = np.array([x2, y2], dtype=np.float64)
                    segment = end - start
                    segment_len_sq = float(np.dot(segment, segment))
                    for point in mouth_points:
                        point_array = np.asarray(point, dtype=np.float64)
                        t = _clamp(
                            float(np.dot(point_array - start, segment)) / max(1e-8, segment_len_sq),
                            0.0,
                            1.0,
                        )
                        closest = start + t * segment
                        mouth_line_ratios.append(
                            float(np.linalg.norm(point_array - closest)) / shoulder_width_small
                        )
            elif abs(ang) >= 72.0:
                vert_count += 1
        out: dict[str, Any] = {"bow_line_detected": vert_count >= 1}
        if horiz_angles:
            out["arrow_cv_tilt_deg"] = round(float(np.median(horiz_angles)), 1)
        if mouth_line_ratios:
            nearest_ratio = min(mouth_line_ratios)
            out["arrow_mouth_distance_ratio"] = round(nearest_ratio, 3)
            out["arrow_near_mouth_estimate"] = (
                nearest_ratio <= _KUCHIWARI_MAX_ARROW_MOUTH_SHOULDER_RATIO
            )
        return out
    except Exception:
        return {}


def _one_euro_filter(
    values: list[np.ndarray],
    timestamps: list[float],
    min_cutoff: float = 1.0,
    beta: float = 1.0,
    derivative_cutoff: float = 1.0,
) -> list[np.ndarray]:
    """不規則なフレーム間隔にも対応する One Euro Filter。動きが速いほど追従性を上げる。"""
    if len(values) != len(timestamps):
        raise ValueError("values and timestamps must have the same length")
    if not values:
        return []
    if min_cutoff <= 0.0 or derivative_cutoff <= 0.0 or beta < 0.0:
        raise ValueError("cutoffs must be positive and beta must be non-negative")

    def smoothing_alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    filtered = [np.asarray(values[0], dtype=np.float64).copy()]
    filtered_derivative = np.zeros_like(filtered[0])
    previous_raw = np.asarray(values[0], dtype=np.float64)
    previous_time = float(timestamps[0])

    for raw_value, timestamp in zip(values[1:], timestamps[1:]):
        raw = np.asarray(raw_value, dtype=np.float64)
        dt = float(timestamp) - previous_time
        if dt <= 0.0:
            dt = 1e-3

        derivative = (raw - previous_raw) / dt
        derivative_alpha = smoothing_alpha(derivative_cutoff, dt)
        filtered_derivative += derivative_alpha * (derivative - filtered_derivative)

        cutoff = min_cutoff + beta * float(np.linalg.norm(filtered_derivative))
        value_alpha = smoothing_alpha(cutoff, dt)
        filtered_value = filtered[-1] + value_alpha * (raw - filtered[-1])
        filtered.append(filtered_value)
        previous_raw = raw
        previous_time = float(timestamp)

    return filtered


def _select_kai_representative(
    observations: list[dict[str, Any]],
    kai_indices: list[int],
    key_idx: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """代表フレームの骨格を保ちつつ、会区間の数値指標だけを中央値で安定化する。"""
    rep_obs = observations[key_idx]
    rep_meta = dict(rep_obs["meta"])
    kai_pool = [
        observations[idx]
        for idx in kai_indices
        if observations[idx].get("mm_res") is not None
    ]
    if len(kai_pool) < 2 and len(kai_indices) >= 2 and rep_obs.get("mm_res") is None:
        kai_pool = [observations[idx] for idx in kai_indices]

    if len(kai_pool) >= 2:
        for key in (
            "trunk_tilt_pitch",
            "trunk_tilt_roll",
            "shoulder_draw_level",
            "height_scale",
            "shoulder_width_scale",
            "draw_length_ratio",
            "torikake_depth",
            "elbow_back_depth",
            "oshide_angle_y",
        ):
            rep_meta[key] = round(float(np.median([ob["meta"][key] for ob in kai_pool])), 2)

    return rep_obs, rep_meta


def _estimate_kuchiwari_alignment(observation: dict[str, Any]) -> dict[str, Any]:
    """Estimate whether the drawing-hand thumb base is near a detected mouth corner."""
    mm = observation.get("mm_res")
    if mm is not None:
        k2 = np.asarray(mm.get("k2"), dtype=np.float64)
        scores = np.asarray(mm.get("sc"), dtype=np.float64)
        thumb_indices = (
            _MM_HAND_LANDMARK_INDICES["right"]["thumb_cmc"],
            _MM_HAND_LANDMARK_INDICES["right"]["thumb_mcp"],
        )
        required_indices = (
            _MM_L_SHOULDER,
            _MM_R_SHOULDER,
            _MM_MOUTH_LEFT,
            _MM_MOUTH_RIGHT,
            *thumb_indices,
        )
        if (
            k2.ndim == 2
            and scores.ndim == 1
            and k2.shape[1] >= 2
            and max(required_indices) < len(k2)
            and max(required_indices) < len(scores)
        ):
            confidence = float(np.min(scores[list(required_indices)]))
            shoulder_width = _dist2d(k2[_MM_L_SHOULDER], k2[_MM_R_SHOULDER])
            if (
                confidence >= _KUCHIWARI_MIN_LANDMARK_CONFIDENCE
                and shoulder_width > 1.0
            ):
                mouth_corners = k2[[_MM_MOUTH_LEFT, _MM_MOUTH_RIGHT]]
                thumb_base = np.mean(k2[list(thumb_indices)], axis=0)
                distance = min(_dist2d(thumb_base, corner) for corner in mouth_corners)
                ratio = distance / shoulder_width
                return {
                    "method": "mmpose_thumb_base",
                    "distance_ratio": round(ratio, 3),
                    "near_mouth_estimate": ratio <= _KUCHIWARI_MAX_THUMB_MOUTH_SHOULDER_RATIO,
                    "confidence": round(confidence, 3),
                    "mouth_corners_px": [
                        tuple(float(v) for v in point)
                        for point in mouth_corners
                    ],
                    "shoulder_width_px": shoulder_width,
                }

    landmarks = observation.get("mp_lms2d")
    if landmarks is not None and len(landmarks) > _R_WRIST:
        mouth_left = _lm_2d(landmarks, _MOUTH_L)
        mouth_right = _lm_2d(landmarks, _MOUTH_R)
        right_wrist = _lm_2d(landmarks, _R_WRIST)
        left_shoulder = _lm_2d(landmarks, _L_SHOULDER)
        right_shoulder = _lm_2d(landmarks, _R_SHOULDER)
        confidence = min(
            mouth_left[2],
            mouth_right[2],
            right_wrist[2],
            left_shoulder[2],
            right_shoulder[2],
        )
        shoulder_width = _dist2d(left_shoulder[:2], right_shoulder[:2])
        if (
            confidence >= _KUCHIWARI_MIN_LANDMARK_CONFIDENCE
            and shoulder_width > 1e-4
        ):
            distance = min(
                _dist2d(right_wrist[:2], mouth_left[:2]),
                _dist2d(right_wrist[:2], mouth_right[:2]),
            )
            ratio = distance / shoulder_width
            frame = observation.get("frame")
            if frame is not None:
                frame_h, frame_w = frame.shape[:2]
                mouth_corners_px = [
                    (mouth_left[0] * frame_w, mouth_left[1] * frame_h),
                    (mouth_right[0] * frame_w, mouth_right[1] * frame_h),
                ]
                shoulder_width_px = _dist2d(
                    (left_shoulder[0] * frame_w, left_shoulder[1] * frame_h),
                    (right_shoulder[0] * frame_w, right_shoulder[1] * frame_h),
                )
            else:
                mouth_corners_px = []
                shoulder_width_px = 0.0
            return {
                "method": "mediapipe_wrist_proxy",
                "distance_ratio": round(ratio, 3),
                "near_mouth_estimate": ratio <= _KUCHIWARI_MAX_WRIST_PROXY_SHOULDER_RATIO,
                "confidence": round(confidence, 3),
                "mouth_corners_px": mouth_corners_px,
                "shoulder_width_px": shoulder_width_px,
            }

    return {
        "method": "unavailable",
        "distance_ratio": None,
        "near_mouth_estimate": None,
        "confidence": None,
        "mouth_corners_px": [],
        "shoulder_width_px": 0.0,
    }


def _select_kuchiwari_candidate(
    observations: list[dict[str, Any]],
    kai_indices: list[int],
    key_idx: int,
) -> tuple[int, dict[str, Any]]:
    """Choose the pose candidate closest to the mouth, without claiming arrow contact."""
    scored = [
        (idx, _estimate_kuchiwari_alignment(observations[idx]))
        for idx in kai_indices
    ]
    for idx, result in scored:
        frame = observations[idx].get("frame")
        if frame is None or not result["mouth_corners_px"]:
            continue
        arrow_result = _detect_bow_arrow_lines_2d(
            frame,
            mouth_corners_px=result["mouth_corners_px"],
            shoulder_width_px=result["shoulder_width_px"],
        )
        result["arrow_near_mouth_estimate"] = arrow_result.get("arrow_near_mouth_estimate")
        result["arrow_mouth_distance_ratio"] = arrow_result.get("arrow_mouth_distance_ratio")

    arrow_near_mouth = [
        (idx, result)
        for idx, result in scored
        if result.get("arrow_near_mouth_estimate") is True
        and result.get("near_mouth_estimate") is True
    ]
    if arrow_near_mouth:
        selected_idx, selected = min(
            arrow_near_mouth,
            key=lambda item: (
                not bool(item[1].get("near_mouth_estimate")),
                item[1]["arrow_mouth_distance_ratio"],
            ),
        )
        return selected_idx, {
            "status": "arrow_line_near_mouth_estimate",
            "method": selected["method"],
            "distance_ratio": selected["distance_ratio"],
            "confidence": selected["confidence"],
            "arrow_mouth_distance_ratio": selected["arrow_mouth_distance_ratio"],
            "arrow_contact_verified": False,
        }

    mmpose_scored = [(idx, result) for idx, result in scored if result["method"] == "mmpose_thumb_base"]
    if mmpose_scored:
        aligned = [(idx, result) for idx, result in mmpose_scored if result["near_mouth_estimate"]]
        pool = aligned or mmpose_scored
        selected_idx, selected = min(pool, key=lambda item: item[1]["distance_ratio"])
        status = "thumb_base_near_mouth_estimate" if aligned else "thumb_base_not_near_mouth"
    else:
        proxy_scored = [(idx, result) for idx, result in scored if result["method"] == "mediapipe_wrist_proxy"]
        if not proxy_scored:
            return key_idx, {
                "status": "unavailable",
                "method": "unavailable",
                "distance_ratio": None,
                "confidence": None,
                "arrow_mouth_distance_ratio": None,
                "arrow_contact_verified": False,
            }
        selected_idx, selected = min(proxy_scored, key=lambda item: item[1]["distance_ratio"])
        status = "wrist_proxy_only"

    return selected_idx, {
        "status": status,
        "method": selected["method"],
        "distance_ratio": selected["distance_ratio"],
        "confidence": selected["confidence"],
        "arrow_mouth_distance_ratio": selected.get("arrow_mouth_distance_ratio"),
        "arrow_contact_verified": False,
    }


def _kai_pose_features(observation: dict[str, Any]) -> dict[str, Any] | None:
    """手の高さと妻手位置を返す。MediaPipeは3D world座標、MMPoseのみの場合は2Dピクセル座標を使う。"""
    world = observation.get("mp_wlms")
    mm = observation.get("mm_res")
    lms2d = observation.get("mp_lms2d")
    if world is not None:
        idxs = (_MOUTH_L, _MOUTH_R, _L_SHOULDER, _R_SHOULDER, _L_HIP, _R_HIP, _L_WRIST, _R_WRIST)
        pts = [_lm_3d(world, i)[0] for i in idxs]
    elif mm is not None:
        idxs = (_MM_MOUTH_LEFT, _MM_MOUTH_RIGHT, _MM_L_SHOULDER, _MM_R_SHOULDER,
                _MM_L_HIP, _MM_R_HIP, _MM_L_WRIST, _MM_R_WRIST)
        pts = [np.asarray(mm["k2"][i][:2], dtype=np.float64) for i in idxs]
    elif lms2d is not None:
        def lm(idx: int) -> np.ndarray:
            point = lms2d[idx]
            return np.asarray([float(point.x), float(point.y)], dtype=np.float64)
        pts = [
            lm(_NOSE),
            lm(_NOSE),
            lm(_L_SHOULDER),
            lm(_R_SHOULDER),
            lm(_L_HIP),
            lm(_R_HIP),
            lm(_L_WRIST),
            lm(_R_WRIST),
        ]
        mouth_l, mouth_r, ls, rs, lh, rh, lw, rw = pts
        shoulder_mid = (ls + rs) * 0.5
        torso = float(np.linalg.norm(shoulder_mid - (lh + rh) * 0.5))
        if torso <= 1e-4:
            shoulder_width = float(np.linalg.norm(ls - rs))
            torso = max(shoulder_width * 1.4, 1e-4)
        mouth_y = float(mouth_l[1])
        shoulder_y = float((ls[1] + rs[1]) * 0.5)
        elbow_l = lm(_L_ELBOW)
        elbow_r = lm(_R_ELBOW)
        elbow_at_shoulder = (
            elbow_l[1] > float(lm(_NOSE)[1])
            and elbow_r[1] > float(lm(_NOSE)[1])
            and abs(elbow_l[1] - shoulder_y) <= torso * 0.35
            and abs(elbow_r[1] - shoulder_y) <= torso * 0.35
        )
        confidences = [float(lms2d[idx].visibility) for idx in (
            _NOSE, _L_SHOULDER, _R_SHOULDER, _L_ELBOW, _R_ELBOW, _L_WRIST, _R_WRIST
        )]
        return {
            "draw_height": (mouth_y - float(rw[1])) / torso,
            "bow_height": (mouth_y - float(lw[1])) / torso,
            "draw_wrist_rel": (rw - shoulder_mid) / torso,
            "draw_length_ratio": float(np.linalg.norm(lw - rw)) / torso,
            "elbows_at_shoulder": elbow_at_shoulder,
            "confidence": min(confidences),
        }
    else:
        return None
    mouth_l, mouth_r, ls, rs, lh, rh, lw, rw = pts
    shoulder_mid = (ls + rs) * 0.5
    # 肩幅は横から撮ると潰れるため、向きに左右されにくい体幹長を物差しにする
    torso = float(np.linalg.norm(shoulder_mid - (lh + rh) * 0.5))
    if torso <= 1e-4:
        return None
    mouth_y = float(mouth_l[1] + mouth_r[1]) * 0.5   # yは下向きが正
    # 撮影方向により片腕は隠れるので、信頼度で足切りせず時系列補間・中央値に任せる
    return {
        "draw_height": (mouth_y - float(rw[1])) / torso,
        "bow_height": (mouth_y - float(lw[1])) / torso,
        "draw_wrist_rel": (rw - shoulder_mid) / torso,
        "draw_length_ratio": float(np.linalg.norm(lw - rw)) / torso,
    }


def _right_wrist_relative_track(
    observations: list[dict[str, Any]],
) -> tuple[list[float], list[np.ndarray]]:
    """Build a smoothed right-wrist track relative to shoulder center and width."""
    timestamps = [float(ob["t"]) for ob in observations]
    points: list[np.ndarray] = []
    confidences: list[float] = []
    for observation in observations:
        joints = observation["joints"]
        left_shoulder = np.asarray(joints["L_Shoulder"], dtype=np.float64)
        right_shoulder = np.asarray(joints["R_Shoulder"], dtype=np.float64)
        right_wrist = np.asarray(observation.get("rw_pos", joints["R_Wrist"]), dtype=np.float64)
        shoulder_width = max(1e-3, _dist3d(left_shoulder, right_shoulder))
        shoulder_center = (left_shoulder + right_shoulder) * 0.5
        points.append((right_wrist - shoulder_center) / shoulder_width)
        confidences.append(float((observation.get("joint_vis") or {}).get("rw_pos", 1.0)))

    clean_points = _interpolate_low_conf_series(points, confidences, timestamps, thr=0.35)
    return timestamps, _one_euro_filter(clean_points, timestamps)


def _select_fallback_kai_index(
    observations: list[dict[str, Any]],
    features: list[dict[str, Any] | None],
) -> int:
    """離れピーク不明時に、最大引き前の安定フレームを選ぶ互換フォールバック。"""
    if not observations:
        return 0

    timestamps, relative_track = _right_wrist_relative_track(observations)
    speeds = [0.0] * len(relative_track)
    for idx in range(1, len(relative_track)):
        dt = max(1e-3, timestamps[idx] - timestamps[idx - 1])
        speeds[idx] = _dist3d(relative_track[idx], relative_track[idx - 1]) / dt

    eligible = [
        idx for idx, feature in enumerate(features)
        if feature is not None
    ]
    if not eligible:
        return int(np.argmin(speeds)) if speeds else 0

    ratios = [float(features[idx]["draw_length_ratio"]) for idx in eligible]
    max_ratio = max(ratios)
    ratio_threshold = max_ratio * 0.88
    full_draw = [
        idx for idx in eligible
        if float(features[idx]["draw_length_ratio"]) >= ratio_threshold
    ]
    candidates = full_draw or eligible
    return min(
        candidates,
        key=lambda idx: (
            -float(features[idx]["draw_length_ratio"]),
            speeds[idx],
            idx,
        ),
    )


def _detect_release_peaks(observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect release-motion peaks from the right-wrist relative track."""
    if len(observations) < 3:
        return []

    timestamps, track = _right_wrist_relative_track(observations)
    speeds = [0.0] * len(track)
    accelerations = [0.0] * len(track)
    for idx in range(1, len(track)):
        dt = max(1e-3, timestamps[idx] - timestamps[idx - 1])
        speeds[idx] = _dist3d(track[idx], track[idx - 1]) / dt
        if idx >= 2:
            speed_dt = max(1e-3, (timestamps[idx] - timestamps[idx - 2]) * 0.5)
            accelerations[idx] = abs(speeds[idx] - speeds[idx - 1]) / speed_dt

    candidates: list[dict[str, Any]] = []
    speed_median = float(np.median(speeds[1:])) if len(speeds) > 1 else 0.0
    speed_mad = float(np.median(np.abs(np.asarray(speeds[1:]) - speed_median))) if len(speeds) > 1 else 0.0
    accel_median = float(np.median(accelerations[2:])) if len(accelerations) > 2 else 0.0
    accel_mad = float(np.median(np.abs(np.asarray(accelerations[2:]) - accel_median))) if len(accelerations) > 2 else 0.0
    speed_threshold = max(_KAI_RELEASE_MIN_SPEED_SHOULDER_WIDTHS_S, speed_median + 4.0 * speed_mad)
    accel_threshold = max(_KAI_RELEASE_MIN_ACCEL_SHOULDER_WIDTHS_S2, accel_median + 4.0 * accel_mad)

    for idx in range(2, len(track) - 1):
        strength = min(speeds[idx] / speed_threshold, accelerations[idx] / accel_threshold)
        if (
            speeds[idx] >= speed_threshold
            and accelerations[idx] >= accel_threshold
            and strength >= speeds[idx - 1] / max(speed_threshold, 1e-3)
            and strength >= speeds[idx + 1] / max(speed_threshold, 1e-3)
        ):
            candidates.append({
                "index": idx,
                "t_sec": timestamps[idx],
                "speed_shoulder_widths_s": round(speeds[idx], 3),
                "acceleration_shoulder_widths_s2": round(accelerations[idx], 3),
                "strength": strength,
            })
    return candidates


def _detect_kai_segments(
    observations: list[dict[str, Any]],
    release_peaks: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if release_peaks is not None:
        times = [float(ob["t"]) for ob in observations]
        features = [_kai_pose_features(ob) for ob in observations]
        valid_ratios = [
            float(feature["draw_length_ratio"])
            for feature in features
            if feature is not None
        ]
        if not valid_ratios:
            return []
        max_ratio = max(valid_ratios)
        threshold = max_ratio * 0.88
        qualifies = [
            feature is not None
            and float(feature["draw_length_ratio"]) >= threshold
            and bool(feature.get("elbows_at_shoulder", True))
            for feature in features
        ]
        segments: list[dict[str, Any]] = []
        for peak in release_peaks:
            release_idx = int(peak["index"])
            target_idx = max(0, release_idx - 2)
            anchor_candidates = [
                idx for idx in range(release_idx)
                if qualifies[idx]
                and abs(times[idx] - times[target_idx]) <= 0.31
            ]
            if not anchor_candidates:
                continue
            end_idx = min(anchor_candidates, key=lambda idx: abs(idx - target_idx))
            start_idx = end_idx
            while start_idx > 0 and qualifies[start_idx - 1]:
                start_idx -= 1
            stable = list(range(start_idx, end_idx + 1))
            if len(stable) < 2 or times[end_idx] - times[start_idx] < 0.10:
                continue
            representative_idx = min(
                stable,
                key=lambda idx: (
                    -float(features[idx]["draw_length_ratio"]),
                    abs(idx - end_idx),
                ),
            )
            segments.append({
                "start_idx": start_idx,
                "end_idx": end_idx,
                "frame_indices": stable,
                "release_idx": release_idx,
                "representative_idx": representative_idx,
                "start_t_sec": times[start_idx],
                "end_t_sec": times[end_idx],
                "release_t_sec": times[release_idx],
                "duration_sec": round(times[end_idx] - times[start_idx], 3),
                "draw_length_ratio": round(float(features[representative_idx]["draw_length_ratio"]), 3),
                "release_speed_shoulder_widths_s": peak["speed_shoulder_widths_s"],
                "release_acceleration_shoulder_widths_s2": peak["acceleration_shoulder_widths_s2"],
                "release_confirmed": True,
                "short_kai": False,
            })
        return segments

    """打起し → 口の高さへの引き下ろし → 離れ の順で、一射ごとの会を探す。"""
    times = [float(ob["t"]) for ob in observations]
    feats = [_kai_pose_features(ob) for ob in observations]
    valid = [i for i, f in enumerate(feats) if f is not None]

    raised: list[list[int]] = []
    for i in valid:
        if min(feats[i]["draw_height"], feats[i]["bow_height"]) < _KAI_RAISED_MIN_HEIGHT:
            continue
        if raised and times[i] - times[raised[-1][-1]] <= 1.0:
            raised[-1].append(i)
        else:
            raised.append([i])

    def position(i: int, pool: list[int]) -> np.ndarray:  # 前後の中央値で推定ノイズをならす
        return np.median([feats[j]["draw_wrist_rel"] for j in pool if abs(times[j] - times[i]) <= 0.25], axis=0)

    segments: list[dict[str, Any]] = []
    for k, group in enumerate(raised):
        limit = raised[k + 1][0] if k + 1 < len(raised) else len(observations)
        drawn: list[int] = []
        release_idx, release_speed = None, 0.0
        for i in (j for j in valid if group[-1] < j < limit):
            f = feats[i]
            if drawn:
                # 離れ: 直前の位置から大きく移り、その後も戻らない（1コマのノイズは無視）
                before = np.median([feats[j]["draw_wrist_rel"] for j in drawn[-3:]], axis=0)
                upcoming = [j for j in valid if i <= j < limit][:3]
                after = np.median([feats[j]["draw_wrist_rel"] for j in upcoming], axis=0)
                moved = _dist3d_any(f["draw_wrist_rel"], before)
                if min(moved, _dist3d_any(after, before)) >= _KAI_RELEASE_MIN_MOVE:
                    release_idx = i
                    release_speed = moved / max(1e-3, times[i] - times[drawn[-1]])
                    break
                if f["bow_height"] < _KAI_BOW_HAND_MIN_HEIGHT:
                    break
                drawn.append(i)
            elif (abs(f["draw_height"]) <= _KAI_DRAW_LEVEL_TOLERANCE
                    and f["bow_height"] >= _KAI_BOW_HAND_MIN_HEIGHT):
                drawn.append(i)
        if not drawn:
            continue

        end = drawn[-1]
        final = np.median([feats[i]["draw_wrist_rel"] for i in drawn if times[end] - times[i] <= 0.5], axis=0)
        first = len(drawn) - 1
        while first > 0 and _dist3d_any(position(drawn[first - 1], drawn), final) <= _KAI_SETTLED_RADIUS_RATIO:
            first -= 1
        frames = drawn[first:]
        duration = times[end] - times[frames[0]]
        # 代表は会の後半（伸合い）で最も静かなフレーム
        rep = min(
            frames[len(frames) // 2:],
            key=lambda i: _dist3d_any(feats[i]["draw_wrist_rel"], position(i, frames)),
        )
        release_at = release_idx if release_idx is not None else min(len(observations) - 1, end + 1)
        segments.append({
            "start_idx": frames[0],
            "end_idx": end,
            "frame_indices": frames,
            "release_idx": release_at,
            "release_confirmed": release_idx is not None,
            "short_kai": release_idx is None,   # 離れ未確認は参考扱い
            "representative_idx": rep,
            "start_t_sec": times[frames[0]],
            "end_t_sec": times[end],
            "release_t_sec": times[release_at],
            "duration_sec": round(duration, 3),
            "draw_length_ratio": round(float(feats[rep]["draw_length_ratio"]), 3),
            "release_speed_shoulder_widths_s": round(release_speed, 3),
            "release_acceleration_shoulder_widths_s2": round(release_speed / max(1e-3, times[release_at] - times[end]), 3),
        })
    return segments


def _dist3d_any(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


def _primary_kai_segment(segments: list[dict[str, Any]]) -> dict[str, Any]:
    """離れが確認できた会を優先し、その中で最も長いものを選ぶ。"""
    return max(segments, key=lambda s: (s["release_confirmed"], s["duration_sec"], s["draw_length_ratio"]))


def _mmpose_target_indices(observations: list[dict[str, Any]], segments: list[dict[str, Any]]) -> list[int]:
    """重いMMPoseは会の前後だけに適用する。"""
    times = [float(ob["t"]) for ob in observations]
    targets: set[int] = set()
    for seg in segments:
        frames = seg["frame_indices"]
        targets.update(frames[:: max(1, len(frames) // 12)])
        targets.add(seg["representative_idx"])
        before = [i for i, t in enumerate(times) if seg["start_t_sec"] - 3.0 <= t < seg["start_t_sec"]]
        targets.update(before[::3])
        targets.update(i for i, t in enumerate(times) if abs(t - seg["release_t_sec"]) <= 0.5)
    return sorted(targets)


def _ordered_phase_frame_indices(
    phase_indices: dict[str, int],
    kai_idx: int,
) -> list[tuple[str, int]]:
    return [("kai", kai_idx)] + [
        (phase, frame_idx)
        for phase, frame_idx in phase_indices.items()
        if phase != "kai"
    ]


def extract_media_biomechanics(
    file_path: str,
    is_video: bool = True,
    user_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    動画または画像ファイルから MMPose (Wholebody3d / RTMW3D-x 133点) および
    MediaPipe PoseLandmarker で関節座標を実測し、射法八節フェーズ、物理指標、3D骨格座標を返す。
    user_profile が渡された場合は、ユーザーの体格キャリブレーション・段位/課題に応じた
    早気しきい値および理想の会許容誤差を個別に適用する。
    """
    if not is_cv_pose_available() or not file_path or not os.path.exists(file_path):
        return {"available": False, "reason": "cv_or_pose_unavailable"}

    prof = user_profile or {}
    hayake_thr_sec = _clamp(float(prof.get("hayake_threshold_sec", 1.3) or 1.3), 0.6, 5.0)
    profile_label = str(prof.get("profile_label", "") or "")

    landmarker = None
    cap = None
    try:
        wb = _get_mmpose_wholebody3d()
        landmarker = _create_pose_landmarker()

        sampled_frames: list[tuple[float, np.ndarray]] = []
        if is_video:
            cap = cv2.VideoCapture(file_path)
            if not cap.isOpened():
                return {"available": False, "reason": "video_open_failed"}
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            if fps <= 1.0 or fps > 240.0:
                fps = 30.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            # 会と離れを逃さないよう約10fpsで走査（MediaPipeが無い場合は処理時間のため上限を下げる）
            max_samples = _VIDEO_MAX_SCAN_FRAMES if landmarker is not None else 120
            step = max(1, int(round(fps / _VIDEO_SCAN_FPS)))
            if total_frames > 0:
                step = max(step, int(math.ceil(total_frames / max_samples)))
            idx = 0
            while len(sampled_frames) < max_samples and cap.grab():
                if idx % step == 0:
                    ok, frame = cap.retrieve()
                    if ok and frame is not None:
                        scale = _VIDEO_MAX_SIDE_PX / max(frame.shape[:2])
                        if scale < 1.0:
                            frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                        sampled_frames.append((idx / fps, frame))
                idx += 1
        else:
            raw_bytes = np.fromfile(file_path, dtype=np.uint8)
            frame = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
            if frame is None:
                return {"available": False, "reason": "image_decode_failed"}
            sampled_frames.append((0.0, frame))

        if not sampled_frames:
            return {"available": False, "reason": "no_frames"}

        observations: list[dict[str, Any]] = []
        used_mmpose = False
        used_mediapipe = False

        # 動画で MediaPipe が使える場合は全48フレームを高速スキャンして時間曲線を取得し、
        # 主要キーフレームに対して MMPose Wholebody3d (133点) を実行するハイブリッド動作
        if landmarker is not None and (is_video or wb is None):
            per_frame_poses: list[tuple[float, np.ndarray, list[tuple[Any, Any]]]] = []
            for t_sec, frame_bgr in sampled_frames:
                rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                res = landmarker.detect(mp_img)
                if not res.pose_landmarks or not res.pose_world_landmarks:
                    continue
                n_people = min(len(res.pose_landmarks), len(res.pose_world_landmarks))
                per_frame_poses.append((
                    t_sec,
                    frame_bgr,
                    [(res.pose_landmarks[i], res.pose_world_landmarks[i]) for i in range(n_people)],
                ))
            # 複数人が映る場合は、会に入っている（弓を引く姿勢が最も明確な）射手の系列だけを使う
            observations = _select_shooter_observations(per_frame_poses)

            filtered_lms2d: list[list[Any]] = []
            filtered_wlms: list[list[Any]] = []
            if observations:
                timestamps = [float(ob["t"]) for ob in observations]
                filtered_lms2d = _smooth_landmark_sequence(
                    [ob["raw_mp_lms2d"] for ob in observations],
                    timestamps,
                )
                filtered_wlms = _smooth_landmark_sequence(
                    [ob["raw_mp_wlms"] for ob in observations],
                    timestamps,
                )

            for ob, lms2d, wlms in zip(observations, filtered_lms2d, filtered_wlms):
                used_mediapipe = True
                cam_ang, _ = _detect_camera_angle_from_2d(lms2d)
                joints, meta = _world_to_yumiqa_joints(wlms, lms2d, cam_ang)

                lw = _lm_2d(lms2d, _L_WRIST)
                rw = _lm_2d(lms2d, _R_WRIST)
                le = _lm_2d(lms2d, _L_EAR)
                re = _lm_2d(lms2d, _R_EAR)
                ls = _lm_2d(lms2d, _L_SHOULDER)
                rs = _lm_2d(lms2d, _R_SHOULDER)
                wrist_rel_h = (ls[1] + rs[1]) * 0.5 - (lw[1] + rw[1]) * 0.5
                ob.update({
                    "mp_lms2d": lms2d,
                    "mp_wlms": wlms,
                    "mm_res": None,
                    "camera_angle": cam_ang,
                    "joints": joints,
                    "meta": meta,
                    "wrist_span": meta["wrist_span_norm"],
                    "wrist_rel_height": wrist_rel_h,
                    "lw_pos": np.array(joints["L_Wrist"], dtype=np.float64),
                    "rw_pos": np.array(joints["R_Wrist"], dtype=np.float64),
                    "head_pos": np.array(joints["Head"], dtype=np.float64),
                    "joint_vis": {
                        "lw_pos": float(lw[2]),
                        "rw_pos": float(rw[2]),
                        "head_pos": float(max(le[2], re[2])),
                    },
                    "ear_sh_ratio": meta["ear_shoulder_ratio"],
                })

        # 画像または MediaPipe 非検出時: 全サンプルに MMPose Wholebody3d を直接適用
        if not observations and wb is not None:
            for t_sec, frame_bgr in sampled_frames:
                mm = _run_mmpose_on_frame(wb, frame_bgr)
                if mm is None:
                    continue
                used_mmpose = True
                joints = mm["joints"]
                meta = mm["meta"]
                observations.append({
                    "t": t_sec,
                    "frame": frame_bgr,
                    "mp_lms2d": None,
                    "mm_res": mm,
                    "camera_angle": mm["camera_angle"],
                    "joints": joints,
                    "meta": meta,
                    "wrist_span": meta["wrist_span_norm"],
                    "wrist_rel_height": mm["wrist_rel_height"],
                    "lw_pos": np.array(joints["L_Wrist"], dtype=np.float64),
                    "rw_pos": np.array(joints["R_Wrist"], dtype=np.float64),
                    "head_pos": np.array(joints["Head"], dtype=np.float64),
                    "joint_vis": {
                        "lw_pos": float(mm["sc"][_MM_L_WRIST]),
                        "rw_pos": float(mm["sc"][_MM_R_WRIST]),
                        "head_pos": float(max(mm["sc"][_MM_L_EAR], mm["sc"][_MM_R_EAR])),
                    },
                    "ear_sh_ratio": meta["ear_shoulder_ratio"],
                })

        if not observations:
            return {"available": False, "reason": "no_pose_detected"}

        # 多数決で代表カメラ角度を決定
        angle_counts: dict[str, int] = {}
        for ob in observations:
            a = ob["camera_angle"]
            angle_counts[a] = angle_counts.get(a, 0) + 1
        dominant_angle = max(angle_counts.items(), key=lambda x: x[1])[0]

        # 時系列フェーズ検出（打起し・会・離れ・残心）
        n_obs = len(observations)
        key_idx = 0
        kai_indices: list[int] = [0]
        phase_indices: dict[str, int] = {"kai": 0}
        kai_segments: list[dict[str, Any]] = []
        release_peaks: list[dict[str, Any]] = []
        kai_fallback = False
        hanare_idx = 0
        kai_duration_sec = 0.0
        kai_sway_cm = 0.0
        hanare_jerk = 0.0
        shrug_drop_pct = 0.0

        if is_video:
            kai_segments = _detect_kai_segments(observations)
            if not kai_segments:
                # 別の節（弓構えなど）を会として出さない
                return {"available": False, "reason": "kai_not_detected"}
            else:
                for segment in kai_segments:
                    segment["kuchiwari_alignment"] = {
                        "status": "unavailable",
                        "method": "unavailable",
                        "arrow_contact_verified": False,
                    }
                primary_segment = _primary_kai_segment(kai_segments)
                kai_fallback = bool(primary_segment["short_kai"])
                release_peaks = [
                    {
                        "t_sec": s["release_t_sec"],
                        "speed_shoulder_widths_s": s["release_speed_shoulder_widths_s"],
                        "acceleration_shoulder_widths_s2": s["release_acceleration_shoulder_widths_s2"],
                    }
                    for s in kai_segments if s["release_confirmed"]
                ]
                key_idx = int(primary_segment["representative_idx"])
                kai_indices = list(primary_segment["frame_indices"])
                hanare_idx = int(primary_segment["release_idx"])
                kai_duration_sec = float(primary_segment["duration_sec"])
                hanare_jerk = float(primary_segment["release_speed_shoulder_widths_s"])
                primary_start = int(primary_segment["start_idx"])
                if len(kai_indices) >= 2:
                    lw_pts = np.array([observations[idx]["lw_pos"] for idx in kai_indices])
                    rw_pts = np.array([observations[idx]["rw_pos"] for idx in kai_indices])
                    hd_pts = np.array([observations[idx]["head_pos"] for idx in kai_indices])
                    sway_m = (
                        float(np.mean(np.std(lw_pts, axis=0)))
                        + float(np.mean(np.std(rw_pts, axis=0)))
                        + float(np.mean(np.std(hd_pts, axis=0)))
                    ) / 3.0
                    kai_sway_cm = round(sway_m * 100.0, 2)

                base_ear_sh = float(np.median([ob["ear_sh_ratio"] for ob in observations[: max(1, n_obs // 5)]]))
                uchi_end = max(1, primary_start)
                uchi_from = max(
                    [s["release_idx"] for s in kai_segments if s["release_idx"] < primary_start],
                    default=0,
                )
                uchi_idx = max(range(uchi_from, uchi_end), key=lambda i: observations[i]["wrist_rel_height"])
                phase_indices = {"uchiokoshi": uchi_idx, "kai": key_idx}
                if primary_segment["release_confirmed"]:
                    zanshin_t = float(observations[hanare_idx]["t"]) + 1.0
                    phase_indices["hanare"] = hanare_idx
                    phase_indices["zanshin"] = min(
                        range(hanare_idx, n_obs), key=lambda i: abs(observations[i]["t"] - zanshin_t)
                    )
                kai_ear_sh = float(np.median([observations[i]["ear_sh_ratio"] for i in kai_indices]))
                if base_ear_sh > 1e-4:
                    shrug_drop_pct = round(((base_ear_sh - kai_ear_sh) / base_ear_sh) * 100.0, 1)
        else:
            key_idx = n_obs // 2
            phase_indices = {"kai": key_idx}

        # 指先の速度・加速度を追うため、動画は全サンプルへ、静止画は代表フレームへMMPoseを適用
        if wb is not None:
            kai_sample_idxs: list[int] = []
            if len(kai_indices) >= 3:
                kai_sample_idxs = [
                    kai_indices[len(kai_indices) // 4],
                    key_idx,
                    kai_indices[(3 * len(kai_indices)) // 4],
                ]
            else:
                kai_sample_idxs = list(kai_indices)
            target_idxs = (
                sorted(set(_mmpose_target_indices(observations, kai_segments)) | set(phase_indices.values()))
                if is_video
                else sorted(set(list(phase_indices.values()) + kai_sample_idxs))[:6]
            )
            for tidx in target_idxs:
                ob = observations[tidx]
                if ob["mm_res"] is None:
                    mm = _run_mmpose_on_frame(wb, ob["frame"], anchor=ob.get("anchor"))
                    if mm is not None:
                        used_mmpose = True
                        ob["mm_res"] = mm
                        ob["joints"] = mm["joints"]
                        ob["meta"].update(mm["meta"])
                        ob["camera_angle"] = mm["camera_angle"]

        if is_video and kai_segments:
            _correct_kai_right_elbows(observations, kai_segments)

        if is_video and kai_segments:
            for segment in kai_segments:
                segment_idx, segment_alignment = _select_kuchiwari_candidate(
                    observations,
                    segment["frame_indices"],
                    int(segment["representative_idx"]),
                )
                segment["representative_idx"] = segment_idx
                segment["kuchiwari_alignment"] = segment_alignment
            primary_segment = _primary_kai_segment(kai_segments)
            key_idx = int(primary_segment["representative_idx"])
            kai_indices = list(primary_segment["frame_indices"])
            hanare_idx = int(primary_segment["release_idx"])
            kai_duration_sec = float(primary_segment["duration_sec"])
            hanare_jerk = float(primary_segment["release_speed_shoulder_widths_s"])
            kuchiwari_alignment = dict(primary_segment["kuchiwari_alignment"])
            phase_indices["kai"] = key_idx
        else:
            key_idx, kuchiwari_alignment = _select_kuchiwari_candidate(
                observations,
                kai_indices,
                key_idx,
            )
            phase_indices["kai"] = key_idx

        hand_hanare_idx = hanare_idx if is_video and n_obs >= 2 else key_idx
        hand_analysis = _build_mmpose_hand_analysis(
            observations,
            kai_idx=key_idx,
            hanare_idx=hand_hanare_idx,
        )

        rep_obs, rep_meta = _select_kai_representative(
            observations,
            kai_indices,
            key_idx,
        )

        # MMPoseが主要フレームで取得できた場合、角度を MMPose の高精度結果で更新
        if rep_obs.get("mm_res") is not None:
            dominant_angle = rep_obs["mm_res"]["camera_angle"]

        phase_labels = {
            "uchiokoshi": "1. Uchiokoshi",
            "kai": "2. Kai candidate",
            "hanare": "3. Hanare",
            "zanshin": "4. Zanshin",
        }
        if kuchiwari_alignment["status"] in (
            "thumb_base_near_mouth_estimate",
            "arrow_line_near_mouth_estimate",
        ):
            phase_labels["kai"] = "2. Kai candidate (mouth alignment estimate)"
        keyframes_jpeg: list[dict[str, Any]] = []
        used_idx: set[int] = set()
        phase_render_indices = _ordered_phase_frame_indices(phase_indices, key_idx)
        for pkey, pidx in phase_render_indices:
            if pidx in used_idx and len(phase_indices) > 1:
                continue
            used_idx.add(pidx)
            ob = observations[pidx]
            mm_r = ob.get("mm_res")
            jpg = _draw_skeleton_overlay_jpeg(
                ob["frame"],
                phase_labels.get(pkey, pkey),
                mp_lms2d=ob.get("mp_lms2d"),
                mm_kpts2d=mm_r["k2"] if mm_r else None,
                mm_scores=mm_r["sc"] if mm_r else None,
                mm_corrected_indices={_MM_R_ELBOW}
                if mm_r and mm_r.get("right_elbow_corrected")
                else None,
            )
            if jpg:
                keyframes_jpeg.append({"phase": pkey, "label": phase_labels.get(pkey, pkey), "t_sec": round(ob["t"], 2), "jpeg": jpg})
        kai_keyframe = next(
            (keyframe for keyframe in keyframes_jpeg if keyframe["phase"] == "kai"),
            None,
        )
        kai_segments_output: list[dict[str, Any]] = []
        if is_video:
            for segment_idx, segment in enumerate(kai_segments):
                representative_idx = int(segment["representative_idx"])
                representative = observations[representative_idx]
                representative_mm = representative.get("mm_res")
                segment_phase = "kai" if representative_idx == key_idx else f"kai_{segment_idx + 1}"
                segment_frame = (
                    kai_keyframe["jpeg"]
                    if representative_idx == key_idx and kai_keyframe
                    else _draw_skeleton_overlay_jpeg(
                        representative["frame"],
                        f"2. Kai candidate #{segment_idx + 1}",
                        mp_lms2d=representative.get("mp_lms2d"),
                        mm_kpts2d=representative_mm["k2"] if representative_mm else None,
                        mm_scores=representative_mm["sc"] if representative_mm else None,
                        mm_corrected_indices={_MM_R_ELBOW}
                        if representative_mm and representative_mm.get("right_elbow_corrected")
                        else None,
                    )
                )
                if segment_frame and representative_idx != key_idx:
                    keyframes_jpeg.append({
                        "phase": segment_phase,
                        "label": f"2. Kai candidate #{segment_idx + 1}",
                        "t_sec": round(float(representative["t"]), 2),
                        "jpeg": segment_frame,
                    })
                kai_segments_output.append({
                    "index": segment_idx + 1,
                    "start_t_sec": round(float(segment["start_t_sec"]), 2),
                    "end_t_sec": round(float(segment["end_t_sec"]), 2),
                    "release_t_sec": round(float(segment["release_t_sec"]), 2),
                    "representative_t_sec": round(float(representative["t"]), 2),
                    "duration_sec": float(segment["duration_sec"]),
                    "draw_length_ratio": float(segment["draw_length_ratio"]),
                    "release_speed_shoulder_widths_s": float(segment["release_speed_shoulder_widths_s"]),
                    "release_acceleration_shoulder_widths_s2": float(segment["release_acceleration_shoulder_widths_s2"]),
                    "kuchiwari_alignment": segment["kuchiwari_alignment"],
                    "frame_jpeg": segment_frame,
                })

        pitch_abs = abs(float(rep_meta["trunk_tilt_pitch"]))
        roll_abs = abs(float(rep_meta["trunk_tilt_roll"]))
        sh_lvl_abs = abs(float(rep_meta["shoulder_draw_level"]))
        yaju_dev = max(abs(float(rep_meta["torikake_depth"])), abs(float(rep_meta["oshide_angle_y"])), abs(float(rep_meta["elbow_back_depth"])))

        is_hayake = bool(
            is_video
            and kai_segments
            and n_obs >= 2
            and primary_segment["release_confirmed"]
            and kai_duration_sec < hayake_thr_sec
        )
        relax_phys = _clamp(92.0 - max(0.0, shrug_drop_pct) * 1.4 - sh_lvl_abs * 2.6, 38.0, 96.0)
        deep_phys = _clamp(88.0 - max(0.0, abs(float(rep_meta["elbow_back_depth"])) - 2.0) * 2.5 - sh_lvl_abs * 1.8, 40.0, 95.0)
        core_phys = _clamp(92.0 - pitch_abs * 2.2 - roll_abs * 2.8 - kai_sway_cm * 3.0, 38.0, 97.0)
        cross_phys = _clamp(90.0 - sh_lvl_abs * 2.4 - yaju_dev * 2.0 - (10.0 if is_hayake else 0.0), 40.0, 96.0)

        physical_scores: dict[str, float] = {
            "首肩の脱力(僧帽筋)": round(relax_phys, 1),
            "背中の引き込み(広背筋)": round(deep_phys, 1),
            "体幹・丹田の安定": round(core_phys, 1),
            "十文字の伸び合い": round(cross_phys, 1),
        }
        if "mmpose_tenouchi_score" in rep_meta:
            physical_scores["手の内の柔らかさ"] = float(rep_meta["mmpose_tenouchi_score"])

        if used_mmpose and used_mediapipe:
            pose_engine = "mmpose_rtmw3d+mediapipe"
        elif used_mmpose:
            pose_engine = "mmpose_rtmw3d"
        else:
            pose_engine = "mediapipe_pose"

        reliability = _compute_reliability_map(dominant_angle, "single_view", rep_meta["pose_visibility_avg"])

        cal_h = prof.get("calibrated_height_scale")
        cal_sh = prof.get("calibrated_shoulder_width_scale")
        cal_dr = prof.get("calibrated_draw_length_ratio")
        eff_h = (float(rep_meta["height_scale"]) * 0.65 + float(cal_h) * 0.35) if cal_h else float(rep_meta["height_scale"])
        eff_sh = (float(rep_meta["shoulder_width_scale"]) * 0.65 + float(cal_sh) * 0.35) if cal_sh else float(rep_meta["shoulder_width_scale"])
        eff_dr = (float(rep_meta["draw_length_ratio"]) * 0.65 + float(cal_dr) * 0.35) if cal_dr else float(rep_meta["draw_length_ratio"])

        ideal_joints = compute_ideal_kai_joints(
            height_scale=eff_h,
            shoulder_width_scale=eff_sh,
            arm_scale=1.0 + eff_dr * 0.003,
        )
        kai_deviations = compute_ideal_kai_deviations(rep_obs["joints"], ideal_joints, user_profile=prof)
        raw_measured_joints = {
            jk: [round(float(v), 3) for v in vals]
            for jk, vals in rep_obs["joints"].items()
            if isinstance(vals, (list, tuple)) and len(vals) == 3
        }

        posture_3d: dict[str, Any] = {
            "camera_angle": dominant_angle,
            "trunk_tilt_pitch": rep_meta["trunk_tilt_pitch"],
            "trunk_tilt_roll": rep_meta["trunk_tilt_roll"],
            "shoulder_draw_level": rep_meta["shoulder_draw_level"],
            "height_scale": rep_meta["height_scale"],
            "shoulder_width_scale": rep_meta["shoulder_width_scale"],
            "draw_length_ratio": rep_meta["draw_length_ratio"],
            "torikake_depth": rep_meta["torikake_depth"],
            "elbow_back_depth": rep_meta["elbow_back_depth"],
            "oshide_angle_y": rep_meta["oshide_angle_y"],
            "measured_joints_3d": raw_measured_joints,
            "ideal_joints_3d": ideal_joints,
            "kai_deviations": kai_deviations,
            "kai_segments": [
                {
                    key: value
                    for key, value in segment.items()
                    if key != "frame_jpeg"
                }
                for segment in kai_segments_output
            ],
            "fusion_mode": "single_view",
            "pose_engine": pose_engine,
            "kai_fallback": kai_fallback,
            "kai_segment_confidence": "limited" if kai_fallback else "detected",
            "reliability": reliability,
            "kuchiwari_alignment": kuchiwari_alignment,
            "kai_duration_sec": round(kai_duration_sec, 2),
            "kai_segment_count": len(kai_segments_output),
            "kai_sway_cm": kai_sway_cm,
            "shrug_drop_pct": shrug_drop_pct,
            "hakama_interpolated": rep_meta["hakama_interpolated"],
        }
        if "mmpose_tenouchi_score" in rep_meta:
            posture_3d["mmpose_tenouchi_score"] = rep_meta["mmpose_tenouchi_score"]
        if "foot_stance_px_diff" in rep_meta:
            posture_3d["foot_stance_px_diff"] = rep_meta["foot_stance_px_diff"]
        hanare_t_sec: float | None = None
        if is_video and n_obs >= 2 and primary_segment["release_confirmed"]:
            hanare_t_sec = round(float(observations[hanare_idx]["t"]), 2)
        bow_arrow_cv = _detect_bow_arrow_lines_2d(rep_obs.get("frame"))
        if bow_arrow_cv.get("bow_line_detected") is not None:
            posture_3d["bow_line_detected"] = bool(bow_arrow_cv["bow_line_detected"])
        if "arrow_cv_tilt_deg" in bow_arrow_cv:
            posture_3d["arrow_cv_tilt_deg"] = bow_arrow_cv["arrow_cv_tilt_deg"]
        if profile_label:
            posture_3d["user_profile_label"] = profile_label

        measured_metrics = {
            "kai_duration_sec": round(kai_duration_sec, 2),
            "kai_sway_cm": kai_sway_cm,
            "shrug_drop_pct": shrug_drop_pct,
            "hanare_jerk": round(hanare_jerk, 2),
            "hanare_t_sec": hanare_t_sec,
            "hakama_interpolated": rep_meta["hakama_interpolated"],
            "pose_visibility_avg": rep_meta["pose_visibility_avg"],
            "hayake_warning": is_hayake,
            "hayake_threshold_sec": round(hayake_thr_sec, 2),
            "pose_engine": pose_engine,
            "mmpose_tenouchi_score": rep_meta.get("mmpose_tenouchi_score"),
            "bow_line_detected": bow_arrow_cv.get("bow_line_detected"),
            "arrow_cv_tilt_deg": bow_arrow_cv.get("arrow_cv_tilt_deg"),
        }
        if hand_analysis is not None:
            measured_metrics["hand_analysis"] = hand_analysis

        return {
            "available": True,
            "is_video": is_video,
            "frames_analyzed": n_obs,
            "camera_angle": dominant_angle,
            "pose_engine": pose_engine,
            "posture_3d": posture_3d,
            "physical_scores": physical_scores,
            "measured_metrics": measured_metrics,
            "keyframes_jpeg": keyframes_jpeg,
            "kai_frame_jpeg": kai_keyframe["jpeg"] if kai_keyframe else None,
            "kai_frame_t_sec": kai_keyframe["t_sec"] if kai_keyframe else None,
            "kai_segments": kai_segments_output,
            "release_peaks": [
                {
                    "t_sec": round(float(peak["t_sec"]), 2),
                    "speed_shoulder_widths_s": float(peak["speed_shoulder_widths_s"]),
                    "acceleration_shoulder_widths_s2": float(peak["acceleration_shoulder_widths_s2"]),
                }
                for peak in release_peaks
            ],
        }
    except Exception as e:
        print(f"[extract_media_biomechanics error]: {type(e).__name__}: {e}", flush=True)
        return {"available": False, "reason": f"extract_error: {type(e).__name__}"}
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
        if landmarker is not None:
            try:
                landmarker.close()
            except Exception:
                pass


def fuse_dual_view_biomechanics(
    bio_a: dict[str, Any],
    bio_b: dict[str, Any],
    user_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    2視点（例: 正面 front + 的正面 side または 真上 top）の実測結果を統合し、
    X/Z（左右・上下）は正面系、Y/Pitch（前後奥行き・前傾後傾）は側面/俯瞰系から実測合成する。
    """
    if not bio_a.get("available"):
        return bio_b
    if not bio_b.get("available"):
        return bio_a

    ang_a = bio_a.get("camera_angle", "front")
    ang_b = bio_b.get("camera_angle", "front")
    if ang_a in ("side", "top") and ang_b not in ("side", "top"):
        primary_xz, depth_src = bio_b, bio_a
    else:
        primary_xz, depth_src = bio_a, bio_b

    p_xz = dict(primary_xz.get("posture_3d") or {})
    p_dp = dict(depth_src.get("posture_3d") or {})

    merged_posture = dict(p_xz)
    if depth_src.get("camera_angle") in ("side", "top"):
        merged_posture["trunk_tilt_pitch"] = p_dp.get("trunk_tilt_pitch", p_xz.get("trunk_tilt_pitch", 0.0))
        merged_posture["torikake_depth"] = p_dp.get("torikake_depth", p_xz.get("torikake_depth", 0.0))
        merged_posture["elbow_back_depth"] = p_dp.get("elbow_back_depth", p_xz.get("elbow_back_depth", 0.0))
        merged_posture["oshide_angle_y"] = p_dp.get("oshide_angle_y", p_xz.get("oshide_angle_y", 0.0))

    j_xz = p_xz.get("measured_joints_3d")
    j_dp = p_dp.get("measured_joints_3d")
    if isinstance(j_xz, dict) and isinstance(j_dp, dict):
        fused_joints: dict[str, list[float]] = {}
        for k, pt in j_xz.items():
            if k in j_dp and len(pt) == 3 and len(j_dp[k]) == 3:
                fused_joints[k] = [pt[0], j_dp[k][1], pt[2]]
            else:
                fused_joints[k] = list(pt)
        merged_posture["measured_joints_3d"] = fused_joints

    avg_vis = (
        float((primary_xz.get("measured_metrics") or {}).get("pose_visibility_avg", 0.7))
        + float((depth_src.get("measured_metrics") or {}).get("pose_visibility_avg", 0.7))
    ) * 0.5
    merged_posture["fusion_mode"] = "dual_view"
    merged_posture["reliability"] = _compute_reliability_map(p_xz.get("camera_angle", "front"), "dual_view", avg_vis)

    sc_a = primary_xz.get("physical_scores") or {}
    sc_b = depth_src.get("physical_scores") or {}
    merged_phys: dict[str, float] = {}
    for k in set(sc_a.keys()) | set(sc_b.keys()):
        vals = [float(d[k]) for d in (sc_a, sc_b) if k in d]
        if vals:
            merged_phys[k] = round(sum(vals) / len(vals), 1)

    m_a = primary_xz.get("measured_metrics") or {}
    m_b = depth_src.get("measured_metrics") or {}
    t_han_a = m_a.get("hanare_t_sec")
    t_han_b = m_b.get("hanare_t_sec")
    hanare_sync_diff = (
        round(abs(float(t_han_a) - float(t_han_b)), 2)
        if isinstance(t_han_a, (int, float)) and isinstance(t_han_b, (int, float))
        else None
    )
    merged_metrics = {
        "kai_duration_sec": max(float(m_a.get("kai_duration_sec", 0.0)), float(m_b.get("kai_duration_sec", 0.0))),
        "kai_sway_cm": round((float(m_a.get("kai_sway_cm", 0.0)) + float(m_b.get("kai_sway_cm", 0.0))) * 0.5, 2),
        "shrug_drop_pct": round((float(m_a.get("shrug_drop_pct", 0.0)) + float(m_b.get("shrug_drop_pct", 0.0))) * 0.5, 1),
        "hanare_jerk": max(float(m_a.get("hanare_jerk", 0.0)), float(m_b.get("hanare_jerk", 0.0))),
        "hanare_sync_diff_sec": hanare_sync_diff,
        "hakama_interpolated": bool(m_a.get("hakama_interpolated") or m_b.get("hakama_interpolated")),
        "pose_visibility_avg": round(avg_vis, 3),
        "hayake_warning": bool(m_a.get("hayake_warning") or m_b.get("hayake_warning")),
        "hayake_threshold_sec": m_a.get("hayake_threshold_sec") or m_b.get("hayake_threshold_sec") or 1.3,
        "pose_engine": primary_xz.get("pose_engine") or depth_src.get("pose_engine"),
    }
    hand_candidates = [
        result
        for result in (m_a.get("hand_analysis"), m_b.get("hand_analysis"))
        if isinstance(result, dict) and result.get("available")
    ]
    if hand_candidates:
        def hand_confidence(result: dict[str, Any]) -> float:
            summaries = (result.get("kai_summary"), result.get("hanare_summary"))
            values = [
                float(summary["landmark_confidence"])
                for summary in summaries
                if isinstance(summary, dict) and summary.get("landmark_confidence") is not None
            ]
            return sum(values) / len(values) if values else 0.0

        merged_metrics["hand_analysis"] = max(hand_candidates, key=hand_confidence)

    if user_profile and isinstance(merged_posture.get("measured_joints_3d"), dict):
        merged_posture["kai_deviations"] = compute_ideal_kai_deviations(
            merged_posture["measured_joints_3d"],
            merged_posture.get("ideal_joints_3d"),
            user_profile=user_profile,
        )
        if user_profile.get("profile_label"):
            merged_posture["user_profile_label"] = str(user_profile["profile_label"])

    keyframes = list(primary_xz.get("keyframes_jpeg") or [])[:2] + list(depth_src.get("keyframes_jpeg") or [])[:2]
    kai_frame_source = next(
        (source for source in (primary_xz, depth_src) if source.get("is_video")),
        primary_xz,
    )

    return {
        "available": True,
        "is_video": bool(primary_xz.get("is_video") or depth_src.get("is_video")),
        "frames_analyzed": int(primary_xz.get("frames_analyzed", 0)) + int(depth_src.get("frames_analyzed", 0)),
        "camera_angle": merged_posture.get("camera_angle", "front"),
        "pose_engine": merged_metrics["pose_engine"],
        "posture_3d": merged_posture,
        "physical_scores": merged_phys,
        "measured_metrics": merged_metrics,
        "keyframes_jpeg": keyframes,
        "kai_frame_jpeg": kai_frame_source.get("kai_frame_jpeg"),
        "kai_frame_t_sec": kai_frame_source.get("kai_frame_t_sec"),
        "kai_segments": kai_frame_source.get("kai_segments", []),
    }


def compute_ideal_kai_joints(
    height_scale: float = 1.0,
    shoulder_width_scale: float = 1.0,
    arm_scale: float = 1.0,
) -> dict[str, list[float]]:
    """
    理想の「会」（2枚目正面：三重十文字の垂直軸＋水平な肩線＋口割へ水平の矢、
    3枚目真上：第4のねらい＝両肩線が矢に平行・妻手肘が後方に収まる形）
    の3D基準骨格座標を、射手の体格スケールに合わせて生成する。
    """
    hs = _clamp(height_scale, 0.80, 1.25)
    sw = _clamp(shoulder_width_scale, 0.80, 1.25)
    arm = _clamp(arm_scale, 0.80, 1.25)

    arrow_z = 1.53 * hs
    arrow_y = -0.10  # 第4のねらい：矢と口割は体幹・肩線よりわずかに前（顔面側面）を通る
    l_wrist = [0.90 * arm, arrow_y, arrow_z]
    r_wrist = [-0.18 * sw, arrow_y, arrow_z + 0.005 * hs]
    kuchiwari = [0.0, arrow_y, arrow_z + 0.003 * hs]

    return {
        "Head": [0.0, 0.0, round(1.68 * hs, 3)],
        "Neck": [0.0, 0.0, round(1.50 * hs, 3)],
        "Chest": [0.0, 0.0, round(1.42 * hs, 3)],  # 両肩を結ぶ水平線の中点
        "Pelvis": [0.0, 0.0, round(0.90 * hs, 3)],
        "L_Shoulder": [round(0.21 * sw, 3), 0.0, round(1.42 * hs, 3)],
        "L_Elbow": [round(0.56 * arm, 3), -0.05, round(1.48 * hs, 3)],
        "L_Wrist": [round(v, 3) for v in l_wrist],
        "R_Shoulder": [round(-0.21 * sw, 3), 0.0, round(1.42 * hs, 3)],
        "R_Elbow": [round(-0.56 * arm, 3), 0.08, round(1.49 * hs, 3)],
        "R_Wrist": [round(v, 3) for v in r_wrist],
        "L_Hip": [round(0.13 * sw, 3), 0.0, round(0.88 * hs, 3)],
        "L_Foot": [round(0.44 * hs, 3), 0.0, 0.0],
        "R_Hip": [round(-0.13 * sw, 3), 0.0, round(0.88 * hs, 3)],
        "R_Foot": [round(-0.44 * hs, 3), 0.0, 0.0],
        "Bow_Top": [round(0.86 * arm, 3), arrow_y, round(2.32 * hs, 3)],
        "Bow_Bottom": [round(0.80 * arm, 3), arrow_y, round(0.42 * hs, 3)],
        "Kuchiwari": [round(v, 3) for v in kuchiwari],
    }


def build_kai_posture_joints_from_metrics(
    posture_params: dict[str, Any],
    ideal: dict[str, list[float]] | None = None,
) -> dict[str, list[float]]:
    """
    2枚目（正面の会）＆3枚目（第4のねらい）の理想骨格をベースに、
    実測された体幹傾斜・肩上下・妻手肘・押手・取懸けのズレを解剖学的骨長を保ったまま反映する。
    """
    hs = _clamp(float(posture_params.get("height_scale", 1.0)), 0.80, 1.25)
    sw = _clamp(float(posture_params.get("shoulder_width_scale", 1.0)), 0.80, 1.25)
    arm = _clamp(1.0 + float(posture_params.get("draw_length_ratio", 0.0)) * 0.003, 0.80, 1.25)
    if ideal is None:
        ideal = compute_ideal_kai_joints(hs, sw, arm)

    j = {k: list(v) for k, v in ideal.items()}
    pitch_rad = math.radians(_clamp(float(posture_params.get("trunk_tilt_pitch", 0.0)), -15.0, 15.0))
    roll_rad = math.radians(_clamp(float(posture_params.get("trunk_tilt_roll", 0.0)), -15.0, 15.0))

    # 1. 体幹の傾き（Pelvis 基準で上半身を傾ける）
    pelvis_z = j["Pelvis"][2]
    for k in ("Chest", "Neck", "Head", "L_Shoulder", "R_Shoulder"):
        dz = j[k][2] - pelvis_z
        j[k][0] = round(j[k][0] + dz * math.sin(roll_rad), 3)
        j[k][1] = round(j[k][1] - dz * math.sin(pitch_rad), 3)

    # 2. 両肩・肘・押手の上下差
    sh_lvl = _clamp(float(posture_params.get("shoulder_draw_level", 0.0)), -10.0, 10.0)
    dev = posture_params.get("kai_deviations") if isinstance(posture_params.get("kai_deviations"), dict) else {}

    oshide_dz = _clamp(float(dev.get("oshide_z_diff_cm", 0.0)) / 100.0, -0.09, 0.10)
    mete_elb_dz = _clamp(float(dev.get("mete_elbow_z_diff_cm", sh_lvl * 1.4)) / 100.0, -0.09, 0.10)
    if abs(sh_lvl) > 0.1:
        j["R_Shoulder"][2] = round(j["R_Shoulder"][2] + sh_lvl * 0.004, 3)
        j["L_Shoulder"][2] = round(j["L_Shoulder"][2] - sh_lvl * 0.003, 3)

    j["L_Wrist"][2] = round(j["L_Wrist"][2] + oshide_dz, 3)
    j["L_Elbow"][2] = round(j["L_Elbow"][2] + oshide_dz * 0.65, 3)
    j["R_Elbow"][2] = round(j["R_Elbow"][2] + mete_elb_dz, 3)

    # 3. 第4のねらい（前後奥行きズレ）反映
    oshide_dy = _clamp(float(posture_params.get("oshide_angle_y", 0.0)) * 0.015, -0.15, 0.15)
    torikake_dy = _clamp(float(posture_params.get("torikake_depth", 0.0)) * 0.015, -0.15, 0.15)
    elbow_dy = _clamp(float(posture_params.get("elbow_back_depth", 0.0)) * 0.015, -0.15, 0.15)
    j["L_Wrist"][1] = round(j["L_Wrist"][1] + oshide_dy, 3)
    j["L_Elbow"][1] = round(j["L_Elbow"][1] + oshide_dy * 0.6, 3)
    j["R_Wrist"][1] = round(j["R_Wrist"][1] + torikake_dy, 3)
    j["R_Elbow"][1] = round(j["R_Elbow"][1] + elbow_dy, 3)

    # 4. 引き尺・取懸け位置（耳横基準からの控えめな水平ズレ）
    torikake_out_m = _clamp(float(dev.get("torikake_outward_cm", 0.0)) / 100.0, -0.06, 0.12)
    j["R_Wrist"][0] = round(j["R_Wrist"][0] - torikake_out_m, 3)

    # 5. 口割を実際の矢線（R_Wrist -> L_Wrist）上の x=0 に再計算、弓も押手に追従
    dx = j["L_Wrist"][0] - j["R_Wrist"][0]
    t_kw = _clamp((0.0 - j["R_Wrist"][0]) / dx, 0.0, 1.0) if abs(dx) > 1e-4 else 0.15
    j["Kuchiwari"] = [
        0.0,
        round(j["R_Wrist"][1] + t_kw * (j["L_Wrist"][1] - j["R_Wrist"][1]), 3),
        round(j["R_Wrist"][2] + t_kw * (j["L_Wrist"][2] - j["R_Wrist"][2]), 3),
    ]
    bow_dx = j["L_Wrist"][0] - ideal["L_Wrist"][0]
    bow_dy = j["L_Wrist"][1] - ideal["L_Wrist"][1]
    bow_dz = j["L_Wrist"][2] - ideal["L_Wrist"][2]
    j["Bow_Top"] = [round(ideal["Bow_Top"][0] + bow_dx, 3), round(ideal["Bow_Top"][1] + bow_dy, 3), round(ideal["Bow_Top"][2] + bow_dz, 3)]
    j["Bow_Bottom"] = [round(ideal["Bow_Bottom"][0] + bow_dx, 3), round(ideal["Bow_Bottom"][1] + bow_dy, 3), round(ideal["Bow_Bottom"][2] + bow_dz, 3)]
    return j


def compute_ideal_kai_deviations(
    measured: dict[str, list[float]] | None,
    ideal: dict[str, list[float]] | None = None,
    user_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    実測骨格と理想の「会」（正面・第4のねらい）を比較し、どこがどうズレているかを数値＆所見で返す。
    user_profile が指定された場合は個人別の許容誤差（段位・目標・過去補正）を適用する。
    """
    if not isinstance(measured, dict) or "L_Wrist" not in measured or "R_Wrist" not in measured:
        return {}
    if ideal is None:
        ideal = compute_ideal_kai_joints()

    prof = user_profile or {}
    tilt_tol = float(prof.get("tilt_tol_deg", 4.0) or 4.0)
    elbow_tol = float(prof.get("elbow_tol_cm", 5.0) or 5.0)
    twist_tol = float(prof.get("twist_tol_deg", 5.0) or 5.0)
    trunk_roll_tol = float(prof.get("trunk_roll_tol_cm", 4.0) or 4.0)
    trunk_pitch_tol = float(prof.get("trunk_pitch_tol_cm", 4.5) or 4.5)
    outward_tol = float(prof.get("torikake_outward_tol_cm", 12.0) or 12.0)

    lw, rw = measured["L_Wrist"], measured["R_Wrist"]
    le, re = measured.get("L_Elbow", lw), measured.get("R_Elbow", rw)
    ls, rs = measured["L_Shoulder"], measured["R_Shoulder"]
    hd, pl = measured["Head"], measured["Pelvis"]

    ilw, irw = ideal["L_Wrist"], ideal["R_Wrist"]
    ire = ideal["R_Elbow"]

    # 1. 矢（押手手首〜取懸け）の水平傾き
    dx_arr = max(0.15, float(lw[0] - rw[0]))
    arrow_tilt_deg = round(math.degrees(math.atan2(float(lw[2] - rw[2]), dx_arr)), 1)

    # 2. 押手高さ差・妻手肘高さ差 (cm)
    oshide_z_cm = round((float(lw[2]) - float(ilw[2])) * 100.0, 1)
    mete_elbow_z_cm = round((float(re[2]) - float(ire[2])) * 100.0, 1)
    mete_elbow_y_cm = round((float(re[1]) - float(ire[1])) * 100.0, 1)

    # 3. 取懸け(R_Wrist)の引き込み位置（耳横 -0.14m 付近まで引けているか、肘より内側に入っているか）
    torikake_outward_cm = round((float(irw[0]) - float(rw[0])) * 100.0, 1)  # +なら引き不足/外側残り
    torikake_is_outside_elbow = float(rw[0]) <= float(re[0]) + 0.03

    # 4. 第4のねらい（俯瞰）：肩線と矢線の水平角ズレ
    sh_ang = math.degrees(math.atan2(float(ls[1] - rs[1]), max(0.1, float(ls[0] - rs[0]))))
    arr_ang = math.degrees(math.atan2(float(lw[1] - rw[1]), dx_arr))
    shoulder_arrow_twist_deg = round(arr_ang - sh_ang, 1)

    # 5. 体幹軸ズレ（Head vs Pelvis）
    trunk_roll_cm = round((float(hd[0]) - float(pl[0])) * 100.0, 1)
    trunk_pitch_cm = round(-(float(hd[1]) - float(pl[1])) * 100.0, 1)

    findings: list[str] = []
    if torikake_is_outside_elbow or torikake_outward_cm > outward_tol:
        findings.append("会の代表フレームで取懸けが耳横基準より外側（骨格推定による参考値。動画で確認）")
    elif abs(torikake_outward_cm) > elbow_tol:
        findings.append(f"会の代表フレームで取懸けが理想の口割基準より{'外側' if torikake_outward_cm > 0 else '深め'}（推定約{abs(torikake_outward_cm):.0f}cm差。動画で確認）")

    if abs(arrow_tilt_deg) > tilt_tol:
        findings.append(f"矢の傾き: 押手が妻手より{'高め' if arrow_tilt_deg > 0 else '下がり気味'}（{arrow_tilt_deg:+.1f}°）")
    else:
        findings.append(f"矢の水平バランス良好（{arrow_tilt_deg:+.1f}°）")

    if abs(mete_elbow_z_cm) > elbow_tol:
        findings.append(f"妻手肘の高さが理想の会より{'高め（浮き気味）' if mete_elbow_z_cm > 0 else '低め（落ち気味）'}（{mete_elbow_z_cm:+.0f}cm）")
    if abs(mete_elbow_y_cm) > elbow_tol:
        findings.append(f"第4のねらい（真上）比で妻手肘が{'前方へ出気味' if mete_elbow_y_cm < 0 else '後方へ張り出し強め'}（{abs(mete_elbow_y_cm):.0f}cm）")
    if abs(shoulder_arrow_twist_deg) > twist_tol:
        findings.append(f"第4のねらい（真上）：肩線と矢筋にねじれあり（{shoulder_arrow_twist_deg:+.1f}°）")
    else:
        findings.append(f"第4のねらい（真上）：肩線と矢筋が概ね平行（{shoulder_arrow_twist_deg:+.1f}°）")

    if abs(trunk_roll_cm) > trunk_roll_tol or abs(trunk_pitch_cm) > trunk_pitch_tol:
        findings.append(f"三重十文字の軸: 左右ズレ {trunk_roll_cm:+.1f}cm / 前後ズレ {trunk_pitch_cm:+.1f}cm")
    else:
        findings.append("三重十文字の垂直軸は安定")

    return {
        "arrow_tilt_deg": arrow_tilt_deg,
        "oshide_z_diff_cm": oshide_z_cm,
        "mete_elbow_z_diff_cm": mete_elbow_z_cm,
        "mete_elbow_y_diff_cm": mete_elbow_y_cm,
        "torikake_outward_cm": torikake_outward_cm,
        "shoulder_arrow_twist_deg": shoulder_arrow_twist_deg,
        "trunk_roll_cm": trunk_roll_cm,
        "trunk_pitch_cm": trunk_pitch_cm,
        "findings": findings,
    }


def fuse_with_gemini_scores(
    bio: dict[str, Any] | None,
    gemini_obs: dict[str, Any] | None,
    user_profile: dict[str, Any] | None = None,
) -> tuple[dict[str, float], dict[str, Any]]:
    """
    MMPose / MediaPipe実測データとGeminiの視覚観察（手の内・胸郭・残心など）をハイブリッド統合する。
    """
    g_scores = dict((gemini_obs or {}).get("muscle_scores") or {})
    g_posture = dict((gemini_obs or {}).get("posture_3d") or {})

    default_scores = {
        "首肩の脱力(僧帽筋)": 72.0,
        "背中の引き込み(広背筋)": 74.0,
        "胸郭の広がり(深呼吸)": 72.0,
        "体幹・丹田の安定": 76.0,
        "手の内の柔らかさ": 70.0,
        "十文字の伸び合い": 74.0,
    }

    final_scores: dict[str, float] = {}
    phys_scores = (bio or {}).get("physical_scores") or {}

    for key in MUSCLE_SCORE_KEYS:
        gv = g_scores.get(key)
        g_val = _clamp(float(gv), 20.0, 100.0) if isinstance(gv, (int, float)) else default_scores[key]
        if key in phys_scores and bio and bio.get("available"):
            p_val = float(phys_scores[key])
            w_phys = 0.40 if key == "手の内の柔らかさ" else 0.55
            final_scores[key] = round(_clamp(p_val * w_phys + g_val * (1.0 - w_phys), 25.0, 99.0), 1)
        else:
            final_scores[key] = round(g_val, 1)

    if bio and bio.get("available"):
        p_out = dict(bio.get("posture_3d") or {})
        g_cam = str((gemini_obs or {}).get("camera_angle") or g_posture.get("camera_angle") or "").lower()
        if p_out.get("fusion_mode") != "dual_view" and g_cam in ("front", "side", "top", "oblique"):
            if p_out.get("camera_angle") == "front":
                for dk in ("trunk_tilt_pitch", "torikake_depth", "elbow_back_depth", "oshide_angle_y"):
                    if dk in g_posture and isinstance(g_posture[dk], (int, float)):
                        p_out[dk] = round(float(p_out.get(dk, 0.0)) * 0.45 + float(g_posture[dk]) * 0.55, 2)
        p_out["ideal_joints_3d"] = compute_ideal_kai_joints(
            height_scale=float(p_out.get("height_scale", 1.0)),
            shoulder_width_scale=float(p_out.get("shoulder_width_scale", 1.0)),
            arm_scale=1.0 + float(p_out.get("draw_length_ratio", 0.0)) * 0.003,
        )
        if not isinstance(p_out.get("kai_deviations"), dict) and isinstance(p_out.get("measured_joints_3d"), dict):
            p_out["kai_deviations"] = compute_ideal_kai_deviations(
                p_out["measured_joints_3d"],
                p_out["ideal_joints_3d"],
                user_profile=user_profile,
            )
        if not isinstance(p_out.get("measured_joints_3d"), dict):
            p_out["measured_joints_3d"] = build_kai_posture_joints_from_metrics(p_out, p_out["ideal_joints_3d"])
        p_out["score_source"] = "hybrid_mmpose_gemini" if "mmpose" in str(p_out.get("pose_engine", "")) else "hybrid_mediapipe_gemini"
        return final_scores, p_out

    p_fallback = {
        "camera_angle": str((gemini_obs or {}).get("camera_angle") or g_posture.get("camera_angle") or "front").lower(),
        "trunk_tilt_pitch": float(g_posture.get("trunk_tilt_pitch", 1.0)),
        "trunk_tilt_roll": float(g_posture.get("trunk_tilt_roll", 0.0)),
        "shoulder_draw_level": float(g_posture.get("shoulder_draw_level", 0.0)),
        "height_scale": float(g_posture.get("height_scale", 1.0)),
        "shoulder_width_scale": float(g_posture.get("shoulder_width_scale", 1.0)),
        "draw_length_ratio": float(g_posture.get("draw_length_ratio", 0.0)),
        "torikake_depth": float(g_posture.get("torikake_depth", 0.0)),
        "elbow_back_depth": float(g_posture.get("elbow_back_depth", 0.0)),
        "oshide_angle_y": float(g_posture.get("oshide_angle_y", 0.0)),
        "fusion_mode": "ai_vision_only",
        "score_source": "gemini_vision_only",
        "reliability": {
            "trunk_pitch": "AI視覚推定",
            "trunk_roll": "AI視覚推定",
            "shoulder_level": "AI視覚推定",
            "depth_yaju": "AI視覚推定",
            "confidence_label": "参考推定（AI視覚解析のみ）",
        },
    }
    return final_scores, p_fallback