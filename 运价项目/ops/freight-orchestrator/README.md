# 运价提取引擎 0.26.0

0.26.2 起新增群停采告警：工作日调度窗口内超过 3 小时没有新批次的群，直接在工作台顶部亮红条并列出停采时长。交付核对在台账把一条记录拆成多行或按内容键去重时，改用回执入库条数判定，不再误报未送达；诊断完成却未回放的工单 15 分钟后可被重新领取；根路径 `/` 直接跳转 `/studio`，不再展示旧契约下的恒零页面。

0.26.1 起，交付核对改为读回业务身份：台账入库会展开港群、归一船司并改写备注，原件指纹不再作为唯一判据，只有读回确实缺记录才判失败。同时，单条消息永久失败只在自身轮次可见，不再把整群水位和后续批次一起卡死；同群新批次可以在失败消息之后继续采集。

0.26.0 起，Worker 线程有监督补员：线程异常退出会在下一轮调度（≤10 秒）按槽位重建，并在健康快照 `worker_supervisor` 记录重启次数、时间和最近退出原因；服务不会再因为单个线程消失就长期少一个并发槽。并发上限可在工作台在线调整，扩容立即生效，缩容立即限制领取量、多余线程完成当前租约后闲置，重启后释放。同版新增 `handoff/build_manifest.py`，用于把“解析必须读到的规范文件”指纹成清单，换 Agent 时可用 `--check` 证明读到同一版本。

0.25.4 起，无价现舱、停收、询舱和订舱需求有独立的事实保留路径：分类判 `noise` 时由确定性业务词纠偏；抽取和盘点可以使用 `section_role=inquiry + _table=space`；coverage 将带明确港口/航线/服务范围的 inquiry space 视为产品；抽取漏掉时可由独立盘点补回 space。参考表和“可能甩货”等预判仍不生成产品。

0.25.0 起，Trace 质量告警可进入持久自动工单：`OPEN → CLAIMED → DIAGNOSED → REPLAYING → CLOSED/ESCALATED`。工单保存领取、诊断和回放事件；Codex 只读诊断并生成 `packet.json`。自动回放只允许 `agent_timeout`、`provider_throttled`、`technical_failure`、`execution_stall`，且诊断必须为技术问题；价格、港口、日期、船司和业务歧义一律转人工。安全回放按失败阶段重开该阶段及下游，已有 `pending_ids`、`submission` 或送审/读回成功回执时拒绝自动重放。只有回放后的 run 真正 `DONE` 且同类告警消失才允许 `CLOSED`；run 为 `FAILED / PARTIAL_REVIEW / NEEDS_REVIEW / MISSING` 时一律 `ESCALATED`。

0.24.1 起，候选只有合法开始日、但明确截止日不存在时（例如原文 `11.16--11.31`），不再因 `day is out of range` 阻断整张报价。系统保留原文到备注、清空非法截止日、标记日期待核，并继续处理其他产品字段；不会把 `11.31` 猜成 `11.30`。非法开始日、倒置区间和多周歧义仍按原规则阻断。

0.23.0 起，群级拉取回执改为消息 ID 账本：DWS 返回集合会被拆成本轮选择、已提交、已有任务、窗口外、显式跳过和延后处理，所有 ID 必须解释完后才允许对账；同一响应出现重复消息 ID 直接拒绝。群对账同时核对子任务的 messageId 集合，不再只比较数量，并汇总逐消息终态和来源/识别/读回数量。Trace 质量告警按消息轮次去重，已确认且签名未变化的告警移出活动池，显示为已确认；任务状态或错误签名变化后告警自动重开。技术问题与业务问题分开计数，历史已确认问题仍保留在轮次详情中。

