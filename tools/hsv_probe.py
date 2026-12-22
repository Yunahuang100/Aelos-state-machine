#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hsv_probe.py —— 采物块 HSV（画面中心区域）

用法：
    python3 -u tools/hsv_probe.py                        # 胸部（默认）
    python3 -u tools/hsv_probe.py /usb_cam_head/image_raw
把物块放在画面中心，每 0.5s 打印中心区域的 HSV。
"""

import sys

import numpy as np
import rospy
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2

TOPIC = sys.argv[1] if len(sys.argv) > 1 else "/usb_cam_chest/image_raw"
bridge = CvBridge()
frame = None


def cb(msg):
    global frame
    try:
        frame = bridge.imgmsg_to_cv2(msg, "bgr8")
    except Exception:
        return


def main():
    rospy.init_node("hsv_probe", anonymous=True)
    rospy.Subscriber(TOPIC, Image, cb)
    print("hsv_probe %s —— 把物块放在画面中心" % TOPIC)
    rate = rospy.Rate(2)
    while not rospy.is_shutdown():
        if frame is None:
            print("no frame")
            rate.sleep()
            continue
        h, w = frame.shape[:2]
        roi = frame[int(h * 0.4):int(h * 0.6), int(w * 0.4):int(w * 0.6)]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        pix = hsv.reshape(-1, 3)
        m = pix[:, 1] > 60          # 只看有颜色的像素
        if m.sum() == 0:
            print("中心没有明显颜色")
            rate.sleep()
            continue
        H, S, V = pix[m, 0], pix[m, 1], pix[m, 2]
        print("H med=%d [%d..%d]  S med=%d [%d..%d]  V med=%d [%d..%d]  n=%d"
              % (np.median(H), H.min(), H.max(),
                 np.median(S), S.min(), S.max(),
                 np.median(V), V.min(), V.max(), m.sum()))
        rate.sleep()


if __name__ == "__main__":
    main()
