# -*- coding: utf-8 -*-
"""离线航向保持逻辑测试：不接磁力计、不接机器人，只用假 yaw。"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from config import params as P  # noqa: E402
from mission.heading import (  # noqa: E402
    HeadingHold,
    heading_error,
    normalize_angle,
    turn_direction,
)


class TestHeadingMath(unittest.TestCase):
    def test_normalize_angle_wrap(self):
        self.assertEqual(normalize_angle(0.0), 0.0)
        self.assertEqual(normalize_angle(359.0), -1.0)
        self.assertEqual(normalize_angle(-359.0), 1.0)
        self.assertEqual(normalize_angle(181.0), -179.0)
        self.assertEqual(normalize_angle(-181.0), 179.0)
        self.assertEqual(normalize_angle(180.0), -180.0)

    def test_heading_error_shortest_path(self):
        self.assertEqual(heading_error(0.0, 5.0), -5.0)
        self.assertEqual(heading_error(0.0, 355.0), 5.0)
        self.assertEqual(heading_error(180.0, 370.0), 170.0)
        self.assertEqual(heading_error(0.0, 180.0), -180.0)

    def test_turn_direction_uses_calibrated_sign(self):
        self.assertEqual(turn_direction(5.0, True), "left")
        self.assertEqual(turn_direction(-5.0, True), "right")
        self.assertEqual(turn_direction(5.0, False), "right")
        self.assertEqual(turn_direction(-5.0, False), "left")
        self.assertIsNone(turn_direction(0.0, True))


class TestHeadingHold(unittest.TestCase):
    def test_initial_tolerance_is_ten_degrees(self):
        self.assertEqual(P.HEADING_CORRECT_THRESHOLD_DEG, 10.0)
        self.assertEqual(P.HEADING_STOP_TOL_DEG, 3.0)

    def test_within_start_threshold_does_not_turn(self):
        h = HeadingHold(target=0.0)
        self.assertIsNone(h.update(355.0))   # +5°
        self.assertFalse(h.active)

    def test_exact_start_threshold_does_not_turn(self):
        h = HeadingHold(target=0.0)
        self.assertIsNone(h.update(350.0))   # +10°，按 <= 阈值不启动

    def test_above_start_threshold_starts_correction(self):
        h = HeadingHold(target=0.0)
        self.assertEqual(h.update(349.0), "left")  # +11°，朝西偏一点，要左转增大 yaw
        self.assertTrue(h.active)
        self.assertEqual(h.corrections, 1)

    def test_mid_band_continues_until_stop_threshold(self):
        h = HeadingHold(target=0.0)
        self.assertEqual(h.update(349.0), "left")   # +11°，开始
        self.assertEqual(h.update(355.0), "left")   # +5°，仍在纠偏段
        self.assertIsNone(h.update(358.0))          # +2°，停止
        self.assertFalse(h.active)

    def test_stop_threshold_exactly_stops(self):
        h = HeadingHold(target=0.0)
        self.assertEqual(h.update(349.0), "left")
        self.assertIsNone(h.update(357.0))          # 误差正好 3°，停止

    def test_negative_error_turns_right(self):
        h = HeadingHold(target=0.0)
        self.assertEqual(h.update(11.0), "right")   # -11°
        self.assertTrue(h.active)

    def test_direction_sign_can_be_reversed(self):
        h = HeadingHold(target=0.0, left_increases_yaw=False)
        self.assertEqual(h.update(349.0), "right")  # 需要增大 yaw，但 left 是减小
        self.assertTrue(h.active)

    def test_invalid_sensor_does_not_turn(self):
        h = HeadingHold(target=0.0)
        self.assertIsNone(h.update(349.0, valid=False))
        self.assertFalse(h.active)
        self.assertFalse(h.valid)

    def test_max_corrections_marks_failure(self):
        h = HeadingHold(target=0.0, start_tol=10.0, stop_tol=3.0,
                        max_corrections=2)
        self.assertEqual(h.update(340.0), "left")
        self.assertEqual(h.update(343.0), "left")
        self.assertIsNone(h.update(346.0))
        self.assertTrue(h.failed)

    def test_target_can_be_changed_for_return(self):
        h = HeadingHold(target=0.0)
        h.reset(target=180.0)
        self.assertEqual(h.update(169.0), "left")   # 朝西目标，169° 需增大
        self.assertIsNone(h.update(179.0))          # 距目标 1°，不转


if __name__ == "__main__":
    unittest.main()
