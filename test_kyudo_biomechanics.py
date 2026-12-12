import unittest
from types import SimpleNamespace

import numpy as np
import kyudo_biomechanics as biomechanics_module

from kyudo_biomechanics import (
    _MM_HAND_LANDMARK_INDICES,
    _MM_L_SHOULDER,
    _MM_L_WRIST,
    _MM_NOSE,
    _MM_R_ELBOW,
    _MM_R_SHOULDER,
    _MM_R_WRIST,
    _build_mmpose_hand_analysis,
    _correct_kai_right_elbows,
    fuse_dual_view_biomechanics,
    _interpolate_low_conf_series,
    _mmpose_hand_frame_metrics,
    _one_euro_filter,
    _detect_kai_segments,
    _detect_release_peaks,
    _select_fallback_kai_index,
    _estimate_kuchiwari_alignment,
    _kai_pose_features,
    _ordered_phase_frame_indices,
    _select_kuchiwari_candidate,
    _select_kai_representative,
    _smooth_landmark_sequence,
    _mmpose_right_arm_measurements,
    _right_elbow_violates_spatial_prior,
)
from kyudo_viz import create_3d_kyudo_skeleton


class OneEuroFilterTests(unittest.TestCase):
    def test_reduces_stationary_pose_jitter(self):
        timestamps = [i / 30.0 for i in range(30)]
        values = [
            np.array([0.0, 0.0, 0.0]) if i % 2 == 0 else np.array([0.03, -0.02, 0.01])
            for i in range(len(timestamps))
        ]

        filtered = _one_euro_filter(values, timestamps)

        raw_jitter = np.mean(np.std(np.asarray(values), axis=0))
        filtered_jitter = np.mean(np.std(np.asarray(filtered), axis=0))
        self.assertLess(filtered_jitter, raw_jitter * 0.6)

    def test_tracks_a_fast_release_step_without_overshoot(self):
        timestamps = [0.0, 0.04, 0.08, 0.12, 0.16]
        values = [np.array([0.0, 0.0, 0.0]) for _ in timestamps]
        values[-1] = np.array([0.5, 0.0, 0.0])

        filtered = _one_euro_filter(values, timestamps)

        self.assertGreater(filtered[-1][0], 0.2)
        self.assertLessEqual(filtered[-1][0], values[-1][0])

    def test_rejects_mismatched_timestamps(self):
        with self.assertRaises(ValueError):
            _one_euro_filter([np.zeros(3)], [])

    def test_interpolates_low_confidence_occlusion(self):
        timestamps = [0.0, 0.1, 0.2]
        points = [
            np.array([0.0, 0.0, 0.0]),
            np.array([10.0, 10.0, 10.0]),
            np.array([2.0, 2.0, 2.0]),
        ]

        result = _interpolate_low_conf_series(points, [0.9, 0.1, 0.9], timestamps)

        np.testing.assert_allclose(result[1], [1.0, 1.0, 1.0])

    def test_smooths_every_landmark_and_holds_when_all_confidence_is_low(self):
        timestamps = [0.0, 0.04, 0.08]
        frames = [
            [
                SimpleNamespace(x=float(i % 2), y=0.0, z=0.0, visibility=0.9, presence=0.9),
                SimpleNamespace(x=float(i * 2), y=1.0, z=2.0, visibility=0.1, presence=0.1),
            ]
            for i in range(len(timestamps))
        ]
        frames[1][1].x = 100.0
        frames[2][1].x = -100.0

        result = _smooth_landmark_sequence(frames, timestamps)

        first_landmark_x = [frame[0].x for frame in result]
        self.assertLess(np.std(first_landmark_x), np.std([frame[0].x for frame in frames]))
        self.assertEqual([frame[1].x for frame in result], [0.0, 0.0, 0.0])


