# -*- coding: utf-8 -*-
"""上位机离线开发用的模拟状态序列。

不是真机数据：用状态和估算位置拼出一条 S2→S3→S2→S5 的演示轨迹，
用于开发浏览器看板。界面和日志会明确标注 Mock。
"""

from copy import deepcopy

STATE_NAMES = [
    "待机/充电", "出坞/抓A", "去程导航", "侧移过弯", "抓取样本",
    "中转放置", "返航导航", "充电对接", "任务结束", "安全停机",
]


def _snapshot(t, state, out_sides, x, y, ratio, near, lost,
              tag=None, last=None, recent=None, thresholds=None):
    near_thr, lost_thr = thresholds or (0.30, 0.18)
    last_transition = None
    if last:
        src, nxt, event, action, note = last
        last_transition = {
            "t": 0.5, "from": src, "to": nxt, "event": event,
            "action": action, "note": note,
        }
    return {
        "protocol": 1,
        "ts": t,
        "seq": 0,
        "mode": "after-a",
        "paused": False,
        "state": state,
        "state_name": STATE_NAMES[state],
        "loaded": True,
        "out_sides": out_sides,
        "retry": 0,
        "t_state": 0.5,
        "wall": {
            "ratio": ratio,
            "near": near,
            "lost": lost,
            "near_threshold": near_thr,
            "lost_threshold": lost_thr,
            "roi_top": None,
        },
        "tag": tag or {"id": None, "dist": 99.0, "yaw": 0.0, "stable": False},
        "pose": {"x": x, "y": y, "heading": 0.0,
                 "estimated": True, "source": "state+step"},
        "last_event": last_transition["event"] if last_transition else None,
        "last_action": last_transition["action"] if last_transition else None,
        "last_transition": last_transition,
        "recent": deepcopy(recent or []),
    }


def mock_sequence(t0=0.0):
    """返回 Mock 快照列表；t0 是时间戳基准。"""
    snaps = []
    recent = []
    t = float(t0)

    def add(dt, state, out_sides, x, y, ratio, near, lost,
            tag=None, last=None, thresholds=None):
        nonlocal t
        t += dt
        if last:
            recent.append(_snapshot(t, state, out_sides, x, y, ratio, near,
                                    lost, tag=tag, last=last,
                                    thresholds=thresholds)["last_transition"])
            recent[:] = recent[-8:]
        snaps.append(_snapshot(t, state, out_sides, x, y, ratio, near, lost,
                               tag=tag, last=last, recent=recent,
                               thresholds=thresholds))

    # S2 直行到墙1
    add(0.0, 2, 0, 0.0, 60.0, 0.15, False, False)
    for i in range(1, 5):
        add(0.5, 2, 0, 3.2 * i, 60.0, 0.15 + 0.045 * i, False, False)
    # S2→S3 墙1
    add(0.5, 3, 0, 15.0, 60.0, 0.33, True, False,
        last=(2, 3, "WALL_NEAR", "begin_side_out", "前方黄墙进入近距"))
    for i in range(1, 4):
        add(0.5, 3, 0, 15.0, 60.0 - 6.3 * i, 0.30 - 0.05 * i,
            False, False)
    add(0.5, 2, 1, 15.0, 19.75, 0.16, False, True,
        last=(3, 2, "WALL_LOST", "end_side_out", "墙1离开视野，侧移结束"),
        thresholds=(0.20, 0.13))
    # S2 直行到墙2
    for i in range(1, 4):
        add(0.5, 2, 1, 15.0 + 3.2 * i, 19.75, 0.14 + 0.05 * i,
            False, False, thresholds=(0.20, 0.13))
    add(0.5, 3, 1, 27.6, 19.75, 0.31, True, False,
        last=(2, 3, "WALL_NEAR", "begin_side_out", "墙2前开始第二次侧移"),
        thresholds=(0.20, 0.13))
    for i in range(1, 4):
        add(0.5, 3, 1, 27.6, 19.75 + 6.3 * i, 0.26 - 0.05 * i,
            False, False, thresholds=(0.20, 0.13))
    add(0.5, 2, 2, 27.6, 65.0, 0.12, False, True,
        last=(3, 2, "WALL_LOST", "end_side_out", "墙2离开视野，第二次侧移结束"),
        thresholds=(0.20, 0.13))
    # S2 去中转区
    for i in range(1, 4):
        add(0.5, 2, 2, 27.6 + 3.2 * i, 65.0, 0.13 + 0.01 * i,
            False, False, thresholds=(0.20, 0.13))
    add(0.5, 5, 2, 40.0, 65.0, 0.14, False, False,
        tag={"id": 1, "dist": 0.28, "yaw": -90.0, "stable": True},
        last=(2, 5, "TAG", "begin_place_a", "1 号码进入停距，进入中转放置"),
        thresholds=(0.20, 0.13))
    return snaps


def sample_jsonl(path, t0=1798000000.0):
    """把 Mock 序列写成 JSONL，供 Replay 模式测试。"""
    import json
    with open(path, "w", encoding="utf-8") as fh:
        for i, snap in enumerate(mock_sequence(t0)):
            snap["seq"] = i + 1
            fh.write(json.dumps(snap, ensure_ascii=False, separators=(",", ":")) + "\n")
