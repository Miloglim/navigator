import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from navigator_mcp.tools import TOOLS


class ToolContractTests(unittest.TestCase):
    def test_p0_tools_are_unique_and_read_only(self):
        names = [tool["name"] for tool in TOOLS]
        self.assertEqual(len(names), len(set(names)))
        for tool in TOOLS:
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertEqual(tool["inputSchema"]["type"], "object")

    def test_no_write_tool_is_exposed(self):
        names = {tool["name"] for tool in TOOLS}
        self.assertNotIn("navigator_pending_update", names)
        self.assertNotIn("navigator_master_save", names)
        self.assertNotIn("navigator_trace_batch", names)


if __name__ == "__main__":
    unittest.main()
