# -*- coding: utf-8 -*-
"""真机动作端口：把语义动作名经 `action_receive` 服务发给主控板，并接语音播报。

只在机器人上 import（电脑上 import rospy 会失败，main.py 会自动退回 DryRunArm）。

为什么要自己包一层：
    官方 `leju/base_action.py` 里 `resp1 = val(...)` 之后**没有 return**，
    动作超时/被拒时服务端返回 False，调用方一无所知 —— 现场表现就是
    「代码跑了，机器人不动，也不报错」。这里拿返回值并打印出来。

12-22 合并：语音统一走 bridge.speech.Speaker（主控板 play_* 真人语音，
后台单线程队列，不阻塞状态机主循环；失败自动降级不抛异常）。
"""

import rospy
from aelos_smart_ros.srv import CMDcontrol

from arm.grasp import resolve_action


def _resp_ok(resp):
    """服务端 `return [True]/[False]`；字段名以 srv 定义为准，取第一个字段。"""
    if resp is None:
        return False
    for field in getattr(resp, "__slots__", []):
        try:
            return bool(getattr(resp, field))
        except Exception:
            pass
    return True


class RosArm:
    def __init__(self, service="action_receive", wait_time=20):
        self.wait_time = int(wait_time)  # CMDcontrol.srv 的 wait_time 是 uint8，必须传整数
        rospy.wait_for_service(service, timeout=10.0)
        self._call = rospy.ServiceProxy(service, CMDcontrol)
        from bridge.speech import Speaker
        self.speaker = Speaker()

    def do(self, name, n=1):
        """执行一个语义动作 n 次。返回 False = 至少有一次没被执行。

        语义名（grab_slow 等）先经 ACTION_LIB 转成主控板底层动作名（GrabCube1 等），
        不能把语义名直接发给 /action_receive；旧版就是这里漏了转换。
        """
        base, default_n = resolve_action(name)
        repeat = int(default_n) * int(n)
        for i in range(repeat):
            try:
                resp = self._call(base, self.wait_time)
            except Exception as exc:
                print("[动作异常] %s（第 %d/%d 次）：%r" % (base, i + 1, repeat, exc))
                return False
            if not _resp_ok(resp):
                print("[动作未执行] %s（False：名字不在动作库 / 超时 / 队列忙）" % base)
                return False
        return True

    def say(self, text):
        """语音播报：主控板 play_* 真人语音，后台队列播放，绝不阻塞主循环。"""
        self.speaker.say(text)


if __name__ == "__main__":
    # 单独自检：python3 -m arm.ros_arm  （机器人上）
    rospy.init_node("arm_selftest", anonymous=True)
    arm = RosArm()
    print("语音模式 ->", arm.speaker.mode)
    arm.say("月面物资转运任务开始，正在出坞")
    import time
    time.sleep(2)
    print("挥手 ->", arm.do("挥手"))
