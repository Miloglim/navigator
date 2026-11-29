from __future__ import annotations

import threading
import unittest
from urllib.request import Request, urlopen

import manual_server


class AckActuatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.original = dict(manual_server.CFG)
        self.server = manual_server.FreightHTTPServer(("127.0.0.1", 0), manual_server.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        manual_server.CFG.clear()
        manual_server.CFG.update(self.original)

    def test_info_get_and_head(self) -> None:
        with urlopen(self.base + manual_server.ACTUATOR_INFO_PATH, timeout=2) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), b'{"status": "UP"}')
        with urlopen(Request(self.base + manual_server.ACTUATOR_INFO_PATH, method="HEAD"), timeout=2) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), b"")

    def test_prometheus_text(self) -> None:
        with urlopen(self.base + manual_server.ACTUATOR_PROMETHEUS_PATH, timeout=2) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("navigator_up 1", response.read().decode("ascii"))


if __name__ == "__main__":
    unittest.main()
