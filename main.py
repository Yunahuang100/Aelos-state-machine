# -*- coding: utf-8 -*-
"""入口。

电脑上（不需要机器人）：
    python main.py --demo      # 跑一遍完整的假任务，看状态怎么走
    python main.py --check     # 转移表自检
    python main.py --table     # 导出报告用的转移表

机器人上（Python 3.9 + ROS Noetic）：
    python3 main.py            # 真机主循环（10Hz）
"""

import argparse
import sys
import time

from config import params as P
from mission.fsm import FSM
from mission.sim import FULL_MISSION, FALL_AND_RESET, GRASP_RETRY_EXHAUST, Clock, Sim


def run_demo():
    clock = Clock()
    fsm = FSM(now=clock)
    sim = Sim(fsm, clock)
    print("=" * 78)
    print("离线演示：不接机器人，用假事件把 S0→S8 走一遍")
    print("=" * 78)
    sim.run(FULL_MISSION)
    print("-" * 78)
    print("最终状态：S%d %s" % (fsm.state, fsm.state_name))
    print("状态跳转：%s" % " -> ".join("S%d" % b for a, b in fsm.transitions() if a != -1))
    print("转移次数：%d（自环也算，用来核对重试有没有失控）" % len(fsm.history))
    return 0

def run_script(script, title):
    clock = Clock()
    fsm = FSM(now=clock)
    sim = Sim(fsm, clock)
    print("=" * 78)
    print(title)
    print("=" * 78)
    sim.run(script)
    print("-" * 78)
    print("最终状态：S%d %s" % (fsm.state, fsm.state_name))
    print("状态跳转：%s" % " -> ".join("S%d" % b for a, b in fsm.transitions() if a != -1))
    return 0
def run_check():
    from tools.check_table import main as check_main

    return check_main()


def run_table():
    from tools import export_state_table

    return export_state_table.main([])


def run_real():
    """真机主循环骨架。

    新方案需要 B 的 perception/wall.py（WALL_NEAR/WALL_LOST）和 C 的四段动作序列。
    缺任何一项时直接拒绝启动，避免拿着未标定的状态机去指挥真机。
    """
    import rospy
    rospy.init_node("aelos_fsm", anonymous=True)

    from arm import DryRunArm
    from arm.grasp import (A_APPROACH_SEQ, B_APPROACH_SEQ, RETURN_PREP_SEQ,
                           RETURN_ROUTE_SEQ)

    try:
        from arm.ros_arm import RosArm as Arm  # 只有机器人上才有这两个 import
        from perception.camera import Camera
    except ImportError:
        print("没有找到 arm.ros_arm / perception.camera：现在跑的是空壳模式。")
        print("真机上按 arm/__init__.py 的说明把 RosArm 和 Camera 补上。")
        Arm, Camera = DryRunArm, None

    from perception.markers import MarkerReader

    missing = []
    try:
        from perception.wall import WallDetector
    except ImportError:
        WallDetector = None
        missing.append("B：perception/wall.py（WALL_NEAR / WALL_LOST）")
    if not A_APPROACH_SEQ:
        missing.append("C：arm/grasp.py 的 A_APPROACH_SEQ（出舱到 A 前）")
    if not B_APPROACH_SEQ:
        missing.append("C：arm/grasp.py 的 B_APPROACH_SEQ（放 A 后转向/靠近 B）")
    if not RETURN_PREP_SEQ or not RETURN_ROUTE_SEQ:
        missing.append("C：arm/grasp.py 的 RETURN_PREP_SEQ / RETURN_ROUTE_SEQ（抓B后后退、返程直行/侧移）")
    if not P.RETURN_ALIGN_CALIBRATED:
        missing.append("B/A：1号码朝西 yaw 目标、容差、转向符号尚未标定（config/params.py）")
    if missing:
        print("新方案真机主循环暂不启动：以下输入/动作尚未提交，")
        print("直接跑会让状态机停在 S1/S2 或按空序列等待，不能当作联调成功。")
        for item in missing:
            print("  - " + item)
        print("请先运行 python main.py --check / --demo；B、C 提交后再接真机。")
        return 2

    arm = Arm()
    fsm = FSM(arm=arm)
    marker = MarkerReader()
    wall = WallDetector()
    cam = Camera() if Camera else None

    print("进入主循环（Ctrl+C 退出）。在营内等起点码 5，确认后启动并出舱抓 A。")
    while True:
        frame = cam.read() if cam else None
        ts = marker.update(cam.read_tag() if cam else None)
        ws = wall.update(frame) if wall else None
        env = fsm_env(ts, ws)
        fsm.tick(env)
        time.sleep(0.1)  # 10Hz；动作本身是阻塞的，不要再额外长 sleep


def fsm_env(tag_state, wall_state=None):
    """把感知读数装成 Env。动作确认（grasp_ok/place_ok/dock_ok）仍需 B/C 接入。"""
    from mission.state_defs import Env, return_heading_error, return_heading_ok

    env = Env(
        tag=tag_state.tag_id if tag_state.stable else None,
        dist=tag_state.dist,
        yaw=tag_state.yaw,
        # B 的 WallDetector 约定返回 .near / .lost 两个布尔量。
        wall_near=bool(getattr(wall_state, "near", False)),
        wall_lost=bool(getattr(wall_state, "lost", False)),
        # TODO（真机必须接，缺一项就少一条安全/任务分支）：
        #   fall=摔倒检测（IMU / 舵机负载）
        #   estop=急停按钮 / 堵转
        #   bat=电量
        #   grasp_ok=B 的 A/B HSV 连续双帧确认
        #   place_ok=B 的 A 落点确认
        #   dock_ok=充电信号 / GPIO 读桩
        # 这些值当前没有真实来源，不能填假数据；所以真机主循环还缺 B/C 两段实现。
    )
    err = return_heading_error(env)
    env.heading_error = 0.0 if err is None else err
    env.heading_ok = return_heading_ok(env)
    return env


def main(argv=None):
    parser = argparse.ArgumentParser(description="Aelos-S 月面物资转运状态机")
    parser.add_argument("--demo", action="store_true", help="离线跑一遍假任务")
    parser.add_argument("--check", action="store_true", help="转移表自检")
    parser.add_argument("--table", action="store_true", help="导出状态转移表")
    parser.add_argument("--fall", action="store_true", help="离线演示：摔倒进 S9")
    parser.add_argument("--fail", action="store_true", help="离线演示：抓取重试到顶进 S9")
    args = parser.parse_args(argv)

    if args.demo:
        return run_demo()
    if args.fall:
        return run_script(FALL_AND_RESET, "离线演示：摔倒 -> S9 -> 人工复位")
    if args.fail:
        return run_script(GRASP_RETRY_EXHAUST, "离线演示：抓取失败 -> retry 到顶 -> S9")
    if args.check:
        return run_check()
    if args.table:
        return run_table()
    return run_real()


if __name__ == "__main__":
    sys.exit(main())
