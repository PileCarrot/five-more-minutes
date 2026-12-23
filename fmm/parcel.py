"""Read-only link to Parcel, the author's separate task app, through its own MCP server.

Parcel is not changed and nothing is written to it: only tools in READ_TOOLS are
ever called. The path of parcel-mcp.mjs is private to this Mac, so it comes from
$FMM_PARCEL_MCP or data/private/parcel_mcp.txt (git-ignored). No path = link off.
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

READ_TOOLS = {"list_tasks"}


class ParcelError(Exception):
    pass


def server_command(root: Path) -> list[str] | None:
    path = os.environ.get("FMM_PARCEL_MCP", "").strip()
    note = root / "data" / "private" / "parcel_mcp.txt"
    if not path and note.exists():
        path = note.read_text(encoding="utf-8").strip()
    if not path:
        return None
    node = shutil.which("node") or str(Path.home() / ".local/bin/node")
    return [node, path]


class ParcelReader:
    def __init__(self, command: list[str] | None, timeout_s: float = 20, cache_s: float = 300):
        self.command = command
        self.timeout_s = timeout_s
        self.cache_s = cache_s
        self._lock = threading.Lock()
        self._cache: tuple[float, list[dict]] | None = None

    def call(self, tool: str, arguments: dict) -> dict:
        """One MCP tool call in a short-lived server process (stdio, one JSON per line)."""
        if tool not in READ_TOOLS:
            raise ParcelError(f"{tool} is not a read-only tool")
        if not self.command:
            raise ParcelError("Parcel link is not set up on the Mac")
        try:
            p = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        except OSError as e:
            raise ParcelError(f"cannot start the Parcel server: {e.strerror}") from e
        timer = threading.Timer(self.timeout_s, p.kill)
        timer.start()
        try:
            for msg in (
                {"id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "five-more-minutes", "version": "1"}}},
                {"method": "notifications/initialized"},
                {"id": 2, "method": "tools/call", "params": {"name": tool, "arguments": arguments}},
            ):
                p.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}) + "\n")
            p.stdin.flush()
            for line in p.stdout:  # stdin stays open until the answer is here
                try:
                    reply = json.loads(line)
                except ValueError:
                    continue
                if reply.get("id") != 2:
                    continue
                result = reply.get("result") or {}
                if "error" in reply or result.get("isError"):
                    text = (result.get("content") or [{}])[0].get("text", "")
                    raise ParcelError(text or "Parcel refused the request")
                return result.get("structuredContent") or json.loads(result["content"][0]["text"])
            raise ParcelError("no answer from the Parcel server")
        except (OSError, KeyError, ValueError) as e:
            raise ParcelError("no usable answer from the Parcel server") from e
        finally:
            timer.cancel()
            p.kill()
            p.wait()
            p.stdin.close() if not p.stdin.closed else None
            p.stdout.close()

    def tasks(self, refresh: bool = False) -> list[dict]:
        """Open tasks, soonest due first. Only title, parent and due leave this class."""
        with self._lock:
            now = time.monotonic()
            if self._cache and not refresh and now - self._cache[0] < self.cache_s:
                return self._cache[1]
            out: list[dict] = []
            for t in self.call("list_tasks", {"list": "must"}).get("tasks", []):
                steps = t.get("steps") or []
                for x in steps or [t]:
                    out.append({"title": x["title"], "parent": t["title"] if steps else None,
                                "due": x.get("due") or t.get("due")})
            self._cache = (now, out)
            return out


class FocusLog:
    """Focus time per task. Titles are personal, so this stays in data/private/."""
    FIELDS = ["start_iso", "end_iso", "task", "focus_actual_s", "outcome", "mode"]

    def __init__(self, path: Path):
        self.path = path

    def add(self, session: dict, task: str, mode: str) -> None:
        if not session.get("focus_actual_s"):
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.path.exists()
        with open(self.path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, self.FIELDS, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerow({**session, "task": task, "mode": mode})
