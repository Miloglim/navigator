"""Small dependency-free HTTP client for the Navigator API."""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


class NavigatorError(RuntimeError):
    def __init__(self, message: str, *, status: int = 0, code: str = "", payload=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.payload = payload


def _query_value(value):
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (list, tuple)):
        return ",".join(str(item) for item in value)
    return value


class NavigatorClient:
    def __init__(self, base_url: str, token: str, timeout: float = 20.0):
        self.base_url = str(base_url or "").rstrip("/")
        self.token = str(token or "").strip()
        self.timeout = float(timeout)
        if not self.base_url.startswith(("http://", "https://")):
            raise ValueError("NAVIGATOR_BASE_URL must start with http:// or https://")
        if not self.token:
            raise ValueError("NAVIGATOR_API_TOKEN is required")

    def _request(self, method: str, path: str, *, query=None, body=None):
        params = {key: _query_value(value) for key, value in (query or {}).items()
                  if value is not None and value != ""}
        url = self.base_url + path
        if params:
            url += ("&" if "?" in url else "?") + urlencode(params)
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = Request(url, data=data, method=method, headers={
            "Authorization": "Bearer " + self.token,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "navigator-mcp/1.0",
        })
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            raw = error.read().decode("utf-8", "replace")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"ok": False, "error": raw or str(error)}
            message = str(payload.get("error") or payload.get("message") or error)
            raise NavigatorError(message, status=error.code,
                                 code=str(payload.get("code") or ""), payload=payload) from error
        except URLError as error:
            raise NavigatorError("Navigator API unavailable: " + str(error.reason)) from error
        except json.JSONDecodeError as error:
            raise NavigatorError("Navigator returned invalid JSON") from error
        if not isinstance(payload, dict) or not payload.get("ok"):
            message = payload.get("error") if isinstance(payload, dict) else "Invalid response"
            raise NavigatorError(str(message or "Navigator request failed"), payload=payload)
        return payload.get("data")

    def rates_search(self, **params):
        return self._request("GET", "/api/partner/v1/rates", query=params)

    def rate_detail(self, rate_id: str):
        return self._request("GET", "/api/partner/v1/rates/" + quote(str(rate_id), safe=""))

    def rate_changes(self, **params):
        return self._request("GET", "/api/partner/v1/rates/changes", query=params)

    def rate_facets(self, dimension: str = ""):
        return self._request("GET", "/api/partner/v1/rates/facets", query={"dimension": dimension})

    def master(self, full: bool = True):
        return self._request("GET", "/api/agent/v1/master", query={"full": "1" if full else "0"})

    def pending(self, **params):
        return self._request("GET", "/api/agent/v1/pending", query=params)

