#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""replay_wall_log.py —— 用录好的 wall_log.csv 离线复算阈值触发。

用法：
    python3 tools/replay_wall_log.py wall_log.csv
    python3 tools/replay_wall_log.py wall_log.csv 0.30 0.18
    python3 tools/replay_wall_log.py wall_log.csv 0.30 0.13

CSV 需要至少有 t 和 full 两列（wall_log.py / wall_log2 的格式）：
    t,full,up,cy,lower,top,touch,left,right
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from perception.wall import WallDetector


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1

    path = sys.argv[1]
    near = float(sys.argv[2]) if len(sys.argv) > 2 else 0.30
    lost = float(sys.argv[3]) if len(sys.argv) > 3 else 0.18

    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    det = WallDetector(near_ratio=near, lost_ratio=lost, confirm_frames=3)

    print("file=%s n=%d near=%.2f lost=%.2f confirm=3" % (path, len(rows), near, lost))
    prev_near = prev_lost = False
    for i, r in enumerate(rows):
        full = float(r["full"])
        t = float(r["t"]) if "t" in r else float(i)
        st = det.update_ratio(full)
        if st.near and not prev_near:
            print("  [%4d] t=%7.2fs full=%.3f  -> NEAR" % (i, t, full))
        if prev_near and not st.near:
            print("  [%4d] t=%7.2fs full=%.3f  -> near 释放" % (i, t, full))
        if st.lost and not prev_lost:
            print("  [%4d] t=%7.2fs full=%.3f  -> LOST" % (i, t, full))
        if prev_lost and not st.lost:
            print("  [%4d] t=%7.2fs full=%.3f  -> lost 释放" % (i, t, full))
        prev_near, prev_lost = st.near, st.lost

    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
