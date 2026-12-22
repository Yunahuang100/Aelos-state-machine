#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""block_probe.py —— 打印 A/B 物块检测结果（area / cx / cy / offset）

用法：
    python3 -u tools/block_probe.py
"""

import os
import sys

import rospy
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from perception.blocks import BlockDetector  # noqa: E402

bridge = CvBridge()
frame = None


def cb(msg):
    global frame
    try:
        frame = bridge.imgmsg_to_cv2(msg, "bgr8")
    except Exception:
        return


def main():
    rospy.init_node("block_probe", anonymous=True)
    rospy.Subscriber("/usb_cam_chest/image_raw", Image, cb)
    a = BlockDetector("A")
    b = BlockDetector("B")
    print("block_probe —— 把物块放到画面前方（空地板看会不会误检）")
    rate = rospy.Rate(2)
    while not rospy.is_shutdown():
        sa = a.update(frame)
        sb = b.update(frame)
        print("A area=%.3f cx=%.2f cy=%.2f off=%+.2f vis=%s center=%s | "
              "B area=%.3f cx=%.2f cy=%.2f off=%+.2f vis=%s center=%s"
              % (sa.area, sa.cx, sa.cy, sa.offset, sa.visible, sa.centered,
                 sb.area, sb.cx, sb.cy, sb.offset, sb.visible, sb.centered))
        rate.sleep()


if __name__ == "__main__":
    main()
