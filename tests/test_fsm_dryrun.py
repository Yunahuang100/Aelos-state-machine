# -*- coding: utf-8 -*-
"""离线自测：不接机器人、不接相机，验证新方案状态链路与异常分支。

    python -m unittest discover -s tests -v

新方案：S0 识别起点码 5 → S1 启动后抓 A → S2 码/墙导航 → S3 侧移 → S2 …
→ S5 放 A → S4 抓 B → S6 返航 → S7 对接 → S8。
"""

import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from arm.grasp import resolve_action  # noqa: E402
from config import params as P  # noqa: E402
from mission.fsm import FSM  # noqa: E402
from perception.wall import WallDetector  # noqa: E402
from mission.sim import (  # noqa: E402
    FALL_AND_RESET,
    FULL_MISSION,
    GRASP_RETRY_EXHAUST,
    SIDE_RETRY_EXHAUST,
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
    TIMEOUT_S,
    Env,
    return_heading_error,
    return_heading_ok,
)


def build():
    clock = Clock()
    fsm = FSM(now=clock)
    return fsm, Sim(fsm, clock)


class RecArm:
    """只记录调用了哪些语义动作 / 播报，不接机器人。"""

    def __init__(self):
        self.calls = []

    def do(self, name, n=1):
        self.calls.append(("do", name))
        self.last_ok = True
        return True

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
                (S0, S1), (S1, S2), (S2, S3), (S3, S2),
                (S2, S3), (S3, S2), (S2, S5), (S5, S4),
                (S4, S6), (S6, S7), (S7, S8),
            ],
        )

    def test_a_is_grabbed_after_start_code5_in_s1(self):
        """用户确认：在营内确认起点码 5 并启动，出舱后再抓 A；A 不在 S0 抓。"""
        fsm, sim = build()
        sim.step(tag=5, bat=0.90)
        self.assertEqual(fsm.state, S1, "看到起点码 5 后应进入 S1 出坞/抓A")
        self.assertFalse(fsm.loaded, "S0 不应已经抓住 A")

        sim.step()  # S1 TICK：执行 A 抓取尝试
        self.assertEqual(fsm.state, S1)
        self.assertFalse(fsm.loaded, "没有视觉 GRASP_OK 前不能判定 A 已夹紧")

        sim.step(grasp_ok=True)
        self.assertEqual(fsm.state, S2)
        self.assertTrue(fsm.loaded, "S1→S2 的确认动作必须置载样标志")

    def test_s2_transfer_code1_is_ignored_until_two_side_shifts(self):
        """新方案只有两次侧移后，S2 才可以进入 S5 放 A。"""
        fsm, sim = build()
        sim.run(
            [
                (1.0, {"tag": 5, "bat": 0.90}, S0),
                (0.2, {"grasp_ok": True}, S1),       # → S2
                (0.4, {"tag": 1, "dist": 0.28}, S2),  # 还没侧移，不能放
            ]
        )
        self.assertEqual(fsm.state, S2)
        self.assertEqual(fsm.flags.get("out_sides", 0), 0)

    def test_old_code_ids_0_and_2_are_ignored(self):
        """旧方案 ID0/ID2 已被 5/1 取代，不能再触发启动或中转停靠。"""
        fsm, sim = build()
        for _ in range(3):
            sim.step(tag=0, bat=0.90)
            sim.step(tag=2, dist=0.20, bat=0.90)
        self.assertEqual(fsm.state, S0, "旧 ID0/ID2 不应再触发状态转移")

    def test_s6_delivers_b_and_clears_load(self):
        fsm, sim = build()
        sim.run(FULL_MISSION)
        self.assertEqual(fsm.state, S8)
        self.assertFalse(fsm.loaded, "S6→S7 交付 B 后载荷必须清零")

    def test_s3_uses_wall_lost_not_line(self):
        """S3 的出口是 B 的墙消失事件；旧的丢线/循迹字段已不存在。"""
        fsm, sim = build()
        sim.step(tag=5, bat=0.90)       # S0→S1
        sim.step(grasp_ok=True)          # S1→S2
        sim.step(wall_near=True)         # S2→S3
        self.assertEqual(fsm.state, S3)
        sim.step()                       # S3 TICK 侧移一步
        self.assertEqual(fsm.state, S3)
        sim.step(wall_lost=True)         # S3→S2
        self.assertEqual(fsm.state, S2)
        self.assertEqual(fsm.flags.get("out_sides"), 1)