0.20.0 起，运行工作台新增识别质量告警：近 24 小时的 `FAILED / PARTIAL_REVIEW / NEEDS_REVIEW / HELD` 以及执行租约过期的 `RUNNING` 会按 `识别错误、识别缺失/漏项、复核驳回、归一错误、交付不完整、执行卡死` 分类。技术失败进一步从业务识别错误中拆出 `429 限流、认证失败、Agent 超时、结构化输出契约失败`，避免把模型通道问题当成识图能力不足。顶部红色告警条、`需检查` 指标和运行面板同时显示；告警可按阶段打开对应轮次，历史未结问题单独汇总，不把 partial 当正常完成。同期统一五个柜型枚举，`40GP` 与 `40HQ/HC` 同价也独立保留；复合免期按合计天数核对。

0.19.4 起，覆盖检查允许同一图片上下重复段：商业身份相同、仅来源行号不同的重复格按同一产品覆盖，不再误报 partial；来源视图同时按消息和运价/舱位类型拆卡。

0.19.3 起，40GP/40DC/40DV 与 40HC/HQ 统一进入 `40HQ/HC` 价格档，同时用 `柜型细分=40GP` 保留原始 40 尺子型并参与产品身份。40GP 与 40HC 不同价时会并列为两个条目并通过校验，不再互相覆盖；真正无法识别的其他柜型仍显示“柜型未识别 + 原柜型 + 价格 + 原因”。

0.19.2 起，`T/T航程` 只保存非负整数；`18-25`、`18~25` 等范围不再写入整数栏，而是清空该栏并在备注保留原值，避免页面数字框显示空白但后台仍因范围值校验失败。

0.19.1 起，部分交付遇到主数据未命中但原文明确的船司代码时不再清空船司；代码会保留到待审提交，先走规范名和别名唯一命中，未命中时再由台账按带溯源的新船司代码登记。`TRI` 已按人工修正证据吸收为 `TRL` 的别名。

0.19.0 起，历史回补可先运行独立有效期预检，只跳过纯文本中能唯一证明已过期的消息；图片、文件、引用、日期冲突和无法证明的内容全部保留。历史批次通过独立白名单推进自己的游标，不读取或改写实时水位。

0.18.7 起，独立盘点中的 `11/08/2026`、`11/14/2026 18:00` 等月/日/四位年份格式可直接归一为 ISO 日期，不再因日期格式差异阻断 coverage。

0.18.6 起，多船期候选与独立盘点按每个明确 ETD 拆成单船期产品；盘价格没有实际箱量时不再默认补 `箱量=1`，箱量和箱型箱量保持原文证据。

0.18.5 起，一条 `ETD 7, 8, 10, 11 NOV` 会在 coverage 前后展开为四个具体船期：候选与独立盘点都按 2026-11-07/08/10/11 四行对账，台账最终保留四条单船期产品。

0.18.4 起，候选与独立盘点的来源行对齐支持 `text:n`/`text:n-m`；文本消息模型行号漂移时，只要产品键唯一匹配，就采用盘点来源范围。

0.18.3 起，同一来源行由多个明确 ETD 展开出的候选会统一折叠为一个多船期产品：ETD 留空，备注保留完整日期列表，coverage 只核对同一格产品。

0.18.2 起，`ETD 7, 8, 10, 11 NOV` 这类多个明确开船日不再阻断 coverage：单值 `船期ETD` 留空，备注保留 `多船期:...`，有效期和产品继续送审。代码修复后的 `PARTIAL_REVIEW` coverage 也允许按同一原证据重跑。

0.18.1 起，裸 `20FT/40FT/45FT` 按柜型尺寸排除；`21FT` 及 1-30 范围内其他数字按免期。复合免期按合计天数（FT7+7=14、免柜14+7=21），免期上限为 30 天。

0.16.5 起，消息开头的 `11.-7` 这类紧凑月份区间按有效期 `11 月 1 日至 7 日` 处理，不再误放进 ETD 后阻断整条消息；文本来源证据允许 `text:1-2` 连续行范围。两项修复用于恢复真实 CMA/Ningbo 和 COSCO 现舱消息，恢复结果只进待审核。

0.16.4 起，宁波舱位滚动更新群的“带价现舱”按群规范执行运价 + 舱位双入：金额只写运价，同一产品另生成不带价格的舱位标记。仅限明确识别为 `现舱` 的带价候选，不把普通价格表强行扩成舱位。