class MmposeHandMetricTests(unittest.TestCase):
    def _frame(self, opening):
        kpts3d = np.zeros((133, 3), dtype=np.float64)
        scores = np.ones(133, dtype=np.float64)
        left = _MM_HAND_LANDMARK_INDICES["left"]
        right = _MM_HAND_LANDMARK_INDICES["right"]

        kpts3d[7] = [-1.0, 0.0, 0.0]
        kpts3d[left["wrist"]] = [0.0, 0.0, 0.0]
        kpts3d[left["index_mcp"]] = [0.0, 1.0, 0.0]
        kpts3d[left["middle_mcp"]] = [0.0, 1.0, 0.0]
        kpts3d[left["ring_mcp"]] = [0.0, -0.5, 0.5]
        kpts3d[left["pinky_mcp"]] = [0.0, -1.0, 1.0]
        kpts3d[left["thumb_tip"]] = [0.3, 0.3, 0.0]
        kpts3d[left["index_tip"]] = [0.0, 1.5, 0.0]
        kpts3d[left["middle_tip"]] = [0.0, 2.0, 0.0]
        kpts3d[left["ring_tip"]] = [0.0, -1.5, 0.5]

        kpts3d[8] = [-1.0, 0.0, 0.0]
        kpts3d[right["wrist"]] = [0.0, 0.0, 0.0]
        kpts3d[right["index_mcp"]] = [0.0, 1.0, 0.0]
        kpts3d[right["middle_mcp"]] = [0.0, 1.0, 0.5]
        kpts3d[right["ring_mcp"]] = [0.0, -0.5, 0.5]
        kpts3d[right["pinky_mcp"]] = [0.0, -1.0, 1.0]
        kpts3d[right["thumb_tip"]] = [opening + 0.2, 0.0, 0.0]
        kpts3d[right["index_tip"]] = [0.2, 0.0, 0.0]
        kpts3d[right["middle_tip"]] = [0.0, 2.0, 0.5]
        kpts3d[right["ring_tip"]] = [0.0, -1.5, 0.5]
        return kpts3d, scores

    def test_maps_all_21_landmarks_per_hand(self):
        left = _MM_HAND_LANDMARK_INDICES["left"]
        right = _MM_HAND_LANDMARK_INDICES["right"]

        self.assertEqual(len(left), 21)
        self.assertEqual(len(right), 21)
        self.assertEqual((left["wrist"], left["thumb_tip"], left["middle_tip"], left["ring_tip"]), (91, 95, 103, 107))
        self.assertEqual((right["wrist"], right["thumb_tip"], right["middle_tip"], right["ring_tip"]), (112, 116, 124, 128))
        self.assertEqual(left["pinky_tip"], 111)
        self.assertEqual(right["pinky_tip"], 132)

    def test_computes_3d_wrist_and_grip_metrics(self):
        kpts3d, scores = self._frame(0.5)

        metrics, _ = _mmpose_hand_frame_metrics(kpts3d, scores)

        self.assertIsNotNone(metrics["left"]["wrist_flexion_extension_deg"])
        self.assertIsNotNone(metrics["left"]["thumb_tip_to_palm_ratio"])
        self.assertIsNotNone(metrics["left"]["middle_tip_to_palm_ratio"])
        self.assertIsNotNone(metrics["left"]["ring_tip_to_palm_ratio"])

    def test_omits_hand_analysis_when_hand_confidence_is_too_low(self):
        kpts3d, scores = self._frame(0.5)
        scores[:] = 0.1
        observations = [{"t": 0.0, "mm_res": {"k3": kpts3d, "sc": scores}}]

        self.assertIsNone(_build_mmpose_hand_analysis(observations, kai_idx=0, hanare_idx=0))

    def test_calculates_release_opening_velocity_and_acceleration(self):
        observations = []
        for idx, opening in enumerate((0.05, 0.20, 0.55)):
            kpts3d, scores = self._frame(opening)
            observations.append({
                "t": idx * 0.1,
                "mm_res": {"k3": kpts3d, "sc": scores},
            })

        analysis = _build_mmpose_hand_analysis(observations, kai_idx=0, hanare_idx=2)

        self.assertIsNotNone(analysis)
        self.assertEqual(len(analysis["frames"]), 3)
        release = analysis["hanare_summary"]
        self.assertGreater(release["thumb_index_opening_velocity_ratio_s"], 0.0)
        self.assertGreater(release["thumb_index_opening_acceleration_ratio_s2"], 0.0)
        self.assertIn("wrist_return_deg", release)
        self.assertIn("not wrist-position displacement", analysis["wrist_return_metric_definition"])

    def test_dual_view_fusion_keeps_the_higher_confidence_hand_analysis(self):
        front = {
            "available": True,
            "camera_angle": "front",
            "posture_3d": {"camera_angle": "front"},
            "measured_metrics": {
                "hand_analysis": {
                    "available": True,
                    "kai_summary": {"landmark_confidence": 0.6},
                    "hanare_summary": {"landmark_confidence": 0.6},
                },
            },
        }
        side = {
            "available": True,
            "camera_angle": "side",
            "posture_3d": {"camera_angle": "side"},
            "measured_metrics": {
                "hand_analysis": {
                    "available": True,
                    "kai_summary": {"landmark_confidence": 0.9},
                    "hanare_summary": {"landmark_confidence": 0.9},
                },
            },
        }

        fused = fuse_dual_view_biomechanics(front, side)

        self.assertEqual(
            fused["measured_metrics"]["hand_analysis"]["kai_summary"]["landmark_confidence"],
            0.9,
        )


