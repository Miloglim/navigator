"""Pure account capabilities. Database state and HTTP details are supplied by callers."""
import ipaddress
from urllib.parse import urlparse

from core.contracts import (ROLE_SUPERADMIN, ROLE_ADMIN, ROLE_OPERATOR, ROLE_SALES, SALES_SCOPED_GET,
    OPS_OWNERSHIP_GET, OWNERSHIP_QUERY_PARAM, OWNERSHIP_MINE, OWNERSHIP_ALL)

ROLE_VIEWS = {
    ROLE_SUPERADMIN: ("sales", "ops", "config", "account", "monitor"),
    ROLE_ADMIN: ("sales", "ops", "config", "account", "monitor"),
    ROLE_OPERATOR: ("sales", "ops", "account"),
    ROLE_SALES: ("sales", "account"),
}
SESSION_SECURITY_FIELDS = ("role", "active", "password_hash")

# Proxies allowed to terminate TLS for us: loopback, RFC1918 and the cloud
# shared address range used by internal load balancers.
DEFAULT_TRUSTED_PROXY_NETWORKS = ("127.0.0.1/32", "::1/128", "10.0.0.0/8",
                                  "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")


def parse_networks(raw):
    """Comma separated CIDRs; empty or invalid input falls back to the defaults."""
    items = [item.strip() for item in str(raw or "").split(",") if item.strip()]
    networks = []
    for item in items:
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            continue
    if networks:
        return tuple(networks)
    return tuple(ipaddress.ip_network(item) for item in DEFAULT_TRUSTED_PROXY_NETWORKS)


def _trusted_proxy_peer(peer, networks=None):
    try:
        address = ipaddress.ip_address(str(peer or "").strip())
    except (ValueError, TypeError):
        return False
    if address.is_private:
        return True
    for network in (networks or DEFAULT_TRUSTED_PROXY_NETWORKS):
        if isinstance(network, str):
            network = ipaddress.ip_network(network)
        if network.version == address.version and address in network:
            return True
    return False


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


def normalize_origin(value):
    """scheme://host[:port] lowercased, default ports and trailing slashes removed."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parts = urlparse(text)
    except ValueError:
        return ""
    scheme = (parts.scheme or "").lower()
    host = (parts.hostname or "").lower()
    if scheme not in ("http", "https") or not host:
        return ""
    try:
        port = parts.port
    except ValueError:
        return ""
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        return "%s://%s:%d" % (scheme, host, port)
    return "%s://%s" % (scheme, host)


def parse_origins(raw):
    """Comma separated absolute origins; duplicates and malformed entries are dropped."""
    origins = []
    for item in str(raw or "").split(","):
        value = normalize_origin(item)
        if value and value not in origins:
            origins.append(value)
    return tuple(origins)


def origin_allowed(origin, host="", secure=False, allowed_origins=()):
    """A browser Origin is accepted when it matches a configured public origin."""
    candidate = normalize_origin(origin)
    if not candidate:
        return True
    configured = tuple(allowed_origins or ())
    if configured:
        return candidate in configured
    expected = normalize_origin(("https://" if secure else "http://") + str(host or ""))
    return bool(expected) and candidate == expected


def browser_write_allowed(origin, fetch_site, host, secure=False, allowed_origins=()):
    """Browser cookie writes must come from an accepted origin; CLI requests carry none."""
    if fetch_site == "cross-site":
        return False
    return origin_allowed(origin, host=host, secure=secure, allowed_origins=allowed_origins)


def secure_transport(tls=False, peer="", forwarded_proto="", trusted_proxy_https=False, trusted_networks=None):
    """Treat an HTTPS proxy as secure only when explicitly enabled for a trusted peer."""
    if tls:
        return True
    if not trusted_proxy_https:
        return False
    if not _trusted_proxy_peer(peer, trusted_networks):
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