0.16.3 起，Trace 根列表在“全局最近 100 个批次”之外，还会保留每个群最近 5 个批次，避免长期安静或卡住的群从左侧消失。DWS 引用消息重复携带当前消息的图片 owner 时，以当前消息资源为准确认归属，不再把正常引用图片误判成元数据冲突并锁死整条群 lane。

0.16.2 起，来源行证据支持连续范围 `image:1:row:9-10`；覆盖时范围内单行可作为同一候选证据，连续同产品现舱行会合并箱量并保留完整来源范围。候选源行漂移时，会按同目的港/柜型/价格/船名航次/ETD 对齐独立盘点行，并可由唯一来源行补齐目的港；完全相同的来源行产品去重。该规则修复了上海中印红等表格中模型正确合并、但证据契约拒收的问题。

0.16.1 起，英文单日期支持两位年份，`31-Oct-26` 和 `7-Nov-26` 不再被区间解析器误读。独立盘点中出现 `SEA` 基准列时，`MFR`、`PSS`、`ALL IN` 及同列构成价只作为派生证据，不参与主海运费覆盖；一格多港如 `BRPEC/BRSUA/BRSSA` 在覆盖前按来源行机械展开。

0.16.0 起，Trace Studio 的“来源”检查器会显示批次内群文件，列出工作表并提供解析文本预览；“打开原文件”按轮次和固化路径读取，不接受任意文件路径。`.xlsx` 不依赖浏览器插件渲染原表格，原件可打开或下载，页面内展示解析后的单元格文本。

0.15.0 起，RF/40RF 冷藏箱暂不录入。抽取候选、独立盘点、coverage 和 partial delivery 会排除能确认的 RF 行；同图普通柜型继续进入待审。RF 原图和来源证据仍保留，未来启用冷藏箱时再单独扩展契约。

0.14.3 起，Karachi 的 OCR 变体 `KARACHI S`、`KARACHI-S`、`KARACHI K`、`KARACHI(S),PAKISTAN`、`PKKHI` 在字段归一和覆盖比较前统一折叠为标准港 `Karachi`，并清除 S/K 目的码头。该规则全局生效，不再要求业务选择 South/K 码头。

0.14.2 起，数字日期允许使用中文日/号后缀，例如 `11.6号`、`11.10号`、`2026.11.6日`。这些写法在 ETD 字段中先机械去除单位后缀再转 ISO，不再因日期格式差异把已经识别的产品从 partial delivery 中排除。

0.14.1 收紧后的覆盖匹配允许更具体的价格分类覆盖盘点中的一般分类（如“偏点收货”覆盖“收货”），并支持 `10-29晚1` 这类带航次时段后缀的明确日期，避免已提交主价被误记为 partial 或漏行。

0.14.0 起，抽取和独立盘点都显式输出 `目免`。`Free time / Freetime / FT / 目免 / 免柜 / 免箱` 后紧邻的明确整数天数由 Agent 识读，并在台账转换前做确定性兜底；`FT 4+12` 取首个免期 4、完整原文留备注。多值冲突、并列免期、局部条款未绑定产品或只有费用/72小时时效时留空，不猜。全文兜底只用于同一船司/港口/船期/服务/码头/船名航次的产品多柜型；不同目的港或重复同柜型不共享免期，也不覆盖已有明确值。

0.12.3 起，覆盖检查不再要求候选与独立盘点的全部维度逐字相同：盘点明确写出的字段必须匹配，盘点缺失的 ETD 等细化维度允许由候选补足；候选使用已登记港群时可覆盖同一盘点的成员港，但群外港口和没有任何盘点依据的候选仍会失败。单周日期补充 `W45`、`week45` 写法，中文日期补充“号/省略日”写法，英文日期补充带年份、时间和星期注记的常见形式。XLSX/XLSM 文件改用标准库 ZIP/XML 解析，不再依赖 `openpyxl`。

