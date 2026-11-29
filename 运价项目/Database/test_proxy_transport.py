import unittest

from services.access_policy import (browser_write_allowed, normalize_origin, origin_allowed,
                                    parse_networks, parse_origins, secure_transport)


class ProxyTransportTests(unittest.TestCase):
    def test_forwarded_https_is_trusted_only_for_private_peers_when_enabled(self):
        self.assertTrue(secure_transport(False, "172.18.0.4", "https", True))
        self.assertFalse(secure_transport(False, "47.96.159.26", "https", True))
        self.assertFalse(secure_transport(False, "172.18.0.4", "https", False))
        self.assertFalse(secure_transport(False, "172.18.0.4", "http", True))

    def test_native_tls_remains_authoritative(self):
        self.assertTrue(secure_transport(True, "172.18.0.4", "", False))

    def test_cloud_proxy_peer_is_trusted(self):
        self.assertTrue(secure_transport(False, "100.127.4.9", "https", True))
        self.assertTrue(secure_transport(False, "100.127.4.9", "https", True,
                                         trusted_networks=parse_networks("100.64.0.0/10")))
        self.assertFalse(secure_transport(False, "100.127.4.9", "https", True,
                                          trusted_networks=parse_networks("10.0.0.0/8")))


class OriginPolicyTests(unittest.TestCase):
    def test_configured_origins_decide_without_proxy_headers(self):
        allowed = parse_origins("https://pro-22125.iyunquna.com/ , http://22125.qa4.yqn.corp:22125")
        self.assertEqual(allowed, ("https://pro-22125.iyunquna.com", "http://22125.qa4.yqn.corp:22125"))
        self.assertTrue(origin_allowed("https://pro-22125.iyunquna.com", "svc-22125", False, allowed))
        self.assertTrue(origin_allowed("HTTP://22125.QA4.YQN.CORP:22125", "", False, allowed))
        self.assertFalse(origin_allowed("https://evil.example.com", "pro-22125.iyunquna.com", True, allowed))
        self.assertFalse(browser_write_allowed("https://evil.example.com", "same-origin",
                                               "pro-22125.iyunquna.com", True, allowed))

    def test_missing_origin_is_not_a_browser_write(self):
        self.assertTrue(browser_write_allowed(None, "same-origin", "pro-22125.iyunquna.com", True, ()))

    def test_legacy_scheme_host_rule_still_applies_without_configuration(self):
        self.assertTrue(origin_allowed("https://pro-22125.iyunquna.com", "pro-22125.iyunquna.com", True))
        self.assertFalse(origin_allowed("https://pro-22125.iyunquna.com", "pro-22125.iyunquna.com", False))

    def test_cross_site_is_always_rejected(self):
        self.assertFalse(browser_write_allowed("https://pro-22125.iyunquna.com", "cross-site",
                                               "pro-22125.iyunquna.com", True,
                                               ("https://pro-22125.iyunquna.com",)))

    def test_origin_normalization_drops_default_ports(self):
        self.assertEqual(normalize_origin("https://A.example.com:443/"), "https://a.example.com")
        self.assertEqual(normalize_origin("http://a.example.com:80"), "http://a.example.com")
        self.assertEqual(normalize_origin("not a url"), "")


if __name__ == "__main__":
    unittest.main()
