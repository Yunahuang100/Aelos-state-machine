# -*- coding: utf-8 -*-
"""动作执行端口。

两个实现：
· DryRunArm  —— 不接机器人，只打印。三个人在宿舍也能跑完整条状态机。
· RosArm     —— 真机：base_action.action(name) 是**同步阻塞**的，
                返回后再 sleep 就是纯白等，时序会乱（第 03 号坑）。

真机实现照这个骨架写（在机器人上才 import，避免电脑上 import 报错）：

    from aelos_smart_ros import base_action

    class RosArm:
        def do(self, name, n=1):
            for _ in range(n):
                ok = base_action.action(name)
                if ok is False:
                    print("[动作未执行] %s" % name)

        def say(self, text):
            from bridge.speech import Speaker
            Speaker().say(text)
"""


class DryRunArm:
    def do(self, name, n=1):
        print("    [动作] %-18s x%d" % (name, n))

    def say(self, text):
        print("    [播报] %s" % text)
