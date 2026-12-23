"""Parcel link against a fake MCP server (never the real account), and the task API."""
from __future__ import annotations

import csv
import json
import sys
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fmm.parcel import ParcelError, ParcelReader  # noqa: E402
from fmm.web import serve_in_background  # noqa: E402
from test_flow import Harness  # noqa: E402

FAKE = r'''
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if m.get("id") == 1:
        print(json.dumps({"id": 1, "result": {}}), flush=True)
    elif m.get("id") == 2:
        if MODE == "error":
            r = {"isError": True, "content": [{"type": "text", "text": "not logged in"}]}
        else:
            r = {"structuredContent": {"tasks": [
                {"title": "Essay", "due": "2026-12-24 23:59", "notes": "secret",
                 "steps": [{"title": "Outline", "due": None}]},
                {"title": "Read paper", "due": None}]}}
        print(json.dumps({"id": 2, "result": r}), flush=True)
'''


def fake(mode="ok"):
    return ParcelReader([sys.executable, "-c", f"MODE={mode!r}\n" + FAKE], timeout_s=10)


class Parcel(unittest.TestCase):
    def test_tasks_are_flat_and_minimal(self):
        self.assertEqual(fake().tasks(), [
            {"title": "Outline", "parent": "Essay", "due": "2026-12-24 23:59"},
            {"title": "Read paper", "parent": None, "due": None}])

    def test_write_tools_are_refused(self):
        for tool in ("add_task", "add_event", "undo_added"):
            with self.assertRaises(ParcelError):
                fake().call(tool, {})

    def test_errors_are_reported(self):
        with self.assertRaisesRegex(ParcelError, "not logged in"):
            fake("error").tasks()
        with self.assertRaisesRegex(ParcelError, "not set up"):
            ParcelReader(None).tasks()
        with self.assertRaisesRegex(ParcelError, "no answer"):
            ParcelReader([sys.executable, "-c", "import time; time.sleep(9)"], timeout_s=0.3).tasks()


class TaskFlow(unittest.TestCase):
    def test_task_api_and_private_focus_log(self):
        h = Harness()
        srv = serve_in_background(h.app, "127.0.0.1", 0)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            h.app.parcel = fake()
            with urllib.request.urlopen(base + "/api/parcel", timeout=10) as r:
                self.assertEqual(json.load(r)["tasks"][0]["title"], "Outline")
            req = urllib.request.Request(base + "/api/task", method="POST",
                                         data=json.dumps({"title": " Outline\n x "}).encode())
            urllib.request.urlopen(req, timeout=3).close()
            h.act("phone_on")
            self.assertEqual(h.app.snapshot()["task"], "Outline x")
            h.run(25)
            self.assertEqual(h.state, "done")
            with open(h.app.focus_log.path, encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual((rows[0]["task"], rows[0]["outcome"], rows[0]["mode"]),
                             ("Outline x", "completed", "sim-fast"))
            self.assertIn("private", h.app.focus_log.path.parts)
            events = Path(h.app.log.events_path).read_text(encoding="utf-8")
            self.assertNotIn("Outline", events)
        finally:
            srv.shutdown()
            srv.server_close()
            h.close()


if __name__ == "__main__":
    unittest.main()
