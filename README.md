# Aelos-S 月面物资转运 · 状态机

2026 年电信机器人实验室

## 小组成员


| 成员 | GitHub | 
|---|---|---|
| 黄优    |
| 王俊杰  | 
| 单兰俊秋|

## 30 秒上手（不需要机器人）

```bash
python main.py --demo     # 跑一遍完整的假任务：S0 → S8，打印每一次转移
python main.py --check    # 转移表自检：孤立状态 / 非法出口 / 被屏蔽却写了行……
python main.py --table    # 从代码导出报告用的转移表到 docs/state_table.md
python -m unittest discover -s tests -v   # 13 个离线用例
```

三条命令都能跑通，说明你本地环境没问题，也说明**状态机与机器人是解耦的**。

## 目录

```
aelos-moon-fsm/
├── main.py                 入口：--demo / --check / --table / 真机主循环
├── mission/
│   ├── state_defs.py       ★ 定义层：状态 / 事件 / 优先级 / 屏蔽矩阵 / 超时 / Env
│   ├── fsm.py              ★ 逻辑层：TABLE 唯一事实源 + 引擎（一次 tick 只走一条）
│   ├── actions.py          封装层：语义动作（say_start / detour_3s / regrasp …）
│   └── sim.py              假世界 + 三条脚本（全链路 / 摔倒 / 重试到顶）
├── perception/
│   ├── line.py             循迹：偏移量 + 丢线时长
│   └── markers.py          AR Tag：ID / 距离 / 偏角 + 连续帧确认
├── arm/
│   ├── __init__.py         DryRunArm（只打印）/ RosArm 写法说明
│   └── grasp.py            动作名 ↔ 语义 ↔ 实测耗时（队员 C 的主战场）
├── bridge/speech.py        语音播报：aplay / espeak / 打印三选一
├── config/params.py        ★ 现场标定参数，只有一个人改
├── tools/
│   ├── check_table.py      转移表自检（8 条规则）
│   └── export_state_table.py  从代码导出 Markdown 表
├── tests/                  不接机器人也能跑的用例
└── docs/
    ├── state_table.md      自动导出的转移表（报告直接粘）
    ├── state_diagram.md    Mermaid 状态图（报告截图用）
    ├── architecture.md     四层模型与数据流
    ├── roles.md            分工与答辩 15 题分配
    ├── checklist.md        交稿前打勾清单
    ├── test_log.md         每次实跑一行
    └── ai_log/             AI 对话记录（必交）
```


## 分支与提交

| 分支 | 谁用 | 规则 |
|---|---|---|
| `main` | 只由 A 合并 | 保护分支；只能从 PR 合入；合并前 CI/自检必须绿 |
| `feat/fsm-<主题>` | A | 例 `feat/fsm-s3-detour` |
| `feat/perception-<主题>` | B | 例 `feat/perception-hsv-calib` |
| `feat/action-<主题>` | C | 例 `feat/action-grasp-seq` |



一个 PR 只干一件事。PR 描述里必须写：**改了什么 / 为什么 / 怎么验证的 / 影响哪个状态**。




- 官方 AR Tag 走 `ar_track_alvar`（ALVAR 系），**不是** `cv2.aruco`。
- 距离与打印码边长强相关，官方默认 `marker_size = 4.4cm`，换尺寸必须同步改 `config/params.py`。
- 语音播报要先用 5 分钟试通一条（aplay / espeak / 主控板音乐），再决定后面所有播报怎么写。

