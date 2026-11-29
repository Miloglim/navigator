# review-bench 口径基准集

用途只有一个：**证明另一个 Agent 判得和你一样，而不是看起来一样**。
同一批真实难例，同一份产出格式，逐字段比对，加机械闸门。

## 一个用例长什么样

`cases/<群slug>/<消息ID>/`

| 文件 | 谁写 | 说明 |
| --- | --- | --- |
| `input.json` | `make_case.py` | 原文、引用、发送人、图片清单，全部来自编排器留档 |
| `baseline.json` | `make_case.py` | 当时引擎的抽取结果，**不等于正确**，只用于回归对比 |
| `images/` | `make_case.py` | 原图（按 SHA-256 命名，扩展名按文件头还原） |
| `meta.json` | `make_case.py` | run id、取用时间、`status`、是否缺图 |
| `expected.json` | **人** | 人工最终结论，唯一真值 |
| `actual.json` | 被测 Agent | 待验收的产出，格式与 `baseline.json` 相同 |

`expected.json` 只能来自人工结论、已放行记录或已确认的群规范，脚本不生成、模型不自产。
没有 `expected.json` 的用例只算"已收料"，不参与验收（`--all` 会跳过）。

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

退出码 0 才算过。报告分四段：缺失、多余、字段差异、规则违规。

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
