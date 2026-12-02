"""Minimal stdio MCP server for Navigator."""
from __future__ import annotations

import json
import os
import sys
from typing import Callable

from .client import NavigatorClient, NavigatorError
from .tools import TOOLS, call_tool


SERVER_INFO = {"name": "navigator-mcp", "version": "1.0.0"}
PROTOCOL_VERSION = "2024-11-05"


def default_client_factory():
    token = os.environ.get("NAVIGATOR_API_TOKEN", "").strip()
    if not token:
        token_file = os.environ.get("NAVIGATOR_TOKEN_FILE", "").strip()
        if token_file:
            try:
                from pathlib import Path
                token = Path(token_file).read_text(encoding="utf-8").strip()
            except OSError as error:
                raise ValueError("Unable to read NAVIGATOR_TOKEN_FILE: " + str(error)) from error
    return NavigatorClient(os.environ.get("NAVIGATOR_BASE_URL", ""), token)


def _response(request_id, result=None, error=None):
    payload = {"jsonrpc": "2.0", "id": request_id}
    if error is not None:
        payload["error"] = error
    else:
        payload["result"] = result
    return payload


def handle_message(message: dict, client_factory: Callable = default_client_factory):
    request_id = message.get("id")
    method = message.get("method")
    if method == "initialize":
        requested = str((message.get("params") or {}).get("protocolVersion") or PROTOCOL_VERSION)
        return _response(request_id, {
            "protocolVersion": requested or PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        })
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return _response(request_id, {})
    if method == "tools/list":
        return _response(request_id, {"tools": list(TOOLS)})
    if method == "tools/call":
        params = message.get("params") or {}
        name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        try:
            result = call_tool(client_factory(), name, arguments)
            return _response(request_id, {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "isError": False,
            })
        except (ValueError, NavigatorError) as error:
            return _response(request_id, {
                "content": [{"type": "text", "text": str(error)}],
                "isError": True,
            })
        except Exception as error:  # noqa: BLE001 - MCP must return a structured error
            return _response(request_id, {
                "content": [{"type": "text", "text": "Navigator MCP error: " + str(error)}],
                "isError": True,
            })
    return _response(request_id, error={"code": -32601, "message": "Method not found"})


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
            result = handle_message(message)
        except json.JSONDecodeError:
            result = _response(None, error={"code": -32700, "message": "Parse error"})
        if result is not None:
            sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0