0.11.1 起，Trace 生产树固定为一群一行，不会因为每次拉取或历史批次而重复增加群记录。当前轮次和历史待检查轮次挂在同一个群下，历史问题通过“历史待检查批次”入口查看；群行单独显示最近一次成功拉取时间，尚未拉取和正在拉取使用明确文案，不用创建时间冒充。点选消息子轮次后群列表保持展开，并用独立选中态标出当前条目；群节点显示动态工作阶段，消息子项显示可读摘要、拉取时间、消息时间以及“已完成/已入库/当前阶段”状态。选中消息以详情任务状态覆盖可能滞后的群摘要，`WORKING / COMPLETED / INGESTED` 在左树、标题、链路节点和待审输出使用同一口径。顶部混合状态筛选改称“处理中”，实时队列计数排除已取消历史回填。右侧用“上次水位 → 本次拉取 → 当前水位”三级时间线替代技术 ID，完整展示拉取范围、消息时间范围和未推进原因。单群“立即解析”会持久保存所选群，手动触发合并同群未开始轮次后置顶队列，前端打开新任务并明确提示已入队等待 Worker。

“需检查”中的已结束轮次可直接“标记已处置”，填写说明并记录当前任务状态签名；处置不会把失败任务伪装成成功，只从待检查列表移除。后续任务状态、阶段或错误变化会使处置失效并重新出现在需检查列表。

0.10.0 起，抽取向导和独立盘点输出 `currency`，台账转换为 `币种`；原文未注明时默认 USD，EUR/CNY 等原币金额直接保留，不再用“见原图”占位。

0.9.21 起，Windows 下 DWS、水位脚本、登录探测和旧采集流水线的所有子进程统一使用 `CREATE_NO_WINDOW`；外部办公入口隧道改由 `wscript //B` + 零窗口 VBS 启动，定时重复触发也不再闪 PowerShell 控制台。

0.9.20 起，部分交付只把 `section_role=product` 的候选写入待审。提单清单、船期参考表、Local 费用和询价等 `reference/local_charge/inquiry` 分区只保留在来源证据和排除清单，不得转换成可检索、可放行的舱位或运价。

0.9.19 起，引用消息中的图片只下载为看板展示副本并计算 SHA-256，不进入 vision、extract 或独立盘点；只有本条消息自己的图片参与解析。引用图片下载失败不阻塞本条业务，引用正文仍可用于补充/修订上下文。

0.9.3 起，Agent 子进程失败会写入脱敏 `failure.json`；模型网关返回 404“model not supported”时按配置故障熔断 Worker。0.9.4 增加裸日期自动补月和未绑定周次降级备注。0.9.5 将无法安全自动修复的业务歧义自动转为 `NEEDS_REVIEW`。0.9.6 增加来源分区。0.9.7 在 Trace Studio 中提供就地处置。0.9.8 统一船名航次格式。0.9.9 将判噪回执纳入群级对账。0.9.10 增加业务失败的部分解析交付与 `PARTIAL_REVIEW_COMPLETE` 正常对账终态。0.9.11 将带价现舱统一为同源运价 + 舱位双入，并拆分两类专属字段。0.9.12 修复无效港名归一后部分候选身份碰撞，保留原始值并完成唯一待审读回。0.9.13 让技术失败待核携带已完成阶段、产品/盘点数量和事实摘要。0.9.14 在 extract 已成功而后续阶段技术失败时保留已有产品并形成带 technical 标记的可见部分待核。0.9.15 在 Trace Studio 展示全部消息子轮次并按多列排布，补齐中文部分解析状态，修正父轮次“需检查”统计，并支持从群链路直接下钻到消息条目链路再返回。

运行形态是单个本机常驻服务，内部包含工作日 09:00–13:59 每小时、14:00–18:59 每 30 分钟运行的 Asia/Shanghai 调度器，默认 3 个 Worker 执行线程和同一进程内的 Trace Studio HTTP 服务。周末不拉取，B 分片相对 A 延后 5 分钟。服务直接生成幂等触发并写入持久 SQLite 队列，不依赖 Windows 计划任务、`schtasks`、Codex 自动化时钟或外部守护器。调度配置每个 tick 重新读取，修改 `config/schedule.json` 即可热更新时段和启停，已入队任务不受影响。

