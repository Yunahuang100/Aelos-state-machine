# -*- coding: utf-8 -*-
"""语音播报：关键任务点必须播报（题目硬指标）。

12-22 真机链路排查结论：
- 乐聚主控板 Musics.lua 自带 44 条真人语音，调用名是 play_xxx；
  服务端 action_append() 会做 leju_ + md5(act_name) 寻址，
  所以 base_action.action("play_start") 就能播 0:/music/start.mp3。
  （注意：不能传 leju_92d46... 这种哈希名，会被二次 md5 而找不到动作。）
- 播报走后台单线程队列，不阻塞状态机主循环，也不会并发冲击 ROS 服务。
- 任何环节失败只打印降级，绝不让任务中断。

上机一键验证：python3 -m bridge.speech
"""

import os
import queue
import shutil
import subprocess
import threading

# 关键词 -> 主控板真人语音动作名（Musics.lua 中已 md5 校验）
# 说明：这是主控板固定语音库里语义最贴近的映射，不是逐字 TTS。
VOICE_MAP = [
    (("电量", "低电"), "play_lowbat"),
    (("丢线", "走歪", "黑线"), "play_zouwaile"),
    (("障碍", "异常", "失败", "停机", "中止", "人工", "起身"), "play_zhangai"),
    (("抓取", "放置", "中转舱", "样本", "易燃物"), "play_移除易燃物"),
    (("开始", "出坞", "对接", "充电", "复位", "自检", "返航", "通过"), "play_start"),
]
DEFAULT_VOICE = "play_start"

# 若主控板语音不可用，可放预录 wav 到 assets/voice/ 作为兜底
WAV_MAP = {
    "开始": "start.wav",
    "抓取": "grasp_ok.wav",
    "放置": "place_ok.wav",
    "对接": "dock_ok.wav",
    "异常": "error.wav",
}


def _pick_voice(text):
    for keys, action in VOICE_MAP:
        if any(k in text for k in keys):
            return action
    return DEFAULT_VOICE


def _pick_wav(text, wav_dir):
    for key, fname in WAV_MAP.items():
        if key in text and os.path.isfile(os.path.join(wav_dir, fname)):
            return os.path.join(wav_dir, fname)
    return None


def _load_base_action():
    """只在机器人上导入；本地电脑导入失败即返回 None。"""
    try:
        import sys
        sys.path.append("/home/lemon/catkin_ws/src/aelos_smart_ros")
        from leju import base_action
        return base_action
    except Exception:
        return None


class Speaker:
    def __init__(self, wav_dir="assets/voice", rate=160, blocking=False):
        self.wav_dir = wav_dir
        self.rate = rate
        self.blocking = blocking
        self.base_action = _load_base_action()
        self.aplay = shutil.which("aplay")
        self.espeak = shutil.which("espeak")

        if self.base_action is not None:
            self.mode = "board"
        elif self.aplay and any(
            os.path.isfile(os.path.join(wav_dir, f)) for f in WAV_MAP.values()
        ):
            self.mode = "wav"
        elif self.espeak:
            self.mode = "espeak"
        else:
            self.mode = "print"

        self._q = queue.Queue()
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def _play(self, text):
        if self.mode == "board":
            act = _pick_voice(text)
            try:
                ok = self.base_action.action(act, wait_time=5)
                if ok is not False:
                    return
            except Exception as exc:
                print("    [播报失败-主控板] %s: %s" % (act, exc))
        if self.mode == "wav" or self.aplay:
            wav = _pick_wav(text, self.wav_dir)
            if wav:
                try:
                    subprocess.run(
                        ["aplay", wav],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                    )
                    return
                except Exception as exc:
                    print("    [播报失败-aplay] %s: %s" % (wav, exc))
        if self.espeak:
            try:
                subprocess.run(
                    ["espeak", "-v", "zh", "-s", str(self.rate), text],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                return
            except Exception as exc:
                print("    [播报失败-espeak] %s: %s" % (text, exc))
        print("    [播报-未发声] %s" % text)

    def _run(self):
        while True:
            text = self._q.get()
            try:
                self._play(text)
            except Exception as exc:
                print("    [播报失败] %s: %s" % (text, exc))
            finally:
                self._q.task_done()

    def say(self, text):
        """非阻塞入队；失败只打印降级。"""
        print("    [播报] %s" % text)
        self._q.put(text)
        if self.blocking:
            self._q.join()

    def say_blocking(self, text):
        """兼容旧接口：等这一条播完再返回。"""
        old = self.blocking
        self.blocking = True
        try:
            self.say(text)
        finally:
            self.blocking = old

    def verify(self):
        """上机试播一条，返回当前模式与动作名。"""
        act = _pick_voice("月面物资转运任务开始，正在出坞")
        print("语音模式=%s  试播动作=%s" % (self.mode, act))
        self.say_blocking("月面物资转运任务开始，正在出坞")
        return self.mode, act


if __name__ == "__main__":
    Speaker().verify()
