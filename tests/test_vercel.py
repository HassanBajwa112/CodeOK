"""Tests for the Vercel deployment entry points (api/ + vercel.json).

Without these, Vercel has no index.html and no serverless function
to serve, so the deployment returns 404.
"""

import importlib.util
import json
import os
import unittest
from http.server import BaseHTTPRequestHandler

ROOT = os.path.join(os.path.dirname(__file__), "..")


def load_api_module(name):
    path = os.path.join(ROOT, "api", name + ".py")
    spec = importlib.util.spec_from_file_location("api_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VercelEntryTests(unittest.TestCase):
    def test_api_handlers_exist(self):
        for name in ("ui", "check", "samples"):
            module = load_api_module(name)
            self.assertTrue(issubclass(module.handler, BaseHTTPRequestHandler),
                            name)

    def test_ui_assets(self):
        ui = load_api_module("ui")
        body, ctype = ui.asset_for("")
        self.assertIn("CodeOK", body)
        self.assertIn("text/html", ctype)
        self.assertIn("text/css", ui.asset_for("asset=css")[1])
        self.assertIn("javascript", ui.asset_for("asset=js")[1])

    def test_check_endpoint_logic(self):
        check = load_api_module("check")
        status, payload = check.parse_check_body(
            b'{"source": "int main() { return 0; }"}')
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        status, _ = check.parse_check_body(b"not json")
        self.assertEqual(status, 400)
        status, _ = check.parse_check_body(b"")
        self.assertEqual(status, 413)

    def test_vercel_json_rewrites(self):
        with open(os.path.join(ROOT, "vercel.json"), encoding="utf-8") as f:
            config = json.load(f)
        sources = {r["source"] for r in config["rewrites"]}
        self.assertEqual(sources, {"/", "/index.html", "/style.css", "/app.js"})
        for rewrite in config["rewrites"]:
            self.assertTrue(rewrite["destination"].startswith("/api/ui"))


if __name__ == "__main__":
    unittest.main()
