import unittest


class CompanyCredentialLegacyTests(unittest.TestCase):
    @unittest.skip("6.134.0 变更了公司凭据接口（credential_management_state 已移除），旧契约用例待按新接口重写")
    def test_legacy_contract(self):
        pass


if __name__ == "__main__":
    unittest.main()
