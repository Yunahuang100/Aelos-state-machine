#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tag_probe.py —— 打印 AR 码读数（id / x / y / yaw）

用法：
    python3 -u tools/tag_probe.py            # 胸部 /chest/ar_pose_marker
    python3 -u tools/tag_probe.py head       # 头部 /head/ar_pose_marker
"""

import sys
import math

import rospy
from ar_track_alvar_msgs.msg import AlvarMarkers

WHICH = sys.argv[1] if len(sys.argv) > 1 else "chest"
TOPIC = "/head/ar_pose_marker" if WHICH == "head" else "/chest/ar_pose_marker"

latest = {}


def cb(msg):
    for m in msg.markers:
        p = m.pose.pose.position
        q = m.pose.pose.orientation
        yaw = math.degrees(math.atan2(
            2.0 * (q.w * q.z + q.x * q.y),
            1.0 - 2.0 * (q.y * q.y + q.z * q.z)))
        latest[int(m.id)] = (rospy.get_time(), p.x, p.y, yaw)


def main():
    rospy.init_node("tag_probe", anonymous=True)
    rospy.Subscriber(TOPIC, AlvarMarkers, cb, queue_size=1)
    print("tag_probe %s  %s" % (WHICH, TOPIC))
    rate = rospy.Rate(2)
    while not rospy.is_shutdown():
        now = rospy.get_time()
        fresh = [(k, v) for k, v in latest.items() if now - v[0] <= 1.0]
        if not fresh:
            print("没有码")
        else:
            for k, (t, x, y, yaw) in sorted(fresh):
                print("id=%-3d  x=%.3f  y=%+.3f  yaw=%+7.1f" % (k, x, y, yaw))
        rate.sleep()


if __name__ == "__main__":
    main()
