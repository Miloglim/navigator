# 解析接入包

换 Agent、加机器、开更多并发，都从这里开始。目标是让另一个执行者拿到**同一套判断依据、同一套机械闸、同一批可复现样本**，而不是重新听一遍口头经验。

## 包里有什么

| 交付物 | 位置 | 现状 |
|---|---|---|
| 知识 | `Database/docs/agent-input-contract.md`、`Skill/freight-rate-heartbeat/` 下 SKILL、Instruction、抽取规则、learnings、输出契约、13 份群规范 | 已就绪，指纹见 `knowledge-manifest.json` |
| 流程 | 本引擎（`pull → 分类 → 识图 → 抽取 → 独立盘点 → 覆盖 → 复核 → 归一 → 校验 → 送审 → 读回`） | 已就绪，版本见 `/api/health` |
| 规则 | 同上知识文件里的编号条款；`rule_basis` 必须引用真实条款 | 已就绪 |
| 样本 | 尚未建（下一步） | 缺 |

知识清单是 48 个文件、引擎每次判定前都会整份注入的原文，不是摘要。生成与校验：

```text
python handoff/build_manifest.py
python handoff/build_manifest.py --check handoff/knowledge-manifest.json
```

`--check` 报出 `changed / missing / added` 就是规范被人改过、两边已经不同版；先对齐再比结论。

## 三种并行接入方式

1. **同一台机器加 Worker**（最省事）。工作台 `运行 → Worker 配置` 改并发数即可，扩容立即生效，上限 8。同一条消息只会被一个 Worker 认领：认领是加锁事务，带代次校验，租约过期的结果会被拒绝。
2. **另一台机器跑自己的引擎**，只接自己负责的群。每台机器一个控制库、一套 `.runtime`，共用一个台账；靠 `来源群 + 消息ID` 幂等，重复提交只会更新同一待审条目。
3. **别的 Agent 只交结果**，不跑引擎：`/api/agent/intake/v1`，服务端仍做必填、主数据、柜型、合并船司校验。适合能力已经稳定、只需要入队的执行者。

并行边界必须记住：**一个群同一时刻只有一条消息在跑**（同一 lane 串行，保证水位与引用上下文不倒序），并行度来自群的数量。想让单个群内的消息并发，等于放弃水位顺序，不要这么做。

## 接入步骤

1. 装同一版本引擎，`/api/health` 的 `version` 与包内版本一致。
2. 跑 `build_manifest.py --check`，必须 `ok: true`。
3. 配 `codex_exe`、模型名、`dws_exe`；DWS 登录态和公司 token 是机器级凭据，在本机授权，不进包、不进对话。
4. 用 `POST /api/runtime/trigger` 单群试跑一条，看 `/api/runs` 与待审读回回执。
5. 稳定后再放开定时调度。

## 验收要看什么

- `/api/health`：`worker_alive`、`worker_threads` 全绿，`worker_supervisor.restarts` 不持续增长。
- 单条消息：`coverage` 通过、`audit` 无 issues、送审后读回一致。
- 待审条目：每条都能追到 `来源群 + 消息ID + _source_row`。

## 不做的事

- 不改正式港口、船司、港群主数据来让校验通过；未知就留可见待核。
- 不把引用消息里的价格当新报价，不把参考船期表当产品。
- 不在只有文字规则、没有独立盘点与覆盖检查的情况下宣称“解析通过”。
