# -*- coding: utf-8 -*-
"""转移表自检 —— 报告 5.3「交稿前 8 条自检」的机器版。

用法：
    python tools/check_table.py

任何一条不过都会打印出来并返回非零退出码。提 PR 前必须跑通。
"""

import inspect
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arm.grasp import ACTION_LIB  # noqa: E402
from config import params as P  # noqa: E402
from mission.actions import ACTIONS  # noqa: E402
from mission.fsm import TABLE  # noqa: E402
from mission.state_defs import (  # noqa: E402
    ALL_EVENTS,
    ALL_STATES,
    MASK,
    PRIORITY,
    RETRY_LIMIT,
    S0,
    S9,
    TERMINAL_STATES,
    TIMEOUT_S,
)


def _cond_src(row):
    try:
        return inspect.getsource(row.cond)
    except (OSError, TypeError):
        return ""


def check(table=TABLE, mask=MASK):
    problems = []

    # 规则 1/2：每个状态都有出边、有入边（不能有孤立状态）
    for s in ALL_STATES:
        if not [r for r in table if r.state == s]:
            problems.append("S%d 没有任何出边（孤立状态）" % s)
        if not [r for r in table if r.next == s]:
            problems.append("S%d 没有任何入边（永远到不了）" % s)

    # 规则 3：非终态必须有一条「向前」的转移，不能是只进不出的死胡同
    for s in ALL_STATES:
        if s in TERMINAL_STATES:
            continue
        if not [r for r in table if r.state == s and r.next != s]:
            problems.append("S%d 只有自环，没有向前转移" % s)

    # 规则 4：S8 / S9 的唯一出口是人工复位回 S0
    for s in TERMINAL_STATES:
        for r in table:
            if r.state == s and r.next != s and not (r.event == "RESET" and r.next == S0):
                problems.append(
                    "S%d 出现了非法出口：%s -> S%d（终态只允许 RESET -> S0）" % (s, r.event, r.next)
                )

    # 规则 5：每条转移的字段都合法、可执行
    seen = set()
    for i, r in enumerate(table):
        where = "第 %d 行（S%d/%s）" % (i + 1, r.state, r.event)
        if r.state not in ALL_STATES:
            problems.append("%s 状态号非法" % where)
        if r.next not in ALL_STATES:
            problems.append("%s 下一状态非法" % where)
        if r.event not in PRIORITY:
            problems.append("%s 事件未在 PRIORITY 里登记" % where)
        if r.action not in ACTIONS:
            problems.append("%s 动作 %r 在 actions.py 里不存在" % (where, r.action))
        if not r.note.strip():
            problems.append("%s 缺少备注（答辩会被问「这条为什么存在」）" % where)
        key = (r.state, r.event, r.next, r.action)
        if key in seen:
            problems.append("%s 与前面某行完全重复（死代码）" % where)
        seen.add(key)

    # 规则 6：被屏蔽的事件不许在这个状态里写行
    for s, blocked in mask.items():
        for ev in blocked:
            if ev not in PRIORITY:
                problems.append("MASK[S%d] 里的事件 %r 未登记" % (s, ev))
            for r in table:
                if r.state == s and r.event == ev:
                    problems.append(
                        "S%d 屏蔽了 %s，却还写了 %s 行（永远不会执行）" % (s, ev, r.action)
                    )

    # 规则 7：登记了超时的状态必须真有超时行
    for s, limit in TIMEOUT_S.items():
        if limit <= 0:
            problems.append("S%d 超时值必须为正" % s)
        if not [r for r in table if r.state == s and r.event == "TIMEOUT"]:
            problems.append("S%d 登记了超时 %.1fs，但 TABLE 里没有 TIMEOUT 行" % (s, limit))

    # 规则 8：同一状态同一事件里，「retry 到顶」那行必须写在超时自环之前
    groups = {}
    for i, r in enumerate(table):
        groups.setdefault((r.state, r.event), []).append((i, r))
    for (s, ev), rows in groups.items():
        if len(rows) < 2:
            continue
        flags = [(i, "RETRY_LIMIT" in _cond_src(r)) for i, r in rows]
        if any(is_retry for _, is_retry in flags):
            first_non_retry = next((i for i, is_retry in flags if not is_retry), None)
            last_retry = max((i for i, is_retry in flags if is_retry), default=None)
            if first_non_retry is not None and last_retry is not None and last_retry > first_non_retry:
                problems.append(
                    "S%d/%s：retry 到顶的行写在自环之后，超时永远走不到 S9" % (s, ev)
                )

    # 规则 9：FALL / ESTOP 必须覆盖每个非终态，且都去 S9。
    # 「全局安全转移」写到文档里只有 0 分，TABLE 里没有行就是不存在。
    for s in ALL_STATES:
        if s in TERMINAL_STATES:
            continue
        for ev in ("FALL", "ESTOP"):
            hits = [r for r in table if r.state == s and r.event == ev]
            if not hits:
                problems.append("S%d 没有 %s 行（安全转移未覆盖）" % (s, ev))
            elif not any(r.next == S9 for r in hits):
                problems.append("S%d 的 %s 没有去 S9" % (s, ev))

    # 规则 10：条件里引用的 TAG_STOP_DIST 键必须在 params.py 里真实存在。
    # 之前 S2 用 ID2 却没配参数，等于「看到 ID2 无论多远都放」，靠这个规则拦住。
    for r in table:
        for key in re.findall(r'TAG_STOP_DIST\["([^"]+)"\]', _cond_src(r)):
            if key not in P.TAG_STOP_DIST:
                problems.append(
                    "S%d/%s 引用了 TAG_STOP_DIST[%r]，但 config/params.py 没配" % (r.state, r.event, key)
                )

    # 规则 11：抓 B 前的转向参数必须合法，否则 S5→S4 会转错方向或原地不动。
    if P.B_SIDE not in ("right", "left"):
        problems.append("config/params.py 的 B_SIDE 必须是 'right' / 'left'，现在是 %r" % P.B_SIDE)
    if P.B_TURN_STEPS <= 0:
        problems.append("B_TURN_STEPS 必须为正（turn003 次数）")
    if P.B_APPROACH_ACTION not in ACTION_LIB:
        problems.append("B_APPROACH_ACTION=%r 不在 arm/grasp.py 的 ACTION_LIB 里" % P.B_APPROACH_ACTION)

    return problems


def main():
    problems = check()
    if problems:
        print("转移表自检未通过：%d 条\n" % len(problems))
        for p in problems:
            print("  ✗ " + p)
        return 1
    print("转移表自检通过：%d 条转移，%d 个状态，0 条问题" % (len(TABLE), len(ALL_STATES)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
