# -*- coding: utf-8 -*-
"""语音播报：关键任务点必须播报（题目硬指标）。

三种实现按现场条件选一种，第一天就用 5 分钟试通一条：
1. 树莓派 aplay 播预录 wav ---------- 最稳，推荐
2. espeak 文本转语音 --------------- 不用准备音频，机器音
3. 主控板音乐播放 ------------------ 需要 Actionlib/Musics.lua 支持

选不出来的话：先用 DryRun 打印顶上，别让播报卡住主线流程。
"""

import shutil
import subprocess


class Speaker:
    def __init__(self, wav_dir="assets/voice", rate=160):
        self.wav_dir = wav_dir
        self.rate = rate
        self.enabled = shutil.which("aplay") is not None or shutil.which("espeak") is not None

    def say(self, text):
        if not self.enabled:
            print("    [播报] %s" % text)
            return
        try:
            if shutil.which("espeak"):
                subprocess.Popen(
                    ["espeak", "-v", "zh", "-s", str(self.rate), text],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                # TODO(队员 C)：预录 wav 的映射表 text -> 文件名
                print("    [播报] %s（无预录音频）" % text)
        except Exception as exc:  # 播报失败绝不能让任务中断
            print("    [播报失败] %s: %s" % (text, exc))

    # 播报是「说完再走」还是「说完就停」，要实测决定：
    #   block=True  → 现场演示更清楚，但多花 1~2s
    #   block=False → 快，但可能和动作声重叠
    def say_blocking(self, text):
        self.say(text)
