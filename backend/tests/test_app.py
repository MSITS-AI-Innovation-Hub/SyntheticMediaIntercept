import json
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import pytest

# backend.app is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend import app  # noqa: E402


@pytest.fixture
def server(monkeypatch):
    """The real handler with analyze() stubbed out, so no ffmpeg is needed."""
    calls = []

    def analyze(path, context, reports_root):
        calls.append({"path": path, "name": path.name, "data": path.read_bytes(),
                      "context": context})
        if context.get("notes") == "fail":
            raise RuntimeError("decoder failed")
        return {"report": "ok"}

    monkeypatch.setattr(app, "analyze", analyze)
    srv = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_port, calls
    srv.shutdown()
    srv.server_close()


def post(port, fields, files=None):
    boundary = uuid.uuid4().hex
    body = b""
    for name, value in fields.items():
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
                 f"\r\n\r\n{value}\r\n").encode()
    for name, (filename, data) in (files or {}).items():
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
                 f'filename="{filename}"\r\n\r\n').encode() + data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/analyze", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def raw_post(port, headers: str) -> str:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(f"POST /analyze HTTP/1.1\r\nHost: x\r\n{headers}\r\n".encode())
        # Headers and body can arrive in separate reads; the server closes
        # the connection after these error responses.
        chunks = []
        while chunk := s.recv(4096):
            chunks.append(chunk)
        return b"".join(chunks).decode()


def test_upload_bytes_and_context_reach_pipeline(server):
    port, calls = server
    data = bytes(range(256)) * 20 + b"\r\n--not-a-boundary\r\n"
    status, body = post(port, {"claimed_source": "bodycam", "notes": "café"},
                        {"media": ("clip.mp4", data)})
    assert (status, body) == (200, {"report": "ok"})
    assert calls[0]["name"] == "clip.mp4"
    assert calls[0]["data"] == data
    assert calls[0]["context"] == {"claimed_source": "bodycam", "notes": "café"}


# The last case is ..\..\escaped.mp4 with its backslashes escaped, as a
# quoted header parameter requires.
@pytest.mark.parametrize("filename", ["../../escaped.mp4", "/tmp/escaped.mp4",
                                      "..\\\\..\\\\escaped.mp4"])
def test_path_in_filename_stays_in_temp_dir(server, filename):
    port, calls = server
    status, _ = post(port, {}, {"media": (filename, b"x")})
    assert status == 200
    written = calls[0]["path"].resolve()
    assert written.name == "escaped.mp4"
    # <system temp>/<TemporaryDirectory>/escaped.mp4, nothing else.
    assert written.parent.parent == Path(tempfile.gettempdir()).resolve()


@pytest.mark.parametrize("name, expected", [
    (None, "upload"), ("", "upload"), ("..", "upload"), ("dir/", "upload"),
    ("a\x00b.wav", "ab.wav"), ("C:\\Users\\a\\v.mov", "v.mov"), ("clip.mp4", "clip.mp4"),
])
def test_safe_filename(name, expected):
    assert app.safe_filename(name) == expected


def test_missing_media_is_400(server):
    port, calls = server
    assert post(port, {"notes": "no file"}) == (400, {"error": "no media file uploaded"})
    assert calls == []


def test_analysis_error_returns_json_500(server, capsys):
    port, _ = server
    status, body = post(port, {"notes": "fail"}, {"media": ("a.mp4", b"x")})
    assert status == 500
    assert body == {"error": "analysis failed: RuntimeError: decoder failed"}
    assert "decoder failed" in capsys.readouterr().err


def test_oversize_rejected_before_analysis(server, monkeypatch):
    port, calls = server
    monkeypatch.setattr(app, "MAX_UPLOAD_BYTES", 100)
    resp = raw_post(port, "Content-Length: 101\r\n")
    assert resp.startswith("HTTP/1.0 413")
    assert "limit is 100 bytes" in resp
    assert calls == []


@pytest.mark.parametrize("headers, status", [
    ("", "411"), ("Content-Length: abc\r\n", "411"), ("Content-Length: -5\r\n", "400"),
])
def test_bad_content_length(server, headers, status):
    port, calls = server
    assert raw_post(port, headers).startswith(f"HTTP/1.0 {status}")
    assert calls == []
