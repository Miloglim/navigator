import unittest

from ops.postgres_schema_transfer import rewrite_dump, validate_schema


class SchemaTransferTests(unittest.TestCase):
    def test_rewrites_sql_but_never_copy_payload(self):
        source = (
            b"CREATE SCHEMA public;\n"
            b"CREATE TABLE public.demo (id integer);\n"
            b"COPY public.demo (id) FROM stdin;\n"
            b"public.inside-data\n"
            b"\\.\n"
            b"CREATE INDEX demo_idx ON public.demo (id);\n"
        )
        result = rewrite_dump(source, "public", "navigator_import_20261109").decode("utf-8")
        self.assertNotIn("CREATE SCHEMA public", result)
        self.assertIn("CREATE TABLE navigator_import_20261109.demo", result)
        self.assertIn("COPY navigator_import_20261109.demo", result)
        self.assertIn("public.inside-data", result)
        self.assertIn("ON navigator_import_20261109.demo", result)

    def test_staging_schema_requires_prefix_and_write_target_is_allowed(self):
        self.assertEqual(validate_schema("navigator_import_test", staging=True), "navigator_import_test")
        with self.assertRaises(ValueError):
            validate_schema("navigator", staging=True)
        self.assertEqual(validate_schema("navigator"), "navigator")
        with self.assertRaises(ValueError):
            validate_schema("public")


if __name__ == "__main__":
    unittest.main()