class KaiFrameFusionTests(unittest.TestCase):
    def test_dual_view_prefers_the_video_kai_frame_over_a_still_image(self):
        front = {
            "available": True,
            "is_video": False,
            "camera_angle": "front",
            "posture_3d": {"camera_angle": "front"},
            "measured_metrics": {},
            "physical_scores": {},
            "kai_frame_jpeg": b"still-frame",
            "kai_frame_t_sec": 0.0,
        }
        side = {
            "available": True,
            "is_video": True,
            "camera_angle": "side",
            "posture_3d": {"camera_angle": "side"},
            "measured_metrics": {},
            "physical_scores": {},
            "kai_frame_jpeg": b"video-kai-frame",
            "kai_frame_t_sec": 4.25,
            "kai_segments": [{"index": 1, "release_t_sec": 4.5}],
        }

        fused = fuse_dual_view_biomechanics(front, side)

        self.assertEqual(fused["kai_frame_jpeg"], b"video-kai-frame")
        self.assertEqual(fused["kai_frame_t_sec"], 4.25)
        self.assertEqual(fused["kai_segments"], [{"index": 1, "release_t_sec": 4.5}])


class KaiRepresentativeTests(unittest.TestCase):
    def test_kai_frame_is_kept_when_it_shares_a_sample_with_another_phase(self):
        frame_order = _ordered_phase_frame_indices(
            {"uchiokoshi": 2, "kai": 2, "hanare": 5},
            kai_idx=2,
        )

        self.assertEqual(frame_order[0], ("kai", 2))
        self.assertEqual(frame_order[1:], [("uchiokoshi", 2), ("hanare", 5)])

    def test_keeps_the_selected_frame_pose_instead_of_averaging_shapes(self):
        metric_keys = (
            "trunk_tilt_pitch", "trunk_tilt_roll", "shoulder_draw_level",
            "height_scale", "shoulder_width_scale", "draw_length_ratio",
            "torikake_depth", "elbow_back_depth", "oshide_angle_y",
        )
        values = (0.0, 0.2, 0.9)
        observations = [
            {
                "joints": {"L_Wrist": [value, 0.0, 1.4]},
                "meta": {key: value for key in metric_keys},
                "mm_res": {},
            }
            for value in values
        ]

        representative, summary = _select_kai_representative(
            observations,
            kai_indices=[0, 1, 2],
            key_idx=2,
        )

        self.assertEqual(representative["joints"]["L_Wrist"], [0.9, 0.0, 1.4])
        self.assertEqual(summary["trunk_tilt_pitch"], 0.2)