```text
python orchestrator.py start-service --codex <CodexCLI> --dws <DWSCLI> --port 8797
python orchestrator.py service-status
python orchestrator.py stop-service
```

`start-service` 使用当前 Windows 用户的回环 HTTP、`worker.lock` 单实例锁和脱离终端的服务进程，启动后必须看到真实线程心跳才返回；`stop-service` 只写优雅停止请求并等待退出，不调用进程强杀。`worker-health.json` 记录上次调度、下一槽位、Worker 线程、队列计数和 DWS 状态，`service.log` 保存分级运行日志，`/api/health` 返回同一服务快照。DWS 认证失败只记录固定安全原因，不保存 CLI 原始诊断或凭据。原 `serve` 只用于只读审查；不能与 `service` 同时占用同一控制库和端口。

首次切换生产前必须停止旧 `serve`，确认 DWS 已由原账号重新授权；在调度窗口内启动会立即按当前槽位入队。legacy prompt/pipeline 保留为历史恢复入口，不能和新服务同时采集同群。

`/api/runtime/trigger` 的 JSON 可选 `message_id`。指定时只允许该群当前最旧未登记消息，已存在于控制库的水位边界会先过滤；不合规请求拒绝，避免 canary 水位越过缺口。

固定历史窗口使用 `enqueue-history`；它完成后只推进 `history-backfill.json`，不调用实时 watermark。

群阶段：pull → fanout → reconcile → watermark。每条消息独立持久子轮次：prepare → classify → vision（有图才执行）→ extract → inventory → coverage → audit → normalize → validate → submit → readback。父轮次等待子轮次时不占worker；同群后轮不能越过前轮。默认并发3，租约120秒，10秒续期；基础设施3次尝试，30秒间隔；业务最多一次来源重读。业务失败会把已识别产品写成带“部分解析待核”标记的待审行并逐条读回，再写精确 review issue；没有可用产品时仍写可见待核。回执确认后子轮次进入 `PARTIAL_REVIEW_COMPLETE`，下游完整解析阶段软跳过，父批次可正常对账并推进水位；该终态不证明解析完整，也不自动放行。

fanout 自身是机械拆消息阶段，不是大模型阶段。0.16.5 起，fanout 业务失败会保留成功 pull 结果并自动重试两次，恢复指导会传给后续所有模型阶段；重试期间同群下一轮可以先 pull。两次重试仍失败时，原始消息逐条写入待审核的“待核问题”，父批次以 `PARTIAL_REVIEW_COMPLETE` 收口，不再让新拉取永久停在 `QUEUED`。归属不确定的图片只展示、不解析。

原文、引用原文、真实时间、发送人ID和消息ID保留。原图先取得唯一文件并复制到轮次快照，逐阶段核对SHA256；引用图片使用图片所属原消息ID下载。群知识包含全局文件、共享规范、本群规范和知识。独立盘点不看解析结果；机械覆盖先权威解析港口名称和机械转换日期，再逐产品对账。相同报价的运价/舱位字段并集只产生一行，冲突不合并。

台账写入仅预校验→POST /api/pending（保留其他来源与已存在来源行）。回执不明确时下次先查询实际条目，只补缺项；读回核对台账自身产品指纹和原文来源，不能用条数凑覆盖。预校验不通过的源事实可送入待审核，不能自动放行。读回完毕才锁内比较原水位并提交，任何并发变化都保留原交付回执而不越过。

Worker 默认模型 gpt-6-sol；gpt-5.6-luna 在真实报价测试多次产生空价、重复行和船期扩张，未用于正式接管。保留用户配置的提供方，不输出凭据、不使用 `--ignore-user-config`。整个服务用 OS 文件锁保证单实例；每个 Agent 阶段仍启动独立 Codex 子进程，模型或命令异常不会改写已持久化来源和队列。

