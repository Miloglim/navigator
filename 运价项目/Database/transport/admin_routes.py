"""Route-only terminal adapters; caller authentication is handled by the host."""
from core.admin_contracts import PUBLISHER_BIND_ROUTE


def build_admin_routes(connect, repository, people, hash_password, now):
    from ops import publisher_identity
    from core.contracts import ok
    def read(operation, query):
        conn = connect()
        try:
            return operation(conn,query)
        finally:
            conn.close()
    def write(operation, body):
        conn = connect()
        try:
            return operation(conn,body)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    return ({PUBLISHER_BIND_ROUTE:lambda q:read(lambda c,x:ok(publisher_identity.choices(c,x.get("user_id"),x.get("q"))),q)},
            {PUBLISHER_BIND_ROUTE:lambda b:write(lambda c,x:publisher_identity.bind(c,x,now()),b)})
