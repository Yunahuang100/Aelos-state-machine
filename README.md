# Aelos-S 月面物资转运 · 状态机

2026 年电信机器人实验室算法考核。三人一组，交付**状态机代码 + README + GitHub 提交记录 + AI 对话记录 + 报告 + 现场演示**。

## 小组成员

| 成员 | GitHub |
|---|---|
| 黄优 | |
| 王俊杰 | |
| 单兰俊秋 | |

> 评分结构：状态图 30 + 转移条件 20 + 计时重试异常 10 + 代码 20 + 报告与协作 20。
> **80 分在「想清楚、写清楚」，只有 20 分在「代码跑起来」。**

## 30 秒上手（不需要机器人）

```bash
python main.py --demo     # 跑一遍完整的假任务：S0 → S8，打印每一次转移
python main.py --check    # 转移表自检：孤立状态 / 非法出口 / 被屏蔽却写了行 / 安全转移漏覆盖……
python main.py --table    # 从代码导出报告用的转移表到 docs/state_table.md
python -m unittest discover -s tests -v   # 22 个离线用例（含双物块回归）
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
│   ├── check_table.py      转移表自检（11 条规则）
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

## 任务流程（双物块）

S0 待机 → S1 出坞 → S2 去程 → **S4 抓 A** → S2 → **S5 放 A** → **转向舱旁 B、S4 抓 B** → 退一步回线 → S6 返航 → S7 放 B + 对接 → S8。

A 放进中转舱，B 放在中转舱**旁边**。机器人放完 A 时面朝中转舱，所以 S5→S4 的进入动作是
「转向 B（`B_SIDE` / `B_TURN_STEPS`）→ 靠近 → 合爪」；不转身直接抓，抓的是空气。

S4 用两次，靠 `prev_state` 区分「从 S2 来 = 抓 A 回 S2」和「从 S5 来 = 抓 B 去 S6」。
`prev_state` 只在真正换状态时更新，重抓自环不会污染它（否则抓 B 重抓一次就会被送回 S2）。
详见 `docs/state_diagram.md` 的「双物块转运说明」。

## 三条铁律

1. **转移只写在 `mission/fsm.py` 的 `TABLE` 里。** 业务代码、感知代码、动作代码都不许写 `state = ...`。
   违反了，联调时会出现「明明该停却继续走」，而且极难排查。
2. **状态机不读相机、不读 GPIO。** 所有输入都是 `Env` 快照，所以能在电脑上造 `Env(fall=True)` 测摔倒分支。
3. **每个循环都有上限。** 超时有去向，重试有上限，不许 `while True` 里一直重试。

## 写一条转移

```python
Row(S2, "TAG", lambda e: e.tag == 1 and e.dist <= P.TAG_STOP_DIST["ID1"] and not e.loaded,
    S4, "begin_grasp", "空爪且 ID1 进入 35cm → 抓 A")
```

格式固定为 `Row(当前状态, "事件", lambda e: 条件, 下一状态, "动作名", "备注")`，
`tools/export_state_table.py` 靠这个格式导出报告用表。**条件里不许出现魔法数字**，一律引用 `config/params.py`。

## 分支与提交

| 分支 | 谁用 | 规则 |
|---|---|---|
| `main` | 只由 A 合并 | 保护分支；只能从 PR 合入；合并前 CI/自检必须绿 |
| `feat/fsm-<主题>` | A | 例 `feat/fsm-s3-detour` |
| `feat/perception-<主题>` | B | 例 `feat/perception-hsv-calib` |
| `feat/action-<主题>` | C | 例 `feat/action-grasp-seq` |

提交信息：`type(scope): 中文一句话`

```
feat(fsm): S3 增加绕行次数上限，超过 2 次进 S9
fix(perception): 下午灯光下 HSV 的 S 上限从 80 收到 60
docs(ai_log): 补 12/05 HSV 漂移的对话记录
test(fsm): 加 S4 重试到顶的用例
```

一个 PR 只干一件事。PR 描述里必须写：**改了什么 / 为什么 / 怎么验证的 / 影响哪个状态**。

## 每周节奏

| 时间 | 做什么 | 产出 |
|---|---|---|
| 周一早 | 排本周 3 件必做的事（不超过 3 件） | 群里一条排期 |
| 周三晚 | 中期检查：谁卡住了，当场换人或降难度 | 调整后的排期 |
| 周五晚 | 演示 + 录像 + 更新 `docs/test_log.md` | 1 段视频 + 1 行数据 |
| 周日 | 提交汇总 + AI 对话归档 | 周报 5 行 |

站会三问（15 分钟）：昨天做完了什么（要具体到数据）/ 今天做什么 / 卡在哪。

## 真机部署

机器人上不是跑这个目录的副本，注意三件事：

1. `base_action.action(name)` 是**同步阻塞**的，返回后不要再 `time.sleep`。
2. 改 `Actionlib.lua` 必须走 `aelos_edu` → U 盘模式 → 替换 → **复位**，树莓派上改不生效。
3. 代码若放在 overlay 分区，重启会丢；长期保存要关 overlay 或用软链接放 `/mnt/leju_data`。

## 已知的「第一天就要确认」的技术事实

- 官方 AR Tag 走 `ar_track_alvar`（ALVAR 系），**不是** `cv2.aruco`。
- 距离与打印码边长强相关，官方默认 `marker_size = 4.4cm`，换尺寸必须同步改 `config/params.py`。
- 语音播报要先用 5 分钟试通一条（aplay / espeak / 主控板音乐），再决定后面所有播报怎么写。

## 许可

实验室内部考核用，代码与文档归小组三人共同所有。
