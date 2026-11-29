"""Download the full company port catalogue and reconcile local port identities."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime
from itertools import product
import json
from pathlib import Path
import re
import string
import sys
import time
import unicodedata

DATABASE = Path(__file__).resolve().parents[1]
if str(DATABASE) not in sys.path:
    sys.path.insert(0, str(DATABASE))

import postgresdb
from core.company_rates_contracts import COMPANY_PORT_INDEX_DDL, COMPANY_RATE_DDL
from ops.company_credentials import CompanyCredentialStore
from ops.company_rates import CompanyRateRuntime
from ops.postgres_backup import backup
from services.company_rates import build_geo_query_request

sys.stdout.reconfigure(encoding="utf-8")

PORT_TYPE = 11
COUNTRY_TYPE = 2
STATE_TYPE = 3
CITY_TYPE = 4
QUERY_LIMIT = 200
DEFAULT_WORKERS = 8
MAPPING_ACTOR = "company-port-catalog-20261028"
GENERIC_NAME_TOKENS = {"port", "terminal", "container", "island", "city", "港", "码头"}
PARTITION_CHARS = string.digits + string.ascii_uppercase
MAX_PARTITION_DEPTH = 4


def country_codes():
    return ["".join(pair) for pair in product(string.ascii_uppercase, repeat=2)]


def _clean(value):
    return re.sub(r"\s+", " ", str(value or "").strip())


def _identity(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text)


def _tokens(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    tokens = [token for token in re.split(r"[^\w]+", text, flags=re.UNICODE) if token]
    useful = [token for token in tokens if token not in GENERIC_NAME_TOKENS and len(token) > 2]
    return set(useful or [token for token in tokens if token not in GENERIC_NAME_TOKENS])


def _catalog_row(row, country, state=None, city=None):
    company_id = row.get("id") or row.get("originId")
    name = _clean(row.get("enName") or row.get("name"))
    if not company_id or not name or row.get("type") != PORT_TYPE:
        return None
    return {
        "company_id": int(company_id),
        "company_code": _clean(row.get("code")),
        "company_name": name,
        "company_cn_name": _clean(row.get("cnName") or (row.get("name") if row.get("name") != row.get("enName") else "")),
        "country_code": _clean(country.get("code")).upper(),
        "country_name": _clean(row.get("countryEnName") or country.get("enName")),
        "state_name": _clean(row.get("stateEnName") or (state or {}).get("enName")),
        "city_name": _clean(row.get("cityEnName") or (city or {}).get("enName")),
        "port_type": row.get("portType"),
        "base_port_type": row.get("basePortType"),
    }


class CatalogClient:
    def __init__(self, runtime, user_id, workers=DEFAULT_WORKERS):
        self.runtime = runtime
        self.user_id = user_id
        self.workers = workers
        self.capped = []

    def query(self, types, city_id=0, country_id=None, state_id=None, country_code=None):
        payload = build_geo_query_request(
            self.user_id, types, city_id=city_id, country_id=country_id,
            state_id=state_id, country_code=country_code,
        )
        data = self.runtime._post(payload)
        content = data.get("content") if isinstance(data, dict) else None
        if not isinstance(content, list):
            raise ValueError("公司地理港口响应格式不正确")
        return content

    def query_ports(self, country_id, state_id=None, keyword=None):
        model_kwargs = {"country_id": country_id, "state_id": state_id}
        if keyword is not None:
            model_kwargs["keyword"] = keyword
        return self.query_with_keyword([PORT_TYPE], **model_kwargs)

    def query_with_keyword(self, types, city_id=0, country_id=None, state_id=None,
                           country_code=None, keyword=None):
        payload = build_geo_query_request(
            self.user_id, types, city_id=city_id, country_id=country_id,
            state_id=state_id, country_code=country_code,
        )
        if keyword is not None:
            payload["body"]["model"]["keyword"] = keyword
        data = self.runtime._post(payload)
        content = data.get("content") if isinstance(data, dict) else None
        if not isinstance(content, list):
            raise ValueError("公司地理港口响应格式不正确")
        return content

    def partition_ports(self, country, state=None, prefix="", depth=0):
        rows = []
        for char in PARTITION_CHARS:
            keyword = prefix + char
            bucket = self.query_with_keyword(
                [PORT_TYPE], country_id=country["id"],
                state_id=(state or {}).get("id"), keyword=keyword,
            )
            if len(bucket) < QUERY_LIMIT:
                rows.extend(bucket)
            elif depth + 1 >= MAX_PARTITION_DEPTH:
                self.capped.append({
                    "country": country.get("code"), "state": (state or {}).get("enName"),
                    "prefix": keyword, "level": "keyword",
                })
            else:
                rows.extend(self.partition_ports(country, state, keyword, depth + 1))
        return rows

    def discover_countries(self):
        codes = country_codes()
        countries = {}
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            jobs = {
                pool.submit(self.query, [COUNTRY_TYPE], country_code=code): code
                for code in codes
            }
            for future in as_completed(jobs):
                for row in future.result():
                    if row.get("type") == COUNTRY_TYPE and row.get("id"):
                        countries[int(row["id"])] = row
        return sorted(countries.values(), key=lambda row: (str(row.get("code")), int(row["id"])))

    def country_ports(self, country):
        country_id = int(country["id"])
        direct = self.query([PORT_TYPE], country_id=country_id)
        if len(direct) < QUERY_LIMIT:
            return direct
        states = self.query([STATE_TYPE], country_id=country_id)
        collected = list(direct)
        if states:
            if len(states) >= QUERY_LIMIT:
                self.capped.append({"country": country.get("code"), "state": None, "level": "state_list"})
            for state in states:
                rows = self.query([PORT_TYPE], country_id=country_id, state_id=state.get("id"))
                if len(rows) < QUERY_LIMIT:
                    collected.extend(rows)
                    continue
                collected.extend(self.partition_ports(country, state))
        else:
            collected.extend(self.partition_ports(country))
        return collected

    def harvest(self):
        countries = self.discover_countries()
        rows = {}
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            jobs = {pool.submit(self.country_ports, country): country for country in countries}
            for future in as_completed(jobs):
                country = jobs[future]
                for row in future.result():
                    normalized = _catalog_row(row, country)
                    if normalized:
                        rows[normalized["company_id"]] = normalized
        return list(rows.values())


def upsert_catalog(connection, business_id, rows, synced_at=None):
    connection.execute(COMPANY_RATE_DDL["company_ports"])
    for statement in COMPANY_PORT_INDEX_DDL:
        connection.execute(statement)
    stamp = int(synced_at or time.time())
    for row in rows:
        connection.execute(
            "INSERT INTO company_ports(business_user_id,company_id,company_code,company_name,company_cn_name,"
            "country_code,country_name,state_name,city_name,port_type,base_port_type,source,synced_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,'hierarchical',?) "
            "ON CONFLICT(business_user_id,company_id) DO UPDATE SET company_code=excluded.company_code,"
            "company_name=excluded.company_name,company_cn_name=excluded.company_cn_name,country_code=excluded.country_code,"
            "country_name=excluded.country_name,state_name=excluded.state_name,city_name=excluded.city_name,"
            "port_type=excluded.port_type,base_port_type=excluded.base_port_type,synced_at=excluded.synced_at",
            (business_id, row["company_id"], row["company_code"], row["company_name"], row["company_cn_name"],
             row["country_code"], row["country_name"], row["state_name"], row["city_name"],
             row["port_type"], row["base_port_type"], stamp),
        )
    connection.commit()


def _unique_catalog_indexes(rows):
    by_code, by_name = {}, {}
    for row in rows:
        if row["company_code"]:
            by_code.setdefault(row["company_code"].upper(), []).append(row)
        for value in (row["company_name"], row["company_cn_name"]):
            key = _identity(value)
            if key:
                by_name.setdefault(key, []).append(row)
    return by_code, by_name


def reconcile_local_ports(connection, business_id, rows):
    by_id = {row["company_id"]: row for row in rows}
    by_code, by_name = _unique_catalog_indexes(rows)
    local_ports = [dict(row) for row in connection.execute(
        "SELECT * FROM ports WHERE active=1 ORDER BY name"
    )]
    mappings = {row["local_name"]: dict(row) for row in connection.execute(
        "SELECT * FROM company_mappings WHERE business_user_id=? AND kind='port'", (business_id,)
    )}
    inserted, confirmed, updated_ports, unresolved = [], [], [], []
    for port in local_ports:
        mapping = mappings.get(port["name"])
        company = by_id.get(int(mapping["company_id"])) if mapping and mapping["status"] == "confirmed" else None
        if not company:
            candidates = by_code.get(str(port.get("locode_ref") or "").upper(), [])
            if len(candidates) != 1:
                names = {_identity(port.get("name")), _identity(port.get("name_en"))} - {""}
                candidates = [row for key, values in by_name.items() if key in names for row in values]
                candidates = list({row["company_id"]: row for row in candidates}.values())
            if len(candidates) == 1:
                company = candidates[0]
        if not company:
            unresolved.append(port["name"])
            continue
        if not mapping:
            connection.execute(
                "INSERT INTO company_mappings(business_user_id,kind,local_name,company_id,company_code,company_name,"
                "country,status,note,updated_by,updated_at) VALUES(?,'port',?,?,?,?,?,'confirmed',?,?,?)",
                (business_id, port["name"], company["company_id"], company["company_code"], company["company_name"],
                 company["country_code"], "公司全量港口目录", MAPPING_ACTOR, int(time.time())),
            )
            inserted.append(port["name"])
        elif mapping["status"] != "disabled" and (
                int(mapping["company_id"]) != company["company_id"]
                or (mapping["company_code"] or "") != company["company_code"]
                or (mapping["company_name"] or "") != company["company_name"]):
            connection.execute(
                "UPDATE company_mappings SET company_id=?,company_code=?,company_name=?,country=?,status='confirmed',"
                "note=?,updated_by=?,updated_at=?,revision=revision+1 WHERE business_user_id=? AND kind='port' AND local_name=?",
                (company["company_id"], company["company_code"], company["company_name"], company["country_code"],
                 "公司全量港口目录", MAPPING_ACTOR, int(time.time()), business_id, port["name"]),
            )
            confirmed.append(port["name"])
        connection.execute(
            "UPDATE ports SET locode_ref=? WHERE name=?",
            (company["company_code"] or port.get("locode_ref") or "", port["name"]),
        )
        updated_ports.append(port["name"])
    connection.commit()
    return {"inserted_mappings": inserted, "confirmed_mappings": confirmed,
            "updated_ports": updated_ports, "unresolved": unresolved}


def write_catalog(rows, output, capped=None):
    output.mkdir(parents=True, exist_ok=True)
    fields = ["company_id", "company_code", "company_name", "company_cn_name", "country_code",
              "country_name", "state_name", "city_name", "port_type", "base_port_type"]
    (output / "company-ports.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with (output / "company-ports.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    counts = {}
    for row in rows:
        counts[row["country_code"]] = counts.get(row["country_code"], 0) + 1
    lines = [
        "# 公司全量港口目录", "",
        f"- 港口记录：{len(rows)}",
        f"- 国家/地区：{len(counts)}",
        f"- 唯一公司 ID：{len({row['company_id'] for row in rows})}",
        f"- 缺少公司代码：{sum(not row['company_code'] for row in rows)}",
        f"- 未解决分页上限：{len(capped or [])}",
        "", "## 数量前列", "", "| 国家代码 | 港口数 |", "|---|---:|",
    ]
    for code, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:30]:
        lines.append(f"| {code} | {count} |")
    if capped:
        lines += ["", "## 未解决上限", "", "```json",
                  json.dumps(capped, ensure_ascii=False, indent=2), "```"]
    (output / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--env-file", type=Path, default=postgresdb.DEFAULT_ENV_FILE)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--input", type=Path, help="existing company-ports.json to write without refetching")
    args = parser.parse_args()
    stored = CompanyCredentialStore().credentials()
    if not stored:
        raise RuntimeError("公司查价凭据尚未配置")
    capped = []
    if args.input:
        rows = json.loads(args.input.read_text(encoding="utf-8"))
    else:
        runtime = CompanyRateRuntime(
            postgresdb.connect,
            environ={"YQN_DINGTALK_TOKEN": stored["token"], "YQN_USER_ID": str(stored["user_id"])},
        )
        client = CatalogClient(runtime, stored["user_id"], max(1, args.workers))
        rows = client.harvest()
        capped = client.capped
    output = args.output or DATABASE / "ops" / "reports" / ("company-port-catalog-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    write_catalog(rows, output, capped)
    summary = {"ok": True, "apply": args.apply, "company_ports": len(rows),
               "countries": len({row["country_code"] for row in rows}),
               "capped": capped, "output": str(output)}
    if args.apply:
        connection = postgresdb.connect(args.env_file)
        try:
            summary["backup"] = backup(args.env_file)
            upsert_catalog(connection, stored["user_id"], rows)
            summary["reconcile"] = reconcile_local_ports(connection, stored["user_id"], rows)
        finally:
            connection.close()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
