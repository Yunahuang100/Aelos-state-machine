# -*- coding: utf-8 -*-
"""四段动作序列的现场配步工具（只在机器人上跑）。

为什么要有它：
    A_APPROACH_SEQ / B_APPROACH_SEQ / RETURN_PREP_SEQ / RETURN_ROUTE_SEQ
    这四段要按「每个动作实际走多远 / 转多少度」来配步数，光看代码猜不出来。
    这个工具让你一次只发 1 组动作，掐表 + 读位移，把数填进 docs/四段序列配步记录.md，
    再把串好的序列写回 arm/grasp.py。

用法（先 source ROS 环境，在 /mnt/leju_data/Aelos-state-machine 下）：
    python3 tools/seq_tool.py run forward_1s:3           # 语义名:次数
    python3 tools/seq_tool.py run forward_1s turn_left_small:30
    python3 tools/seq_tool.py seq A_APPROACH             # 直接试跑 arm/grasp.py 里已填的序列
    python3 tools/seq_tool.py list                       # 看 ACTION_LIB 和已填序列
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rospy  # noqa: E402


def _lib():
    from arm import grasp
    return grasp


def _print_lib():
    g = _lib()
    print("== ACTION_LIB（语义名 -> 底层名, 默认次数, 实测耗时s）==")
    for name, (base, n, cost, note) in g.ACTION_LIB.items():
        print("  %-22s -> %-22s x%-2d %-7s %s" % (name, base, n, cost, note))
    print("== 四段序列 ==")
    for seq_name in ("A_APPROACH_SEQ", "B_APPROACH_SEQ", "RETURN_PREP_SEQ",
                     "RETURN_ROUTE_SEQ", "GRASP_SEQ", "PLACE_SEQ", "RETURN_SEQ"):
        print("  %-18s %s" % (seq_name, getattr(g, seq_name, None)))


def _run_items(arm, items):
    """items: [(name, n)]，逐条执行并打印耗时。"""
    total = 0.0
    failed = 0
    for name, n in items:
        t0 = time.time()
        ok = arm.do(name, n)
        dt = time.time() - t0
        total += dt
        if ok is False:
            failed += 1
        print("  [%s] %s x%d  %.2fs" % ("OK" if ok is not False else "FAIL", name, n, dt),
              flush=True)
    print("合计 %.2fs，失败 %d 条" % (total, failed), flush=True)
    return failed == 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    cmd = argv[1]
    if cmd == "list":
        _print_lib()
        return 0

    rospy.init_node("seq_tool", anonymous=True)
    from arm.ros_arm import RosArm
    arm = RosArm()
    print("语音模式 =", arm.speaker.mode, flush=True)

    if cmd == "run":
        items = []
        for tok in argv[2:]:
            if ":" in tok:
                name, n = tok.rsplit(":", 1)
                items.append((name, int(n)))
            else:
                items.append((tok, 1))
        if not items:
            print("没给动作名")
            return 1
        print("即将执行：", items, flush=True)
        return 0 if _run_items(arm, items) else 2

    if cmd == "seq":
        g = _lib()
        key = argv[2]
        seq_name = key if key.endswith("_SEQ") else key + "_SEQ"
        seq = getattr(g, seq_name, None)
        if seq is None:
            print("没有这个序列：%s" % seq_name)
            return 1
        if not seq:
            print("%s 还是空的（[]），先把动作填进 arm/grasp.py" % seq_name)
            return 1
        print("即将执行 %s = %s" % (seq_name, seq), flush=True)
        return 0 if _run_items(arm, [(name, 1) for name in seq]) else 2

    print("未知命令：%s" % cmd)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
