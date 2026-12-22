# -*- coding: utf-8 -*-
"""物块颜色感知（A=绿 / B=橙）：面积 + 重心 + 偏移 + 连续帧确认。

状态机需要：
    grasp_ok   : A/B 被夹紧（物块挡在胸前 → 颜色面积大，连续 N 帧）
    place_ok   : A 已放下（物块在地面 → 面积小、重心偏下）
    b_offset   : B 相对画面中心的偏移（负=左，正=右）→ A 的小角度对准
    b_centered : |offset| <= B_CENTER_TOL

ROI：
    只看画面下方（y >= BLOCK_ROI_TOP 比例）的部分。
    实测黄墙（H33/S87/V122）与 B 橙块（H29/S69/V113）HSV 几乎重叠，
    HSV 阈值分不开；墙在画面上方、物块在下方，用位置把它们分开。

阈值现场标定：
    tools/hsv_probe.py   → 采 HSV
    tools/block_probe.py → 看 area/cx/cy/offset，定面积阈值
"""

from dataclasses import dataclass


@dataclass
class BlockState:
    name: str = ""
    area: float = 0.0        # 颜色像素占整幅画面的比例（分母始终是整幅）
    cx: float = 0.5          # 重心 x（0 左 ~ 1 右）
    cy: float = 0.5          # 重心 y（0 顶 ~ 1 底）
    offset: float = 0.0      # cx - 0.5（负=偏左，正=偏右）
    centered: bool = False   # |offset| <= B_CENTER_TOL
    visible: bool = False
    stable: bool = False     # 连续 N 帧看到
    hits: int = 0


class BlockDetector:
    def __init__(self, name, hsv_low=None, hsv_high=None,
                 min_area=None, confirm_frames=None, center_tol=None,
                 roi_top=None):
        try:
            from config import params as P
        except Exception:
            P = None
        self.name = name
        if hsv_low is None or hsv_high is None:
            spec = getattr(P, "BLOCK_HSV", {}).get(name) if P else None
            if spec:
                hsv_low, hsv_high = spec[:3], spec[3:]
        self.hsv_low = tuple(hsv_low or (35, 80, 60))
        self.hsv_high = tuple(hsv_high or (85, 255, 255))

        if min_area is None:
            min_area = getattr(P, "BLOCK_MIN_AREA", 0.004)
            if isinstance(min_area, dict):        # 支持按物块分别设面积下限
                min_area = min_area.get(name, 0.004)
        self.min_area = float(min_area)
        if confirm_frames is None:
            confirm_frames = getattr(P, "BLOCK_CONFIRM_FRAMES", 3)
        self.confirm_frames = int(confirm_frames)
        if center_tol is None:
            center_tol = getattr(P, "B_CENTER_TOL", 0.12)
        self.center_tol = float(center_tol)
        if roi_top is None:
            roi_top = getattr(P, "BLOCK_ROI_TOP", 0.0)
        self.roi_top = float(roi_top)
        self._hits = 0

    def update(self, frame=None) -> BlockState:
        if frame is None:
            self._hits = 0
            return BlockState(name=self.name)
        try:
            import cv2
            import numpy as np
        except ImportError:
            return BlockState(name=self.name)

        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array(self.hsv_low), np.array(self.hsv_high))
        h, w = mask.shape[:2]

        # ROI：只看画面下方（墙在画面上方，用它把黄墙误检切掉）
        if self.roi_top > 0.0:
            mask[:int(h * self.roi_top), :] = 0

        n = int(cv2.countNonZero(mask))
        area = n / float(h * w)

        if area < self.min_area:
            self._hits = 0
            return BlockState(name=self.name, area=area)

        ys, xs = np.where(mask > 0)
        cx = float(xs.mean()) / w
        cy = float(ys.mean()) / h
        offset = cx - 0.5
        self._hits += 1
        return BlockState(
            name=self.name, area=area, cx=cx, cy=cy, offset=offset,
            centered=abs(offset) <= self.center_tol,
            visible=True,
            stable=self._hits >= self.confirm_frames,
            hits=self._hits,
        )
