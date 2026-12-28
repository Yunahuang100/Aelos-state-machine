# -*- coding: utf-8 -*-
"""只读磁力计探针：订阅机器人原有 /sensor_info，不执行任何动作。

用法（机器人上，先 source ROS 与机器人工作空间）：
    python3 tools/mag_probe.py --duration 20

不导入 g1bao / test_mag_*；只读取原始 ROS 消息，输出 mag 与三轴值。
"""

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from perception.compass import RosCompass, median_heading  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="只读 /sensor_info 磁力计数据")
    parser.add_argument("--topic", default=None, help="默认使用 config.params.MAG_TOPIC")
    parser.add_argument("--duration", type=float, default=20.0, help="读取秒数")
    parser.add_argument("--interval", type=float, default=0.5, help="打印间隔秒数")
    args = parser.parse_args()

    try:
        import rospy
    except Exception as exc:
        print("无法导入 rospy（请先 source ROS 与机器人工作空间）: %s" % exc)
        return 2

    rospy.init_node("aelos_mag_probe", anonymous=True)
    reader = RosCompass(topic=args.topic)
    if not reader.start():
        print("磁力计读取启动失败: %s" % reader.error)
        return 2

    print("只读探针启动：topic=%s，不执行任何动作" % reader.topic, flush=True)
    deadline = time.monotonic() + args.duration
    headings = []
    last_print = 0.0
    try:
        while not rospy.is_shutdown() and time.monotonic() < deadline:
            sample = reader.latest()
            if sample is not None:
                headings.append(sample.heading)
                if len(headings) > 15:
                    headings.pop(0)
                now = time.monotonic()
                if now - last_print >= args.interval:
                    print("mag=%.1f  mag_xyz=(%.0f, %.0f, %.0f)" %
                          (sample.heading, sample.mag_x, sample.mag_y, sample.mag_z),
                          flush=True)
                    last_print = now
            time.sleep(0.05)
    finally:
        reader.stop()

    if headings:
        print("读取结束：样本=%d，中值航向=%.1f°" %
              (len(headings), median_heading(headings)))
    else:
        print("读取结束：没有收到有效的 /sensor_info 数据")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
