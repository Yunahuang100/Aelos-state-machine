#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analyze_wall2.py —— 黄墙 CSV 分段统计（按时间断点自动分段）

用法：
    python3 analyze_wall2.py
    python3 analyze_wall2.py /home/lemon/wall_log.csv
    python3 analyze_wall2.py wall_log.csv 0.45 0.40 0.20 0.15
"""
import sys
import csv
import statistics

PATH = sys.argv[1] if len(sys.argv) > 1 else "/home/lemon/wall_log.csv"
THS = [float(x) for x in sys.argv[2:]] or [0.45, 0.40, 0.20, 0.15]
GAP_S = 2.0

rows = list(csv.DictReader(open(PATH)))
if not rows:
    raise SystemExit("空文件: %s" % PATH)

# 按时间断点分段（t 变小或间隔 > GAP_S 就当新的一段）
segs = []
cur = []
last_t = None
for r in rows:
    t = float(r["t"])
    if last_t is not None and (t - last_t > GAP_S or t < last_t):
        segs.append(cur)
        cur = []
    cur.append(r)
    last_t = t
if cur:
    segs.append(cur)

for si, seg in enumerate(segs, 1):
    f = [float(r["full"]) for r in seg]
    t = [float(r["t"]) for r in seg]
    dur = t[-1] - t[0] if len(t) > 1 else 0.0
    print("=" * 56)
    print("段 %d  n=%d  时长=%.1fs  fps=%.1f"
          % (si, len(f), dur, len(f) / dur if dur > 0 else 0))
    print("full: min=%.3f max=%.3f mean=%.3f std=%.4f"
          % (min(f), max(f), statistics.mean(f), statistics.pstdev(f)))
    for th in THS:
        xs = [i for i in range(1, len(f))
              if (f[i] - th) * (f[i - 1] - th) <= 0]
        print("  阈值 %.2f 穿越 %d 次" % (th, len(xs)))