"""Vercel serverless function: POST /api/check {"source": "..."}."""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from server import MAX_SOURCE_BYTES, check_payload  # noqa: E402


def parse_check_body(raw: bytes):
    """Return (status, payload_dict) for a request body."""
    if not raw or len(raw) > MAX_SOURCE_BYTES:
        return 413, {"error": "source missing or too large"}
    try:
        source = json.loads(raw.decode("utf-8"))["source"]
        if not isinstance(source, str):
            raise TypeError("source must be a string")
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return 400, {"error": 'expected JSON {"source": "..."}'}
    return 200, check_payload(source)


class handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send_json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b""
        status, payload = parse_check_body(raw)
        self._send_json(status, payload)

    def do_GET(self):
        self._send_json(405, {"error": "POST a JSON body {\"source\": \"...\"}"})
