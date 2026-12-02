import json
import os
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class StdioProtocolTests(unittest.TestCase):
    def test_initialize_and_tools_list_over_stdio(self):
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ]
        process = subprocess.run(
            [sys.executable, "-m", "navigator_mcp"],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": str(ROOT)},
            input="\n".join(json.dumps(item) for item in messages) + "\n",
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        replies = [json.loads(line) for line in process.stdout.splitlines() if line.strip()]
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "navigator-mcp")
        self.assertEqual(len(replies[1]["result"]["tools"]), 6)


if __name__ == "__main__":
    unittest.main()

