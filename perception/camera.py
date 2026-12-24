# -*- coding: utf-8 -*-
"""真机相机 + AR 码感知：把 ROS 话题转成 LineTracker / MarkerReader 要的格式。

订阅：
    /chest/ar_pose_marker     (ar_track_alvar_msgs/AlvarMarkers)  -> read_tag()
    /usb_cam_chest/image_raw  (sensor_msgs/Image)                 -> read()
    /usb_cam_head/image_raw   (sensor_msgs/Image)                 -> read_head()

话题名现场用
    rostopic list | grep -E "ar_pose|image_raw"
对一遍再改默认值。
"""

import math
import threading
import time

import rospy
from sensor_msgs.msg import Image
from ar_track_alvar_msgs.msg import AlvarMarkers

TAG_TIMEOUT = 0.5          # 超过这么久没有新消息，就当作「没认到」
DIST_MIN, DIST_MAX = 0.05, 2.0


class Camera:
    def __init__(self, image_topic="/usb_cam_chest/image_raw",
                 tag_topic="/chest/ar_pose_marker",
                 head_topic="/usb_cam_head/image_raw"):
        self._lock = threading.Lock()
        self._frame = None
        self._head_frame = None
        self._tag = None           # (monotonic, {"id","dist","yaw"})
        self._bridge = None
        rospy.Subscriber(tag_topic, AlvarMarkers, self._on_tag, queue_size=1)
        rospy.Subscriber(image_topic, Image, self._on_img, queue_size=1)
        rospy.Subscriber(head_topic, Image, self._on_head, queue_size=1)

    # ---------------------------------------------------------------- 图像
    def _on_img(self, msg):
        """用 cv_bridge 解码；装不上 cv_bridge 时 read() 返回 None（循迹会走离线分支）。"""
        if self._bridge is None:
            try:
                from cv_bridge import CvBridge
                self._bridge = CvBridge()
            except Exception:
                return
        try:
            frame = self._bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception:
            return
        with self._lock:
            self._frame = frame

    def read(self):
        with self._lock:
            return self._frame

    def _on_head(self, msg):
        """头部相机回调：黄墙感知用这一帧，不要和胸部相机帧混用。"""
        if self._bridge is None:
            try:
                from cv_bridge import CvBridge
                self._bridge = CvBridge()
            except Exception:
                return
        try:
            frame = self._bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception:
            return
        with self._lock:
            self._head_frame = frame

    def read_head(self):
        with self._lock:
            return self._head_frame

    # ---------------------------------------------------------------- 码
    def _on_tag(self, msg):
        best = None
        for m in msg.markers:
            p = m.pose.pose.position
            if not (DIST_MIN <= p.x <= DIST_MAX):
                continue
            if best is not None and p.x >= best[0]:
                continue
            q = m.pose.pose.orientation
            yaw = math.degrees(math.atan2(
                2.0 * (q.w * q.z + q.x * q.y),
                1.0 - 2.0 * (q.y * q.y + q.z * q.z)))
            best = (p.x, {"id": int(m.id), "dist": float(p.x), "yaw": yaw})
        with self._lock:
            self._tag = (time.monotonic(), best[1]) if best else None

    def read_tag(self):
        with self._lock:
            item = self._tag
        if not item or time.monotonic() - item[0] > TAG_TIMEOUT:
            return None
        return item[1]


if __name__ == "__main__":
    # 单独自检：python3 -m perception.camera  （会打印 3 秒的码和图像尺寸）
    rospy.init_node("camera_selftest", anonymous=True)
    cam = Camera()
    t0 = time.time()
    while time.time() - t0 < 3.0:
        f = cam.read()
        print("tag=%s  frame=%s" % (cam.read_tag(), None if f is None else f.shape))
        time.sleep(0.5)
