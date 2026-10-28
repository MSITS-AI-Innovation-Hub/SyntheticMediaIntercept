"""Minimal web interface (stdlib only, no framework dependency).

GET / serves the upload form; POST /analyze accepts a media file plus
officer-context fields and returns the JSON report. Run from the repo
root:  python -m backend.app   (listens on localhost:8000)

This is a PoC interface for local / Hub-sandbox use, not a hardened
multi-user service: no authentication, no rate limiting, uploads are
processed in a temp directory and removed after analysis.
"""
from __future__ import annotations

import cgi
import json
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.pipeline import analyze  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = (ROOT / "frontend" / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/analyze":
            self.send_error(404)
            return
        form = cgi.FieldStorage(fp=self.rfile, headers=self.headers,
                                environ={"REQUEST_METHOD": "POST"})
        upload = form["media"] if "media" in form else None
        if upload is None or not getattr(upload, "file", None):
            self.send_error(400, "no media file uploaded")
            return
        context = {k: form[k].value for k in
                   ("claimed_source", "claimed_time", "claimed_conditions", "notes")
                   if k in form and form[k].value}
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp) / (upload.filename or "upload")
            tmp_path.write_bytes(upload.file.read())
            result = analyze(tmp_path, context, ROOT / "reports")
        body = json.dumps(result, indent=2).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("DeepTrace PoC at http://localhost:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
