## 这个 PR 干了什么

<!-- 一句话。不要写「优化了一下」。 -->

## 为什么

<!-- 对应哪个状态 / 哪个指标。例：S2 停车距离 35cm 时经常冲过头，实测 30cm 更稳。 -->

## 怎么验证的

- [ ] `python main.py --check` 通过
- [ ] `python -m unittest discover -s tests` 全绿
- [ ] `python main.py --demo` 链路没断
- [ ] （上机改动）跑了 3 次，结果记在 `docs/test_log.md` 第 __ 行

## 影响范围

- 影响的状态：S__
- 影响的参数：`config/params.py` 里的 ___
- 是否需要重新烧板：是 / 否

## 自查

- [ ] 没有在 `actions.py` / `perception` 里改 `fsm.state`
- [ ] TABLE 的条件里没有魔法数字
- [ ] 一条 PR 只做了一件事
