"""Tiny local web UI (standard library only)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .parcel import ParcelError

PAGE = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")
FACE = (Path(__file__).parent / "face.html").read_text(encoding="utf-8")  # shown on the docked iPhone
ACTIONS = {"phone_on", "phone_off", "stop", "reset", "recall", "ok"}


def make_server(app, host: str, port: int, token: str = "") -> ThreadingHTTPServer:
    """token: when serving on the LAN, every request needs ?k=<token> (or X-Token)."""
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _authorised(self) -> bool:
            if not token:
                return True
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            ok = q.get("k", [""])[0] == token or self.headers.get("X-Token", "") == token
            if not ok:  # visible in the event log, so a misconfigured phone is easy to spot
                app.log.event("sys", "http", f"403 wrong/missing token: {self.command} "
                              f"{self.path.split('?')[0]} from {self.client_address[0]}", "")
            return ok

        def _event(self, body: bytes) -> None:
            """iPhone event. Accepts JSON body, form body or URL parameters, so an
            iOS Shortcut can be just one URL: /api/event?k=..&type=app_open&app=Safari"""
            from urllib.parse import parse_qs, urlparse
            data = {}
            if body:
                try:
                    j = json.loads(body)
                    if isinstance(j, dict):
                        data.update(j)
                except ValueError:
                    data.update({k: v[0] for k, v in parse_qs(body.decode("utf-8", "replace")).items()})
            data.update({k: v[0] for k, v in parse_qs(urlparse(self.path).query).items() if k != "k"})
            if "type" not in data:
                app.log.event("sys", "http", f"400 event without type from {self.client_address[0]}: "
                              f"body={body[:80]!r}", "")
                self._send(400, b'{"ok":false,"error":"missing type"}', "application/json")
                return
            app.enqueue_phone_event({str(k)[:20]: str(v)[:40] for k, v in data.items()})
            self._send(200, b'{"ok":true}', "application/json")

        def do_GET(self):
            if not self._authorised():
                self._send(403, b"forbidden", "text/plain")
                return
            if self.path.split("?", 1)[0] == "/api/event":
                self._event(b"")
                return
            self.path = self.path.split("?", 1)[0]
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/face":
                self._send(200, FACE.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                body = json.dumps(app.snapshot(), ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            elif self.path == "/api/parcel":
                try:
                    out = {"ok": True, "tasks": app.parcel.tasks()}
                except ParcelError as e:
                    out = {"ok": False, "error": str(e), "tasks": []}
                self._send(200, json.dumps(out, ensure_ascii=False).encode("utf-8"),
                           "application/json; charset=utf-8")
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):
            if not self._authorised():
                self._send(403, b"forbidden", "text/plain")
                return
            if self.path.split("?", 1)[0] == "/api/event":
                n = int(self.headers.get("Content-Length", "0") or 0)
                self._event(self.rfile.read(n) if n else b"")
                return
            self.path = self.path.split("?", 1)[0]
            if self.path.split("?", 1)[0] == "/api/task":
                try:
                    n = int(self.headers.get("Content-Length", "0") or 0)
                    title = json.loads(self.rfile.read(min(n, 4096)))["title"]
                    if not isinstance(title, str):
                        raise ValueError
                except (ValueError, KeyError, TypeError):
                    self._send(400, b'{"ok":false}', "application/json")
                    return
                app.enqueue_task(" ".join(title.split())[:100])
                self._send(200, b'{"ok":true}', "application/json")
                return
            if self.path != "/api/action":
                self._send(404, b"not found", "text/plain")
                return
            try:
                n = int(self.headers.get("Content-Length", "0"))
                data = json.loads(self.rfile.read(n) or b"{}")
                action = data.get("action")
            except Exception:
                action = None
            if action not in ACTIONS:
                self._send(400, b'{"ok":false}', "application/json")
                return
            app.enqueue_action(action)
            self._send(200, b'{"ok":true}', "application/json")

        def log_message(self, *args):  # keep the terminal quiet
            pass

    return ThreadingHTTPServer((host, port), Handler)


def serve_in_background(app, host: str, port: int, token: str = "") -> ThreadingHTTPServer:
    srv = make_server(app, host, port, token)
    threading.Thread(target=srv.serve_forever, name="web", daemon=True).start()
    return srv
