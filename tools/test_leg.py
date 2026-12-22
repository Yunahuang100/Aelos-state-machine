#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_leg.py —— 去程单段闭环测试：直走 →（侧移），用头部相机 full 阈值停。

用法：
    python3 -u tools/test_leg.py                              # 直走→0.45→左移→0.20
    python3 -u tools/test_leg.py 0.45 stop                    # 只直走到 0.45 停
    python3 -u tools/test_leg.py 0.48 Box_move_right 0.15     # 墙2 段
    python3 -u tools/test_leg.py 0.45 Box_move_left 0.20 8    # 侧移最多 8 步

动作（空载）：FastForward1s；侧移：Box_move_left / Box_move_right
相机：头部 /usb_cam_head/image_raw（0.45 / 0.20 是头部标定的阈值）
"""

import sys
import time

import numpy as np
import rospy
import cv2
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from aelos_smart_ros.srv import CMDcontrol

# ---------- 配置 ----------
H_LO, H_HI = 20, 40
S_MIN, V_MIN = 80, 80

FWD_ACTION = "FastForward1s"   # 空载直行 1s
FWD_WAIT = 5
SIDE_WAIT = 4
N_FRAMES = 3
MAX_STEPS = 40
TOPIC = "/usb_cam_head/image_raw"
# ---------------------------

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


def main():
    near = float(sys.argv[1]) if len(sys.argv) > 1 else 0.45
    side = sys.argv[2] if len(sys.argv) > 2 else "Box_move_left"
    lost = float(sys.argv[3]) if len(sys.argv) > 3 else 0.20
    max_side = int(sys.argv[4]) if len(sys.argv) > 4 else MAX_STEPS
    min_side = int(sys.argv[5]) if len(sys.argv) > 5 else 0

    rospy.init_node("test_leg", anonymous=True)
    rospy.Subscriber(TOPIC, Image, cb)
    rospy.wait_for_service("action_receive", timeout=10)
    proxy = rospy.ServiceProxy("action_receive", CMDcontrol)

    print("=" * 60)
    print("阶段1：直走 %s，直到 full > %.2f 连续 %d 帧" % (FWD_ACTION, near, N_FRAMES))
    print("=" * 60)
    time.sleep(2)

    for i in range(MAX_STEPS):
        dt = call(proxy, FWD_ACTION, FWD_WAIT)
        print("  fwd %2d  full=%.3f  dt=%.2f  hist=%s"
              % (i + 1, full, dt, ["%.3f" % v for v in hist]))
        if above(near):
            print("→ full > %.2f，停" % near)
            break
        time.sleep(0.2)

    if side.strip().lower() == "stop":
        print("结束（只直走）")
        return

    hist.clear()
    print("=" * 60)
    print("阶段2：%s，直到 full < %.2f（前 %d 步不判）" % (side, lost, min_side))
    print("=" * 60)
    for i in range(max_side):
        dt = call(proxy, side, SIDE_WAIT)
        print("  side %2d  full=%.3f  dt=%.2f  hist=%s"
              % (i + 1, full, dt, ["%.3f" % v for v in hist]))
        if (i + 1) >= min_side and below(lost):
            print("→ full < %.2f，停" % lost)
            break
        time.sleep(0.2)

    print("结束")


if __name__ == "__main__":
    main()
