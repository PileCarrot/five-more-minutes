"""Summarise the author's own Pomodoro app ("Tomato") history.

    .venv/bin/python analysis/tomato_summary.py

Reads ~/Library/Application Support/Tomato/parcel.json (never written to) and
writes only aggregates, without task titles or notes:
  data/real/tomato/tomato_monthly.csv   month, sessions, hours, active_days, planned_blocks
  data/real/tomato/tomato_hourly.csv    start hour, sessions
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

SRC = Path.home() / "Library" / "Application Support" / "Tomato" / "parcel.json"
OUT = Path(__file__).resolve().parent.parent / "data" / "real" / "tomato"


def main() -> int:
    d = json.loads(SRC.read_text(encoding="utf-8"))
    work = [x for x in d.get("history", []) if x.get("type") == "work" and x.get("start")]
    planned = Counter(s["start"][:7] for s in d.get("schedule", []) if s.get("kind") == "work")
    months: dict = defaultdict(lambda: [0, 0.0, set()])
    for x in work:
        m = months[x["start"][:7]]
        m[0] += 1
        m[1] += (x.get("minutes") or 0) / 60
        m[2].add(x["start"][:10])
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "tomato_monthly.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["month", "sessions", "hours", "active_days", "planned_blocks"])
        for k in sorted(set(months) | set(planned)):
            n, h, days = months.get(k, [0, 0.0, set()])
            w.writerow([k, n, round(h, 1), len(days), planned.get(k, 0)])
    hours = Counter(int(x["start"][11:13]) for x in work)
    with open(OUT / "tomato_hourly.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["start_hour", "sessions"])
        for hr in range(24):
            w.writerow([hr, hours.get(hr, 0)])
    total_h = sum(m[1] for m in months.values())
    top = max(months.items(), key=lambda kv: kv[1][0])
    print(f"{len(work)} focus sessions, {total_h:.1f} h, {min(months)} to {max(months)}; "
          f"busiest month {top[0]} with {top[1][0]}; planned blocks {dict(planned)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
