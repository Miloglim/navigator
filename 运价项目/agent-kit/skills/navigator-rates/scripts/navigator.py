#!/usr/bin/env python3
"""Read-only CLI for the Navigator Agent API used by the navigator-rates skill."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


BASE_URL = os.environ.get("NAVIGATOR_BASE_URL", "http://127.0.0.1:8795").rstrip("/")


def token() -> str:
    value = os.environ.get("NAVIGATOR_API_TOKEN", "").strip()
    if value:
        return value
    candidates = []
    if os.environ.get("NAVIGATOR_TOKEN_FILE"):
        candidates.append(Path(os.environ["NAVIGATOR_TOKEN_FILE"]).expanduser())
    candidates.extend([
        Path.home() / ".config" / "navigator" / "mcp-token",
        Path("C:/ProgramData/Navigator/mcp-token.txt"),
    ])
    for path in candidates:
        try:
            if path.is_file():
                return path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
    raise RuntimeError("Navigator credential is not configured")


def request(path: str, query=None):
    params = {key: value for key, value in (query or {}).items() if value not in (None, "")}
    url = BASE_URL + path
    if params:
        url += "?" + urlencode(params)
    req = Request(url, headers={
        "Authorization": "Bearer " + token(),
        "Accept": "application/json",
        "User-Agent": "navigator-rates-skill/1.0",
    })
    try:
        with urlopen(req, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raw = error.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"ok": False, "error": raw or str(error)}
        raise RuntimeError(str(payload.get("error") or error)) from error
    except URLError as error:
        raise RuntimeError("Navigator API unavailable: " + str(error.reason)) from error
    if not isinstance(payload, dict) or not payload.get("ok"):
        raise RuntimeError(str(payload.get("error") if isinstance(payload, dict) else "Invalid response"))
    return payload.get("data")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only Navigator Agent API CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    rates = sub.add_parser("rates")
    for name in ("origin", "destination", "carrier", "container-type", "trade-lane", "keyword",
                 "valid-on", "valid-since", "updated-since", "sort", "direction", "cursor", "limit"):
        rates.add_argument("--" + name, dest=name.replace("-", "_"))

    detail = sub.add_parser("detail")
    detail.add_argument("--rate-id", required=True)

    changes = sub.add_parser("changes")
    changes.add_argument("--updated-since")
    changes.add_argument("--cursor")
    changes.add_argument("--limit")

    facets = sub.add_parser("facets")
    facets.add_argument("--dimension", default="")

    master = sub.add_parser("master")
    master.add_argument("--kind", choices=("ports", "carriers", "port_groups", "all"), default="all")
    master.add_argument("--q", default="")
    master.add_argument("--limit", type=int, default=100)

    pending = sub.add_parser("pending")
    pending.add_argument("--limit")
    pending.add_argument("--offset")
    pending.add_argument("--kind", choices=("rates", "space"))

    args = parser.parse_args()
    try:
        if args.command == "rates":
            data = request("/api/partner/v1/rates", vars(args))
        elif args.command == "detail":
            data = request("/api/partner/v1/rates/" + quote(args.rate_id, safe=""))
        elif args.command == "changes":
            data = request("/api/partner/v1/rates/changes", vars(args))
        elif args.command == "facets":
            data = request("/api/partner/v1/rates/facets", {"dimension": args.dimension})
        elif args.command == "master":
            data = request("/api/agent/v1/master", {"full": "1"})
            if args.kind != "all":
                rows = data.get(args.kind, []) if isinstance(data, dict) else []
                if args.q:
                    needle = args.q.casefold()
                    rows = [row for row in rows if needle in json.dumps(row, ensure_ascii=False).casefold()]
                data = rows[:args.limit]
        else:
            data = request("/api/agent/v1/pending", vars(args))
        json.dump(data, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0
    except (RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