class TestReturnAlignment(unittest.TestCase):
    """S6 返程前必须先用 1 号码 yaw 对准，不能盲转 180°/90°。"""

    def test_s6_turns_one_small_step_until_heading_ok(self):
        fsm, sim, arm = build_with_arm()
        sim.run(FULL_MISSION[:11])  # 抓 B 确认后进入 S6
        self.assertEqual(fsm.state, S6)

        sim.step(tag=1, heading_ok=False, heading_error=10.0)
        do_calls = [name for kind, name in arm.calls if kind == "do"]
        self.assertIn("box_turn_left_small", do_calls)
        self.assertFalse(fsm.flags.get("return_route_started"))
        self.assertEqual(fsm.state, S6)

        sim.step(tag=1, heading_ok=True)
        self.assertTrue(fsm.flags.get("return_route_started"))
        self.assertEqual(fsm.history[-1]["action"], "start_return_route")
        self.assertEqual(fsm.state, S6)

    def test_s6_ignores_start_code_before_return_route_started(self):
        fsm, sim = build()
        sim.run(FULL_MISSION[:11])
        self.assertEqual(fsm.state, S6)
        sim.step(tag=5, dist=0.20)
        self.assertEqual(fsm.state, S6, "返程路线没开始前，看到 5 号码也不能进 S7")
        self.assertFalse(fsm.flags.get("return_route_started"))

    def test_s6_heading_timeout_goes_s9(self):
        fsm, sim = build()
        sim.run(FULL_MISSION[:11])
        sim.step(tag=1, heading_ok=False, heading_error=10.0)
        sim.clock.t += TIMEOUT_S[S6] + 1.0
        sim.step(tag=1, heading_ok=False, heading_error=10.0)
        self.assertEqual(fsm.state, S9, "1 号码一直未对准时必须超时进 S9")

    def test_heading_error_wraps_at_180_boundary(self):
        with mock.patch.object(P, "RETURN_ALIGN_YAW_TARGET_DEG", 0.0):
            self.assertTrue(return_heading_ok(Env(tag=1, yaw=359.0)))
            self.assertTrue(return_heading_ok(Env(tag=1, yaw=1.0)))
            self.assertFalse(return_heading_ok(Env(tag=1, yaw=5.0)))
            self.assertFalse(return_heading_ok(Env(tag=5, yaw=0.0)))
            self.assertAlmostEqual(return_heading_error(Env(tag=1, yaw=359.0)), 1.0)

    def test_turn_direction_follows_calibrated_sign(self):
        with mock.patch.object(P, "TURN_LEFT_INCREASES_YAW", False):
            fsm, sim, arm = build_with_arm()
            sim.run(FULL_MISSION[:11])
            sim.step(tag=1, heading_ok=False, heading_error=10.0)
            do_calls = [name for kind, name in arm.calls if kind == "do"]
            self.assertIn("box_turn_right_small", do_calls)


class TestSafety(unittest.TestCase):
    def test_fall_goes_to_s9_and_reset_returns(self):
        fsm, sim = build()
        sim.run(FALL_AND_RESET)
        self.assertEqual(fsm.state, S0, "复位后应回到 S0")
        self.assertIn((S1, S9), fsm.transitions())
        self.assertIn((S9, S0), fsm.transitions())

    def test_estop_from_s2(self):
        fsm, sim = build()
        sim.step(tag=5, bat=0.90)
        sim.step(grasp_ok=True)
        sim.step(estop=True, tag=1, dist=0.20)
        self.assertEqual(fsm.state, S9, "急停必须进 S9，不能继续去程")

    def test_s9_ignores_task_events(self):
        fsm, sim = build()
        fsm.state = S9
        before = len(fsm.history)
        for _ in range(20):
            sim.step(tag=1, dist=0.2, wall_near=True, wall_lost=True, bat=0.1)
        self.assertEqual(fsm.state, S9, "S9 里任何任务信号都不许改变状态")
        self.assertEqual(len(fsm.history), before, "S9 里不应产生新转移")


