# -*- coding: utf-8 -*-
"""MarkerReader 离线测试：连续 N 帧确认 / 距离窗口 / 切换 ID / yaw。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from perception.markers import MarkerReader, TagState


class TestMarkerReader(unittest.TestCase):

    def test_none_resets(self):
        r = MarkerReader(confirm_frames=2)
        r.update({"id": 5, "dist": 0.25, "yaw": 90.0})
        st = r.update(None)
        self.assertIsInstance(st, TagState)
        self.assertIsNone(st.tag_id)
        self.assertFalse(st.stable)

    def test_confirm_two_frames(self):
        r = MarkerReader(confirm_frames=2)
        st = r.update({"id": 5, "dist": 0.25, "yaw": 90.0})
        self.assertEqual(st.tag_id, 5)
        self.assertEqual(st.frames, 1)
        self.assertFalse(st.stable)

        st = r.update({"id": 5, "dist": 0.26, "yaw": 91.0})
        self.assertEqual(st.frames, 2)
        self.assertTrue(st.stable)
        self.assertAlmostEqual(st.yaw, 91.0)

    def test_distance_window_rejects(self):
        r = MarkerReader(confirm_frames=2, min_dist=0.05, max_dist=1.5)
        self.assertIsNone(r.update({"id": 1, "dist": 0.01, "yaw": 0}).tag_id)
        self.assertIsNone(r.update({"id": 1, "dist": 2.00, "yaw": 0}).tag_id)
        st = r.update({"id": 1, "dist": 0.30, "yaw": 0})
        self.assertEqual(st.tag_id, 1)
        self.assertEqual(st.frames, 1)

    def test_changing_id_resets_count(self):
        r = MarkerReader(confirm_frames=2)
        r.update({"id": 5, "dist": 0.25, "yaw": 0})
        r.update({"id": 5, "dist": 0.25, "yaw": 0})
        st = r.update({"id": 1, "dist": 0.30, "yaw": 0})
        self.assertEqual(st.tag_id, 1)
        self.assertEqual(st.frames, 1)
        self.assertFalse(st.stable)

    def test_dropout_then_again_needs_reconfirm(self):
        r = MarkerReader(confirm_frames=2)
        r.update({"id": 5, "dist": 0.25, "yaw": 0})
        r.update({"id": 5, "dist": 0.25, "yaw": 0})
        r.update(None)
        st = r.update({"id": 5, "dist": 0.25, "yaw": 0})
        self.assertEqual(st.frames, 1)
        self.assertFalse(st.stable)

    def test_yaw_passthrough(self):
        r = MarkerReader(confirm_frames=2)
        st = r.update({"id": 1, "dist": 0.30, "yaw": -92.5})
        self.assertAlmostEqual(st.yaw, -92.5)


if __name__ == "__main__":
    unittest.main()
