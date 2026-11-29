import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict

from ops.postgres_migrate import POSTGRES_DSN_ENV
from ops.postgres_sync import load_dsn


class PostgresSyncTests(unittest.TestCase):
    def test_load_dsn_reads_only_expected_key(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / "freight-postgres.env"
            env_file.write_text("OTHER=value\n%s=postgresql://user:password@127.0.0.1/freight\n" % POSTGRES_DSN_ENV,
                                encoding="ascii")
            self.assertEqual(load_dsn(env_file), "postgresql://user:password@127.0.0.1/freight")

    def test_load_dsn_rejects_missing_or_duplicate_key(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / "freight-postgres.env"
            env_file.write_text("OTHER=value\n", encoding="ascii")
            with self.assertRaises(RuntimeError):
                load_dsn(env_file)
            env_file.write_text("%s=a\n%s=b\n" % (POSTGRES_DSN_ENV, POSTGRES_DSN_ENV), encoding="ascii")
            with self.assertRaises(RuntimeError):
                load_dsn(env_file)

    def test_load_dsn_reads_container_environment_before_file(self):
        env = {
            "FREIGHT_POSTGRES_HOST": "navigator-postgres",
            "FREIGHT_POSTGRES_PORT": "5432",
            "FREIGHT_POSTGRES_DATABASE": "freight_rate_ledger",
            "FREIGHT_POSTGRES_USER": "freight_rate_app",
            "FREIGHT_POSTGRES_PASSWORD": "p@ss word",
        }
        with patch.dict("os.environ", env, clear=True):
            self.assertEqual(load_dsn(Path("missing.env")),
                             "postgresql://freight_rate_app:p%40ss%20word@navigator-postgres:5432/freight_rate_ledger")

    def test_load_dsn_identifies_the_container_service(self):
        env = {
            "FREIGHT_POSTGRES_HOST": "company-postgres.internal",
            "FREIGHT_POSTGRES_DATABASE": "milogin_center",
            "FREIGHT_POSTGRES_USER": "company_app",
            "FREIGHT_POSTGRES_PASSWORD": "password",
            "FREIGHT_POSTGRES_APPLICATION_NAME": "navigator-api",
        }
        with patch.dict("os.environ", env, clear=True):
            self.assertEqual(load_dsn(Path("missing.env")),
                             "postgresql://company_app:password@company-postgres.internal:5432/milogin_center?application_name=navigator-api")

    def test_load_dsn_applies_product_schema(self):
        env = {
            "FREIGHT_POSTGRES_HOST": "company-postgres.internal",
            "FREIGHT_POSTGRES_DATABASE": "milogin_center",
            "FREIGHT_POSTGRES_USER": "company_app",
            "FREIGHT_POSTGRES_PASSWORD": "password",
            "FREIGHT_POSTGRES_SCHEMA": "navigator",
        }
        with patch.dict("os.environ", env, clear=True):
            self.assertEqual(load_dsn(Path("missing.env")),
                             "postgresql://company_app:password@company-postgres.internal:5432/milogin_center?options=-c%20search_path%3Dnavigator%2Cpublic")

    def test_product_schema_options_never_use_plus_for_spaces(self):
        env = {
            "FREIGHT_POSTGRES_HOST": "company-postgres.internal",
            "FREIGHT_POSTGRES_DATABASE": "milogin_center",
            "FREIGHT_POSTGRES_USER": "company_app",
            "FREIGHT_POSTGRES_PASSWORD": "password",
            "FREIGHT_POSTGRES_SCHEMA": "navigator",
        }
        with patch.dict("os.environ", env, clear=True):
            dsn = load_dsn(Path("missing.env"))
        self.assertIn("options=-c%20search_path%3Dnavigator%2Cpublic", dsn)
        self.assertNotIn("+search_path", dsn)
        self.assertEqual(conninfo_to_dict(dsn)["options"], "-c search_path=navigator,public")

    def test_load_dsn_rejects_partial_container_environment(self):
        with patch.dict("os.environ", {"FREIGHT_POSTGRES_HOST": "navigator-postgres"}, clear=True):
            with self.assertRaises(RuntimeError):
                load_dsn(Path("missing.env"))


if __name__ == "__main__":
    unittest.main()
