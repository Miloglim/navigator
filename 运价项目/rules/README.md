# rules/ 可机械判定的口径清单

这个目录不放规则正文。规则正文仍在两处，且只有这两处算数：

- 全局：`Skill/freight-rate-heartbeat/references/extraction-rules.md`（47 个条款锚点，`rule_basis` 写的就是 `extraction-rules.md#N`）
- 分群：`Skill/freight-rate-heartbeat/references/群聊规范/<群>/规范.md`（锚点写 `规范.md#小节`）

这里做的是把其中**不靠判断、程序能直接核对**的条款登记成编号 `R-M01…`，
让任何 Agent、任何模型跑出来的结果都被同一把尺子拦一遍。不能机械判定的条款（语义歧义、
证据强弱、取舍）不在这里冒充规则，它们只能用 `ops/review-bench/cases/` 的真值样本验收。

## 清单怎么用

1. 审查侧：`python ops/review-bench/verify.py --case <case>` 会把每条产出的产品过一遍已实现的检查。
2. 接入侧：新 Agent 的入口说明只写"必须通过 R-M 清单"，不必复述业务口径。
3. 改口径时：先改提取规则正文，再回来改这里的判定条件；两边不一致时以正文为准，并把本条标 `drift`。

## 编号与依据

`id` 是稳定键，不随条款号变化；`ref` 指向正文锚点，正文改号只动 `ref`。
`kind` 只有两种：`mech`（程序可判）和 `review`（需判断，仅靠样本验收，不进 verify）。
`on_fail`：`block` 表示这条不过就是解析错，不能放行；`review` 表示转待核由人看。

清单机器可读版在 `mechanical.json`，`verify.py` 直接读它，不重复实现一份。
断言模式（`assertions.json`）与逐行模式都会跑这份清单，不会只比真值就跳过机械闸门。

## 当前收口

本轮把船司兜底从 `UN` 收敛到 `UNIFEEDER`：全局 `AGENTS.md`、`extraction-rules.md` 第 46 条
与 `learnings.md` 的旧写法已与引擎常量 `CARRIER_FALLBACK` 对齐。旧 `UN`/`UNI`/`NOVC`
一律视为停用写法，只作归一输入，不作输出值。
