# -*- coding: utf-8 -*-
"""离线自测：不接机器人、不接相机，验证状态机链路与异常分支。

    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mission.fsm import FSM  # noqa: E402
from mission.sim import (  # noqa: E402
    FALL_AND_RESET,
    FULL_MISSION,
    GRASP_RETRY_EXHAUST,
    Clock,
    Sim,
)
from mission.state_defs import (  # noqa: E402
    S0,
    S1,
    S2,
    S3,
    S4,
    S5,
    S6,
    S7,
    S8,
    S9,
)


def build():
    clock = Clock()
    fsm = FSM(now=clock)
    return fsm, Sim(fsm, clock)


class TestMissionFlow(unittest.TestCase):
    def test_full_mission_reaches_s8(self):
        fsm, sim = build()
        sim.run(FULL_MISSION)
        self.assertEqual(fsm.state, S8, "全链路没有走到 S8，检查 TABLE 或脚本")

    def test_full_mission_transition_order(self):
        fsm, sim = build()
        sim.run(FULL_MISSION)
        self.assertEqual(
            fsm.transitions(),
            [
                (S0, S1), (S1, S2), (S2, S4), (S4, S2),
                (S2, S5), (S5, S6), (S6, S7), (S7, S8),
            ],
        )

    def test_id3_does_not_change_load_or_state(self):
        fsm, sim = build()
        sim.run(FULL_MISSION[:13])  # 走到 S6 并经过返航门
        self.assertTrue(fsm.flags.get("gate_said"), "经过 ID3 必须播报")
        self.assertFalse(fsm.loaded, "ID3 不改变载荷")


class TestSafety(unittest.TestCase):
    def test_fall_goes_to_s9_and_reset_returns(self):
        fsm, sim = build()
        sim.run(FALL_AND_RESET)
        self.assertEqual(fsm.state, S0, "复位后应回到 S0")
        self.assertIn((S2, S9), fsm.transitions())
        self.assertIn((S9, S0), fsm.transitions())

    def test_s9_ignores_task_events(self):
        fsm, sim = build()
        sim.run(FALL_AND_RESET[:5])
        self.assertEqual(fsm.state, S9)
        before = len(fsm.history)
        for _ in range(20):
            sim.step(tag=1, dist=0.2, line_ok=True, obstacle=True, bat=0.1)
        self.assertEqual(fsm.state, S9, "S9 里任何任务信号都不许改变状态")
        self.assertEqual(len(fsm.history), before, "S9 里不应产生新转移")


class TestRetryLimit(unittest.TestCase):
    def test_grasp_retry_exhausts_to_s9(self):
        fsm, sim = build()
        sim.run(GRASP_RETRY_EXHAUST)
        self.assertEqual(fsm.state, S9, "重试到顶必须进 S9，不能无限重试")
        regrasp = [h for h in fsm.history if h["action"] == "regrasp"]
        self.assertEqual(len(regrasp), 3, "regrasp 应恰好 3 次")

    def test_timeout_resets_state_timer(self):
        fsm, sim = build()
        sim.run(GRASP_RETRY_EXHAUST)
        self.assertLess(len(fsm.history), 10)


class TestMask(unittest.TestCase):
    def test_s4_masks_tag_and_obstacle(self):
        fsm, sim = build()
        sim.run(FULL_MISSION[:5])  # 停在 S4
        self.assertEqual(fsm.state, S4)
        for _ in range(20):
            sim.step(tag=1, dist=0.20, obstacle=True, bat=0.05, line_ok=False)
        self.assertEqual(fsm.state, S4, "抓取过程中点位码/障碍/低电都不许打断")

    def test_s8_masks_everything_except_reset(self):
        fsm, sim = build()
        sim.run(FULL_MISSION)
        self.assertEqual(fsm.state, S8)
        before = len(fsm.history)
        for _ in range(20):
            sim.step(tag=1, dist=0.2, fall=True, bat=0.05, obstacle=True)
        self.assertEqual(len(fsm.history), before, "S8 不应响应任何任务信号")
        sim.step(reset=True)
        self.assertEqual(fsm.state, S0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
