"""Export the Mac's past sleep / wake / display events from the power log.

    python -m fmm.pmset_history

macOS keeps these in `pmset -g log` (usually several days to a few weeks).
They are real, already-recorded usage data: when the laptop screen was on.
Output: data/real/history/pmset_events_<export date>.csv
"""
from __future__ import annotations

import csv
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "real" / "history"

LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d{4})\s+(\S+)\s+(.*)$")


def classify(kind: str, msg: str) -> str | None:
    if "Display is turned on" in msg:
        return "display_on"
    if "Display is turned off" in msg:
        return "display_off"
    if kind == "Sleep":
        return "sleep"
    if kind == "Wake":
        return "wake"
    if kind == "DarkWake":
        return "darkwake"
    return None


def parse(log_text: str) -> list[dict]:
    rows = []
    for line in log_text.splitlines():
        m = LINE.match(line.strip())
        if not m:
            continue
        ts, kind, msg = m.groups()
        event = classify(kind, msg)
        if not event:
            continue
        t = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S %z")
        rows.append({"time_iso": t.isoformat(), "unix": int(t.timestamp()), "event": event,
                     "kind": kind, "message": " ".join(msg.split())[:200]})
    return rows


def main() -> int:
    text = subprocess.run(["pmset", "-g", "log"], capture_output=True, text=True).stdout
    rows = parse(text)
    if not rows:
        print("pmset 日志里没有找到事件", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"pmset_events_{datetime.now():%Y-%m-%d}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["time_iso", "unix", "event", "kind", "message"])
        w.writeheader()
        w.writerows(rows)
    span_days = (rows[-1]["unix"] - rows[0]["unix"]) / 86400
    print(f"{len(rows)} 条事件 · {rows[0]['time_iso'][:10]} → {rows[-1]['time_iso'][:10]}（{span_days:.1f} 天）")
    print(dict(Counter(r["event"] for r in rows)))
    print(f"→ {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