class KuchiwariCandidateTests(unittest.TestCase):
    def _mmpose_observation(self, thumb_base):
        k2 = np.zeros((133, 2), dtype=np.float64)
        scores = np.ones(133, dtype=np.float64)
        k2[5] = [20.0, 20.0]
        k2[6] = [120.0, 20.0]
        k2[71] = [49.0, 50.0]
        k2[77] = [51.0, 50.0]
        k2[113] = thumb_base
        k2[114] = thumb_base
        return {"mm_res": {"k2": k2, "sc": scores}}

    def test_selects_candidate_with_thumb_base_at_mouth_corner(self):
        observations = [
            self._mmpose_observation([95.0, 90.0]),
            self._mmpose_observation([50.0, 50.0]),
        ]

        selected_idx, alignment = _select_kuchiwari_candidate(observations, [0, 1], 0)

        self.assertEqual(selected_idx, 1)
        self.assertEqual(alignment["status"], "thumb_base_near_mouth_estimate")
        self.assertFalse(alignment["arrow_contact_verified"])

    @unittest.skipIf(biomechanics_module.cv2 is None, "OpenCV is unavailable")
    def test_detects_horizontal_line_at_mouth_corner_as_kai_candidate(self):
        frame = np.zeros((200, 200, 3), dtype=np.uint8)
        biomechanics_module.cv2.line(frame, (10, 50), (190, 50), (255, 255, 255), 2)
        observation = self._mmpose_observation([50.0, 50.0])
        observation["frame"] = frame

        selected_idx, alignment = _select_kuchiwari_candidate([observation], [0], 0)

        self.assertEqual(selected_idx, 0)
        self.assertEqual(alignment["status"], "arrow_line_near_mouth_estimate")
        self.assertLessEqual(alignment["arrow_mouth_distance_ratio"], 0.12)
        self.assertFalse(alignment["arrow_contact_verified"])

    def test_does_not_claim_kuchiwari_from_wrist_proxy(self):
        landmarks = [
            SimpleNamespace(x=0.0, y=0.0, visibility=0.9)
            for _ in range(33)
        ]
        landmarks[9] = SimpleNamespace(x=0.49, y=0.50, visibility=0.9)
        landmarks[10] = SimpleNamespace(x=0.51, y=0.50, visibility=0.9)
        landmarks[11] = SimpleNamespace(x=0.30, y=0.40, visibility=0.9)
        landmarks[12] = SimpleNamespace(x=0.70, y=0.40, visibility=0.9)
        landmarks[16] = SimpleNamespace(x=0.50, y=0.51, visibility=0.9)

        alignment = _estimate_kuchiwari_alignment({"mp_lms2d": landmarks})

        self.assertEqual(alignment["method"], "mediapipe_wrist_proxy")
        self.assertTrue(alignment["near_mouth_estimate"])

        _, selected_alignment = _select_kuchiwari_candidate(
            [{"mp_lms2d": landmarks}],
            [0],
            0,
        )
        self.assertEqual(selected_alignment["status"], "wrist_proxy_only")
        self.assertFalse(selected_alignment["arrow_contact_verified"])


