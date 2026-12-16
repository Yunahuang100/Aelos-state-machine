#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tag_calib.py —— 在固定距离采样 AR 码读数，输出统计并追加 CSV

用法：
    python3 tag_calib.py 40          # 卷尺实测 40cm，采 10 秒
    python3 tag_calib.py 60 15       # 60cm，采 15 秒
输出：tag_calib.csv（同目录，追加）
"""
import sys
import time
import math
import csv
import os
import statistics

import rospy
from ar_track_alvar_msgs.msg import AlvarMarkers

CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tag_calib.csv")


def yaw_from_q(q):
    return math.degrees(math.atan2(
        2.0 * (q.w * q.z + q.x * q.y),
        1.0 - 2.0 * (q.y * q.y + q.z * q.z)))


def main():
    true_cm = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0
    duration = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0

    samples = {}

    def cb(msg):
        for m in msg.markers:
            p = m.pose.pose.position
            q = m.pose.pose.orientation
            samples.setdefault(m.id, []).append((p.x, p.y, yaw_from_q(q)))

    rospy.init_node("tag_calib", anonymous=True)
    rospy.Subscriber("/chest/ar_pose_marker", AlvarMarkers, cb)

    print("采样 %.0f 秒 ｜ 卷尺距离 %.0f cm ｜ Ctrl+C 可提前结束" % (duration, true_cm))
    t0 = time.time()
    while time.time() - t0 < duration:
        time.sleep(0.1)

    if not samples:
        print("没有采到任何码 —— 检查：码是否在画面里 / 灯够不够 / 节点在不在")
        return

    new_file = not os.path.exists(CSV_FILE)
    f = open(CSV_FILE, "a", newline="", encoding="utf-8")
    w = csv.writer(f)
    if new_file:
        w.writerow(["true_cm", "id", "n", "x_mean", "x_std",
                    "y_mean", "y_std", "yaw_mean", "yaw_std", "time"])

    for mid, rows in sorted(samples.items()):
        xs = [r[0] for r in rows]
        ys = [r[1] for r in rows]
        yaws = [r[2] for r in rows]
        n = len(rows)
        row = [true_cm, mid, n,
               round(statistics.mean(xs), 4), round(statistics.pstdev(xs), 4),
               round(statistics.mean(ys), 4), round(statistics.pstdev(ys), 4),
               round(statistics.mean(yaws), 2), round(statistics.pstdev(yaws), 2),
               time.strftime("%Y-%m-%d %H:%M:%S")]
        w.writerow(row)
        print("id=%-3d n=%-4d  x=%.3f±%.3f m  y=%+.3f±%.3f m  yaw=%+.1f±%.1f°"
              % (mid, n, statistics.mean(xs), statistics.pstdev(xs),
                 statistics.mean(ys), statistics.pstdev(ys),
                 statistics.mean(yaws), statistics.pstdev(yaws)))
    f.close()
    print("已追加到 %s" % CSV_FILE)
    print("记住核对：x_mean 与卷尺值差多少 → 决定 MARKER_SIZE_M")


if __name__ == "__main__":
    main()