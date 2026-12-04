# 状态转移图 · 骨干图（正文用）

> 这是 `state_diagram_mainflow.png` 的源码，两者必须一致：改了源码就按下面的方法重导图。
> 完整图见 [state_diagram.md](state_diagram.md)（43 条转移全画，放附录）。
> **优先级以 `mission/fsm.py` 的 TABLE 为准**，本图只做呈现。

## 用途

正文放这张：只画主干（S0→S1→S2→S4→S2→S5→S6→S7→S8）+ 两条旁路（S3 避障、S9 停机），
窗口打开就能看清；43 条转移的细节交给 `docs/state_table.md` 那张表。

## 怎么重导 PNG

1. 复制下面 ```mermaid 代码块里的内容（**不要带这行 ``` 符号**）
2. 打开 <https://mermaid.live> 或 <https://mermaid.ink>，粘贴/渲染
3. 导出 PNG，覆盖 `docs/state_diagram_mainflow.png`

```mermaid
stateDiagram-v2
    [*] --> S0
    state "S0 待机/充电" as S0
    state "S1 出坞" as S1
    state "S2 去程循迹" as S2
    state "S3 避障绕行" as S3
    state "S4 抓取样本" as S4
    state "S5 中转放置" as S5
    state "S6 返航循迹" as S6
    state "S7 充电对接" as S7
    state "S8 任务结束" as S8
    state "S9 安全停机" as S9

    S0 --> S1 : P3 ID0 且电量≥30%
    S1 --> S2 : P5 见到黑线
    S2 --> S4 : P3 ID1 ≤35cm
    S4 --> S2 : P3 抓取确认
    S2 --> S5 : P3 ID2 已载样
    S5 --> S6 : P3 落点确认
    S6 --> S7 : P3 ID0 ≤30cm
    S7 --> S8 : P3 对接成功

    S2 --> S3 : P4 障碍
    S6 --> S3 : P4 障碍
    S3 --> S2 : P6 3.0s 返回
    S3 --> S6 : P6 3.0s 返回

    S2 --> S9 : P6 超时
    S6 --> S9 : P6 超时
    S3 --> S9 : P4 绕行≥2次
    S9 --> S0 : P0 人工复位
    S8 --> S0 : P0 人工复位
```

## 与完整图的差异（有意为之）

| 图上省略的 | 在哪看 |
|---|---|
| 各类自环（重试 / 等待：S1、S2、S4、S5、S6、S7、S9） | `docs/state_table.md` 里每一条 `→ 自身` 的行 |
| S0 的低电量自环、S7 的载样低电自环 | 同上 |
| 全局安全转移 `FALL/ESTOP 任意非终态 → S9` | `state_diagram.md` 的文字说明段 |

**注意**：S3 那条 `绕行≥2次 → S9` 的事件是 `OBSTACLE`，所以是 **P4**，不是 P6；
这是它与 S3 两条 `P6 3.0s 返回` 边的区别，别改错。
