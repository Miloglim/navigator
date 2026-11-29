"""Transport adapters for partner credentials and the external rate API."""
from __future__ import annotations

import time

from core.contracts import fail, ok
from core.partner_api_contracts import (
    PARTNER_API_PREFIX,
    PARTNER_CREDENTIAL_ROUTE,
    PARTNER_DOCS_ROUTE,
    PARTNER_OPENAPI_ROUTE,
    PARTNER_RATE_CHANGES_ROUTE,
    PARTNER_RATE_DETAIL_PREFIX,
    PARTNER_RATE_FACETS_ROUTE,
    PARTNER_RATE_SUGGEST_ROUTE,
    PARTNER_RATES_ROUTE,
)
from ops import partner_api as store
from services import partner_api as rules


def build_partner_credential_routes(read, change):
    return (
        {PARTNER_CREDENTIAL_ROUTE: lambda query: read(query.get("_actor_id") or "")},
        {PARTNER_CREDENTIAL_ROUTE: lambda body: change(
            body.get("_actor_id") or "", rules.credential_request(body)
        )},
    )


def matches(path: str) -> bool:
    return path == PARTNER_OPENAPI_ROUTE or (
        path.startswith(PARTNER_API_PREFIX + "/") and path != PARTNER_DOCS_ROUTE
    )


def handle_get(connection, path: str, query, authorization: str, client_ip: str = "", log=None):
    if path == PARTNER_OPENAPI_ROUTE:
        return 200, ok({"spec": rules.openapi_spec()})
    account = None
    status, result = 500, fail("服务器内部错误", "unavailable")
    started = time.monotonic()
    try:
        account = store.authenticate(connection, authorization)
        internal = bool((account.get("scopes") or {}).get("prospector"))
        if path == PARTNER_RATES_ROUTE:
            import manualdb
            status, result = 200, store.list_rates(connection, manualdb.get_master(connection), query, internal)
        elif path == PARTNER_RATE_FACETS_ROUTE:
            import manualdb
            status, result = 200, store.list_facets(connection, manualdb.get_master(connection), query)
        elif path == PARTNER_RATE_SUGGEST_ROUTE:
            import manualdb
            status, result = 200, store.suggest_rates(connection, manualdb.get_master(connection), query)
        elif path == PARTNER_RATE_CHANGES_ROUTE:
            status, result = 200, store.list_changes(connection, query)
        elif path.startswith(PARTNER_RATE_DETAIL_PREFIX):
            rate_id = rules.rate_id(path.removeprefix(PARTNER_RATE_DETAIL_PREFIX))
            status, result = 200, store.get_rate(connection, rate_id, internal)
        else:
            status, result = 404, fail("not found", "not_found")
    except store.PartnerApiAuthError as error:
        status, result = 401, fail(str(error), "unauthenticated")
    except LookupError as error:
        status, result = 404, fail(str(error), "not_found")
    except ValueError as error:
        status, result = 400, fail(str(error), "invalid_request")
    finally:
        if account is not None:
            try:
                store.record_request(
                    connection, account, rules.request_endpoint(path), status,
                    str((result.get("code") or "") if isinstance(result, dict) else ""),
                    int((time.monotonic() - started) * 1000), client_ip,
                    audit=rules.request_audit(query, result))
            except Exception as error:  # noqa: BLE001 - analytics must not break the customer response
                connection.rollback()
                if log:
                    log("WARN", f"合作伙伴接口调用统计写入失败 endpoint={path}: {error}")
    return status, result
