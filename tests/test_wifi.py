"""Wi-Fi transport, LAN web token and iPhone events, over real local sockets."""
from __future__ import annotations

import json
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fmm import config  # noqa: E402
from fmm.app import App  # noqa: E402
from fmm.sim_robot import SimRobot  # noqa: E402
from fmm.web import serve_in_background  # noqa: E402


class FakeRobotServer:
    """SimRobot behind a TCP socket, like the firmware's port 3333."""

    def __init__(self):
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.robot = SimRobot(time.monotonic, travel_s=0.3)
        self.stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        conn, _ = self.srv.accept()
        conn.settimeout(0.05)
        self.robot.hello()
        buf = b""
        while not self.stop.is_set():
            for line in self.robot.drain():
                conn.sendall((line + "\n").encode())
            try:
                chunk = conn.recv(256)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    self.robot.handle_line(raw.decode())
            except socket.timeout:
                pass
            self.robot.tick()
        conn.close()


def wait_for(cond, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.05)
    return False


class WifiFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.robot = FakeRobotServer()
        cfg = config.load(None)
        cfg["fast_wellbeing"]["enabled"] = False
        cfg["sounds"]["mac_sound"] = False
        cfg["fast_timing"].update({"grace_s": 0.5, "focus_s": 0.5})
        self.app = App(cfg, "wifi", port=f"127.0.0.1:{self.robot.port}", fast=True, root=self.tmp)
        self.stop = threading.Event()
        self.app.start()

        def loop():
            while not self.stop.is_set():
                self.app.step()
                time.sleep(0.02)
        threading.Thread(target=loop, daemon=True).start()

    def tearDown(self):
        self.stop.set()
        self.robot.stop.set()
        self.app.shutdown()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_full_session_over_tcp(self):
        self.assertTrue(wait_for(lambda: self.app.transport.connected))
        self.app.enqueue_action("phone_on")
        self.assertTrue(wait_for(lambda: self.app.ctrl.state == "focus"), self.app.ctrl.state)
        self.assertTrue(wait_for(lambda: self.app.ctrl.state == "done"), self.app.ctrl.state)
        self.assertEqual(self.robot.robot.motion, "home")
        self.assertIn("happy", self.robot.robot.beeps)

    def test_iphone_app_open_nudges_when_idle(self):
        self.assertTrue(wait_for(lambda: self.app.transport.connected))
        self.app.enqueue_phone_event({"type": "app_open", "app": "bilibili"})
        self.assertTrue(wait_for(lambda: self.app.ctrl.nudges == 1))
        self.assertTrue(wait_for(lambda: "short" in self.robot.robot.beeps))
        self.assertIn("bilibili", self.app.ctrl.note)


class LanWeb(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        cfg = config.load(None)
        cfg["fast_wellbeing"]["enabled"] = False
        cfg["sounds"]["mac_sound"] = False
        self.app = App(cfg, "sim", fast=True, root=self.tmp)
        self.app.start()
        self.app.step()
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.srv = serve_in_background(self.app, "127.0.0.1", self.port, token="abc123")

    def tearDown(self):
        self.srv.shutdown()
        self.app.shutdown()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _post(self, path, body):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        return urllib.request.urlopen(req, timeout=3).status

    def test_token_required(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=3)
        self.assertEqual(e.exception.code, 403)
        self.assertEqual(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/?k=abc123", timeout=3).status, 200)

    def test_face_page_needs_token(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/face", timeout=3)
        self.assertEqual(e.exception.code, 403)
        r = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/face?k=abc123", timeout=3)
        self.assertEqual(r.status, 200)
        self.assertIn(b'id="face"', r.read())

    def test_event_from_shortcut(self):
        self.assertEqual(self._post("/api/event?k=abc123", {"type": "app_open", "app": "xiaohongshu"}), 200)
        self.app.step()
        self.assertEqual(self.app.ctrl.nudges, 1)
        self.assertEqual(self.app.transport.robot.beeps, ["short"])
        with self.assertRaises(urllib.error.HTTPError):
            self._post("/api/event", {"type": "app_open"})

    def test_event_as_one_url(self):
        url = f"http://127.0.0.1:{self.port}/api/event?k=abc123&type=app_open&app=Safari"
        self.assertEqual(urllib.request.urlopen(url, timeout=3).status, 200)
        self.app.step()
        self.assertEqual(self.app.ctrl.nudges, 1)
        self.assertIn("Safari", self.app.ctrl.note)

    def test_event_without_type_is_400_and_logged(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self._post("/api/event?k=abc123", {})
        self.assertEqual(e.exception.code, 400)
        self.assertTrue(any("400" in ev["text"] for ev in self.app.log.recent))


if __name__ == "__main__":
    unittest.main()
