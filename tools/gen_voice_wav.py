# -*- coding: utf-8 -*-
"""生成本地中文播报 wav（Windows SAPI5 / Microsoft Huihui，离线可用）。

用法（在 Windows 上）：
    python tools/gen_voice_wav.py

产物：assets/voice/*.wav，上传到机器人同目录后由 bridge/speech.py 用 aplay 播放。
"""

import os
import sys

import pyttsx3

VOICES = {
    "start": "月面物资转运任务开始，正在出坞",
    "grasp_ok": "样本抓取成功",
    "place_ok": "样本已放入中转舱",
    "dock_ok": "对接成功，进入充电待命",
    "lowbat": "电量不足，提前返航",
    "error": "检测到异常，已安全停机",
    "grasp_fail": "抓取失败，请人工检查样本",
    "lost_line": "多次丢线，任务中止，请人工复位",
}


def main():
    out_dir = os.path.join("assets", "voice")
    os.makedirs(out_dir, exist_ok=True)
    engine = pyttsx3.init()
    for v in engine.getProperty("voices"):
        if "zh-cn" in str(v.languages).lower():
            engine.setProperty("voice", v.id)
            break
    engine.setProperty("rate", 150)
    engine.setProperty("volume", 1.0)

    for name, text in VOICES.items():
        path = os.path.join(out_dir, name + ".wav")
        engine.save_to_file(text, path)
        engine.runAndWait()
        print("生成 %-14s %s  (%d bytes)" % (name, text, os.path.getsize(path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
