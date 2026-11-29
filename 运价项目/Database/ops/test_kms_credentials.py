from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from ops.kms_credentials import (
    apply_kms_environment,
    postgres_kms_secret_name,
    resolve_postgres_kms_credential,
)


class KmsCredentialTests(unittest.TestCase):
    def test_secret_name_prefers_explicit_environment_key(self) -> None:
        self.assertEqual(
            postgres_kms_secret_name({
                "FREIGHT_POSTGRES_KMS_SECRET": "explicit-secret",
                "postgres.password": "dotted-secret",
            }),
            "explicit-secret",
        )

    def test_resolves_username_and_password(self) -> None:
        requests = []

        def request(url, body):
            requests.append((url, body))
            return {"code": 200, "data": {"secretValue": json.dumps({
                "AccountName": "db-user",
                "AccountPassword": "db-password",
            })}}

        credential = resolve_postgres_kms_credential({
            "FREIGHT_POSTGRES_KMS_SECRET": "database-secret",
            "YQN_APOLLO_CLUSTER": "qa4",
            "APP_ID": "22125",
        }, request)

        self.assertEqual(credential, ("db-user", "db-password"))
        self.assertEqual(requests[0][0], "http://42069.qa4.yqn.corp:42069/aliyun/kms/secret")
        model = requests[0][1]["model"]
        self.assertEqual(model["secretName"], "database-secret")
        self.assertEqual(model["appId"], "22125")

    def test_apply_sets_runtime_environment_without_logging_values(self) -> None:
        env = {
            "FREIGHT_POSTGRES_KMS_SECRET": "database-secret",
            "YQN_APOLLO_CLUSTER": "qa4",
            "APP_ID": "22125",
        }
        with patch.dict("os.environ", env, clear=False), patch(
            "ops.kms_credentials.resolve_postgres_kms_credential",
            return_value=("db-user", "db-password"),
        ):
            apply_kms_environment()
            import os
            self.assertEqual(os.environ["FREIGHT_POSTGRES_USER"], "db-user")
            self.assertEqual(os.environ["FREIGHT_POSTGRES_PASSWORD"], "db-password")

    def test_rejects_incomplete_kms_response_without_secret_name(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "KMS credential is invalid") as caught:
            resolve_postgres_kms_credential({
                "FREIGHT_POSTGRES_KMS_SECRET": "private-secret-name",
                "YQN_APOLLO_CLUSTER": "qa4",
                "APP_ID": "22125",
            }, lambda _url, _body: {"code": 200, "data": {"secretValue": "{}"}})
        self.assertNotIn("private-secret-name", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
