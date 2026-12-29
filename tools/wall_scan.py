#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交互式墙数据采集：读头部相机，按 Enter 执行一次动作，再采集下一帧。

只用于现场标定；不会自动连续走，也不会改 config。
用法（机器人上，先 source ROS 和机器人工作空间）：

    python3 -u tools/wall_scan.py \
        --action "2BoxForward1s11_0_单块修正" \
        --near 0.30 --lost 0.18

到墙前按 Enter 一步步前进；每次都会打印：
    full / up / cy / lower / n / near / lost / wall.ratio
到达侧移点后 Ctrl+C 退出；测侧移时可换成：
    --action "2BoxLeft11_0_单块修正"
    --action "2BoxRight11_0_单块修正"
"""

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import rospy  # noqa: E402

from arm.ros_arm import RosArm  # noqa: E402
from config import params as P  # noqa: E402
from perception.camera import Camera  # noqa: E402
from perception.wall import WallDetector  # noqa: E402


def features(frame):
    """返回头部画面上的原始黄色区域特征。"""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array((20, 80, 80)), np.array((40, 255, 255)))
    h, w = mask.shape[:2]
    n = int(cv2.countNonZero(mask))
    full = n / float(h * w)
    h_up = int(h * 0.5)
    up = int(cv2.countNonZero(mask[:h_up, :])) / float(h_up * w)
    cy = 0.0
    lower = 0.0
    if n > 0:
        ys, _ = np.where(mask > 0)
        cy = float(ys.mean()) / h
        lower = float(ys.max()) / h
    return dict(full=full, up=up, cy=cy, lower=lower, n=n)


def main():
    parser = argparse.ArgumentParser(description="交互式黄墙数据采集")
    parser.add_argument("--action", default="2BoxForward1s11_0_单块修正",
                        help="每按一次 Enter 执行的动作名")
    parser.add_argument("--near", type=float, default=None,
                        help="临时 WALL_NEAR 阈值；不填用 config")
    parser.add_argument("--lost", type=float, default=None,
                        help="临时 WALL_LOST 阈值；不填用 config")
    parser.add_argument("--frames", type=int, default=None,
                        help="临时连续确认帧数；不填用 config")
    args = parser.parse_args()

    rospy.init_node("wall_scan", anonymous=True)
    cam = Camera()
    wall = WallDetector(near_ratio=args.near, lost_ratio=args.lost,
                        confirm_frames=args.frames)
    arm = RosArm()

    print("动作: %s" % args.action)
    print("near=%.3f lost=%.3f frames=%d" %
          (wall.near_ratio, wall.lost_ratio, wall.confirm_frames))
    print("每按 Enter 执行一次动作；输入 q 回车退出。", flush=True)

    while not rospy.is_shutdown():
        frame = cam.read_head()
        if frame is None:
            print("没有头部相机画面，等待...", flush=True)
            time.sleep(0.2)
            continue
        f = features(frame)
        ws = wall.update(frame)
        print("full=%.3f up=%.3f cy=%.3f lower=%.3f n=%d | wall.ratio=%.3f "
              "near=%s lost=%s" %
              (f["full"], f["up"], f["cy"], f["lower"], f["n"],
               ws.ratio, ws.near, ws.lost), flush=True)

        answer = input("Enter=前进一次, q=退出: ").strip().lower()
        if answer == "q":
            break
        print("执行:", args.action, flush=True)
        started = time.monotonic()
        result = arm.do(args.action)
        print("动作返回:", result, "耗时: %.2fs" %
              (time.monotonic() - started), flush=True)
        time.sleep(0.5)

    print("结束。", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已停止。", flush=True)
