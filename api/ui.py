"""Vercel serverless function serving the CodeOK UI assets.

vercel.json rewrites:
    /           -> /api/ui
    /style.css  -> /api/ui?asset=css
    /app.js     -> /api/ui?asset=js
"""

import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from server import UI_CSS, UI_HTML, UI_JS  # noqa: E402

ASSETS = {
    "html": (UI_HTML, "text/html; charset=utf-8"),
    "css": (UI_CSS, "text/css; charset=utf-8"),
    "js": (UI_JS, "text/javascript; charset=utf-8"),
}


def asset_for(query: str):
    """Return (body, content_type) for an ?asset= query string."""
    name = parse_qs(query).get("asset", ["html"])[0]
    return ASSETS.get(name, ASSETS["html"])


class handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body, content_type = asset_for(urlparse(self.path).query)
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
