"""Preflight historical messages before creating model-backed history batches."""
import argparse
import json
import re
import sqlite3
import subprocess
import sys
import uuid
from collections import Counter
from datetime import date, datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "Skill" / "heartbeat-data" / "orchestrator"
SOURCES = ROOT / "Skill" / "freight-rate-heartbeat" / "scripts" / "config" / "chat_sources.json"
DEFAULT_OUTPUT = ROOT / "ops" / "reports" / "history-20261021-20261030" / "preflight.json"
DEFAULT_CONTROL_DB = RUNTIME / "control.sqlite3"
DEFAULT_START = "2026-10-21 00:00:00"
DEFAULT_END = "2026-10-30 23:59:59"
DWS_PAGE_LIMIT = 500
DWS_TIMEOUT_SECONDS = 120
VALIDITY_MARKER = re.compile(
    r"(?:VALIDITY|VALID|价格有效期|报价有效期|有效期)\s*[:：]?\s*([^\n]{1,80})", re.I)
MONTH_WORD = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[A-Za-z]*"
DATE_TOKEN = re.compile(
    r"(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}(?:[-/.]\d{2,4})?"
    r"|\d{1,2}\s*" + MONTH_WORD + r"(?:\s+\d{4})?"
    r"|" + MONTH_WORD + r"\s*\d{1,2}(?:\s+\d{4})?)", re.I)
ETD_MARKER = re.compile(r"(?:ETD|开船)\s*[:：]?\s*(" + DATE_TOKEN.pattern + r")", re.I)


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def compact_month_range(text):
    """Normalize only the common `1-7 NOV` / `NOV 1-7` forms for the shared parser."""
    months = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[A-Za-z]*"

    def front(match):
        month = match.group(3)
        return "%s %s to %s %s" % (match.group(1), month, match.group(2), month)

    def back(match):
        month = match.group(1)
        return "%s %s to %s %s" % (match.group(2), month, match.group(3), month)

    text = re.sub(r"\b(\d{1,2})\s*[-~]\s*(\d{1,2})\s*" + months + r"\b", front, text, flags=re.I)
    return re.sub(r"\b" + months + r"\s*(\d{1,2})\s*[-~]\s*(\d{1,2})\b", back, text, flags=re.I)


def has_attachment_or_quote(message):
    quoted = message.get("quotedMessage") or {}
    if quoted:
        return True
    for item in (quoted, message):
        for resource in item.get("resourceRefs") or []:
            kind = str(resource.get("resourceIdType") or resource.get("type") or "")
            if kind in ("mediaId", "file", "fileId"):
                return True
        for key in ("mediaIds", "media_ids", "imagePaths", "fileIds", "file_resources"):
            if item.get(key):
                return True
        content = item.get("content") or item.get("text") or ""
        if isinstance(content, str) and re.search(r"(?:mediaId|fileId)=", content):
            return True
    return False


def conservative_date(value, message_time):
    text = str(value or "").strip()
    message_date = date.fromisoformat(message_time[:10])
    match = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if match:
        try:
            return date(*(int(part) for part in match.groups())).isoformat()
        except ValueError:
            return None
    if re.fullmatch(r"\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}", text):
        # d/m/y versus m/d/y cannot be proven from the text alone.
        return None
    match = re.fullmatch(r"(\d{1,2})\s*[-/.]\s*(\d{1,2})", text)
    if match:
        month, day = int(match.group(1)), int(match.group(2))
        year = message_date.year + (1 if month - message_date.month > 6 else 0)
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None
    scripts = ROOT / "Skill" / "freight-rate-heartbeat" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import validity_parser
    parsed = validity_parser.parse(text, message_date.isoformat(), week_as_validity=True)
    return parsed.get("etd")


def explicit_expiry(text, message_time, as_of):
    """Return an exclusion only when one labelled validity or one ETD is provable."""
    scripts = ROOT / "Skill" / "freight-rate-heartbeat" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import validity_parser

    original = str(text or "")
    labelled = list(VALIDITY_MARKER.finditer(original))
    if len(labelled) == 1:
        fragment = compact_month_range(labelled[0].group(1))
        parsed = validity_parser.parse(fragment, message_time[:10], week_as_validity=True)
        range_count = sum(len(pattern.findall(fragment)) for pattern in (
            validity_parser._RANGE,
            validity_parser._RANGE_EN,
            validity_parser._RANGE_CN,
            validity_parser._RANGE_SAMEM,
        ))
        if parsed.get("valid_to") and range_count == 1:
            return parsed["valid_to"] < as_of, parsed["valid_to"], "explicit_validity"
        if parsed.get("valid_to") or range_count:
            return False, parsed.get("valid_to"), "multiple_validity_evidence"
    elif len(labelled) > 1:
        return False, None, "multiple_validity_evidence"

    date_tokens = list(DATE_TOKEN.finditer(original))
    etds = list(ETD_MARKER.finditer(original))
    if len(etds) == 1 and len(date_tokens) != 1:
        return False, None, "multiple_date_evidence"
    if len(etds) == 1:
        etd = conservative_date(etds[0].group(1), message_time)
        if etd:
            return etd < as_of, etd, "single_etd"
        return False, None, "ambiguous_etd"
    if len(etds) > 1:
        return False, None, "multiple_date_evidence"

    # A validity range without a nearby label is intentionally not trusted:
    # weight bands and other numeric ranges can look exactly like month spans.
    range_count = sum(len(pattern.findall(original)) for pattern in (
        validity_parser._RANGE,
        validity_parser._RANGE_EN,
        validity_parser._RANGE_CN,
        validity_parser._RANGE_SAMEM,
    ))
    if range_count:
        return False, None, "unlabelled_validity"
    return False, None, "validity_unknown"


