#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_cycle.py —— 去程导航两轮：直走→左移→直走→右移

用法：
    python3 -u tools/test_cycle.py        # 两轮
    python3 -u tools/test_cycle.py 1      # 只跑第一轮（直走→左移）

阈值（抱箱姿势实测 2026-12-22）：
    直走停：full > 0.30 连续 3 帧
    侧移停：full < 0.20 连续 3 帧
"""

import sys
import time

import numpy as np
import rospy
import cv2
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from aelos_smart_ros.srv import CMDcontrol

H_LO, H_HI = 20, 40
S_MIN, V_MIN = 80, 80

NEAR = 0.30
LOSTS = [0.18, 0.13]     # 第 1 轮左移停 <0.18；第 2 轮右移停 <0.13
FWD_ACTION = "BoxForward1s"
FWD_WAIT = 5
SIDE_WAIT = 4
N_FRAMES = 3
MAX_STEPS = 40
TOPIC = "/usb_cam_head/image_raw"

bridge = CvBridge()
full = 0.0
hist = []


def cb(msg):
    global full
    try:
        img = bridge.imgmsg_to_cv2(msg, "bgr8")
    except Exception:
        return
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (H_LO, S_MIN, V_MIN), (H_HI, 255, 255))
    h, w = mask.shape[:2]
    full = cv2.countNonZero(mask) / float(h * w)
    hist.append(full)
    if len(hist) > N_FRAMES:
        hist.pop(0)


def above(th):
    return len(hist) == N_FRAMES and all(v > th for v in hist)


def below(th):
    return len(hist) == N_FRAMES and all(v < th for v in hist)


def call(proxy, name, wait):
    t1 = time.time()
    try:
        proxy(name, int(wait))
    except Exception as e:
        print("    异常：%s" % e)
    return time.time() - t1


def forward_until(proxy, th):
    hist.clear()
    print("-" * 56)
    print("直走 %s，直到 full > %.2f" % (FWD_ACTION, th))
    for i in range(MAX_STEPS):
        dt = call(proxy, FWD_ACTION, FWD_WAIT)
        print("  fwd %2d  full=%.3f  dt=%.2f  hist=%s"
              % (i + 1, full, dt, ["%.3f" % v for v in hist]))
        if above(th):
            print("→ full > %.2f，停" % th)
            return True
        time.sleep(0.2)
    print("! 直走 %d 步仍未到 %.2f" % (MAX_STEPS, th))
    return False


def side_until(proxy, side, th):
    hist.clear()
    print("-" * 56)
    print("%s，直到 full < %.2f" % (side, th))
    for i in range(MAX_STEPS):
        dt = call(proxy, side, SIDE_WAIT)
        print("  side %2d  full=%.3f  dt=%.2f  hist=%s"
              % (i + 1, full, dt, ["%.3f" % v for v in hist]))
        if below(th):
            print("→ full < %.2f，停" % th)
            return True
        time.sleep(0.2)
    print("! 侧移 %d 步仍未到 %.2f" % (MAX_STEPS, th))
    return False


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 2

    rospy.init_node("test_cycle", anonymous=True)
    rospy.Subscriber(TOPIC, Image, cb)
    rospy.wait_for_service("action_receive", timeout=10)
    proxy = rospy.ServiceProxy("action_receive", CMDcontrol)

    sides = ["Box_move_left", "Box_move_right"]
    print("=" * 60)
    print("去程导航 %d 轮   NEAR=%.2f  LOSTS=%s  3 帧确认"
          % (rounds, NEAR, LOSTS))
    print("=" * 60)
    time.sleep(2)

    for r in range(rounds):
        print("\n### 第 %d 轮" % (r + 1))
        if not forward_until(proxy, NEAR):
            return
        lost = LOSTS[r % 2]
        if not side_until(proxy, sides[r % 2], lost):
            return

    print("\n==== 全部完成 ====")


if __name__ == "__main__":
    main()
