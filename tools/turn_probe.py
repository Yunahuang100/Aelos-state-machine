#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测一个自定义转向动作的实际转角和耗时。

只发一个动作，不做闭环，不改配置。用法（机器人上先 source ROS）：
    python3 -u tools/turn_probe.py --action "2boxTurnL1_test_m111_0_单块修正"
    python3 -u tools/turn_probe.py --action "2BoxTurnR111_0_单块修正"

输出：动作前 yaw、动作返回、耗时、动作后 yaw、角度变化，
以及 /tmp/cmd_trace.log 中 START/COMPLETE/ERROR/BADCRC 的增量。
正角度变化表示 mag 增大（此前实测为物理右转），负值表示左转。
"""

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import rospy  # noqa: E402

from arm.ros_arm import RosArm  # noqa: E402
from perception.compass import RosCompass  # noqa: E402


def wait_yaw(compass, after=None, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        sample = compass.latest()
        if sample is not None:
            if after is None or sample.received_at > after:
                return sample
        time.sleep(0.05)
    return None


def trace_counts(path="/tmp/cmd_trace.log"):
    keys = ("START", "COMPLETE", "ERROR", "BADCRC")
    counts = {k: 0 for k in keys}
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                text = line.strip()
                for key in ("START", "COMPLETE", "ERROR"):
                    if text == "CMD:" + key:
                        counts[key] += 1
                if text.startswith("BADCRC"):
                    counts["BADCRC"] += 1
    except OSError:
        return None
    return counts


def main():
    parser = argparse.ArgumentParser(description="单次转向动作角度测试")
    parser.add_argument("--action", required=True, help="要执行的自定义动作名")
    parser.add_argument("--settle", type=float, default=0.8, help="动作后等待秒数")
    args = parser.parse_args()

    rospy.init_node("turn_probe", anonymous=True)
    compass = RosCompass()
    if not compass.start():
        print("磁力计启动失败:", compass.error)
        return 2
    arm = RosArm()

    before = wait_yaw(compass)
    if before is None:
        print("没有有效磁力计数据")
        return 2
    t0 = time.monotonic()
    before_counts = trace_counts()

    print("动作:", args.action)
    print("动作前 yaw: %.1f°" % before.heading)
    t0 = time.monotonic()
    result = arm.do(args.action)
    elapsed = time.monotonic() - t0
    print("动作返回:", result, "耗时: %.2fs" % elapsed)

    time.sleep(args.settle)
    after = wait_yaw(compass, after=before.received_at, timeout=2.5)
    if after is None:
        after = wait_yaw(compass, timeout=1.0)
    if after is None:
        print("动作后没有有效磁力计数据")
        return 2

    delta = (after.heading - before.heading + 180.0) % 360.0 - 180.0
    print("动作后 yaw: %.1f°" % after.heading)
    print("角度变化: %.1f°" % delta)

    after_counts = trace_counts()
    if before_counts is not None and after_counts is not None:
        parts = []
        for key in ("START", "COMPLETE", "ERROR", "BADCRC"):
            parts.append("%s +%d" % (key, after_counts[key] - before_counts[key]))
        print("trace 增量:", ", ".join(parts))
    else:
        print("trace: 无法读取 /tmp/cmd_trace.log")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n已停止。")
