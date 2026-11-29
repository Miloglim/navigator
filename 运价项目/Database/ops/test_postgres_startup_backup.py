from __future__ import annotations

import unittest

from ops.postgres_backup import startup_backup_mode


class StartupBackupModeTests(unittest.TestCase):
    def test_defaults_to_disabled(self) -> None:
        self.assertEqual(startup_backup_mode({}), "disabled")

    def test_accepts_required(self) -> None:
        self.assertEqual(startup_backup_mode({"FREIGHT_STARTUP_BACKUP": "required"}), "required")

    def test_rejects_unknown_values(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "只允许 required 或 disabled"):
            startup_backup_mode({"FREIGHT_STARTUP_BACKUP": "off"})


if __name__ == "__main__":
    unittest.main()
