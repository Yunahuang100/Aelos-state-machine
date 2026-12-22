# -*- coding: utf-8 -*-
"""真机执行层：把状态机的 do()/say() 接到 ROS 动作服务与语音播报。

只在机器人上导入（依赖 leju.base_action）；本地电脑 import 会失败，
main.py 据此回退到 DryRunArm，离线演示不受影响。

12-22 补齐原因：此前该文件缺失，真机运行 main.py 会退回空壳 DryRunArm，
导致 bridge/speech.py 从未被调用 —— 这是「语音播报发不出声」的一个直接根因。
"""

import sys

sys.path.append("/home/lemon/catkin_ws/src/aelos_smart_ros")
from leju import base_action  # noqa: E402

from bridge.speech import Speaker  # noqa: E402


class RosArm:
    def __init__(self):
        self.speaker = Speaker()

    def do(self, name, n=1):
        """base_action.action 是同步阻塞的，返回即动作完成，不要额外 sleep。"""
        for _ in range(n):
            try:
                ok = base_action.action(name)
                if ok is False:
                    print("    [动作未执行] %s" % name)
            except Exception as exc:
                print("    [动作异常] %s: %s" % (name, exc))

    def say(self, text):
        self.speaker.say(text)
