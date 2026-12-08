# -*- coding: utf-8 -*-
"""循迹感知：只输出「线在哪、偏多少、多久没看到线」。

队员 B 的主战场。接口先定死，实现可以慢慢换 —— 状态机只认 LineState。
验收标准（B 的第一周）：拿一段录像跑，能打印 左/中/右 + 画出偏移量的框。

实现建议：
1. HSV 阈值现场采（hsvSelectTools.py），存成 config 里的三元组；
2. 取图像下半部 ROI，按列求和找黑线重心 → offset = (重心列 - 画面中心) / 半宽；
3. 有效像素少于阈值 → ok=False，由上层累加 line_age。
"""

import time
from dataclasses import dataclass
from typing import Optional


@dataclass
class LineState:
    ok: bool = True
    offset: float = 0.0   # -1（线在左）~ +1（线在右）
    age: float = 0.0      # 距上一次见到线的秒数


class LineTracker:
    """把一帧图像变成 LineState。没有 cv2 时退化为「永远看到线」，方便离线跑通。"""

    def __init__(self, hsv_low=None, hsv_high=None, roi_ratio=0.5, min_pixels=200):
        self.hsv_low = hsv_low or (0, 0, 0)
        self.hsv_high = hsv_high or (180, 255, 80)
        self.roi_ratio = roi_ratio
        self.min_pixels = min_pixels
        self._last_seen = None

    def update(self, frame=None, now: Optional[float] = None) -> LineState:
        now = time.monotonic() if now is None else now

        if frame is None:
            # 没有相机帧就是「看不到线」，不能默认 ok=True：那会让 S1 直接跳过出坞，
            # 也会让 S2/S6 的丢线分支永远不触发。line_age 仍按上次见到线的时间累计。
            return LineState(ok=False, offset=0.0, age=self._age(now))

        try:
            import cv2
            import numpy as np
        except ImportError:
            # 电脑上没装 cv2：退化成「一直看得到线」，只用于离线跑通流程
            return LineState(ok=True, offset=0.0, age=0.0)

        h, w = frame.shape[:2]
        roi = frame[int(h * (1 - self.roi_ratio)):, :]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array(self.hsv_low), np.array(self.hsv_high))

        if int(mask.sum()) // 255 < self.min_pixels:
            return LineState(ok=False, offset=0.0, age=self._age(now))

        self._last_seen = now
        cols = np.arange(w)
        weights = mask.sum(axis=0)
        center = float((cols * weights).sum() / max(weights.sum(), 1))
        offset = (center - w / 2.0) / (w / 2.0)
        return LineState(ok=True, offset=offset, age=0.0)

    def _age(self, now: float) -> float:
        """距上一次真正看到线的秒数；从没见过线返回 0，由 S1 的 t 超时兜底。"""
        if self._last_seen is None:
            return 0.0
        return max(0.0, now - self._last_seen)
