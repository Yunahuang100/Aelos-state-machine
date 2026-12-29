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
from bridge.host_link import HostLink
from bridge.telemetry import build_snapshot
from mission.fsm import FSM
from mission.heading import HeadingHold
from mission.pose import PoseEstimator
from mission.sim import FULL_MISSION, FALL_AND_RESET, GRASP_RETRY_EXHAUST, Clock, Sim
from mission.state_defs import S1, S2, S3, S5, S9
from perception.compass import RosCompass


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


def _wait_compass(compass, after=None, timeout=2.0):
    """等待一条有效磁力计样本；after 用于只接受动作后的新帧。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        sample = compass.latest()
        if sample is not None and (after is None or sample.received_at > after):
            return sample
        time.sleep(0.03)
    return None


def _correct_heading(arm, compass, hold):
    """纠偏到 hold 的目标内；返回 True 表示达到次数上限仍未回正。

    这是主循环里的低层航向保持，不改变 FSM 状态，也不消耗 S2 的前进 retry。
    """
    sample = _wait_compass(compass, timeout=1.0)
    if sample is None:
        return False
    direction = hold.update(sample.heading)
    while direction is not None:
        action = "box_turn_left_small" if direction == "left" else "box_turn_right_small"
        previous = sample.received_at
        print("  [航向] 当前 %.1f° / 目标 %.1f°，执行 %s" %
              (sample.heading, hold.target, action), flush=True)
        arm.do(action)
        # 转向动作只有零点几秒，磁力计 2.5Hz；等动作停稳后再取新样本，
        # 否则会把动作过程中的旧航向当成结果，造成来回过冲。
        time.sleep(0.5)
        settled_at = time.monotonic()
        sample = _wait_compass(compass, after=settled_at, timeout=1.5)
        if sample is None:
            print("  [航向] 动作后没有新磁力计样本，停止本次纠偏", flush=True)
            return False
        direction = hold.update(sample.heading)
        if hold.failed:
            print("  [航向] 连续修正达到上限，仍未回到目标", flush=True)
            return True
    if hold.failed:
        return True
    return False


def run_real(after_a=False, to_transfer=False, heading_hold=False, host_link=False,
             host_port=8765, telemetry_log=None):
    """真机主循环骨架。

    after_a=True 是分段调试入口：假定机器人已经抓住 A，直接从 S2 去程导航开始，
    只检查到中转区的必需项（B 的墙感知、相机和 A 码读取），到 S5 后不执行放 A，
    交给人工接管。正常任务仍从 S0 启动，缺项保护保持原样。

    to_transfer=True 是抓 A 到中转区的分段入口：从 S1 开始执行 A 靠近/抓取，
    抓完由人工按 Enter 确认夹紧后进入 S2，到 S5 停止；不执行放 A，也不进入返程。
    heading_hold=True 或环境变量 AELOS_HEADING_HOLD=1 启用磁力计航向保持；
    该开关独立于 AELOS_ACTION_PROFILE，默认关闭。
    host_link=True 时开放 TCP 状态服务；telemetry_log 可独立写 JSONL 供回放。
    """
    import rospy
    rospy.init_node("aelos_fsm", anonymous=True)

    from arm import DryRunArm
    from arm.grasp import (A_APPROACH_SEQ, B_APPROACH_SEQ, GRASP_SEQ,
                           RETURN_PREP_SEQ, RETURN_ROUTE_SEQ)

    real_arm = True
    try:
        from arm.ros_arm import RosArm as Arm  # 只有机器人上才有
    except ImportError:
        real_arm = False
        print("没有找到 arm.ros_arm：现在跑的是空壳模式，语音播报不会生效。")
        Arm = DryRunArm
    try:
        from perception.camera import Camera
    except ImportError:
        Camera = None  # 摄像头模块未接时仅失去视觉，不影响动作与语音

    from perception.markers import MarkerReader

    missing = []
    try:
        from perception.wall import WallDetector
    except ImportError:
        WallDetector = None
        missing.append("B：perception/wall.py（WALL_NEAR / WALL_LOST）")

    debug_outbound = after_a or to_transfer
    if debug_outbound:
        # 分段调试：跳过返程，只检查去程导航必需的感知和真机动作层。
        if Camera is None or not hasattr(Camera, "read_head"):
            missing.append("B：perception/camera.py 缺少头部相机读取 read_head()")
        if WallDetector is None or not hasattr(WallDetector, "set_lost_ratio"):
            missing.append("B：perception/wall.py 缺少按侧移阶段切换 WALL_LOST 阈值的接口")
        if not real_arm:
            missing.append("真机动作层：arm/ros_arm.py 未加载，不能执行真实行走")
        if to_transfer and not A_APPROACH_SEQ:
            missing.append("C：arm/grasp.py 的 A_APPROACH_SEQ（出舱到 A 前）")
        if to_transfer and not GRASP_SEQ:
            missing.append("C：arm/grasp.py 的 GRASP_SEQ（抓 A 动作）")
    else:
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
        if debug_outbound:
            print("本次是去程分段调试；先补 B 的感知/相机和真机动作层。")
        else:
            print("请先运行 python main.py --check / --demo；B、C 提交后再接真机。")
        return 2

    arm = Arm()
    if after_a:
        # 假定已经抓到 A：跳过 S0/S1，直接进入 S2；到达 S5 后由本脚本人工接管。
        fsm = FSM(arm=arm, initial_state=S2, initial_loaded=True)
        fsm.flags["stop_at_transfer"] = True
    elif to_transfer:
        # 从 S1 开始：执行一次 A 靠近/抓取，抓完由人工确认后再继续去程。
        fsm = FSM(arm=arm, initial_state=S1, initial_loaded=False)
        fsm.flags["stop_at_transfer"] = True
    else:
        fsm = FSM(arm=arm)
    marker = MarkerReader()
    wall = WallDetector()
    cam = Camera() if Camera else None

    if after_a:
        print("调试模式：假定已经抓取 A，从 S2 去程导航开始；机器人应在起点、朝东、A 已夹紧。")
        print("到 1 号码进入停距后状态会进 S5，但不执行放 A，立刻停下等人工接管。")
        if sys.stdin.isatty():
            input("确认 A 已夹紧、机器人位置安全后按 Enter 开始...")
        else:
            print("非交互终端，2 秒后自动开始。")
            time.sleep(2.0)
    elif to_transfer:
        print("调试模式：从 S1 抓 A 开始，抓完人工确认后走到中转区；到 S5 不执行放 A，也不返程。")
        print("机器人应在起点、朝东、A 在抓取位置前，周围安全。")
        if not sys.stdin.isatty():
            print("--to-transfer 需要交互终端，用来人工确认 A 是否夹紧；请在终端里运行。")
            return 2
        input("确认机器人位置安全后按 Enter 开始 A 靠近/抓取...")
    else:
        print("进入主循环（Ctrl+C 退出）。在营内等起点码 5，确认后启动并出舱抓 A。")

    pose = PoseEstimator()
    link = None
    if host_link or telemetry_log:
        try:
            link = HostLink(port=host_port, serve=bool(host_link),
                            log_path=telemetry_log)
        except OSError as exc:
            print("[上位机] 状态服务启动失败：%s" % exc)
            return 2

    heading_compass = None
    heading_controller = None
    heading_enabled = (bool(heading_hold)
                       or bool(getattr(P, "HEADING_HOLD_ENABLED", False)))
    if heading_enabled:
        heading_compass = RosCompass()
        if heading_compass.start():
            print("[航向] 磁力计接口已启动，进入 S2 时锁定朝东目标", flush=True)
        else:
            print("[航向] 磁力计不可用：%s" % heading_compass.error, flush=True)
            heading_compass = None

    paused = False
    host_estop = False
    last_row = None
    last_env = None
    to_transfer_confirmed = False
    seq = 0
    last_status = 0.0

    try:
        while True:
            if link is not None:
                for item in link.poll_commands():
                    cmd = item.get("cmd")
                    if cmd == "pause":
                        paused = True
                    elif cmd == "resume":
                        paused = False
                    elif cmd == "estop":
                        host_estop = True
                        paused = False

            ts = marker.update(cam.read_tag() if cam else None)
            # 抱箱姿势下墙阈值按阶段切换：
            #   out_sides=0：墙1前 near 0.30 / 第1次侧移 lost 0.18；
            #   out_sides>=1：墙2前 near 0.20（临时）/ 第2次侧移 lost 0.13。
            out_sides = fsm.flags.get("out_sides", 0)
            if getattr(P, "WALL_NEAR_RATIO_2", None) is not None:
                world_near = P.WALL_NEAR_RATIO_2 if out_sides >= 1 else P.WALL_NEAR_RATIO
                wall.set_near_ratio(world_near)
            if getattr(P, "WALL_LOST_RATIO_2", None) is not None:
                lost_ratio = P.WALL_LOST_RATIO_2 if out_sides >= 1 else P.WALL_LOST_RATIO
                wall.set_lost_ratio(lost_ratio)
            ws = wall.update(cam.read_head() if cam else None)
            env = fsm_env(ts, ws)
            if host_estop:
                env.estop = True
            if to_transfer and to_transfer_confirmed and fsm.state == S1 and not fsm.loaded:
                # 调试用人工确认；仅在 S1 且尚未载样时生效，进入 S2 后自动失效。
                env.grasp_ok = True

            # 新机器人：进入 S2 时把当前磁航向记作“朝东目标”，之后在 S2/S3
            # 每次前进前闭环纠偏。纠偏不调用 fsm.tick，因此不消耗 S2 的 retry。
            if heading_compass is not None and fsm.state == S2 and heading_controller is None:
                sample = _wait_compass(heading_compass, timeout=2.0)
                if sample is not None:
                    heading_controller = HeadingHold(
                        target=sample.heading,
                        left_increases_yaw=P.TURN_LEFT_INCREASES_YAW,
                    )
                    print("[航向] 目标 yaw=%.1f°（进入 S2 时锁定）" %
                          heading_controller.target, flush=True)
            if (heading_compass is not None and heading_controller is not None
                    and fsm.state in (S2, S3) and not paused and not host_estop):
                if _correct_heading(arm, heading_compass, heading_controller):
                    print("[航向] 纠偏失败，转安全停机", flush=True)
                    env.estop = True

            if not paused:
                row = fsm.tick(env)
                if row is not None:
                    last_row = row
                    pose.update(row, fsm)
                last_env = env
                if (to_transfer and not to_transfer_confirmed and row is not None
                        and row.action == "begin_grasp_a"):
                    print("\nS1 的 A 靠近/抓取动作已执行。")
                    answer = input("确认 A 已夹紧后按 Enter 继续；未夹紧输入 n 回车，下次重试...").strip().lower()
                    if answer != "n":
                        to_transfer_confirmed = True
                    else:
                        print("未确认夹紧：下一轮重试 GRASP_SEQ（最多 3 次）。")

            if link is not None:
                snap_env = env if not paused or last_env is None else last_env
                seq += 1
                link.publish(build_snapshot(
                    fsm, snap_env, ts, ws, wall, pose.snapshot(),
                    mode=("after-a" if after_a else
                          ("to-transfer" if to_transfer else "mission")),
                    paused=paused, last_row=last_row, seq=seq,
                ))

            if debug_outbound:
                now = time.monotonic()
                if now - last_status >= 1.0:
                    print("  [去程] S%d wall=%.3f near=%s lost=%s tag=%s dist=%.2f" % (
                        fsm.state,
                        float(getattr(ws, "ratio", 0.0)),
                        bool(getattr(ws, "near", False)),
                        bool(getattr(ws, "lost", False)),
                        ts.tag_id if ts.stable else None,
                        ts.dist,
                    ))
                    last_status = now

            if debug_outbound and fsm.state in (S5, S9):
                if link is not None:
                    time.sleep(0.3)  # 给状态服务一点时间发最后一条快照
                print("-" * 60)
                if fsm.state == S5:
                    print("已到中转区（1号码停距内），未执行放 A，等待人工接管。")
                    return 0
                print("去程调试进入安全停机 S9，请检查日志后人工接管。")
                return 2
            time.sleep(0.1)  # 10Hz；动作本身是阻塞的，不要再额外长 sleep
    except KeyboardInterrupt:
        print("\n已停止主循环。")
        return 0
    finally:
        if heading_compass is not None:
            heading_compass.stop()
        if link is not None:
            link.close()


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
    parser.add_argument("--after-a", action="store_true",
                        help="真机分段调试：假定已抓 A，从 S2 去程导航到中转区后人工接管")
    parser.add_argument("--to-transfer", action="store_true",
                        help="真机分段调试：从 S1 抓 A，人工确认夹紧后走到中转区 S5 停止")
    parser.add_argument("--host-link", action="store_true",
                        help="开放 TCP 状态服务给 PC 上位机（默认端口 8765）")
    parser.add_argument("--heading-hold", action="store_true",
                        help="启用磁力计航向保持（独立开关；默认关闭，也可用 AELOS_HEADING_HOLD=1）")
    parser.add_argument("--host-port", type=int, default=8765,
                        help="上位机状态服务端口（默认 8765）")
    parser.add_argument("--telemetry-log", default=None,
                        help="把状态快照写成 JSONL 文件，供上位机回放")
    args = parser.parse_args(argv)
    if args.after_a and args.to_transfer:
        parser.error("--after-a 和 --to-transfer 只能选一个")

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
    return run_real(after_a=args.after_a, to_transfer=args.to_transfer,
                    heading_hold=args.heading_hold,
                    host_link=args.host_link, host_port=args.host_port,
                    telemetry_log=args.telemetry_log)


if __name__ == "__main__":
    sys.exit(main())
