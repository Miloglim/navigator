# review-bench 口径基准集

用途只有一个：**证明另一个 Agent 判得和你一样，而不是看起来一样**。
同一批真实难例，同一份产出格式，逐字段比对，加机械闸门。

## 一个用例长什么样

`cases/<群slug>/<消息ID>/`

| 文件 | 谁写 | 说明 |
| --- | --- | --- |
| `input.json` | `make_case.py` | 原文、引用、发送人、图片清单，全部来自编排器留档 |
| `extract.json` | `make_case.py` | **抽取阶段**快照。去重、合并、价格分类都在之后的阶段发生，所以它不等于最终产品集，也不等于正确结论 |
| `images/` | `make_case.py` | 原图（按 SHA-256 命名，扩展名按文件头还原） |
| `meta.json` | `make_case.py` | run id、取用时间、`status`、是否缺图 |
| `expected.json` | **人** | 人工最终结论，唯一真值 |
| `assertions.json` | **人** | 只写确认过的结论（条数、有无、字段包含），适合"知道 9 条、不知道每条价格"的场景 |
| `actual.json` | 被测 Agent | 待验收的最终产品集，格式同 `extract.json` |

`expected.json` 只能来自人工结论、已放行记录或已确认的群规范，脚本不生成、模型不自产。
一个用例有 `expected.json` 或 `assertions.json` 之一即可；两个都没有只算"已收料"。

`actual.json` 必须是**最终产品集**（送审或放库口径），不能拿 `extract.json` 充数——
抽取阶段还没去重、没合并同价档、没打价格分类，拿它比对只会得到阶段差异。

## 怎么用

```powershell
# 1. 收一条真实消息（只读 control.sqlite3，不动水位）
python ops/review-bench/make_case.py --cid <群cid> --mid <消息ID> --slug <slug>

# 2. 人工写 expected.json（用基线做草稿，逐条核）

# 3. 被测 Agent 跑完，把产出存成该目录下的 actual.json

# 4. 验收
python ops/review-bench/verify.py --case ops/review-bench/cases/<slug>/<消息ID>
python ops/review-bench/verify.py --all --json
```

最终产品集来自台账，按消息导出（只读 SELECT，在装了 psycopg 的服务机上跑）：

```powershell
python ops/review-bench/export_actual.py --mid "<消息ID>" --case ops/review-bench/cases/<slug>/<消息ID>
```

台账字段与抽取 schema 有两处命名差异，导出脚本已统一：`rates` 归一为 `rate`；`币种` 与 `currency` 两处都认。默认排除 `rejected` 记录（它们不在有效产品集里），需要留证时加 `--include-rejected`。

退出码 0 才算过。报告分四段：缺失、多余、字段差异、规则违规。
`--all` 只跑有 `actual.json` 的用例，缺的会单独打印"待跑 N 个"。

## 两种真值写法

`expected.json` 是逐行真值，字段全比对，最严格，但要求人工把每一档价格都确认过。

`assertions.json` 是结论式真值，适合"条数、有无、某字段必须包含"这类已确认但没逐行定价的场景：

```json
{"assertions": [
  {"id": "A1", "desc": "UNIFEEDER 段合计 9 条", "where": {"船司": "UNIFEEDER"}, "count": {"equals": 9}},
  {"id": "A2", "desc": "Sokhna 2 条", "where": {"目的港": "Sokhna"}, "count": {"equals": 2}},
  {"id": "A3", "desc": "旧价不得计入", "where": {"目的港": "King Abdullah Port"}, "kind": "absent"},
  {"id": "A4", "desc": "外配成本写进价格分类", "contains": {"价格分类": "外配成本"}, "count": {"min": 1}}
]}
```

`where` 精确匹配，`contains` 子串匹配，`count` 支持 `equals`/`min`/`max`，`kind` 支持 `exists`/`absent`。
每条都建议带 `_source` 指向群规范行号，方便复核。

## 比对口径

身份键是 `目的港 + 柜型 + 柜型细分`，同键内先按价格配对，再按顺序配对。
所以"同一港同一柜型但船司或船期不同"会落到字段差异，而不是被当成新增/缺失。
字段比对覆盖船司、ETD、海运费、币种、运输方式、箱量、箱型箱量、T/T、目免、船名航次、
有效期、目的码头、亏舱费及币种。

## 闸门自检

`cases/_gate/negative` 是构造样本（`_synthetic` 标记），故意写错六处：漏 40GP 同价档、
船司落回 UNIFEEDER、目的港混 VIA、缺币种、亏舱费无币种、ETD 一格多值。

```powershell
python ops/review-bench/verify.py --case ops/review-bench/cases/_gate/negative   # 必须不通过
python ops/review-bench/verify.py --self-test                                     # expected 对 expected，必须通过
```

闸门改坏的两个信号：负样本通过了，或自检不通过。

## 已知边界

- 本地留档的图片可能是 0 字节（采集后清理），这类用例 `meta.json` 会标 `images_missing`，
  只能在生产机重新取图后跑视觉链路；纯文本用例不受影响。
- `baseline.json` 是历史产出，含当时的模型判断，不能当答案抄进 `expected.json`。
- 这里不替代 `Database/docs/IPC契约.md` 的字段契约；字段改名以契约为准，本目录跟着改。