当前 Codex CLI/提供方可能不支持 `--output-schema`。Agent 不再依赖该参数，而是把同一 JSON Schema 嵌入只读 Prompt，严格解析最终 JSON，再由本地 `validate_schema` 做字段和类型校验。认证失败只从 stderr 的明确 401/403 标记识别，不能搜索长 Prompt，以免业务文本中的“401/403”造成误报。

审查工作台：[Trace Studio](http://127.0.0.1:8797/studio)。页面以可拖拽、滚轮缩放的无限画布为主体，生产树只作为入口；轮次标题、进度、恢复操作和高密度监测明细集中在画布右侧浮动工作坞，不占用画布下方空间。悬停节点时在节点旁显示单一综合列表，集中呈现状态、耗时、尝试次数、阶段指标、摘要和异常；列表鼠标穿透，移开即收起，不会阻挡节点点击。中央 Trace Map 使用节点和动态曲线表达证据、AI 阶段、机械门禁与待审输出，群级轮次会展开消息分支；右侧用紧凑键值行、阶段指标、异常块和事件摘要展示详情，来源、证据、输出和事件通过标签切换。SSE 先发 `sync_ready` 序号，再以全局 event seq 通知变化；浏览器使用 `Last-Event-ID` 自动续传，整页所有组件从同一轮次快照原子刷新。恢复操作只允许既有 `resume`、`recheck_inventory`、`recheck_source`，经 `/api/trace/action` 提交。

工作坞“运行”标签提供统一控制面：DWS 登录状态和一键浏览器授权、内部调度窗口及下一 A/B/C/D 槽位、最近持久触发、模型与 Worker 容量、线程状态、当前任务和队列状态。`GET /api/runtime` 每 5 秒刷新；`POST /api/dws/login` 只启动 `dws auth login --recommend`，登录态后台轮询，不接收或回显凭据。点击触发器或正在执行的任务可直接定位到对应 Trace 轮次。只读 `serve` 也支持 DWS 授权和调度预览，但不会启动调度器或 Worker。

“运行”标签可以直接编辑并保存内部调度和工作进程：启停调度、Tick、工作日、A/B/C/D 偏移、时间窗，以及 Worker 领取开关、模型、并发、Codex/DWS CLI。调度、Worker 领取、模型和 Codex CLI 在常驻 `service` 中即时生效；新模型从下一个 Agent 阶段开始使用，当前已启动的模型子进程不会被中断。并发数仍需重启服务后生效。`config/schedule.json` 和 `config/runtime.json` 是持久化真源，`POST /api/runtime/schedule`、`POST /api/runtime/worker` 只做校验和原子保存，不接受任意命令。完整 15 阶段执行链会同时展示阶段、执行者类型和代码模块；Agent 阶段仅指临时 Codex 子进程，机械门禁和台账 IO 不调用模型。

“单群立即解析”允许从已登记群聊中选择一个群并创建唯一手动触发；`POST /api/runtime/trigger` 复用同群未开始的自动轮次并将该轮次置顶，没有可复用轮次时才创建新父轮次，不修改自动调度开关。Worker 暂停时拒绝触发；Worker 启用时仍按既有并发、同群保序、依赖和待审边界执行。

维护命令（--runtime位于子命令前）：

```text
python orchestrator.py enqueue-production --shard A --trigger-key unique-trigger
python orchestrator.py enqueue-production --shard A --only <slug> --message-id <oldest-message-id> --trigger-key unique-canary
python orchestrator.py enqueue-history --only <slug> --history-start "2026-10-19 00:00:00" --history-end "2026-10-22 17:36:00" --batch-size 3 --trigger-key unique-history
python orchestrator.py enqueue-history --only <slug> --history-start "2026-10-21 00:00:00" --history-end "2026-10-30 23:59:59" --batch-size 3 --message-plan ops/reports/history-20261021-20261030/preflight.json --trigger-key unique-history
python preflight_history_validity.py
python continue_history_backfill.py --batch-size 3
python orchestrator.py service --codex <既有CodexCLI> --dws <既有DWSCLI>
python orchestrator.py start-service --codex <既有CodexCLI> --dws <既有DWSCLI>
python orchestrator.py service-status
python orchestrator.py stop-service
python orchestrator.py issue-scan
python orchestrator.py issue-list
python orchestrator.py issue-show --id <工单ID>
python orchestrator.py issue-process --auto --invoke --repair --id <工单ID>
python orchestrator.py issue-reconcile --scan
python orchestrator.py resume --run-id <失败轮次>
python orchestrator.py resume --run-id <覆盖失败轮次> --recheck-inventory
python -m unittest test_schedule test_service_control test_runtime_control test_production test_orchestrator -v
```

Trace 的 Windows 自启动与巡检由 `FreightOrchestratorWatchdog` 管理。任务必须注册在当前 YQN 交互式会话，不能改到 SYSTEM，否则 Codex、DWS 和用户级授权路径可能不可用。登录后 30 秒检查一次，之后每 5 分钟探测 8797 `/api/health`；健康时直接退出，异常时才调用既有 `start-service`。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\freight-orchestrator\register-watchdog-task.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ops\freight-orchestrator\register-watchdog-task.ps1 -Apply
```

resume只重启失败阶段，不抹掉成功产物。recheck-inventory仅用于已定位和修复执行规则后的维护恢复，不自动追加业务重读预算。人工编辑/已审核产品存在差异时读回阻止自动覆盖，需维护处理。

`issue-process` 的自动回放不是业务修复入口：它只恢复可证明未送审的技术失败阶段；`--repair` 不表示自动修改价格、港口、日期或主数据。真实端到端关闭要求 Worker 实际完成回放且原告警消失，未满足前不会把工单伪装成 `CLOSED`。

2026-10-12恢复补充：`resume --run-id <轮次> --reread-source`仅用于代码/契约已修复且未送审的coverage/audit/normalize失败轮次；重新执行extract及后续阶段，保留prepare/原图/源消息、历史阶段产物和已消耗的业务重读预算。已送审或正在运行的轮次拒绝重读。此维护入口不由自动触发调用。

名称解析按原词去重并以台账接口200项上限分块；两端日期先执行同一转换，有效期允许明示单周/区间，ETD只允许单日。原文明示不同箱型箱量与箱数的舱位分配保留独立条目，真正重复或冲突继续阻塞。TEU/FEU不直接换算实际箱数；ETA和还空箱条款保留备注。DWS登录态失效显示固定的重新授权原因，不落原始认证诊断。

不同提单/物理行使用 `_source_row`（解析）与 `source_row`（独立盘点）对账：优先 `bill:<原始提单号>`，否则 `image:<图序>:row:<含表头物理行号>` 或 `text:<原文行号>`。进入台账时仅通过已有备注字段保留 `来源行=`，不新增业务接口字段；同一来源行重复仍报错。截断港名不补尾，完整国家后缀两端原样保留；所有主数据映射仍走统一接口，不凭前缀猜港。

原图下载归属取DWS资源的 `download.arguments.message-id`；历史排队源在prepare阶段从父轮次原始pull回执重建归属，验证原文、时间和资源集合一致，只改图片owner并保存恢复回执。回复业务消息ID不改变。失败通知网络异常记录日志，但不能杀死执行线程、留下“只有健康心跳”的假在线。

旧 8796 Agent 监控已弃用，不再由自启动或恢复脚本唤醒。完整生产队列、Worker 心跳和业务状态统一在 8797 Trace Studio 查看。

边界：永久失败会阻塞该群水位，但常驻服务和其他群继续工作；恢复需先修正具体原因，再 resume。尚未引入无依据的强制 DONE/自动批准。

成功POST待核报告保留本地review-issue.json；完整来源读回后允许凭该回执结案，严格核对原文、pending状态、完整ID集合和产品指纹，结案失败重试。历史无回执保持open，不访问受限GET、不猜覆盖。日期同时接受原文明示中文年月日/月日，不接受可能等修饰。
