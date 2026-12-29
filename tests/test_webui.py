"""Tests for the CodeOK web UI server (server.py).

Run from the CodeOK folder:
    python3 -m unittest discover -s tests -v
"""

import json
import os
import sys
import threading
import unittest
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import server  # noqa: E402


class WebUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.make_server(0)  # ephemeral port
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def get(self, path):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}", timeout=5) as res:
            return res.status, res.read().decode("utf-8")

    def post_check(self, source):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/check",
            data=json.dumps({"source": source}).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as res:
            return json.loads(res.read().decode("utf-8"))

    def test_index_page_served(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("CodeOK", body)
        self.assertIn('id="code"', body)

    def test_static_assets_served(self):
        for path in ("/style.css", "/app.js"):
            status, body = self.get(path)
            self.assertEqual(status, 200)
            self.assertGreater(len(body), 500)

    def test_samples_endpoint(self):
        status, body = self.get("/api/samples")
        samples = json.loads(body)
        self.assertEqual(status, 200)
        self.assertIn("valid.c", samples)
        self.assertIn("semantic_errors.c", samples)

    def test_check_valid_program(self):
        payload = self.post_check(
            "int main() { int x = 1 + 2; return x; }")
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["errors"], [])
        self.assertTrue(payload["tac"])
        self.assertTrue(payload["symbols"])
        self.assertTrue(payload["ast"])

    def test_check_semantic_errors(self):
        payload = self.post_check("int main() { return missing; }")
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["errors"][0]["kind"], "Semantic")
        self.assertEqual(payload["tac"], [])

    def test_check_syntax_errors_have_locations(self):
        payload = self.post_check("int main() { int x = ; return 0; }")
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["errors"][0]["kind"], "Syntax")
        self.assertEqual(payload["errors"][0]["line"], 1)


if __name__ == "__main__":
    unittest.main()
