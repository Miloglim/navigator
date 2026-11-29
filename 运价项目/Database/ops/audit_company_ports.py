"""Read-only comparison of active local ports with company port candidates."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime
from difflib import SequenceMatcher
import json
import re
from pathlib import Path
import sys
import time
import unicodedata

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import postgresdb
from core.company_rates_contracts import COMPANY_RATE_HTTP_TIMEOUT_SECONDS
from ops.company_credentials import CompanyCredentialStore
from ops.company_rates import CompanyRateRuntime
from services.company_rates import build_port_match_request, local_mapping_profile, select_exact_port


DEFAULT_WORKERS = 4
DEFAULT_VARIANTS = 3
DEFAULT_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 0.5
NEAR_NAME_THRESHOLD = 0.8
LOCODE_PATTERN = re.compile(r"^[A-Za-z]{2}[A-Za-z0-9]{3}$")


def now_text() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log(level: str, message: str) -> None:
    print(f"[{now_text()}] [{level}] [company-port-audit] {message}", flush=True)


def normalized(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text.casefold())


def values(row: dict) -> set[str]:
    return {normalized(row.get(key)) for key in row if normalized(row.get(key))}


def split_aliases(value: object) -> list[str]:
    return [part.strip() for part in re.split(r"[,，;；]", str(value or "")) if part.strip()]


def classify(local: dict, company: dict) -> dict:
    local_names = values({key: local.get(key) for key in ("name", "name_en", "name_cn")})
    company_names = values({key: company.get(key) for key in ("enName", "name", "cnName")})
    aliases = values({key: alias for key, alias in enumerate(split_aliases(local.get("aliases")))
                      if not LOCODE_PATTERN.fullmatch(alias)})
    local_code = normalized(local.get("locode_ref"))
    company_code = normalized(company.get("code"))
    canonical_match = bool(local_names & company_names)
    alias_match = bool(aliases & company_names)
    if local_code and company_code:
        code_status = "same" if local_code == company_code else "different"
    elif local_code:
        code_status = "company_missing"
    elif company_code:
        code_status = "local_missing"
    else:
        code_status = "both_missing"
    return {
        "name_status": "canonical" if canonical_match else "alias" if alias_match else "other",
        "code_status": code_status,
    }


def company_port(row: dict) -> dict:
    return {
        "id": row.get("id"),
        "code": row.get("code"),
        "name": row.get("enName") or row.get("name"),
        "cn_name": row.get("cnName"),
        "country": row.get("countryCode") or row.get("country"),
    }


def candidate_evidence(port: dict, candidates: list[dict]) -> dict:
    local_code = normalized(port.get("locode_ref"))
    local_name = normalized(port.get("name"))
    exact_code = [row for row in candidates if local_code and normalized(row.get("code")) == local_code]
    similar = []
    if local_name:
        for row in candidates:
            names = [str(row.get(key) or "") for key in ("enName", "name", "cnName")]
            score = max((SequenceMatcher(None, local_name, normalized(name)).ratio() for name in names), default=0)
            if score >= NEAR_NAME_THRESHOLD and row not in exact_code:
                similar.append((score, row))
    similar.sort(key=lambda item: item[0], reverse=True)
    return {
        "same_code": [company_port(row) for row in exact_code],
        "similar_name": [company_port(row) for _score, row in similar[:5]],
    }


def audit_port(port: dict, user_id: int, runtime: CompanyRateRuntime,
               max_variants: int, attempts: int) -> dict:
    profile = local_mapping_profile(port["name"], "port", [port])
    tried = []
    last_error = ""
    observed: dict[object, dict] = {}
    for variant in profile["variants"][:max_variants]:
        tried.append(variant)
        candidates = []
        for attempt in range(1, attempts + 1):
            try:
                candidates = runtime._post(build_port_match_request(user_id, variant))
                if not isinstance(candidates, list):
                    raise ValueError("公司港口响应格式不正确")
                break
            except ValueError as error:
                last_error = str(error)
                if attempt < attempts:
                    time.sleep(RETRY_DELAY_SECONDS)
        if not candidates:
            continue
        for candidate in candidates:
            if isinstance(candidate, dict) and candidate.get("type") == 11:
                observed[candidate.get("id") or json.dumps(candidate, sort_keys=True)] = candidate
        for candidate in candidates:
            if not isinstance(candidate, dict) or candidate.get("type") != 11:
                continue
            try:
                selected = select_exact_port(
                    variant,
                    candidates,
                    profile["codes"],
                    profile.get("country", ""),
                    profile.get("identities", ()),
                )
            except ValueError as error:
                last_error = str(error)
                continue
            comparison = classify(port, selected)
            return {
                "status": "matched",
                "matched_variant": variant,
                "tried": tried,
                "comparison": comparison,
                "company": company_port(selected),
            }
    evidence = candidate_evidence(port, list(observed.values()))
    sample = [company_port(row) for row in list(observed.values())[:5]]
    return {
        "status": "error" if last_error.startswith("公司接口") else "no_match",
        "matched_variant": "",
        "tried": tried,
        "comparison": {},
        "company": None,
        "candidates_sample": sample,
        "candidate_evidence": evidence,
        "error": last_error,
    }


def duplicate_company_ids(rows: list[dict]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for row in rows:
        company = row.get("result", {}).get("company")
        if not company or company.get("id") is None:
            continue
        grouped.setdefault(str(company["id"]), []).append(row["local"]["name"])
    return {key: names for key, names in grouped.items() if len(names) > 1}


def write_mapping_csv(report: dict, path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "local_name", "local_name_en", "local_name_cn", "aliases", "locode_ref", "country",
            "status", "company_id", "company_code", "company_name", "matched_variant",
            "name_status", "code_status", "same_code_candidates", "similar_name_candidates", "error",
        ])
        writer.writeheader()
        for row in report["rows"]:
            local = row["local"]
            result = row["result"]
            company = result.get("company") or {}
            comparison = result.get("comparison") or {}
            evidence = result.get("candidate_evidence") or {}
            writer.writerow({
                "local_name": local.get("name") or "",
                "local_name_en": local.get("name_en") or "",
                "local_name_cn": local.get("name_cn") or "",
                "aliases": local.get("aliases") or "",
                "locode_ref": local.get("locode_ref") or "",
                "country": local.get("country") or "",
                "status": result.get("status") or "",
                "company_id": company.get("id") or "",
                "company_code": company.get("code") or "",
                "company_name": company.get("name") or "",
                "matched_variant": result.get("matched_variant") or "",
                "name_status": comparison.get("name_status") or "",
                "code_status": comparison.get("code_status") or "",
                "same_code_candidates": json.dumps(evidence.get("same_code") or [], ensure_ascii=False),
                "similar_name_candidates": json.dumps(evidence.get("similar_name") or [], ensure_ascii=False),
                "error": result.get("error") or "",
            })


def markdown_report(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# 公司港口名称核对",
        "",
        f"- 生成时间：{report['generated_at']}",
        f"- 启用港口：{summary['total']}",
        f"- 匹配：{summary['matched']}（规范名一致 {summary['canonical']}，仅别名一致 {summary['alias']}，名称证据其他 {summary['other_name']}）",
        f"- 严格未匹配：{summary['no_match']}",
        f"- 接口错误：{summary['error']}",
        f"- LOCODE 不一致：{summary['code_different']}",
        f"- 严格未匹配但有同编号候选：{summary['no_match_same_code']}",
        f"- 严格未匹配但有高相似名称候选：{summary['no_match_similar_name']}",
        f"- 严格未匹配且无可用候选：{summary['no_match_no_candidate']}",
        f"- 公司编号重复：{len(report['duplicate_company_ids'])} 组",
        "",
        "## 需要核对",
        "",
        "| 本地港口 | 本地 LOCODE | 状态 | 匹配输入 | 公司港口 | 公司编号 | 说明 |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in report["rows"]:
        result = row["result"]
        company = result.get("company") or {}
        comparison = result.get("comparison") or {}
        if result["status"] == "matched" and comparison.get("name_status") == "canonical" and comparison.get("code_status") == "same":
            continue
        local = row["local"]
        company_text = " / ".join(part for part in (company.get("name"), company.get("code")) if part)
        notes = []
        if result["status"] != "matched":
            if result.get("error"):
                notes.append(result["error"])
            evidence = result.get("candidate_evidence") or {}
            same_code = evidence.get("same_code") or []
            similar_name = evidence.get("similar_name") or []
            if same_code:
                notes.append("同编号候选：" + "、".join(
                    f"{item.get('name') or ''}({item.get('code') or ''})" for item in same_code[:3]
                ))
            elif similar_name:
                notes.append("相似名称候选：" + "、".join(
                    f"{item.get('name') or ''}({item.get('code') or ''})" for item in similar_name[:3]
                ))
            else:
                notes.append("未找到可用候选")
        if comparison.get("name_status") == "alias":
            notes.append("仅别名与公司名称一致")
        if comparison.get("name_status") == "other":
            notes.append("公司名称与本地规范名/别名不同")
        if comparison.get("code_status") == "different":
            notes.append("LOCODE 不同")
        elif comparison.get("code_status") in {"company_missing", "local_missing", "both_missing"}:
            notes.append("LOCODE 未成对返回")
        lines.append("| {local} | {locode} | {status} | {variant} | {company} | {company_id} | {notes} |".format(
            local=str(local.get("name") or "").replace("|", "\\|"),
            locode=str(local.get("locode_ref") or "").replace("|", "\\|"),
            status=result["status"],
            variant=str(result.get("matched_variant") or "").replace("|", "\\|"),
            company=company_text.replace("|", "\\|"),
            company_id=company.get("id") or "",
            notes="；".join(notes).replace("|", "\\|"),
        ))
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare active local ports with the company system")
    parser.add_argument("--output", type=Path, help="report directory")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--variants", type=int, default=DEFAULT_VARIANTS)
    parser.add_argument("--attempts", type=int, default=DEFAULT_ATTEMPTS)
    parser.add_argument("--limit", type=int, default=0, help="audit only the first N ports")
    args = parser.parse_args()

    stored = CompanyCredentialStore().credentials()
    if not stored:
        raise RuntimeError("公司查价凭据尚未配置")
    connection = postgresdb.connect()
    try:
        ports = [dict(row) for row in connection.execute(
            "SELECT name,name_en,name_cn,aliases,locode_ref,country,active "
            "FROM ports WHERE active=1 ORDER BY name"
        )]
    finally:
        connection.close()
    if args.limit > 0:
        ports = ports[:args.limit]

    runtime = CompanyRateRuntime(
        lambda: None,
        environ={
            "YQN_DINGTALK_TOKEN": stored["token"],
            "YQN_USER_ID": str(stored["user_id"]),
        },
    )
    rows = []
    log("INFO", f"start ports={len(ports)} workers={args.workers} variants={args.variants}")
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(audit_port, port, stored["user_id"], runtime, args.variants, args.attempts): port
            for port in ports
        }
        for index, future in enumerate(as_completed(futures), 1):
            port = futures[future]
            try:
                result = future.result()
            except Exception as error:  # Keep one failed port from aborting the audit.
                result = {"status": "error", "matched_variant": "", "tried": [], "comparison": {},
                          "company": None, "error": str(error)}
            rows.append({"local": port, "result": result})
            if index % 25 == 0 or index == len(futures):
                log("INFO", f"progress {index}/{len(futures)}")

    rows.sort(key=lambda row: row["local"]["name"].casefold())
    matched = [row for row in rows if row["result"]["status"] == "matched"]
    name_counts = {key: sum(row["result"].get("comparison", {}).get("name_status") == key for row in matched)
                   for key in ("canonical", "alias", "other")}
    summary = {
        "total": len(rows),
        "matched": len(matched),
        "no_match": sum(row["result"]["status"] == "no_match" for row in rows),
        "error": sum(row["result"]["status"] == "error" for row in rows),
        "canonical": name_counts["canonical"],
        "alias": name_counts["alias"],
        "other_name": name_counts["other"],
        "code_different": sum(row["result"].get("comparison", {}).get("code_status") == "different" for row in matched),
        "no_match_same_code": sum(bool(row["result"].get("candidate_evidence", {}).get("same_code")) for row in rows
                                  if row["result"]["status"] == "no_match"),
        "no_match_similar_name": sum(
            not row["result"].get("candidate_evidence", {}).get("same_code")
            and bool(row["result"].get("candidate_evidence", {}).get("similar_name"))
            for row in rows if row["result"]["status"] == "no_match"
        ),
        "no_match_no_candidate": sum(
            not row["result"].get("candidate_evidence", {}).get("same_code")
            and not row["result"].get("candidate_evidence", {}).get("similar_name")
            for row in rows if row["result"]["status"] == "no_match"
        ),
        "http_timeout_seconds": COMPANY_RATE_HTTP_TIMEOUT_SECONDS,
    }
    report = {
        "generated_at": now_text(),
        "summary": summary,
        "duplicate_company_ids": duplicate_company_ids(rows),
        "rows": rows,
    }
    output = args.output or Path("ops") / "reports" / f"company-port-audit-{datetime.now():%Y%m%d-%H%M%S}"
    output.mkdir(parents=True, exist_ok=True)
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_mapping_csv(report, output / "mapping.csv")
    (output / "summary.md").write_text(markdown_report(report), encoding="utf-8")
    log("INFO", f"complete output={output} summary={json.dumps(summary, ensure_ascii=False)}")
    return 0 if not summary["error"] else 2


if __name__ == "__main__":
    sys.exit(main())
