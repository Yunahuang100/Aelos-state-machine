# -*- coding: utf-8 -*-
"""上位机通信/位置估算的离线测试，不需要机器人。"""

import json
import os
import socket
import sys
import time
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from bridge.host_link import HostLink  # noqa: E402
from mission.pose import PoseEstimator  # noqa: E402


class TestHostLink(unittest.TestCase):
    def test_publish_and_command_round_trip(self):
        link = HostLink(port=0, rate_hz=50, serve=True)
        sock = None
        try:
            sock = socket.create_connection(("127.0.0.1", link.port), timeout=2)
            sock.settimeout(2)
            link.publish({"seq": 1, "state": 2})
            line = sock.makefile("r", encoding="utf-8", errors="ignore").readline()
            payload = json.loads(line)
            self.assertEqual(payload["state"], 2)
            sock.sendall(b'{"cmd":"pause"}\n')
            for _ in range(40):
                cmds = link.poll_commands()
                if cmds:
                    break
                time.sleep(0.02)
            self.assertEqual(cmds[0]["cmd"], "pause")
        finally:
            if sock is not None:
                sock.close()
            link.close()


class TestPoseEstimator(unittest.TestCase):
    def test_forward_side_and_waypoint(self):
        pose = PoseEstimator()
        fsm = SimpleNamespace(loaded=True, flags={})
        pose.update(SimpleNamespace(action="nav_forward_step"), fsm)
        self.assertAlmostEqual(pose.x, 3.2)
        fsm.flags = {"side_dir": "left"}
        pose.update(SimpleNamespace(action="side_shift_step"), fsm)
        self.assertAlmostEqual(pose.y, 60.0 - 6.3)
        fsm.flags = {"out_sides": 1}
        pose.update(SimpleNamespace(action="end_side_out"), fsm)
        self.assertAlmostEqual(pose.y, 19.75)

    def test_grasp_ok_anchor(self):
        pose = PoseEstimator()
        fsm = SimpleNamespace(loaded=True, flags={})
        pose.update(SimpleNamespace(action="say_grasp_ok_a"), fsm)
        self.assertAlmostEqual(pose.x, 9.6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
