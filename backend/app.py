"""Minimal web interface (stdlib only, no framework dependency).

GET / serves the upload form; POST /analyze accepts a media file plus
officer-context fields and returns the JSON report. Run from the repo
root:  python -m backend.app   (listens on localhost:8000)

This is a PoC interface for local / Hub-sandbox use, not a hardened
multi-user service: no authentication, no rate limiting, uploads are
capped at MAX_UPLOAD_BYTES, processed in a temp directory and removed
after analysis. Errors come back as JSON {"error": ...}.
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.pipeline import analyze  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONTEXT_FIELDS = ("claimed_source", "claimed_time", "claimed_conditions", "notes")
# The whole request is held in memory while parsing, so cap it.
MAX_UPLOAD_BYTES = 200 * 1024 * 1024


def parse_form(content_type: str, body: bytes) -> dict[str, tuple[str | None, bytes]]:
    """Parse multipart/form-data into {field: (filename, raw bytes)}.

    The stdlib cgi module was removed in Python 3.13, so this uses the
    email parser instead. File bytes come back exactly as uploaded.
    """
    message = BytesParser(policy=HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body)
    if not message.is_multipart():
        raise ValueError("expected multipart/form-data")
    fields = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if name:
            fields[name] = (part.get_filename(), part.get_payload(decode=True) or b"")
    return fields


def safe_filename(name: str | None) -> str:
    """Last path component of a client-supplied filename.

    Browsers send a bare name, but a crafted request can send a path
    ("../x" or "/etc/x"), which would write outside the temp directory.
    """
    base = (name or "").replace("\x00", "").replace("\\", "/").rsplit("/", 1)[-1]
    return base if base not in ("", ".", "..") else "upload"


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
        try:
            length = int(self.headers["Content-Length"])
        except (TypeError, ValueError):
            self._send_json(411, {"error": "Content-Length header required"})
            return
        if length < 0:
            self._send_json(400, {"error": "invalid Content-Length"})
            return
        if length > MAX_UPLOAD_BYTES:
            # The body is never read, so the connection cannot be reused.
            self.close_connection = True
            self._send_json(413, {"error": f"upload is {length} bytes; "
                                  f"limit is {MAX_UPLOAD_BYTES} bytes"})
            return
        try:
            form = parse_form(self.headers.get("Content-Type", ""),
                              self.rfile.read(length))
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        filename, data = form.get("media", (None, b""))
        if filename is None or not data:
            self._send_json(400, {"error": "no media file uploaded"})
            return
        context = {k: form[k][1].decode("utf-8", errors="replace") for k in
                   CONTEXT_FIELDS if k in form and form[k][1]}
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp) / safe_filename(filename)
                tmp_path.write_bytes(data)
                result = analyze(tmp_path, context, ROOT / "reports")
        except Exception as exc:
            # log_message is silenced, so the traceback goes to stderr here.
            traceback.print_exc()
            self._send_json(500, {"error": f"analysis failed: "
                                  f"{type(exc).__name__}: {exc}"})
            return
        self._send_json(200, result)

    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("DeepTrace PoC at http://localhost:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
