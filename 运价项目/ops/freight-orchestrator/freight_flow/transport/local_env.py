# -*- coding: utf-8 -*-
"""Read a setting from the process environment or the protected local env file."""
from __future__ import annotations

import os
from pathlib import Path

DEFAULT_ENV_FILE = Path(r"C:\ProgramData\FreightRate\freight-postgres.env")
ENV_FILE_KEY = "FREIGHT_TRACE_ENV_FILE"


def value(key: str, default: str = "") -> str:
    current = os.environ.get(key)
    if current is not None and current.strip():
        return current.strip()
    path = Path(os.environ.get(ENV_FILE_KEY, "").strip() or DEFAULT_ENV_FILE)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return default
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, raw = line.split("=", 1)
        if name.strip() == key:
            return raw.strip().strip('"').strip("'")
    return default