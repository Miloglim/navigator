import unittest
from pathlib import Path
from urllib.request import urlopen

from test_navigator_fixture import NavigatorFixture


class FaviconAssetTests(unittest.TestCase):
    def test_favicon_routes_serve_the_synced_files(self):
        web = Path(__file__).with_name("web")
        expected = {
            "/favicon.svg": ("favicon.svg", "image/svg+xml"),
            "/favicon-32.png": ("favicon-32.png", "image/png"),
            "/favicon.ico": ("favicon.ico", "image/x-icon"),
        }
        with NavigatorFixture() as fixture:
            for route, (name, content_type) in expected.items():
                with self.subTest(route=route):
                    with urlopen(fixture.base_url + route, timeout=10) as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.headers.get_content_type(), content_type)
                        self.assertEqual(response.read(), (web / name).read_bytes())


if __name__ == "__main__":
    unittest.main()
