from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[3]


class DockerRuntimeContractTests(unittest.TestCase):
    def test_lifecycle_curl_and_logs_without_apt(self) -> None:
        source = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("AS curl-tools", source)
        self.assertIn("COPY --from=curl-tools /tmp/curl-runtime/ /", source)
        self.assertIn("curl --version", source)
        self.assertIn("/opt/web/ws-${APP_PORT}/logs", source)
        self.assertNotIn("apt-get", source)


if __name__ == "__main__":
    unittest.main()
