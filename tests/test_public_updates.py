import io
import unittest
import urllib.error
from unittest.mock import patch

import updates


class PublicUpdates(unittest.TestCase):
    def test_anonymous(self):
        for path, binary in [("latest", False), ("assets/123", True)]:
            url = "https://api.github.com/repos/ProjecttLab/ORBIT/releases/" + path
            response = io.BytesIO(b"123")
            response.geturl = lambda: url
            with patch("urllib.request.urlopen", return_value=response) as call:
                self.assertEqual(updates.fetch(path, 3, binary), b"123")
                req = call.call_args.args[0]
                self.assertEqual(req.full_url, url)
                self.assertFalse(req.has_header("Authorization"))
                self.assertEqual(req.get_header("Accept") == "application/octet-stream", binary)

    def test_http_failures(self):
        for code in (403, 404, 429, 502):
            error = urllib.error.HTTPError("https://api.github.com", code, "", {}, None)
            with patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaisesRegex(ValueError, f"HTTP {code}"):
                    updates.fetch("latest", 20)

    def test_bounded(self):
        response = io.BytesIO(b"1234")
        response.geturl = lambda: "https://api.github.com"
        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(ValueError, "too large"):
                updates.fetch("latest", 3)
