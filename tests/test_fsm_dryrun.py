# -*- coding: utf-8 -*-
"""离线自测：不接机器人、不接相机，验证状态机链路与异常分支。

    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from config import params as P  # noqa: E402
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


class RecArm:
    """只记录调用了哪些底层动作 / 播报，不接机器人。"""

    def __init__(self):
        self.calls = []

    def do(self, name, n=1):
        self.calls.append(("do", name))

    def say(self, text):
        self.calls.append(("say", text))


def build_with_arm():
    clock = Clock()
    arm = RecArm()
    fsm = FSM(now=clock, arm=arm)
    return fsm, Sim(fsm, clock), arm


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
                (S2, S5), (S5, S4), (S4, S6), (S6, S7), (S7, S8),
            ],
        )

    def test_id3_does_not_change_load_or_state(self):
        fsm, sim = build()
        sim.run(FULL_MISSION[:15])  # 走到 S6 并经过返航门（抱着B）
        self.assertTrue(fsm.flags.get("gate_said"), "经过 ID3 必须播报")
        self.assertTrue(fsm.loaded, "ID3 不改变载荷（返航抱着B）")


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


class TestDoublePickup(unittest.TestCase):
    """12/08 双物块改动（去程抓A → 中转放A → 抓B抱回）的回归用例。"""

    def test_b_grasp_after_retry_still_returns_s6(self):
        """抓 B 超时重抓一次后，prev_state 不能被自环改成 S4，否则会误回去程 S2。"""
        fsm, sim = build()
        sim.run(FULL_MISSION[:11] + [(21.0, {}, S4), (1.0, {"grasp_ok": True}, S4)])
        self.assertEqual(fsm.state, S6, "抓B重抓后应回 S6，不能回 S2")
        self.assertIn((S5, S4), fsm.transitions())
        self.assertIn((S4, S6), fsm.transitions())
        self.assertTrue(fsm.loaded, "抱着 B 返航，载荷必须为 True")

    def test_loaded_robot_does_not_regrab_a(self):
        """抓完 A 回到 S2 时视觉还看得见 ID1，不能原地再进 S4 空抓。"""
        fsm, sim = build()
        sim.run(FULL_MISSION[:7] + [(2.0, {"tag": 1, "dist": 0.30, "line_ok": True}, S2)])
        self.assertEqual(fsm.state, S2, "载样后见 ID1 应忽略，不是再抓一次")
        self.assertTrue(fsm.loaded)

    def test_id2_needs_stop_distance(self):
        """看到 ID2 但还太远时不能进入放置；进入 30cm 才放。"""
        fsm, sim = build()
        sim.run(FULL_MISSION[:8] + [(1.0, {"tag": 2, "dist": 0.80, "line_ok": True}, S2)])
        self.assertEqual(fsm.state, S2, "80cm 外看到 ID2 不许放 A")

        fsm, sim = build()
        sim.run(FULL_MISSION[:8] + [(1.0, {"tag": 2, "dist": 0.25, "line_ok": True}, S2)])
        self.assertEqual(fsm.state, S5, "25cm 应进入 S5 放 A")

    def test_first_grasp_and_place_actions_run_on_enter(self):
        """第一次进 S4/S5 就要真的抓/放，不能等 15s/10s 超时后的重试。"""
        fsm, sim, arm = build_with_arm()
        sim.run(FULL_MISSION[:5])
        self.assertEqual(fsm.state, S4)
        self.assertIn("grab_slow", [c[1] for c in arm.calls if c[0] == "do"])

        fsm, sim, arm = build_with_arm()
        sim.run(FULL_MISSION[:10])
        self.assertIn("put_down", [c[1] for c in arm.calls if c[0] == "do"])

    def test_place_a_then_grasp_b_clears_load(self):
        """S5→S4 的进入动作要清载荷并立刻抓 B，而不是只播报。"""
        fsm, sim, arm = build_with_arm()
        sim.run(FULL_MISSION[:11])
        self.assertEqual(fsm.state, S4)
        self.assertFalse(fsm.loaded, "A 已放下，进 S4 时爪子应为空")
        self.assertEqual(fsm.prev_state, S5, "S4 应记得自己是从 S5 来的（抓 B）")
        self.assertGreaterEqual(
            [c[1] for c in arm.calls if c[0] == "do"].count("grab_slow"), 2,
            "抓A、抓B各至少一次 grab_slow",
        )

    def test_b_approach_turns_before_grasp(self):
        """B 在中转舱旁：S5→S4 必须先转向、靠近，再合爪，不能对着中转舱空抓。"""
        fsm, sim, arm = build_with_arm()
        sim.run(FULL_MISSION[:10])                 # 停在 S5，A 已放
        before = len(arm.calls)
        sim.run([(2.0, {"place_ok": True}, S5)])   # S5→S4
        actions = [c[1] for c in arm.calls[before:] if c[0] == "do"]
        turn = "turn_right_small" if P.B_SIDE == "right" else "turn_left_small"
        self.assertEqual(
            actions[:3], [turn, P.B_APPROACH_ACTION, "grab_slow"],
            "S5→S4 应先转向 B、靠近，再执行抓取序列",
        )

    def test_empty_battery_return_does_not_fake_delivery(self):
        """低电空载返航：不许空放，也不许播报「B 已放到起点」。"""
        fsm, sim, arm = build_with_arm()
        sim.run(
            [
                (1.0, {"tag": 0, "bat": 0.90, "line_ok": True}, S0),
                (2.0, {"tag": 0, "line_ok": True}, S1),
                (1.0, {"line_ok": True, "bat": 0.24}, S2),
                (1.0, {"tag": 0, "dist": 0.28, "line_ok": True}, S6),
            ]
        )
        self.assertEqual(fsm.state, S7)
        self.assertNotIn("put_down", [c[1] for c in arm.calls if c[0] == "do"])
        self.assertTrue(any("空载" in c[1] for c in arm.calls if c[0] == "say"))


class TestSafetyCoverage(unittest.TestCase):
    def test_estop_goes_s9_from_s2(self):
        fsm, sim = build()
        sim.run(
            [
                (1.0, {"tag": 0, "bat": 0.90, "line_ok": True}, S0),
                (2.0, {"tag": 0, "line_ok": True}, S1),
                (1.0, {"line_ok": True}, S2),
                (1.0, {"line_ok": True, "estop": True}, S2),
            ]
        )
        self.assertEqual(fsm.state, S9, "急停必须进 S9，不能继续循迹")

    def test_s1_scans_three_times_then_s9(self):
        """出坞一直没线：8s 扫一轮，3 轮后进 S9。"""
        fsm, sim = build()
        sim.run(
            [
                (1.0, {"tag": 0, "bat": 0.90, "line_ok": False}, S0),
                (40.0, {"tag": 0, "line_ok": False}, S1),
            ]
        )
        self.assertEqual(fsm.state, S9)
        scans = [h for h in fsm.history if h["action"] == "scan_once"]
        self.assertEqual(len(scans), 3)

    def test_detour_limit_allows_two_then_stops(self):
        """绕行上限 2 次：前两次要能正常绕，第三次遇障才停机。"""
        fsm, sim = build()
        sim.run(
            [
                (1.0, {"tag": 0, "bat": 0.90, "line_ok": True}, S0),
                (2.0, {"tag": 0, "line_ok": True}, S1),
                (1.0, {"line_ok": True, "obstacle": True}, S2),
                (3.5, {"line_ok": True, "obstacle": True}, S3),
                (1.0, {"line_ok": True, "obstacle": True}, S2),
                (0.5, {"line_ok": True, "obstacle": True}, S3),
                (3.5, {"line_ok": True, "obstacle": True}, S3),
                (1.0, {"line_ok": True, "obstacle": True}, S2),
            ]
        )
        self.assertEqual(fsm.state, S9)
        detours = [h for h in fsm.history if h["action"] == "detour_3s"]
        self.assertEqual(len(detours), 2, "第二次绕行必须真的执行，不能被计数误杀")


if __name__ == "__main__":
    unittest.main(verbosity=2)
