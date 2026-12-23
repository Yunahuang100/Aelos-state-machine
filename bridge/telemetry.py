# -*- coding: utf-8 -*-
"""把一轮状态机快照组装成上位机可显示的 JSON 字典。

只读 FSM/Env/感知对象，不改变状态机行为；所有字段必须可 JSON 序列化。
"""

import time


def _row_dict(row):
    if row is None:
        return None
    return {
        "from": int(row.state),
        "to": int(row.next),
        "event": row.event,
        "action": row.action,
        "note": row.note,
    }


def build_snapshot(fsm, env, tag_state, wall_state, wall, pose,
                   mode="mission", paused=False, last_row=None, seq=0,
                   now=None):
    tag = tag_state
    wall_detector = wall
    ws = wall_state
    return {
        "protocol": 1,
        "ts": float(time.time() if now is None else now),
        "seq": int(seq),
        "mode": mode,
        "paused": bool(paused),
        "state": int(fsm.state),
        "state_name": fsm.state_name,
        "loaded": bool(fsm.loaded),
        "out_sides": int(fsm.flags.get("out_sides", 0)),
        "retry": int(getattr(env, "retry", 0)),
        "t_state": round(float(getattr(env, "t", 0.0)), 2),
        "wall": {
            "ratio": round(float(getattr(ws, "ratio", 0.0)), 4),
            "near": bool(getattr(ws, "near", False)),
            "lost": bool(getattr(ws, "lost", False)),
            "near_threshold": getattr(wall_detector, "near_ratio", None),
            "lost_threshold": getattr(wall_detector, "lost_ratio", None),
            "roi_top": getattr(wall_detector, "roi_top", None),
        },
        "tag": {
            "id": getattr(tag, "tag_id", None) if getattr(tag, "stable", False) else None,
            "dist": round(float(getattr(tag, "dist", 99.0)), 3),
            "yaw": round(float(getattr(tag, "yaw", 0.0)), 2),
            "stable": bool(getattr(tag, "stable", False)),
        },
        "pose": dict(pose or {}),
        "last_event": last_row.event if last_row is not None else None,
        "last_action": last_row.action if last_row is not None else None,
        "last_transition": _row_dict(last_row),
        "recent": list(getattr(fsm, "history", [])[-8:]),
    }
