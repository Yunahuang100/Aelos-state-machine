# -*- coding: utf-8 -*-
"""离线磁力计读取处理测试：不接 ROS、不接机器人，只用假消息。"""

import os
import sys
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from config import params as P  # noqa: E402
from perception.compass import (  # noqa: E402
    CompassSample,
    RosCompass,
    median_heading,
    normalize_heading,
    sample_from_message,
    shortest_delta,
)


class TestCompassMath(unittest.TestCase):
    def test_normalize_heading(self):
        self.assertEqual(normalize_heading(0.0), 0.0)
        self.assertEqual(normalize_heading(360.0), 0.0)
        self.assertEqual(normalize_heading(-1.0), 359.0)

    def test_shortest_delta(self):
        self.assertEqual(shortest_delta(359.0, 1.0), -2.0)
        self.assertEqual(shortest_delta(1.0, 359.0), 2.0)
        self.assertEqual(shortest_delta(180.0, 0.0), -180.0)

    def test_median_heading_across_zero(self):
        self.assertAlmostEqual(median_heading([359.0, 1.0, 0.0]), 0.0)

    def test_median_heading_empty(self):
        self.assertIsNone(median_heading([]))


class TestCompassMessage(unittest.TestCase):
    def test_valid_message(self):
        msg = SimpleNamespace(mag=359, mag_x=1, mag_y=2, mag_z=3)
        sample = sample_from_message(msg, received_at=10.0)
        self.assertTrue(sample.valid)
        self.assertEqual(sample.heading, 359.0)
        self.assertEqual((sample.mag_x, sample.mag_y, sample.mag_z), (1.0, 2.0, 3.0))
        self.assertEqual(sample.received_at, 10.0)

    def test_out_of_range_mag_is_invalid(self):
        sample = sample_from_message(SimpleNamespace(mag=400), received_at=10.0)
        self.assertFalse(sample.valid)

    def test_missing_mag_is_invalid(self):
        sample = sample_from_message(SimpleNamespace(), received_at=10.0)
        self.assertFalse(sample.valid)

    def test_reader_stores_latest_and_filters_stale(self):
        reader = RosCompass(stale_timeout=1.0)
        reader._on_message(SimpleNamespace(mag=12, mag_x=1, mag_y=2, mag_z=3))
        received = reader._latest.received_at
        sample = reader.latest(now=received + 0.5)
        self.assertIsNotNone(sample)
        self.assertEqual(sample.heading, 12.0)
        self.assertIsNone(reader.latest(now=received + 2.0))
        self.assertEqual(P.MAG_TOPIC, "/sensor_info")

    def test_invalid_latest_is_not_returned(self):
        reader = RosCompass()
        reader._latest = CompassSample(0.0, received_at=1.0, valid=False)
        self.assertIsNone(reader.latest(now=1.1))


if __name__ == "__main__":
    unittest.main()