class TestRetryLimit(unittest.TestCase):
    def test_a_grasp_retry_exhausts_to_s9(self):
        fsm, sim = build()
        sim.run(GRASP_RETRY_EXHAUST)
        self.assertEqual(fsm.state, S9, "A 抓取重试到顶必须进 S9")
        attempts = [h for h in fsm.history if h["action"] == "begin_grasp_a"]
        self.assertEqual(len(attempts), 3, "A 抓取应恰好尝试 3 次")

    def test_side_shift_retry_exhausts_to_s9(self):
        fsm, sim = build()
        sim.run(SIDE_RETRY_EXHAUST)
        self.assertEqual(fsm.state, S9, "侧移步数到顶必须进 S9")
        steps = [h for h in fsm.history if h["action"] == "side_shift_step"]
        self.assertEqual(len(steps), 24, "侧移应恰好执行到上限 24 步")


class TestS2WallSearchGuard(unittest.TestCase):
    def _run_without_wall(self, out_sides, steps):
        clock = Clock()
        fsm = FSM(now=clock, initial_state=S2, initial_loaded=True)
        fsm.flags["out_sides"] = out_sides
        sim = Sim(fsm, clock)
        for _ in range(steps):
            sim.step()
        return fsm

    def test_stops_before_wall1_when_wall_never_seen(self):
        limit = P.S2_WALL_SEARCH_MAX_STEPS[0]
        fsm = self._run_without_wall(0, limit + 1)
        self.assertEqual(fsm.state, S9, "墙1前长时间没有 WALL_NEAR 必须安全停机")

    def test_stops_before_wall2_when_wall_never_seen(self):
        limit = P.S2_WALL_SEARCH_MAX_STEPS[1]
        fsm = self._run_without_wall(1, limit + 1)
        self.assertEqual(fsm.state, S9, "墙2前长时间没有 WALL_NEAR 必须安全停机")

    def test_disabled_after_two_side_shifts(self):
        limit = P.S2_WALL_SEARCH_MAX_STEPS[1]
        fsm = self._run_without_wall(2, limit + 2)
        self.assertEqual(fsm.state, S2, "两次侧移后去中转区没有墙是正常的，不能误入 S9")


class TestTickAndTimer(unittest.TestCase):
    def test_tick_self_loop_keeps_state_timer(self):
        """TICK 是连续步进，不是重试：自环不能让状态超时永远失效。"""
        fsm, sim = build()
        sim.step(tag=5, bat=0.90)  # S0→S1
        sim.step(grasp_ok=True)     # S1→S2
        before = fsm.t_enter
        sim.step()                  # S2 TICK 直行一步
        self.assertEqual(fsm.state, S2)
        self.assertAlmostEqual(fsm.t_enter, before, msg="TICK 自环不应重置 S2 计时器")

    def test_s2_timeout_even_while_ticking(self):
        fsm, sim = build()
        sim.step(tag=5, bat=0.90)
        sim.step(grasp_ok=True)
        sim.step()  # 先产生一个 TICK 自环
        sim.clock.t += TIMEOUT_S[S2] + 1.0
        sim.step()
        self.assertEqual(fsm.state, S9, "连续 TICK 也必须能被 S2 超时兜底")


