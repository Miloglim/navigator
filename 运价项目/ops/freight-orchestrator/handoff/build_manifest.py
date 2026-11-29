# -*- coding: utf-8 -*-
"""Fingerprint the knowledge an extraction agent must read before judging.

The manifest is the handoff contract: another agent, machine or model can
prove it loaded the same rule revision by re-running ``--check``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENGINE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_ROOT))
sys.path.insert(0, str(ROOT / "Skill" / "freight-rate-heartbeat" / "scripts"))

import knowledge_gate  # noqa: E402  (engine-local module)
import spec_index  # noqa: E402

from freight_flow.core.contracts import VERSION  # noqa: E402

SCHEMA_VERSION = "1.0"
CHAT_SOURCES = ROOT / "Skill" / "freight-rate-heartbeat" / "scripts" / "config" / "chat_sources.json"


def _digest(path: Path):
    data = path.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


def knowledge_files():
    """Return every file the engine injects, in the order it is injected."""
    files = [ROOT / "Database" / "docs" / "agent-input-contract.md"]
    files.extend(Path(item) for item in knowledge_gate.GLOBAL_FILES)
    groups = json.loads(CHAT_SOURCES.read_text(encoding="utf-8"))["groups"]
    for group in groups:
        spec = spec_index.spec_for(group["slug"])
        if not spec.get("exists"):
            raise SystemExit("群规范未定位：" + group["slug"])
        files.extend(Path(spec[key]) for key in ("base_path", "path", "knowledge_path")
                     if spec.get(key))
    return files


def build():
    entries = []
    seen = set()
    for path in knowledge_files():
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        size, sha256 = _digest(resolved)
        entries.append({"path": resolved.relative_to(ROOT).as_posix(),
                        "size": size, "sha256": sha256})
    return {"schema_version": SCHEMA_VERSION, "engine_version": VERSION,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "files": sorted(entries, key=lambda item: item["path"])}


def check(manifest_path):
    saved = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    current = build()
    wanted = {item["path"]: item["sha256"] for item in saved["files"]}
    actual = {item["path"]: item["sha256"] for item in current["files"]}
    changed = sorted(path for path in wanted if path in actual and wanted[path] != actual[path])
    missing = sorted(path for path in wanted if path not in actual)
    added = sorted(path for path in actual if path not in wanted)
    return {"ok": not (changed or missing or added), "engine_version": current["engine_version"],
            "manifest_engine_version": saved.get("engine_version"),
            "changed": changed, "missing": missing, "added": added}


def main():
    parser = argparse.ArgumentParser(description="知识清单生成与校验")
    parser.add_argument("--out", default=str(Path(__file__).parent / "knowledge-manifest.json"))
    parser.add_argument("--check", default="", help="校验现有清单与当前文件是否一致")
    args = parser.parse_args()
    if args.check:
        result = check(args.check)
        print(json.dumps({"ok": result["ok"], "data": result}, ensure_ascii=False))
        raise SystemExit(0 if result["ok"] else 1)
    payload = build()
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "data": {"out": args.out, "files": len(payload["files"]),
                                            "engine_version": payload["engine_version"]}},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