class ReleaseAnchoredKaiDetectionTests(unittest.TestCase):
    def _observations(self):
        draw_positions = [0.62] * 4 + [0.42] * 6 + [0.80] * 4 + [0.62] * 4
        draw_positions += [0.42] * 6 + [0.80] * 4
        release_motion = [-0.2] * len(draw_positions)
        release_motion[10] = 0.65
        release_motion[24] = 1.50

        observations = []
        for idx, (hand_x, wrist_x) in enumerate(zip(draw_positions, release_motion)):
            landmarks = [
                SimpleNamespace(x=0.5, y=0.4, visibility=0.95)
                for _ in range(33)
            ]
            landmarks[0] = SimpleNamespace(x=0.5, y=0.2, visibility=0.95)
            landmarks[11] = SimpleNamespace(x=0.3, y=0.4, visibility=0.95)
            landmarks[12] = SimpleNamespace(x=0.7, y=0.4, visibility=0.95)
            landmarks[13] = SimpleNamespace(x=0.25, y=0.42, visibility=0.95)
            landmarks[14] = SimpleNamespace(x=0.75, y=0.42, visibility=0.95)
            landmarks[15] = SimpleNamespace(x=0.9, y=0.45, visibility=0.95)
            landmarks[16] = SimpleNamespace(x=hand_x, y=0.45, visibility=0.95)
            joints = {
                "L_Shoulder": [0.2, 0.0, 1.4],
                "R_Shoulder": [-0.2, 0.0, 1.4],
                "L_Wrist": [0.5, 0.0, 1.2],
                "R_Wrist": [wrist_x, 0.0, 1.2],
                "Head": [0.0, 0.0, 1.7],
            }
            observations.append({
                "t": idx * 0.1,
                "joints": joints,
                "lw_pos": np.asarray(joints["L_Wrist"], dtype=np.float64),
                "rw_pos": np.asarray(joints["R_Wrist"], dtype=np.float64),
                "head_pos": np.asarray(joints["Head"], dtype=np.float64),
                "joint_vis": {"rw_pos": 0.95},
                "mp_lms2d": landmarks,
            })
        return observations

    def test_requires_full_draw_elbows_near_shoulders_and_elbows_below_nose(self):
        observations = self._observations()
        features = _kai_pose_features(observations[5])
        self.assertIsNotNone(features)
        self.assertTrue(features["elbows_at_shoulder"])

        observations[5]["mp_lms2d"][14] = SimpleNamespace(x=0.75, y=0.15, visibility=0.95)
        features = _kai_pose_features(observations[5])
        self.assertIsNotNone(features)
        self.assertFalse(features["elbows_at_shoulder"])

    def test_finds_two_release_peaks_and_only_their_stable_full_draw_intervals(self):
        observations = self._observations()

        releases = _detect_release_peaks(observations)
        segments = _detect_kai_segments(observations, releases)

        self.assertEqual(len(releases), 2)
        self.assertEqual(len(segments), 2)
        self.assertEqual([segment["release_idx"] for segment in segments], [10, 24])
        self.assertEqual([segment["start_idx"] for segment in segments], [4, 18])
        self.assertEqual([segment["end_idx"] for segment in segments], [8, 22])
        self.assertTrue(all(segment["duration_sec"] >= 0.1 for segment in segments))

    def test_fallback_does_not_choose_post_release_motion_as_kai(self):
        observations = []
        for idx in range(7):
            x = 0.1 if idx < 4 else (0.8 if idx == 4 else 0.1)
            y = 0.0
            joints = {
                "L_Shoulder": [-0.2, 0.0, 1.4],
                "R_Shoulder": [0.2, 0.0, 1.4],
                "R_Wrist": [x, y, 1.2],
                "L_Wrist": [-0.5, 0.0, 1.2],
                "Head": [0.0, 0.0, 1.7],
            }
            observations.append({
                "t": idx * 0.1,
                "joints": joints,
                "rw_pos": np.asarray(joints["R_Wrist"], dtype=np.float64),
                "lw_pos": np.asarray(joints["L_Wrist"], dtype=np.float64),
                "head_pos": np.asarray(joints["Head"], dtype=np.float64),
                "joint_vis": {"rw_pos": 0.95},
            })

        features = [
            {
                "draw_length_ratio": 1.4 if idx in (2, 3, 4) else 0.8,
                "elbows_at_shoulder": idx in (2, 3, 4, 5),
                "confidence": 0.9,
            }
            for idx in range(7)
        ]
        selected = _select_fallback_kai_index(observations, features)
        self.assertIn(selected, (2, 3))


