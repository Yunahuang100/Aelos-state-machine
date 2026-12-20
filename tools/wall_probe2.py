#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wall_probe2.py —— 黄墙特征采集（头部 / 胸部通用）

用法：
    python3 -u wall_probe2.py                              # 默认头部
    python3 -u wall_probe2.py /usb_cam_chest/image_raw     # 胸部
"""
import sys
import numpy as np
import rospy
import cv2
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

# ---------------- 配置 ----------------
H_LO, H_HI = 20, 40          # 黄色 HSV 范围
S_MIN, V_MIN = 80, 80
ROI_FRAC = 0.5               # 上半幅比例
THRESH = 0.05                # low_run 用的“少黄”阈值
TOPIC = sys.argv[1] if len(sys.argv) > 1 else "/usb_cam_head/image_raw"
# --------------------------------------

bridge = CvBridge()
st = {"full": 0.0, "up": 0.0, "cy": 0.0, "lower": 0.0, "top": 1.0,
      "touch": 0, "low_run": 0, "n": 0, "left": 0.0, "right": 0.0,
      "run": 0}


def cb(msg):
    try:
        img = bridge.imgmsg_to_cv2(msg, "bgr8")
    except Exception:
        return

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (H_LO, S_MIN, V_MIN), (H_HI, 255, 255))
    H, W = mask.shape
    n = int(cv2.countNonZero(mask))
    full = n / float(H * W)

    h_up = int(H * ROI_FRAC)
    up = int(cv2.countNonZero(mask[:h_up, :])) / float(h_up * W)
    left = int(cv2.countNonZero(mask[:, :W // 2])) / float(H * (W // 2))
    right = int(cv2.countNonZero(mask[:, W // 2:])) / float(H * (W - W // 2))

    lower, top, touch, cy = 0.0, 1.0, 0, 0.0
    if n > 0:
        ys, xs = np.where(mask > 0)
        lower = float(ys.max()) / H
        top = float(ys.min()) / H
        cy = float(ys.mean()) / H
        touch = 1 if ys.max() >= H - 3 else 0

    low_run = st["low_run"] + 1 if up < THRESH else 0

    st.update({"full": full, "up": up, "cy": cy, "lower": lower,
               "top": top, "touch": touch, "low_run": low_run,
               "n": n, "left": left, "right": right,
               "run": st["run"] + 1})


def main():
    rospy.init_node("wall_probe2", anonymous=True)
    rospy.Subscriber(TOPIC, Image, cb)
    print("=" * 80)
    print("wall_probe2  topic=%s  ROI=上半%.0f%%  THRESH=%.2f"
          % (TOPIC, ROI_FRAC * 100, THRESH))
    print("full / up / cy / lower / top / touch / low_run / left / right / n")
    print("=" * 80)
    rate = rospy.Rate(2)
    while not rospy.is_shutdown():
        print("full=%.3f up=%.3f cy=%.3f lower=%.3f top=%.3f touch=%d "
              "low_run=%d left=%.3f right=%.3f n=%d"
              % (st["full"], st["up"], st["cy"], st["lower"], st["top"],
                 st["touch"], st["low_run"], st["left"], st["right"], st["n"]))
        rate.sleep()


if __name__ == "__main__":
    main()