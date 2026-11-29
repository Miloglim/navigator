from __future__ import annotations

import os
import unittest
from unittest.mock import patch

import ops.apollo_bootstrap as bootstrap


class ApolloBootstrapTests(unittest.TestCase):
    def test_rejects_missing_explicit_cluster_and_metadata(self) -> None:
        with patch.dict(os.environ, {"APOLLO_REQUIRED": "1", "APP_ID": "22125"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "YQN_APOLLO_CLUSTER"):
                bootstrap.apply_apollo_environment()

    def test_maps_dotted_postgres_secret_to_environment_key(self) -> None:
        payload = {"configurations": {
            "FREIGHT_POSTGRES_HOST": "db.example",
            "postgres.password": "database-secret",
        }}
        with patch.dict(os.environ, {
            "APOLLO_REQUIRED": "1",
            "APP_ID": "22125",
            "YQN_APOLLO_CLUSTER": "qa4",
            "YQN_APOLLO_METADATA": "http://apollo.test",
        }, clear=True), patch.object(bootstrap, "_fetch_json", return_value=payload), patch.object(
            bootstrap, "apply_kms_environment"
        ) as apply_kms:
            bootstrap.apply_apollo_environment()
            self.assertEqual(os.environ["FREIGHT_POSTGRES_HOST"], "db.example")
            self.assertEqual(os.environ["FREIGHT_POSTGRES_KMS_SECRET"], "database-secret")
            apply_kms.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
