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
    """真机主循环骨架。把 TODO 换成你们实测出来的东西。"""
    import rospy
    rospy.init_node("aelos_fsm", anonymous=True)

    from arm import DryRunArm

    try:
        from arm.ros_arm import RosArm as Arm  # 只有机器人上才有这两个 import
        from perception.camera import Camera
    except ImportError:
        print("没有找到 arm.ros_arm / perception.camera：现在跑的是空壳模式。")
        print("真机上按 arm/__init__.py 的说明把 RosArm 和 Camera 补上。")
        Arm, Camera = DryRunArm, None

    from perception.line import LineTracker
    from perception.markers import MarkerReader

    arm = Arm()
    fsm = FSM(arm=arm)
    line = LineTracker()
    marker = MarkerReader()
    cam = Camera() if Camera else None

    print("进入主循环（Ctrl+C 退出）。上电后等待 ID0 即可自主启动。")
    while True:
        frame = cam.read() if cam else None
        ls = line.update(frame)
        ts = marker.update(cam.read_tag() if cam else None)

        env = fsm_env(ls, ts)
        fsm.tick(env)
        time.sleep(0.1)  # 10Hz；动作本身是阻塞的，不要再额外长 sleep


def fsm_env(line_state, tag_state):
    from mission.state_defs import Env

    return Env(
        line_ok=line_state.ok,
        line_age=line_state.age,
        tag=tag_state.tag_id if tag_state.stable else None,
        dist=tag_state.dist,
        yaw=tag_state.yaw,
        # TODO（真机必须接，缺一项就少一条安全/任务分支）：
        #   fall=摔倒检测（IMU / 舵机负载）
        #   estop=急停按钮 / 堵转
        #   bat=电量
        #   obstacle=超声或视觉避障
        # 不接的话 S9 只能靠超时和丢线触发，摔倒/障碍分支等于不存在。
    )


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
