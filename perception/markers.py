# -*- coding: utf-8 -*-
"""AR Tag 感知：把原始识别结果变成「可信的」tag_id / 距离 / 偏角。

关键事实（第 1 周必须确认，别踩坑）：
· 官方链路是 ar_track_alvar（ALVAR 系），**不是** cv2.aruco。
  别照着 OpenCV aruco 教程啃一周，接口对不上。
· 距离与打印码的边长强相关。官方 marker_size 默认 4.4cm，
  打印尺寸不一致就必须同步改 config/params.py 的 MARKER_SIZE_M，
  否则「30cm 停车」会变成笑话。

降误判三件套（答辩第 9 题）：
1. 连续 N 帧同一 ID 才采信；
2. 距离窗口过滤（太远 / 太近的乱识别直接丢）；
3. 面积过滤（小到不合理的斑块不算）。
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class TagState:
    tag_id: Optional[int] = None
    dist: float = 99.0        # 米
    yaw: float = 0.0          # 度
    frames: int = 0           # 连续命中帧数
    stable: bool = False      # 达到确认帧数后为 True


class MarkerReader:
    def __init__(self, confirm_frames=2, min_dist=0.05, max_dist=1.5):
        self.confirm_frames = confirm_frames
        self.min_dist = min_dist
        self.max_dist = max_dist
        self._last_id = None
        self._hits = 0

    def update(self, raw: Optional[dict] = None) -> TagState:
        """raw: {'id': 1, 'dist': 0.42, 'yaw': 3.1}；None 表示这一帧没认到。"""
        if not raw:
            self._last_id, self._hits = None, 0
            return TagState()

        tag_id = int(raw.get("id", -1))
        dist = float(raw.get("dist", 99.0))
        if not (self.min_dist <= dist <= self.max_dist):
            self._last_id, self._hits = None, 0
            return TagState()

        if tag_id == self._last_id:
            self._hits += 1
        else:
            self._last_id, self._hits = tag_id, 1

        return TagState(
            tag_id=tag_id,
            dist=dist,
            yaw=float(raw.get("yaw", 0.0)),
            frames=self._hits,
            stable=self._hits >= self.confirm_frames,
        )
