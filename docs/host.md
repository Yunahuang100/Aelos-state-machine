# 上位机网页看板

## 架构

```text
机器人 main.py
  └─ bridge/host_link.py  TCP 8765，JSON Lines 状态流
             │
             ▼
电脑 host/web_dashboard.py  本地 HTTP 127.0.0.1:8000
             │
             ▼
浏览器看板
```

浏览器只负责显示；上位机程序和机器人连接都在电脑上。机器人端没有连接上位机时仍能独立运行。

## 三种数据源

```bash
# Mock：不需要机器人
python host/web_dashboard.py --source mock

# Replay：回放机器人录下的 JSONL
python host/web_dashboard.py --source replay --replay-file host/sample_after_a.jsonl

# Live：机器人端先运行
# 机器人：python3 main.py --after-a --host-link --telemetry-log logs/after_a.jsonl
python host/web_dashboard.py --source live --robot 机器人IP --robot-port 8765
```

浏览器打开 `http://127.0.0.1:8000`。Mock/Replay 下控制按钮禁用；Live 已连接时暂停 / 继续 / 急停可用。

## 状态字段

机器人每秒发送 5~10 条 JSON，主要字段：

```json
{
  "state": 2,
  "state_name": "去程导航",
  "loaded": true,
  "out_sides": 0,
  "wall": {
    "ratio": 0.24,
    "near": false,
    "lost": false,
    "near_threshold": 0.30,
    "lost_threshold": 0.18,
    "roi_top": null
  },
  "tag": {"id": null, "dist": 99.0, "yaw": 0.0, "stable": false},
  "pose": {"x": 12.8, "y": 60.0, "heading": 0.0, "estimated": true},
  "last_event": "WALL_NEAR",
  "last_action": "begin_side_out",
  "recent": []
}
```

阈值由机器人随快照发送，上位机不写死；ROI 或标定改动后，上位机会自动显示新阈值。

## 位置估算

`mission/pose.py` 只用状态、`out_sides` 和动作次数估算位置，不是真实定位；看板明确标注“估算”。
`config/params.py` 中的 `POSE_*_CM` 是估算步幅，后续按实测回填。

## 控制命令

PC → 机器人：

```json
{"cmd": "pause"}
{"cmd": "resume"}
{"cmd": "estop"}
```

机器人主循环每个周期轮询命令；暂停只在当前阻塞动作结束后生效；急停会进入 S9（有物理急停时仍以物理急停优先）。

## 回放日志

机器人端加 `--telemetry-log logs/after_a.jsonl` 会同时写原始 JSON 快照；把文件拷到电脑后可用 Replay 模式回放。
