# -*- coding: utf-8 -*-
"""WallDetector 离线测试：用 update_ratio() 喂比例，不需要相机 / cv2。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from perception.wall import WallDetector, WallState


class TestWallDetector(unittest.TestCase):

    def _det(self, near=0.30, lost=0.18, frames=3):
        return WallDetector(near_ratio=near, lost_ratio=lost,
                            confirm_frames=frames)

    def test_no_frame_returns_empty(self):
        st = self._det().update(None)
        self.assertIsInstance(st, WallState)
        self.assertFalse(st.near)
        self.assertFalse(st.lost)

    def test_near_needs_three_frames(self):
        d = self._det()
        self.assertFalse(d.update_ratio(0.35).near)
        self.assertFalse(d.update_ratio(0.35).near)
        self.assertTrue(d.update_ratio(0.35).near)

    def test_near_resets_when_below_threshold(self):
        d = self._det()
        d.update_ratio(0.35)
        d.update_ratio(0.35)
        self.assertFalse(d.update_ratio(0.25).near)
        self.assertFalse(d.update_ratio(0.35).near)

    def test_lost_needs_three_frames(self):
        d = self._det()
        self.assertFalse(d.update_ratio(0.10).lost)
        self.assertFalse(d.update_ratio(0.10).lost)
        self.assertTrue(d.update_ratio(0.10).lost)

    def test_lost_resets_when_above_threshold(self):
        d = self._det()
        d.update_ratio(0.10)
        d.update_ratio(0.10)
        self.assertFalse(d.update_ratio(0.20).lost)   # 0.20 > lost 0.18 → 清零
        self.assertFalse(d.update_ratio(0.10).lost)

    def test_set_lost_ratio_switches_second_side_shift(self):
        d = self._det(lost=0.18)
        for _ in range(3):
            st = d.update_ratio(0.15)
        self.assertTrue(st.lost)               # 0.15 < 0.18
        d.set_lost_ratio(0.13)
        for _ in range(3):
            self.assertFalse(d.update_ratio(0.15).lost)   # 0.15 > 0.13
        d.update_ratio(0.12)
        d.update_ratio(0.12)
        self.assertTrue(d.update_ratio(0.12).lost)

    def test_set_near_ratio(self):
        d = self._det(near=0.30)
        d.set_near_ratio(0.20)
        d.update_ratio(0.25)
        d.update_ratio(0.25)
        self.assertTrue(d.update_ratio(0.25).near)

    def test_defaults_from_params(self):
        from config import params as P
        d = WallDetector()
        self.assertAlmostEqual(d.near_ratio, P.WALL_NEAR_RATIO)
        self.assertAlmostEqual(d.lost_ratio, P.WALL_LOST_RATIO)
        self.assertEqual(d.confirm_frames, P.WALL_LOST_FRAMES)
        self.assertTrue(0 < P.WALL_LOST_RATIO < P.WALL_NEAR_RATIO < 1)


if __name__ == "__main__":
    unittest.main()
