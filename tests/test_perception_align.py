# -*- coding: utf-8 -*-
"""感知模块离线测试：yaw 误差 / 对准判据 / 物块检测器的参数读取。

    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from perception.align import AlignState, YawAligner, yaw_error  # noqa: E402
from perception.blocks import BlockDetector  # noqa: E402


class TestYawError(unittest.TestCase):
    def test_basic(self):
        self.assertAlmostEqual(yaw_error(5.0, 0.0), 5.0)
        self.assertAlmostEqual(yaw_error(-5.0, 0.0), -5.0)
        self.assertAlmostEqual(yaw_error(0.0, 0.0), 0.0)

    def test_wrap_across_180(self):
        # +170 与 -170 差 20°，不是 340°
        self.assertAlmostEqual(yaw_error(170.0, -170.0), -20.0)
        self.assertAlmostEqual(yaw_error(-170.0, 170.0), 20.0)

    def test_range(self):
        e = yaw_error(180.0, 0.0)
        self.assertTrue(-180.0 <= e < 180.0)


class TestYawAligner(unittest.TestCase):
    def test_need_confirm_frames(self):
        a = YawAligner(target_id=1, target_yaw=0.0, tol_deg=5.0, confirm_frames=3)
        self.assertFalse(a.update(1, 3.0).aligned)
        self.assertFalse(a.update(1, 3.0).aligned)
        self.assertTrue(a.update(1, 3.0).aligned)

    def test_reset_when_out_of_tol(self):
        a = YawAligner(target_id=1, target_yaw=0.0, tol_deg=5.0, confirm_frames=2)
        a.update(1, 1.0)
        self.assertFalse(a.update(1, 30.0).aligned)
        self.assertFalse(a.update(1, 1.0).aligned)   # 计数被清零，要重新攒
        self.assertTrue(a.update(1, 1.0).aligned)

    def test_wrong_tag(self):
        a = YawAligner(target_id=1, target_yaw=0.0, tol_deg=5.0, confirm_frames=1)
        self.assertFalse(a.update(5, 0.0).aligned)

    def test_no_tag(self):
        a = YawAligner(target_id=1, target_yaw=0.0, tol_deg=5.0, confirm_frames=1)
        self.assertFalse(a.update(None, None).aligned)

    def test_uncalibrated_disabled(self):
        a = YawAligner(target_id=99, target_yaw=None, tol_deg=5.0, confirm_frames=1)
        if a.enabled:            # 只有 params 里配了 ID99 才启用
            self.skipTest("params 里配了 ID99 的 yaw 目标")
        st = a.update(99, 0.0)
        self.assertFalse(st.aligned)
        self.assertFalse(st.enabled)


class TestBlockDetectorParams(unittest.TestCase):
    def test_reads_block_hsv_from_params(self):
        a = BlockDetector("A")
        b = BlockDetector("B")
        self.assertEqual(len(a.hsv_low), 3)
        self.assertEqual(len(a.hsv_high), 3)
        self.assertEqual(len(b.hsv_low), 3)
        self.assertLessEqual(a.hsv_low[0], a.hsv_high[0])
        self.assertLessEqual(b.hsv_low[0], b.hsv_high[0])

    def test_no_frame_is_not_visible(self):
        a = BlockDetector("A")
        st = a.update(None)
        self.assertFalse(st.visible)
        self.assertFalse(st.stable)

    def test_center_tol_default(self):
        a = BlockDetector("A")
        self.assertEqual(a.center_tol, 0.12)

    def test_per_block_min_area(self):
        a = BlockDetector("A")
        b = BlockDetector("B")
        self.assertLess(a.min_area, b.min_area)
        self.assertGreater(b.min_area, 0.0)

    def test_roi_top_from_params(self):
        a = BlockDetector("A")
        self.assertGreaterEqual(a.roi_top, 0.0)
        self.assertLess(a.roi_top, 1.0)


if __name__ == "__main__":
    unittest.main()
