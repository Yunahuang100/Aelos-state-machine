#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wall_log.py —— 把黄墙特征逐帧记进 CSV（测阈值偏差用）

用法：
    python3 -u wall_log.py                                # 头部
    python3 -u wall_log.py /usb_cam_chest/image_raw chest.csv
"""
import sys
import time
import csv
import os

import numpy as np
import rospy
import cv2
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

H_LO, H_HI = 20, 40
S_MIN, V_MIN = 80, 80
TOPIC = sys.argv[1] if len(sys.argv) > 1 else "/usb_cam_head/image_raw"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/home/lemon/wall_log.csv"

bridge = CvBridge()
f = None
w = None
t0 = None


def cb(msg):
    global t0
    try:
        img = bridge.imgmsg_to_cv2(msg, "bgr8")
    except Exception:
        return
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (H_LO, S_MIN, V_MIN), (H_HI, 255, 255))
    H, W = mask.shape
    n = int(cv2.countNonZero(mask))
    full = n / float(H * W)
    left = int(cv2.countNonZero(mask[:, :W // 2])) / float(H * (W // 2))
    right = int(cv2.countNonZero(mask[:, W // 2:])) / float(H * (W - W // 2))
    cy = lower = 0.0
    if n > 0:
        ys, _ = np.where(mask > 0)
        cy = float(ys.mean()) / H
        lower = float(ys.max()) / H
    if t0 is None:
        t0 = time.time()
    w.writerow([round(time.time() - t0, 3), round(full, 4),
                round(cy, 4), round(lower, 4), round(left, 4),
                round(right, 4), n])
    f.flush()


def main():
    global f, w
    f = open(OUT, "a", newline="", encoding="utf-8")
    w = csv.writer(f)
    if os.path.getsize(OUT) == 0:
        w.writerow(["t", "full", "cy", "lower", "left", "right", "n"])
    rospy.init_node("wall_log", anonymous=True)
    rospy.Subscriber(TOPIC, Image, cb)
    print("记录到 %s（Ctrl+C 停）" % OUT)
    rospy.spin()


if __name__ == "__main__":
    main()