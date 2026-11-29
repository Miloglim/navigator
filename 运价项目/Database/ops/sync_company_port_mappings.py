"""Promote audited company port identities into confirmed local mappings."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import unicodedata

DATABASE = Path(__file__).resolve().parents[1]
if str(DATABASE) not in sys.path:
    sys.path.insert(0, str(DATABASE))

import postgresdb
from ops.company_credentials import CompanyCredentialStore
from ops.postgres_backup import backup

sys.stdout.reconfigure(encoding="utf-8")


MAPPING_ACTOR = "company-port-audit-20261028"
GENERIC_NAME_TOKENS = {"port", "terminal", "container", "island", "city", "港", "码头"}


def _name_tokens(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    tokens = [token for token in re.split(r"[^\w]+", text, flags=re.UNICODE) if token]
    useful = [token for token in tokens if token not in GENERIC_NAME_TOKENS and len(token) > 2]
    return set(useful or [token for token in tokens if token not in GENERIC_NAME_TOKENS])


def _candidate_has_name_evidence(local_name, candidate):
    local = _name_tokens(local_name)
    company = _name_tokens(" ".join(str(candidate.get(key) or "")
                                    for key in ("name", "enName", "cn_name", "cnName")))
    return bool(local and company and local <= company)


def _company_row(value):
    if not isinstance(value, dict) or not value.get("id") or not value.get("code"):
        return None
    return {
        "company_id": int(value["id"]),
        "company_code": value["code"],
        "company_name": value.get("name") or value.get("enName") or "",
        "country": value.get("country") or "",
        "match_method": "",
    }


def plan_mappings(report, ports):
    active = {row["name"]: row for row in ports if row.get("active", 1)}
    plan = []
    skipped = []
    for row in report.get("rows", []):
        local = row.get("local") or {}
        name = local.get("name")
        if name not in active:
            continue
        result = row.get("result") or {}
        evidence = result.get("candidate_evidence") or {}
        company = None
        method = ""
        if result.get("status") == "matched":
            company = _company_row(result.get("company"))
            method = "matched"
        elif result.get("status") == "no_match" and len(evidence.get("same_code") or []) == 1:
            company = _company_row(evidence["same_code"][0])
            method = "same_code"
        elif result.get("status") == "no_match" and len(evidence.get("similar_name") or []) == 1:
            candidate = evidence["similar_name"][0]
            if _candidate_has_name_evidence(name, candidate):
                company = _company_row(candidate)
                method = "unique_name"
        if not company:
            skipped.append({"local_name": name, "status": result.get("status"),
                            "error": result.get("error") or ""})
            continue
        company["country"] = company["country"] or active[name].get("country") or ""
        company["local_name"] = name
        company["match_method"] = method
        plan.append(company)
    plan.sort(key=lambda row: row["local_name"].casefold())
    return {"rows": plan, "skipped": skipped}


def apply_plan(connection, business_id, plan):
    inserted = []
    updated = []
    unchanged = []
    conflicts = []
    for row in plan["rows"]:
        old = connection.execute(
            "SELECT * FROM company_mappings WHERE business_user_id=? AND kind='port' AND local_name=?",
            (business_id, row["local_name"]),
        ).fetchone()
        if old and old["status"] == "disabled":
            conflicts.append({"local_name": row["local_name"], "reason": "映射已停用"})
            continue
        if old and old["status"] == "confirmed" and int(old["company_id"]) != row["company_id"]:
            conflicts.append({"local_name": row["local_name"], "reason": "已确认映射指向不同公司港口",
                              "old_company_id": old["company_id"], "new_company_id": row["company_id"]})
            continue
        note = "公司港口审计：" + row["match_method"]
        if old and old["status"] == "confirmed" \
                and int(old["company_id"]) == row["company_id"] \
                and (old["company_code"] or "") == row["company_code"] \
                and (old["company_name"] or "") == row["company_name"] \
                and (old["country"] or "") == row["country"] \
                and (old["note"] or "") == note:
            unchanged.append(row["local_name"])
            continue
        values = (row["company_id"], row["company_code"], row["company_name"],
                  row["country"], "confirmed", note,
                  MAPPING_ACTOR, int(datetime.now().timestamp()))
        if old:
            changed = connection.execute(
                "UPDATE company_mappings SET company_id=?,company_code=?,company_name=?,country=?,"
                "status=?,note=?,updated_by=?,updated_at=?,revision=revision+1 "
                "WHERE business_user_id=? AND kind='port' AND local_name=?",
                (*values, business_id, row["local_name"]),
            )
            (updated if changed.rowcount else unchanged).append(row["local_name"])
        else:
            connection.execute(
                "INSERT INTO company_mappings(company_id,company_code,company_name,country,status,note,"
                "updated_by,updated_at,business_user_id,kind,local_name) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (*values, business_id, "port", row["local_name"]),
            )
            inserted.append(row["local_name"])
    if conflicts:
        connection.rollback()
        raise ValueError("公司港口映射存在人工冲突：" + json.dumps(conflicts[:20], ensure_ascii=False))
    connection.commit()
    return {"inserted": inserted, "updated": updated, "unchanged": unchanged}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--env-file", type=Path, default=postgresdb.DEFAULT_ENV_FILE)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    connection = postgresdb.connect(args.env_file)
    try:
        ports = [dict(row) for row in connection.execute(
            "SELECT name,name_en,name_cn,aliases,locode_ref,country,active FROM ports ORDER BY name"
        )]
        plan = plan_mappings(report, ports)
        stored = CompanyCredentialStore().credentials()
        if not stored:
            raise RuntimeError("公司查价凭据尚未配置")
        summary = {"ok": True, "apply": args.apply, "business_user_id": stored["user_id"],
                   "planned": len(plan["rows"]), "skipped": len(plan["skipped"])}
        if args.apply:
            summary["backup"] = backup(args.env_file)
            summary["result"] = apply_plan(connection, stored["user_id"], plan)
        else:
            connection.rollback()
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
