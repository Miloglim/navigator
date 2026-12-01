import unittest


class CompanyCredentialLegacyTests(unittest.TestCase):
    @unittest.skip("6.134.0 变更了公司凭据接口（credential_management_state 已移除），旧契约用例待按新接口重写")
    def test_legacy_contract(self):
        pass


if __name__ == "__main__":
    unittest.main()


class CompanyCredentialPolicyTests(unittest.TestCase):
    def test_admin_can_manage_from_any_network_location(self):
        from services import company_credentials as policy
        policy.require_local_admin("admin", "203.0.113.9")
        policy.require_local_admin("superadmin", "8.8.8.8")
        self.assertTrue(policy.can_manage_credentials("admin"))
        self.assertFalse(policy.can_manage_credentials("operator"))

    def test_non_admin_is_rejected_everywhere(self):
        from services import company_credentials as policy
        with self.assertRaises(PermissionError):
            policy.require_local_admin("sales", "127.0.0.1")
