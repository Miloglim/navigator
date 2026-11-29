"""Pure account capabilities. Database state and HTTP details are supplied by callers."""
import ipaddress

from core.contracts import (ROLE_SUPERADMIN, ROLE_ADMIN, ROLE_OPERATOR, ROLE_SALES, SALES_SCOPED_GET,
    OPS_OWNERSHIP_GET, OWNERSHIP_QUERY_PARAM, OWNERSHIP_MINE, OWNERSHIP_ALL)

ROLE_VIEWS = {
    ROLE_SUPERADMIN: ("sales", "ops", "config", "account", "monitor"),
    ROLE_ADMIN: ("sales", "ops", "config", "account", "monitor"),
    ROLE_OPERATOR: ("sales", "ops", "account"),
    ROLE_SALES: ("sales", "account"),
}
SESSION_SECURITY_FIELDS = ("role", "active", "password_hash")


def account_identity(row):
    return {"user_id": row["user_id"], "name": row["name"], "display_name": (dict(row).get("display_name") or row["name"]), "role": row["role"],
            "must_change_password":bool(dict(row).get('must_change_password')),
            "views": list(ROLE_VIEWS.get(row["role"], ()))}


def scoped_sales_query(path, query, session):
    """Quote visibility by account; OPS views pin operators to their own quote identity."""
    if path not in SALES_SCOPED_GET:
        return query
    result = {k:v for k,v in query.items() if k not in ('viewer',OWNERSHIP_QUERY_PARAM)}
    default = OWNERSHIP_MINE if path in OPS_OWNERSHIP_GET else OWNERSHIP_ALL
    choice = query.get(OWNERSHIP_QUERY_PARAM, default)
    if choice not in (OWNERSHIP_MINE, OWNERSHIP_ALL):
        raise ValueError('ownership must be mine or all')
    if session and session['role'] == ROLE_OPERATOR and (path in OPS_OWNERSHIP_GET or OWNERSHIP_QUERY_PARAM in query):
        # 航管账号只管理本人报价身份归属的条目。
        result['viewer'] = session['name']
        return result
    if session and session['role'] in (ROLE_OPERATOR, ROLE_SUPERADMIN) and choice == OWNERSHIP_MINE:
        result['viewer'] = session['name']
    return result


def browser_write_allowed(origin, fetch_site, host, secure=False):
    """Browser cookie writes must come from this origin; CLI requests have no Origin."""
    if fetch_site == "cross-site":
        return False
    if origin:
        return origin == ("https://" if secure else "http://") + host
    return True


def secure_transport(tls=False, peer="", forwarded_proto="", trusted_proxy_https=False):
    """Treat an HTTPS proxy as secure only when explicitly enabled for a private peer."""
    if tls:
        return True
    if not trusted_proxy_https:
        return False
    try:
        if not ipaddress.ip_address(peer).is_private:
            return False
    except (ValueError, TypeError):
        return False
    return str(forwarded_proto).split(",", 1)[0].strip().lower() == "https"


def request_client_ip(peer="", forwarded_for="", trusted_proxy=False):
    """Resolve the closest client IP only for a trusted proxy request.

    Caddy appends the actual peer to X-Forwarded-For. Reading from the right
    avoids accepting a spoofed value that a client may have supplied earlier in
    the chain. Direct clients never get to override their socket address.
    """
    peer_text = str(peer or "").strip()
    if not trusted_proxy:
        return peer_text
    try:
        peer_address = ipaddress.ip_address(peer_text)
    except (ValueError, TypeError):
        return peer_text
    if not peer_address.is_private:
        return peer_text
    for candidate in reversed(str(forwarded_for or "").split(",")):
        candidate = candidate.strip()
        if not candidate:
            continue
        try:
            return str(ipaddress.ip_address(candidate))
        except (ValueError, TypeError):
            continue
    return peer_text


def record_in_scope(account, record):
    """Legacy routes/groups no longer impose business visibility or action permissions."""
    return bool(account and account.get('active'))


def session_security_changed(before, after):
    return bool(before and any(before.get(key) != after.get(key) for key in SESSION_SECURITY_FIELDS))

