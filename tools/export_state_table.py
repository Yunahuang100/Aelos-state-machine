# -*- coding: utf-8 -*-
"""把 TABLE 导出成 Markdown，直接粘进报告的「状态转移表」。

    python tools/export_state_table.py            # 写到 docs/state_table.md
    python tools/export_state_table.py -o out.md

这样报告里的表和代码里的表永远是同一张 —— 答辩第 12 题的标准答案。
"""

import inspect
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mission.fsm import TABLE  # noqa: E402
from mission.state_defs import NAME, PRIORITY  # noqa: E402

PATTERN = re.compile(r"lambda e:\s*(.+?),\s*S\d", re.S)


def cond_text(row):
    try:
        src = inspect.getsource(row.cond)
    except (OSError, TypeError):
        return "—"
    m = PATTERN.search(src)
    if not m:
        return "—"
    text = " ".join(m.group(1).split())
    return text.replace("P.", "")


def render(table=TABLE):
    lines = [
        "| 当前状态 | 优先级 | 条件 | 动作 | 下一状态 | 备注 |",
        "|---|---|---|---|---|---|",
    ]
    for r in table:
        lines.append(
            "| S%d %s | P%d | `%s` | %s | S%d %s | %s |"
            % (
                r.state,
                NAME[r.state],
                PRIORITY[r.event],
                cond_text(r),
                r.action,
                r.next,
                NAME[r.next],
                r.note,
            )
        )
    return "\n".join(lines) + "\n"


def main(argv):
    out = "docs/state_table.md"
    if "-o" in argv:
        out = argv[argv.index("-o") + 1]
    header = (
        "# 状态转移表（自动生成，勿手改）\n\n"
        "> 由 `python tools/export_state_table.py` 从 `mission/fsm.py` 的 TABLE 导出。\n"
        "> 报告里直接粘贴本文件内容；改了 TABLE 就重跑一次。\n\n"
    )
    with open(out, "w", encoding="utf-8") as f:
        f.write(header + render())
    print("已导出 %d 条转移到 %s" % (len(TABLE), out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
