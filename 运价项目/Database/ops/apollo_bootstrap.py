"""Load Apollo application properties into process environment at startup."""
from __future__ import annotations

import json
import os
import re
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ops.kms_credentials import apply_kms_environment


REQUEST_TIMEOUT_SECONDS = 10
DEFAULT_NAMESPACE = "application"
DEFAULT_APP_ID = "22125"


def _enabled(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _text(name: str, fallback: str = "") -> str:
    return os.environ.get(name, fallback).strip()


def _fetch_json(url: str) -> Any:
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def apply_apollo_environment() -> None:
    if _enabled("APOLLO_DISABLE"):
        return
    if not (_enabled("APOLLO_REQUIRED") or _enabled("APOLLO_LOAD")):
        return

    app_id = _text("APP_ID", _text("APP_PORT", DEFAULT_APP_ID))
    cluster = _text("YQN_APOLLO_CLUSTER")
    namespace = _text("APOLLO_NAMESPACE", DEFAULT_NAMESPACE)
    metadata = _text("YQN_APOLLO_METADATA").rstrip("/")
    if not cluster:
        raise RuntimeError("YQN_APOLLO_CLUSTER is required")
    if not metadata:
        raise RuntimeError("YQN_APOLLO_METADATA is required")
    config_service = _text("YQN_APOLLO_CONFIG_SERVICE", metadata).rstrip("/")

    try:
        payload = _fetch_json(f"{config_service}/configs/{app_id}/{cluster}/{namespace}")
    except HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError(f"Apollo configuration is not published: {app_id}/{cluster}/{namespace}") from exc
        raise
    configurations = payload.get("configurations") if isinstance(payload, dict) else None
    if not isinstance(configurations, dict):
        raise RuntimeError(f"Apollo returned no configurations for {app_id}/{cluster}/{namespace}")

    applied = 0
    for key, raw_value in configurations.items():
        if (key == "postgres.password" and isinstance(raw_value, str) and raw_value.strip()
                and "FREIGHT_POSTGRES_KMS_SECRET" not in os.environ):
            os.environ["FREIGHT_POSTGRES_KMS_SECRET"] = raw_value.strip()
            applied += 1
            continue
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or key in os.environ:
            continue
        os.environ[key] = raw_value if isinstance(raw_value, str) else json.dumps(raw_value, ensure_ascii=False)
        applied += 1
    print(f"[apollo] loaded {app_id}/{cluster}/{namespace} ({applied} keys)", flush=True)
    apply_kms_environment()


def startup_apollo_environment() -> None:
    try:
        apply_apollo_environment()
    except Exception as exc:
        if _enabled("APOLLO_REQUIRED"):
            raise RuntimeError(f"Apollo startup failed: {exc}") from None
        print(f"[apollo] skipped: {exc}", flush=True)
