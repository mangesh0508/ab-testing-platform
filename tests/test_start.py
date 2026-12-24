"""The starter: what counts as finished, which Node works, and who is on a port."""
import http.server
import os
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import start  # noqa: E402


@pytest.mark.parametrize("version, fine", [("v20.18.0", False), ("v20.19.0", True), ("v21.7.0", False), ("v22.11.0", False), ("v22.12.0", True), ("v26.1.0", True), ("", False)])
def test_node_versions(version, fine):
    assert start.node_ok(version) is fine


def test_pages_are_rebuilt_after_a_change(tmp_path):
    for f in ("web/src/App.tsx", "web/index.html", "web/package-lock.json", "web/dist/index.html"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x")
        os.utime(tmp_path / f, (100, 100))
    assert start.pages_current(tmp_path)
    os.utime(tmp_path / "web/src/App.tsx", (200, 200))
    assert not start.pages_current(tmp_path)


def test_packages_are_installed_again_after_a_change(tmp_path):
    python = start.venv_python(tmp_path)
    python.parent.mkdir(parents=True)
    python.write_text("")
    (tmp_path / "requirements.txt").write_bytes(b"a==1\r\n")
    (tmp_path / ".venv/installed.txt").write_text(start.fingerprint(tmp_path / "requirements.txt"))
    (tmp_path / "requirements.txt").write_bytes(b"a==1\n")                  # only the line endings differ
    assert start.packages_current(tmp_path)
    (tmp_path / "requirements.txt").write_bytes(b"a==2\n")
    assert not start.packages_current(tmp_path)


@pytest.mark.parametrize("body, answer", [(b'{"name": "ab-api"}', "ours"), (b'{"name": "x"}', "other"), (b"[1]", "other"), (b"hello", "other")])
def test_who_is_on_a_port(body, answer):
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    with http.server.HTTPServer(("127.0.0.1", 0), Page) as s:
        threading.Thread(target=s.serve_forever, daemon=True).start()
        assert start.app_on(s.server_port) == answer
        s.shutdown()
        port = s.server_port
    assert start.app_on(port) is None
