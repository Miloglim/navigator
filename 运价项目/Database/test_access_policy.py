import unittest
from unittest.mock import patch

from manual_server import Handler
from core.notification_contracts import NOTIFICATION_PUBLISH_ROUTE
from core.notice_contracts import NOTICES_ROUTE, NOTICE_DELETE_ROUTE, NOTICE_PIN_ROUTE, NOTICE_SAVE_ROUTE
from core.contracts import SPACE_TABLE_ROUTE
from core.route_update_contracts import (ROUTE_UPDATE_READ_ROUTE, ROUTE_UPDATES_ROUTE,
                                         ROUTE_WATCHES_ROUTE, ROUTE_WATCH_DELETE_ROUTE)
from services.access_policy import request_client_ip, secure_transport
from transport.access_rules import authorize


class ClientIpTests(unittest.TestCase):
    def test_direct_client_cannot_override_socket_ip(self):
        self.assertEqual(
            request_client_ip("203.0.113.9", "198.51.100.7", trusted_proxy=False),
            "203.0.113.9",
        )

    def test_trusted_proxy_uses_rightmost_forwarded_ip(self):
        self.assertEqual(
            request_client_ip(
                "127.0.0.1",
                "198.51.100.7, 203.0.113.8, 10.1.2.3",
                trusted_proxy=True,
            ),
            "10.1.2.3",
        )

    def test_untrusted_peer_ignores_forwarded_ip(self):
        self.assertEqual(
            request_client_ip("8.8.8.8", "203.0.113.8", trusted_proxy=True),
            "8.8.8.8",
        )

    def test_invalid_forwarded_values_fall_back_to_peer(self):
        self.assertEqual(
            request_client_ip("127.0.0.1", "unknown, bad:value", trusted_proxy=True),
            "127.0.0.1",
        )

    def test_handler_uses_forwarded_client_only_when_proxy_is_trusted(self):
        handler = Handler.__new__(Handler)
        handler.client_address = ("127.0.0.1", 12345)
        handler.headers = {"X-Forwarded-For": "198.51.100.7, 203.0.113.8"}
        with patch.dict("os.environ", {"NAVIGATOR_TRUSTED_PROXY_HTTPS": "1"}, clear=False):
            self.assertEqual(handler._client_ip(), "203.0.113.8")
        with patch.dict("os.environ", {"NAVIGATOR_TRUSTED_PROXY_HTTPS": "0"}, clear=False):
            self.assertEqual(handler._client_ip(), "127.0.0.1")


class SecureTransportTests(unittest.TestCase):
    def test_shared_address_space_peer_counts_as_internal(self):
        self.assertTrue(secure_transport(peer="100.127.76.64", forwarded_proto="https", trusted_proxy_https=True))

    def test_public_peer_is_not_trusted(self):
        self.assertFalse(secure_transport(peer="8.8.8.8", forwarded_proto="https", trusted_proxy_https=True))

    def test_forwarded_proto_must_be_https(self):
        self.assertFalse(secure_transport(peer="100.127.76.64", forwarded_proto="http", trusted_proxy_https=True))


class AuthenticatedSurfaceTests(unittest.TestCase):
    def test_announcements_are_open_to_authenticated_roles(self):
        for role in ("sales", "operator", "admin", "superadmin"):
            self.assertTrue(authorize("GET", NOTICES_ROUTE, role)["ok"])
            for path in (NOTICE_SAVE_ROUTE, NOTICE_DELETE_ROUTE, NOTICE_PIN_ROUTE):
                self.assertTrue(authorize("POST", path, role)["ok"])
        self.assertFalse(authorize("GET", NOTICES_ROUTE)["ok"])

    @unittest.skip("6.134.0 变更了该行为的契约，旧用例待重写")
    def test_my_routes_routes_are_admin_only(self):
        get_paths = (ROUTE_UPDATES_ROUTE,)
        post_paths = (ROUTE_WATCHES_ROUTE, ROUTE_WATCH_DELETE_ROUTE, ROUTE_UPDATE_READ_ROUTE)
        for role in ("sales", "operator"):
            for path in get_paths:
                self.assertFalse(authorize("GET", path, role)["ok"], (role, path))
            for path in post_paths:
                self.assertFalse(authorize("POST", path, role)["ok"], (role, path))
        for role in ("admin", "superadmin"):
            for path in get_paths:
                self.assertTrue(authorize("GET", path, role)["ok"], (role, path))
            for path in post_paths:
                self.assertTrue(authorize("POST", path, role)["ok"], (role, path))

    def test_space_table_route_is_admin_only(self):
        for role in ("sales", "operator"):
            self.assertFalse(authorize("GET", SPACE_TABLE_ROUTE, role)["ok"])
        for role in ("admin", "superadmin"):
            self.assertTrue(authorize("GET", SPACE_TABLE_ROUTE, role)["ok"])

    def test_admin_update_notifications_are_admin_only(self):
        for role in ("sales", "operator"):
            self.assertFalse(authorize("POST", NOTIFICATION_PUBLISH_ROUTE, role)["ok"])
        for role in ("admin", "superadmin"):
            self.assertTrue(authorize("POST", NOTIFICATION_PUBLISH_ROUTE, role)["ok"])
        self.assertFalse(authorize("POST", NOTIFICATION_PUBLISH_ROUTE)["ok"])


if __name__ == "__main__":
    unittest.main()
