# -*- coding: utf-8 -*-
"""我们自己的磁力计读取/处理，不依赖 g1bao / test_mag_* 脚本。

只使用机器人原有 ROS 接口。新机器人当前确认的接口：
    /sensor_info
    aelos_smart_ros.msg.sensor_topic
    字段 mag / mag_x / mag_y / mag_z

读取逻辑放在这里，HeadingHold 只接收 heading；旧机器人如果接口不同，
在 RosCompass 旁边加适配即可，不影响状态机和控制逻辑。

注意：mag 的参考方向、正负号和安装偏置必须机器人实测，不能在这里写死。
"""

from dataclasses import dataclass
import math
import statistics
import threading
import time
from typing import Optional

from config import params as P


def normalize_heading(deg):
    """归一化到 [0, 360)。"""
    return float(deg) % 360.0


def shortest_delta(a, b):
    """a - b 的最短角度差，范围 [-180, 180)。"""
    return (float(a) - float(b) + 180.0) % 360.0 - 180.0


def median_heading(values):
    """对可能跨 0°/360° 的航向做中值滤波。"""
    vals = [normalize_heading(v) for v in values]
    if not vals:
        return None
    anchor = vals[0]
    offsets = [shortest_delta(v, anchor) for v in vals]
    return normalize_heading(anchor + statistics.median(offsets))


@dataclass
class CompassSample:
    heading: float
    mag_x: float = 0.0
    mag_y: float = 0.0
    mag_z: float = 0.0
    received_at: float = 0.0
    valid: bool = True


def sample_from_message(msg, received_at=None):
    """从 sensor_topic 消息取 mag/xyz；字段缺失或越界返回 valid=False。"""
    now = time.monotonic() if received_at is None else float(received_at)
    try:
        raw = float(getattr(msg, "mag"))
        x = float(getattr(msg, "mag_x", 0.0))
        y = float(getattr(msg, "mag_y", 0.0))
        z = float(getattr(msg, "mag_z", 0.0))
    except (AttributeError, TypeError, ValueError):
        return CompassSample(0.0, received_at=now, valid=False)

    if not math.isfinite(raw) or not 0.0 <= raw <= 360.0:
        return CompassSample(0.0, x, y, z, now, valid=False)
    return CompassSample(normalize_heading(raw), x, y, z, now, valid=True)


class RosCompass:
    """订阅原始 /sensor_info 话题的只读磁力计读取器。

    不调用动作、不导入旧测试脚本；调用方负责 rospy.init_node/sleep。
    """

    def __init__(self, topic=None, message_cls=None, stale_timeout=None):
        self.topic = topic or P.MAG_TOPIC
        self.stale_timeout = (P.MAG_STALE_TIMEOUT_S if stale_timeout is None
                              else float(stale_timeout))
        self._message_cls = message_cls
        self._rospy = None
        self._sub = None
        self._latest = None
        self._lock = threading.Lock()
        self.available = False
        self.error = None

    def start(self):
        """订阅话题；没有 ROS 或消息包时返回 False 并保留错误原因。"""
        try:
            import rospy
        except Exception as exc:  # 电脑离线测试没有 rospy
            self.error = "无法导入 rospy: %s" % exc
            return False

        if self._message_cls is None:
            try:
                from aelos_smart_ros.msg import sensor_topic as message_cls
            except Exception as exc:
                self.error = "无法导入 aelos_smart_ros.msg.sensor_topic: %s" % exc
                return False
            self._message_cls = message_cls

        try:
            self._rospy = rospy
            self._sub = rospy.Subscriber(self.topic, self._message_cls,
                                         self._on_message, queue_size=1)
        except Exception as exc:
            self.error = "订阅 %s 失败: %s" % (self.topic, exc)
            return False

        self.available = True
        self.error = None
        return True

    def _on_message(self, msg):
        sample = sample_from_message(msg)
        with self._lock:
            self._latest = sample

    def latest(self, now=None, require_fresh=True):
        """返回最新有效样本；未收到、无效或过期时返回 None。"""
        with self._lock:
            sample = self._latest
        if sample is None or not sample.valid:
            return None
        now = time.monotonic() if now is None else float(now)
        if require_fresh and self.stale_timeout is not None:
            if now - sample.received_at > self.stale_timeout:
                return None
        return sample

    def stop(self):
        if self._sub is not None:
            try:
                self._sub.unregister()
            finally:
                self._sub = None
        self.available = False