def classify_message(message, as_of):
    message_id = message.get("openMessageId") or message.get("messageId") or message.get("id")
    text = message.get("content") if message.get("content") is not None else message.get("text", "")
    if not isinstance(text, str):
        return "include", "non_text_content", None
    if has_attachment_or_quote(message):
        return "include", "attachment_or_quote", None
    expired, valid_to, reason = explicit_expiry(text, message.get("createTime") or "", as_of)
    if expired:
        return "skip", "expired:" + reason, valid_to
    return "include", reason, valid_to


def load_parser():
    scripts = ROOT / "Skill" / "freight-rate-heartbeat" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from freight_flow.services.production import parse_pull
    return parse_pull


def pull_group(dws, cwd, group, start):
    result = subprocess.run(
        [dws, "chat", "message", "list", "--group", group["cid"], "--time", start,
         "--direction", "newer", "--page-all", "--page-limit", str(DWS_PAGE_LIMIT), "--format", "json"],
        cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=DWS_TIMEOUT_SECONDS,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    if result.returncode:
        raise RuntimeError("DWS failed for %s (exit=%s)" % (group["slug"], result.returncode))
    try:
        envelope = json.loads(result.stdout.lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        raise RuntimeError("DWS returned invalid JSON for %s" % group["slug"]) from exc
    return envelope, load_parser()(envelope)


def existing_message_ids(control_db):
    if not control_db.exists():
        return {}
    result = {}
    with sqlite3.connect(str(control_db)) as db:
        rows = db.execute("""
            SELECT json_extract(input, '$.group.slug'), json_extract(input, '$.message_id')
            FROM runs
            WHERE mode='production-message'
              AND json_extract(input, '$.group.slug') IS NOT NULL
              AND json_extract(input, '$.message_id') IS NOT NULL
        """)
        for slug, message_id in rows:
            if slug and message_id:
                result.setdefault(slug, set()).add(str(message_id))
    return result


def build_plan(groups, start, end, as_of, dws, cwd, control_db):
    plan = {
        "schema_version": 1,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "window": {"start": start, "end": end},
        "as_of": as_of,
        "policy": "Skip only pure text with one unambiguous explicit expiry before as_of; keep attachments, quotes, unknown dates and future dates.",
        "groups": {},
        "summary": Counter(),
    }
    known = existing_message_ids(control_db)
    for group in groups:
        envelope, messages = pull_group(dws, cwd, group, start)
        scoped = [item for item in messages if str(item.get("createTime") or "") <= end]
        include_ids, skip_ids = [], []
        skip_details = []
        by_day = Counter()
        reasons = Counter()
        attachment_count = 0
        existing_ids = known.get(group["slug"], set())
        already_seen = 0
        for message in scoped:
            decision, reason, valid_to = classify_message(message, as_of)
            message_id = str(message.get("openMessageId") or message.get("messageId") or message.get("id"))
            if decision == "skip":
                skip_ids.append(message_id)
                skip_details.append({
                    "message_id": message_id,
                    "message_time": message.get("createTime"),
                    "valid_to": valid_to,
                    "reason": reason,
                    "text": str(message.get("content") if message.get("content") is not None
                                else message.get("text", ""))[:500],
                })
            else:
                include_ids.append(message_id)
                if message_id in existing_ids:
                    already_seen += 1
            if reason == "attachment_or_quote":
                attachment_count += 1
            by_day[str(message.get("createTime") or "")[:10]] += 1
            reasons[reason] += 1
        group_result = {
            "name": group["name"],
            "cid": group["cid"],
            "messages": len(scoped),
            "include": len(include_ids),
            "skip": len(skip_ids),
            "already_seen_include": already_seen,
            "new_include": len(include_ids) - already_seen,
            "attachments_or_quotes": attachment_count,
            "by_day": dict(sorted(by_day.items())),
            "reasons": dict(sorted(reasons.items())),
            "include_message_ids": include_ids,
            "skip_message_ids": skip_ids,
            "skip_details": skip_details,
            "dws_reported": envelope.get("count"),
        }
        plan["groups"][group["slug"]] = group_result
        plan["summary"]["groups"] += 1
        plan["summary"]["messages"] += len(scoped)
        plan["summary"]["include"] += len(include_ids)
        plan["summary"]["already_seen_include"] += already_seen
        plan["summary"]["new_include"] += len(include_ids) - already_seen
        plan["summary"]["skip"] += len(skip_ids)
        print("%-38s total=%4d include=%4d skip=%4d" % (
            group["slug"], len(scoped), len(include_ids), len(skip_ids)), flush=True)
    plan["summary"] = dict(sorted(plan["summary"].items()))
    return plan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default=DEFAULT_START)
    parser.add_argument("--end", default=DEFAULT_END)
    parser.add_argument("--as-of", default=date.today().isoformat())
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--dws", default="")
    parser.add_argument("--runtime-config", type=Path,
                        default=ROOT / "ops" / "freight-orchestrator" / "config" / "runtime.json")
    parser.add_argument("--control-db", type=Path, default=DEFAULT_CONTROL_DB)
    args = parser.parse_args()
    config = json.loads(args.runtime_config.read_text(encoding="utf-8"))
    dws = args.dws or config["executables"]["dws_exe"]
    groups = json.loads(SOURCES.read_text(encoding="utf-8"))["groups"]
    selected = [group for group in groups if not args.only or group["slug"] in set(args.only)]
    missing = sorted(set(args.only) - {group["slug"] for group in selected})
    if missing:
        raise ValueError("Unknown group slug: " + ", ".join(missing))
    plan = build_plan(selected, args.start, args.end, args.as_of, dws, ROOT, args.control_db)
    atomic_json(args.output, plan)
    print(json.dumps({"ok": True, "output": str(args.output), "summary": plan["summary"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
