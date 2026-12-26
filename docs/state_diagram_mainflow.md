# 状态转移图 · 骨干图（新方案正文用）

> 这是正文用骨干图的 Mermaid 源码。旧的黑线循迹版
> `state_diagram_v1.png`、`state_diagram_mainflow.png` 已经过期，报告里不要再用；
> 需要图片时把下面代码贴到 mermaid.live 重新导出。
> 精确条件与全部 46 行见 [state_table.md](state_table.md)。

## 新方案主干

```mermaid
stateDiagram-v2
    [*] --> S0
    state "S0 待机/充电" as S0
    state "S1 出坞/抓A" as S1
    state "S2 去程导航" as S2
    state "S3 侧移过弯" as S3
    state "S5 中转放置" as S5
    state "S4 抓 B" as S4
    state "S6 返航" as S6
    state "S7 对接" as S7
    state "S8 结束" as S8
    state "S9 安全停机" as S9

    S0 --> S1 : P3 起点码 ID5 且电量≥30%
    S1 --> S2 : P3 GRASP_OK（抓 A）
    S2 --> S3 : P4 WALL_NEAR
    S3 --> S2 : P4 WALL_LOST
    S2 --> S5 : P3 中转码 ID1≤停距、已侧移两次
    S5 --> S4 : P3 PLACE_OK
    S4 --> S6 : P3 GRASP_OK（抓 B）
    S6 --> S7 : P3 起点码 ID5≤停距
    S7 --> S8 : P3 DOCK_OK

    S0 --> S9 : P0 摔倒/急停（代表边）
    S2 --> S9 : P6 超时/无墙步数超限（仅墙前两段）
    S6 --> S9 : P6 超时
    S8 --> S0 : P0 RESET
    S9 --> S0 : P0 RESET
```

## 省略了什么

- S0–S7 每个状态的 FALL/ESTOP 两行（TABLE 里都有，见 state_diagram.md 说明）。
- S1/S2/S3 的 `TICK` 步进自环（S1 抓 A 尝试、S2 直行、S3 侧移）。
- S4/S5/S7 的超时重试自环；S9 的两条等待自环。
- 所有超时、重试上限和低电量细节，见 state_table.md。
- 旧方案的 ID1/ID3、黑线、障碍绕行、S4 抓 A 路线全部已删除。

## 与旧口径的差异

1. S4 只抓 B；A 在 S1 抓。
2. S3 的职责从“避障绕行”变为“侧移过弯”。
3. S2/S3 的退出不再依赖黑线，依赖 TAG 和 WALL 事件。
4. S6 先由 C 的 `RETURN_PREP_SEQ` 退到返程线，再用 1 号码 yaw 小步对准；对准后执行不含转弯的 `RETURN_ROUTE_SEQ`，最后等起点码 ID5。