class KaiRightElbowCorrectionTests(unittest.TestCase):
    def _observation(self, idx, elbow_2d=(70.0, 60.0), elbow_3d=(0.3, 0.0, -0.15)):
        k2 = np.full((133, 2), 100.0, dtype=np.float64)
        k2[_MM_L_SHOULDER] = [40.0, 50.0]
        k2[_MM_R_SHOULDER] = [60.0, 50.0]
        k2[_MM_L_WRIST] = [20.0, 50.0]
        k2[_MM_R_WRIST] = [80.0, 50.0]
        k2[_MM_R_ELBOW] = elbow_2d
        k2[_MM_NOSE] = [50.0, 35.0]

        k3 = np.zeros((133, 3), dtype=np.float64)
        k3[_MM_L_SHOULDER] = [-0.2, 0.0, 0.0]
        k3[_MM_R_SHOULDER] = [0.2, 0.0, 0.0]
        k3[_MM_R_ELBOW] = elbow_3d
        k3[_MM_R_WRIST] = [0.4, 0.0, -0.05]
        k3[_MM_NOSE] = [0.0, 0.3, 0.1]
        k3[_MM_L_WRIST] = [-0.4, 0.0, 0.0]
        scores = np.full(133, 0.9, dtype=np.float64)
        joints = {
            "L_Shoulder": [0.2, 0.0, 1.4],
            "R_Shoulder": [-0.2, 0.0, 1.4],
            "R_Elbow": [-0.3, 0.15, 1.3],
            "R_Wrist": [-0.4, 0.05, 1.3],
        }
        return {
            "t": idx * 0.1,
            "frame": np.zeros((128, 128, 3), dtype=np.uint8),
            "mm_res": {
                "k2": k2,
                "k3": k3,
                "sc": scores,
                "joints": joints,
                "meta": {},
                "camera_angle": "front",
            },
            "joints": {},
            "meta": {},
            "camera_angle": "front",
        }

    def test_interpolates_anomalous_kai_elbow_in_2d_and_3d(self):
        observations = [self._observation(idx) for idx in range(10)]
        observations[7] = self._observation(
            7,
            elbow_2d=(60.0, 50.0),
            elbow_3d=(0.2, 0.0, 0.0),
        )
        observations[7]["mm_res"]["joints"]["R_Elbow"] = [0.0, -0.1, 1.3]
        segment = {
            "start_idx": 6,
            "end_idx": 8,
            "release_idx": 9,
            "frame_indices": [6, 7, 8],
            "draw_length_ratio": 3.0,
        }

        corrected = _correct_kai_right_elbows(observations, [segment])

        self.assertEqual(corrected, 1)
        mm = observations[7]["mm_res"]
        np.testing.assert_allclose(mm["k2"][_MM_R_ELBOW], [70.0, 60.0])
        np.testing.assert_allclose(mm["k3"][_MM_R_ELBOW], [0.3, 0.0, -0.15])
        self.assertTrue(mm["right_elbow_corrected"])
        self.assertEqual(
            observations[7]["joints"]["R_Elbow"],
            mm["joints"]["R_Elbow"],
        )

    def test_spatial_prior_rejects_an_elbow_in_front_of_the_body_and_inward(self):
        valid_joints = {
            "L_Shoulder": [0.2, 0.0, 1.4],
            "R_Shoulder": [-0.2, 0.0, 1.4],
            "R_Elbow": [-0.3, 0.15, 1.3],
            "R_Wrist": [-0.4, 0.05, 1.3],
        }
        invalid_joints = dict(valid_joints)
        invalid_joints["R_Elbow"] = [0.05, -0.10, 1.3]

        self.assertFalse(_right_elbow_violates_spatial_prior(valid_joints))
        self.assertTrue(_right_elbow_violates_spatial_prior(invalid_joints))

    def test_uses_bone_intersection_when_temporal_neighbors_are_unavailable(self):
        observations = [self._observation(idx) for idx in range(20)]
        for idx in range(3, 18):
            observations[idx]["mm_res"]["sc"][_MM_R_ELBOW] = 0.2
        observations[18] = self._observation(
            18,
            elbow_2d=(60.0, 50.0),
            elbow_3d=(0.2, 0.0, 0.0),
        )
        observations[19]["mm_res"]["sc"][_MM_R_ELBOW] = 0.2
        segment = {
            "start_idx": 18,
            "end_idx": 18,
            "release_idx": 19,
            "frame_indices": [18],
            "draw_length_ratio": 3.0,
        }

        corrected = _correct_kai_right_elbows(observations, [segment])

        self.assertEqual(corrected, 1)
        measurements = _mmpose_right_arm_measurements(observations[18])
        self.assertIsNotNone(measurements)
        self.assertLessEqual(
            abs(measurements["upper_arm_ratio_2d"] / 0.7071 - 1.0),
            0.20,
        )
        self.assertLessEqual(
            abs(measurements["forearm_ratio_2d"] / 0.7071 - 1.0),
            0.20,
        )


