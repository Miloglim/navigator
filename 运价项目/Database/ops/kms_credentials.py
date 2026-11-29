"""Resolve PostgreSQL credentials from the company KMS at startup."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import time
from collections.abc import Callable, Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


KMS_SALT = "default_salt"
KMS_RANDOM_ALPHABET = "1234567890!@#$%^&*()_+=-"
KMS_RANDOM_LENGTH = 6
KMS_TIMEOUT_SECONDS = 10
CLUSTER_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$", re.IGNORECASE)
APP_ID_PATTERN = re.compile(r"^\d{1,10}$")


def postgres_kms_secret_name(env: Mapping[str, str] = os.environ) -> str:
    return (env.get("FREIGHT_POSTGRES_KMS_SECRET", "") or env.get("postgres.password", "")).strip()


def _request_json(url: str, body: dict[str, Any]) -> Any:
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = Request(url, data=payload, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=KMS_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        raise RuntimeError("KMS request failed") from exc


def _credential_from_secret(raw: str) -> tuple[str, str]:
    try:
        value = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("KMS credential is invalid") from exc
    if not isinstance(value, dict):
        raise RuntimeError("KMS credential is invalid")
    raw_username = value.get("AccountName") or value.get("username")
    raw_password = value.get("AccountPassword") or value.get("password")
    username = raw_username.strip() if isinstance(raw_username, str) else ""
    password = raw_password if isinstance(raw_password, str) else ""
    if not username or not password:
        raise RuntimeError("KMS credential is invalid")
    return username, password


def resolve_postgres_kms_credential(
    env: Mapping[str, str] = os.environ,
    request_json: Callable[[str, dict[str, Any]], Any] = _request_json,
) -> tuple[str, str]:
    secret_name = postgres_kms_secret_name(env)
    cluster = (env.get("YQN_APOLLO_CLUSTER", "") or "qa4").strip()
    app_id = (env.get("APP_ID", "") or env.get("APP_PORT", "22125")).strip()
    if not secret_name or not CLUSTER_PATTERN.fullmatch(cluster) or not APP_ID_PATTERN.fullmatch(app_id):
        raise RuntimeError("KMS configuration is incomplete")

    timestamp = str(int(time.time() * 1000))
    random_text = "".join(secrets.choice(KMS_RANDOM_ALPHABET) for _ in range(KMS_RANDOM_LENGTH))
    sign_text = "|".join((app_id, cluster, timestamp, random_text, KMS_SALT))
    sign = base64.b64encode(hashlib.sha256(sign_text.encode("utf-8")).digest()).decode("ascii")
    endpoint = f"http://42069.{cluster}.yqn.corp:42069/aliyun/kms/secret"
    body = {
        "header": {},
        "model": {
            "secretName": secret_name,
            "env": cluster,
            "appId": app_id,
            "timestamp": timestamp,
            "random": random_text,
            "sign": sign,
        },
    }
    response = request_json(endpoint, body)
    if not isinstance(response, dict) or response.get("code") != 200 or not isinstance(response.get("data"), dict):
        raise RuntimeError("KMS request failed")
    secret_value = str(response["data"].get("secretValue") or "").strip()
    if not secret_value:
        raise RuntimeError("KMS credential is invalid")
    return _credential_from_secret(secret_value)


def apply_kms_environment(env: Mapping[str, str] = os.environ) -> None:
    if not postgres_kms_secret_name(env):
        return
    username, password = resolve_postgres_kms_credential(env)
    os.environ["FREIGHT_POSTGRES_USER"] = username
    os.environ["FREIGHT_POSTGRES_PASSWORD"] = password
    print("[kms] loaded PostgreSQL credential", flush=True)
