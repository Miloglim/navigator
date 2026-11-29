"""Read-only audit for port, port-group and port-group alias mappings."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import sys

DATABASE = Path(__file__).resolve().parents[1]
if str(DATABASE) not in sys.path:
    sys.path.insert(0, str(DATABASE))

import manualdb
import postgresdb
from services.master_resolution import alias_list, fold_name, member_list


def _unique(values):
    return list(dict.fromkeys(str(value).strip() for value in values if str(value or "").strip()))


def _directions(kind):
    return {"pol", "pod"} if kind == "both" else {kind or "pod"}


def _group_scope(row):
    return (frozenset(member_list(row.get("members"))),
            frozenset(member_list(row.get("specials"))))


def audit_master(master):
    """Return definition-layer errors without reading or changing business rows."""
    resolver = master.name_resolver
    port_errors = []
    for port in master.ports:
        values = _unique([port.get("name"), port.get("name_cn"), port.get("name_en"),
                          *alias_list(port.get("aliases"))])
        for side in ("pol", "pod"):
            for value in values:
                result = resolver.resolve(side, value)
                if result["status"] == "resolved" \
                        and result["entity"] == "port" \
                        and result["canonical"] == port["name"]:
                    continue
                port_errors.append({
                    "port": port["name"], "side": side, "value": value,
                    "status": result["status"], "canonical": result["canonical"],
                    "candidates": [item["canonical"] for item in result.get("candidates", [])],
                })

    group_errors = []
    group_chain = []
    active_ports = {port["name"] for port in master.ports}
    for group in master.group_rows:
        label = str(group.get("label") or "")
        values = _unique([group.get("name"), label, re.split(r"[（(]", label)[0],
                          *alias_list(group.get("aliases"))])
        for side in _directions(group.get("kind")):
            for value in values:
                result = resolver.resolve(side, value)
                if result["status"] == "resolved" \
                        and result["entity"] == "port_group" \
                        and result["canonical"] == group["name"]:
                    continue
                group_errors.append({
                    "group": group["name"], "side": side, "value": value,
                    "status": result["status"], "canonical": result["canonical"],
                    "candidates": [item["canonical"] for item in result.get("candidates", [])],
                })
        members = member_list(group.get("members"))
        group_chain.append({
            "name": group["name"], "label": label, "kind": group.get("kind") or "pod",
            "aliases": alias_list(group.get("aliases")), "members": members,
            "specials": member_list(group.get("specials")),
        })

    member_errors = []
    for group in master.group_rows:
        members = member_list(group.get("members"))
        counts = Counter(members)
        for member in members:
            if member not in active_ports:
                member_errors.append({"group": group["name"], "member": member,
                                      "reason": "港口不存在或已停用"})
        for member, count in counts.items():
            if count > 1:
                member_errors.append({"group": group["name"], "member": member,
                                      "reason": "成员重复"})

    duplicate_scopes = []
    groups = master.group_rows
    for index, left in enumerate(groups):
        for right in groups[index + 1:]:
            if not (_directions(left.get("kind")) & _directions(right.get("kind"))):
                continue
            if _group_scope(left) == _group_scope(right):
                duplicate_scopes.append({
                    "groups": [left["name"], right["name"]],
                    "members": list(_group_scope(left)[0]),
                    "specials": list(_group_scope(left)[1]),
                })

    return {
        "active_ports": len(master.ports),
        "active_groups": len(master.group_rows),
        "port_errors": port_errors,
        "group_errors": group_errors,
        "member_errors": member_errors,
        "duplicate_group_scopes": duplicate_scopes,
        "group_chain": group_chain,
        "definition_ok": not (port_errors or group_errors or member_errors or duplicate_scopes),
    }


def _record_value(record, master, field, side, source_group):
    raw = str(record.get(field) or record.get(side) or "").strip()
    if not raw:
        return []
    audit_values = []
    for token in manualdb._split_port(raw):
        result = master.name_resolver.resolve(side, token, source_group)
        audit_values.append((token, result))
    return audit_values


def _collect_business(rows, master, payload_parser=False):
    canonical = []
    noncanonical = []
    ambiguous = []
    unknown = []
    for row in rows:
        record = json.loads(row["payload"] or "{}") if payload_parser else dict(row)
        source_group = str(record.get("来源群") or "")
        for field, side in (("起运港", "pol"), ("目的港", "pod")):
            for token, result in _record_value(record, master, field, side, source_group):
                item = {"entry_id": row.get("entry_id") or row.get("id"), "field": field,
                        "input": token, "status": result["status"],
                        "canonical": result["canonical"], "entity": result["entity"],
                        "source_group": source_group}
                if result["status"] == "resolved":
                    if fold_name(token) == fold_name(result["canonical"]):
                        canonical.append(item)
                    else:
                        noncanonical.append(item)
                elif result["status"] == "ambiguous":
                    ambiguous.append(item)
                else:
                    unknown.append(item)
    return {"canonical": canonical, "noncanonical": noncanonical,
            "ambiguous": ambiguous, "unknown": unknown}


def _counter_rows(items):
    counts = Counter((item["input"], item["canonical"], item["entity"])
                     for item in items)
    return [{"input": key[0], "canonical": key[1], "entity": key[2], "count": count}
            for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def audit_business(connection, master):
    covered = manualdb.COVERED
    current_rows = [dict(row) for row in connection.execute(
        "SELECT entry_id,pol,pod,source_group FROM freight_items "
        "WHERE COALESCE(status, '') <> ? AND "
        "((COALESCE(pol, '') <> '') OR (COALESCE(pod, '') <> ''))", (covered,)
    )]
    awaiting_rows = [dict(row) for row in connection.execute(
        "SELECT id,entry_id,payload FROM pending_records "
        "WHERE review_status='awaiting' ORDER BY id"
    )]
    approved_rows = [dict(row) for row in connection.execute(
        "SELECT id,entry_id,payload FROM pending_records "
        "WHERE review_status='approved' ORDER BY id"
    )]
    result = {
        "current": _collect_business(current_rows, master),
        "awaiting": _collect_business(awaiting_rows, master, payload_parser=True),
        "approved_history": _collect_business(approved_rows, master, payload_parser=True),
    }
    for scope, values in result.items():
        values["noncanonical_counts"] = _counter_rows(values["noncanonical"])
        values["ambiguous_counts"] = _counter_rows(values["ambiguous"])
        values["unknown_counts"] = _counter_rows(values["unknown"])
        values["canonical_only"] = not any(
            values[key] for key in ("noncanonical", "ambiguous", "unknown"))
        values["ok"] = not (values["ambiguous"] or values["unknown"])
    return result


def build_report(connection, master):
    definitions = audit_master(master)
    business = audit_business(connection, master)
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        **definitions,
        "business": business,
        "all_mapping_compliant": definitions["definition_ok"]
        and business["current"]["canonical_only"]
        and business["awaiting"]["canonical_only"]
        and business["approved_history"]["ok"],
    }


def _cell(value):
    return str(value if value not in (None, "") else "—").replace("|", "\\|").replace("\n", " ")


def write_markdown(report, path):
    current = report["business"]["current"]
    awaiting = report["business"]["awaiting"]
    approved = report["business"]["approved_history"]
    lines = [
        "# 港口映射链路审计", "",
        f"- 生成时间：{report['generated_at']}",
        f"- 启用港口：{report['active_ports']}",
        f"- 启用港群：{report['active_groups']}",
        f"- 港口别名错误：{len(report['port_errors'])}",
        f"- 港群别名错误：{len(report['group_errors'])}",
        f"- 港群成员错误：{len(report['member_errors'])}",
        f"- 重复港群范围：{len(report['duplicate_group_scopes'])}",
        f"- 当前运价：标准 {len(current['canonical'])}，可归一旧写法 {len(current['noncanonical'])}，"
        f"歧义 {len(current['ambiguous'])}，未知 {len(current['unknown'])}",
        f"- 当前待审：标准 {len(awaiting['canonical'])}，可归一旧写法 {len(awaiting['noncanonical'])}，"
        f"歧义 {len(awaiting['ambiguous'])}，未知 {len(awaiting['unknown'])}",
        f"- 已批准历史：标准 {len(approved['canonical'])}，可归一旧写法 {len(approved['noncanonical'])}，"
        f"歧义 {len(approved['ambiguous'])}，未知 {len(approved['unknown'])}",
        "", "## 定义层结论", "",
        "标准港群名、成员范围和港群别名均已唯一落在同一实体。" if report["definition_ok"] else
        "定义层仍有冲突，不能宣称映射链路已规范。",
        "", "## 业务层结论", "",
        "当前映射链路已全部使用标准值。" if report["all_mapping_compliant"] else
        ("定义层已规范，当前运价和当前待审也已使用标准值；已批准历史仍保留旧写法。"
         if report["definition_ok"] and current["canonical_only"] and awaiting["canonical_only"]
         else "定义层或当前业务仍有非标准写法，不能宣称当前映射链路已规范。"),
        "",
        "当前运价和当前待审没有歧义或未知值。" if current["ok"] and awaiting["ok"] else
        "当前运价或当前待审仍有歧义/未知值，需要先处理。",
        "已批准历史中的旧写法只作为历史证据保留，未由本审计改写。" if approved["noncanonical"] or approved["unknown"] else
        "已批准历史也已全部使用标准值。",
    ]
    if report["group_chain"]:
        lines += ["", "## 标准港群链", "", "| 标准港群 | 方向 | 成员数 | 识别别名 |", "|---|---|---:|---|"]
        for group in report["group_chain"]:
            lines.append("| " + " | ".join(_cell(value) for value in (
                group["name"], group["kind"], len(group["members"]), ", ".join(group["aliases"]))) + " |")
    for title, rows, columns in (
        ("港口别名错误", report["port_errors"], ("port", "side", "value", "status", "canonical", "candidates")),
        ("港群别名错误", report["group_errors"], ("group", "side", "value", "status", "canonical", "candidates")),
        ("港群成员错误", report["member_errors"], ("group", "member", "reason")),
        ("重复港群范围", report["duplicate_group_scopes"], ("groups", "members", "specials")),
    ):
        if not rows:
            continue
        lines += ["", f"## {title}", "", "| " + " | ".join(columns) + " |",
                  "|" + "|".join("---" for _ in columns) + "|"]
        for row in rows:
            lines.append("| " + " | ".join(_cell(", ".join(value) if isinstance(value, list) else row.get(value))
                                           for value in columns) + " |")
    for title, values in (
        ("当前运价可归一旧写法", current["noncanonical_counts"]),
        ("当前待审可归一旧写法", awaiting["noncanonical_counts"]),
        ("已批准历史可归一旧写法", approved["noncanonical_counts"]),
        ("已批准历史未知写法", approved["unknown_counts"]),
    ):
        if not values:
            continue
        lines += ["", f"## {title}", "", "| 原写法 | 归一目标 | 实体 | 数量 |", "|---|---|---|---:|"]
        for row in values:
            lines.append("| " + " | ".join(_cell(value) for value in (
                row["input"], row["canonical"], row["entity"], row["count"])) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--env-file", type=Path, default=postgresdb.DEFAULT_ENV_FILE)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    output = args.output or DATABASE / "ops" / "reports" / (
        "mapping-chain-audit-" + datetime.now().strftime("%Y%m%d"))
    output.mkdir(parents=True, exist_ok=True)
    connection = postgresdb.connect(args.env_file)
    try:
        master = manualdb.Master(connection)
        report = build_report(connection, master)
    finally:
        connection.rollback()
        connection.close()
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(report, output / "summary.md")
    print(json.dumps({
        "ok": True, "definition_ok": report["definition_ok"],
        "all_mapping_compliant": report["all_mapping_compliant"],
        "port_errors": len(report["port_errors"]), "group_errors": len(report["group_errors"]),
        "member_errors": len(report["member_errors"]), "duplicate_scopes": len(report["duplicate_group_scopes"]),
        "output": str(output),
    }, ensure_ascii=False))
    return 1 if args.strict and not report["all_mapping_compliant"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