class KaiSkeletonComparisonTests(unittest.TestCase):
    def _pose(self, wrist_height):
        return {
            "Head": [0.0, 0.0, 1.7],
            "Neck": [0.0, 0.0, 1.5],
            "Chest": [0.0, 0.0, 1.4],
            "Pelvis": [0.0, 0.0, 0.9],
            "L_Shoulder": [0.2, 0.0, 1.4],
            "L_Elbow": [0.5, 0.0, 1.45],
            "L_Wrist": [0.9, -0.1, wrist_height],
            "R_Shoulder": [-0.2, 0.0, 1.4],
            "R_Elbow": [-0.5, 0.1, 1.45],
            "R_Wrist": [-0.2, -0.1, wrist_height],
            "L_Hip": [0.13, 0.0, 0.9],
            "L_Foot": [0.44, 0.0, 0.0],
            "R_Hip": [-0.13, 0.0, 0.9],
            "R_Foot": [-0.44, 0.0, 0.0],
            "Bow_Top": [0.86, -0.1, 2.32],
            "Bow_Bottom": [0.8, -0.1, 0.42],
            "Kuchiwari": [0.0, -0.1, wrist_height],
        }

    def test_overlays_video_pose_and_reference_pose_at_their_measured_heights(self):
        measured = self._pose(1.45)
        reference = self._pose(1.70)

        figure = create_3d_kyudo_skeleton({
            "measured_joints_3d": measured,
            "ideal_joints_3d": reference,
        })

        trace_names = {trace.name for trace in figure.data}
        self.assertIn("動画の会（解析骨格）", trace_names)
        self.assertIn("基準となる会（参考モデル）", trace_names)
        reference_trace = next(
            trace for trace in figure.data
            if trace.name == "基準となる会（参考モデル）"
        )
        self.assertEqual(reference_trace.line.dash, "dash")
        self.assertIn(1.7, list(reference_trace.z))
        figure.to_json()

    def test_does_not_claim_a_comparison_without_a_measured_pose(self):
        figure = create_3d_kyudo_skeleton({
            "ideal_joints_3d": self._pose(1.7),
        })

        trace_names = {trace.name for trace in figure.data}
        self.assertIn("会の体格補正推定", trace_names)
        self.assertNotIn("基準となる会（参考モデル）", trace_names)

    def test_video_pose_view_hides_synthetic_equipment_and_optional_reference(self):
        figure = create_3d_kyudo_skeleton({
            "measured_joints_3d": self._pose(1.45),
            "ideal_joints_3d": self._pose(1.70),
        }, show_ideal_reference=False)

        trace_names = {trace.name for trace in figure.data}
        plotted_z = [
            float(value)
            for trace in figure.data
            for value in (trace.z or [])
            if value is not None
        ]
        self.assertNotIn("基準となる会（参考モデル）", trace_names)
        self.assertLess(max(plotted_z), 2.0)
        self.assertLess(figure.layout.scene.zaxis.range[1], 2.1)


if __name__ == "__main__":
    unittest.main()
