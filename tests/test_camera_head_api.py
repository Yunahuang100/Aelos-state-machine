# -*- coding: utf-8 -*-
"""Camera 离线接口自检：不启 ROS，确认头部相机回调/读取接口存在。"""

import importlib
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class TestCameraHeadApi(unittest.TestCase):
    def test_camera_exposes_head_callback_and_reader(self):
        rospy = types.ModuleType("rospy")
        rospy.Subscriber = lambda *args, **kwargs: None

        sensor_msgs = types.ModuleType("sensor_msgs")
        sensor_msg = types.ModuleType("sensor_msgs.msg")
        sensor_msg.Image = type("Image", (), {})
        sensor_msgs.msg = sensor_msg

        alvar = types.ModuleType("ar_track_alvar_msgs")
        alvar_msg = types.ModuleType("ar_track_alvar_msgs.msg")
        alvar_msg.AlvarMarkers = type("AlvarMarkers", (), {})
        alvar.msg = alvar_msg

        stubs = {
            "rospy": rospy,
            "sensor_msgs": sensor_msgs,
            "sensor_msgs.msg": sensor_msg,
            "ar_track_alvar_msgs": alvar,
            "ar_track_alvar_msgs.msg": alvar_msg,
        }
        try:
            with mock.patch.dict(sys.modules, stubs):
                sys.modules.pop("perception.camera", None)
                camera_mod = importlib.import_module("perception.camera")
                camera = camera_mod.Camera()
                self.assertTrue(callable(getattr(camera, "_on_head", None)))
                self.assertTrue(callable(getattr(camera, "read_head", None)))
                self.assertIsNone(camera.read_head())
        finally:
            sys.modules.pop("perception.camera", None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