class TestMask(unittest.TestCase):
    def test_s4_masks_tag_wall_and_low_battery(self):
        fsm, sim = build()
        sim.run(FULL_MISSION[:10])  # 停在 S4（抓 B 前）
        self.assertEqual(fsm.state, S4)
        for _ in range(20):
            sim.step(tag=1, dist=0.20, wall_near=True, wall_lost=True, bat=0.05)
        self.assertEqual(fsm.state, S4, "抓 B 过程中点位码/墙/低电都不许打断")

    def test_s8_masks_everything_except_reset(self):
        fsm, sim = build()
        sim.run(FULL_MISSION)
        self.assertEqual(fsm.state, S8)
        before = len(fsm.history)
        for _ in range(20):
            sim.step(tag=5, dist=0.2, fall=True, bat=0.05, wall_near=True)
        self.assertEqual(len(fsm.history), before, "S8 不应响应任何任务信号")
        sim.step(reset=True)
        self.assertEqual(fsm.state, S0)


class TestActionNames(unittest.TestCase):
    def test_semantic_names_resolve_to_lua_actions(self):
        self.assertEqual(resolve_action("grab_slow"), ("GrabCube1", 1))
        self.assertEqual(resolve_action("box_side_left"), ("Box_move_left", 1))
        self.assertEqual(resolve_action("box_turn_left_small"), ("BoxTurn003L", 1))
        self.assertEqual(resolve_action("挥手"), ("挥手", 1))

    def test_a_and_b_grasps_call_grasp_sequence(self):
        fsm, sim, arm = build_with_arm()
        sim.run(FULL_MISSION)
        do_calls = [name for kind, name in arm.calls if kind == "do"]
        self.assertGreaterEqual(do_calls.count("grab_slow"), 2,
                                "A、B 各应至少执行一次抓取序列")

    def test_a_grasp_action_runs_on_s1_tick(self):
        fsm, sim, arm = build_with_arm()
        sim.step(tag=5, bat=0.90)
        sim.step()  # S1 TICK
        self.assertIn("grab_slow", [name for kind, name in arm.calls if kind == "do"])


class TestAfterADebug(unittest.TestCase):
    def test_debug_entry_starts_s2_loaded(self):
        fsm = FSM(initial_state=S2, initial_loaded=True)
        self.assertEqual(fsm.state, S2)
        self.assertTrue(fsm.loaded)

    def test_stop_at_transfer_skips_place_a(self):
        clock = Clock()
        arm = RecArm()
        fsm = FSM(now=clock, arm=arm, initial_state=S2, initial_loaded=True)
        fsm.flags["stop_at_transfer"] = True
        fsm.flags["out_sides"] = 2
        sim = Sim(fsm, clock)
        sim.step(tag=P.TAG_TRANSFER_ID, dist=0.10)
        self.assertEqual(fsm.state, S5)
        self.assertEqual(arm.calls, [], "调试入口到中转区后不应执行放A或走动动作")

    def test_without_stop_flag_place_a_still_runs(self):
        clock = Clock()
        arm = RecArm()
        fsm = FSM(now=clock, arm=arm, initial_state=S2, initial_loaded=True)
        fsm.flags["out_sides"] = 2
        sim = Sim(fsm, clock)
        sim.step(tag=P.TAG_TRANSFER_ID, dist=0.10)
        self.assertEqual(fsm.state, S5)
        self.assertIn(("do", "put_down"), arm.calls)


class TestWallPhase(unittest.TestCase):
    def test_lost_threshold_switches_and_resets_counter(self):
        wall = WallDetector()
        for _ in range(2):
            self.assertFalse(wall.update_ratio(0.15).lost)
        wall.set_lost_ratio(P.WALL_LOST_RATIO_2)
        self.assertFalse(wall.update_ratio(0.15).lost,
                         "切换到第二轮阈值后应清掉旧计数，0.15 不满足 <0.13")
        lost = None
        for _ in range(3):
            lost = wall.update_ratio(0.10)
        self.assertTrue(lost.lost)

    def test_wall2_near_threshold_is_lower(self):
        self.assertLess(P.WALL_NEAR_RATIO_2, P.WALL_NEAR_RATIO)
        wall = WallDetector()
        wall.set_near_ratio(P.WALL_NEAR_RATIO_2)
        near = None
        for _ in range(3):
            near = wall.update_ratio(P.WALL_NEAR_RATIO_2 + 0.01)
        self.assertTrue(near.near)


if __name__ == "__main__":
    unittest.main(verbosity=2)
