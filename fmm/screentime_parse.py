"""Turn copied Screen Time stores into app-usage sessions.

    python -m fmm.screentime_parse [data/private/screentime_<stamp>]

Reads (copies made by fmm.screentime_copy, never the live system files):
  Knowledge/knowledgeC.db  /app/usage            Mac foreground app intervals
  Biome App.InFocus SEGB   local/ and remote/<device>/  app-in-focus transitions

Writes to data/private/ (git-ignored, contains app names):
  app_sessions.csv   device, source, bundle_id, start_iso, end_iso, duration_s
And to data/real/screentime/ (aggregated, no app names, safe to publish):
  usage_hourly.csv           device, hour_iso, minutes_in_use, sessions
  usage_hourly_category.csv  device, hour_iso, category, minutes (category only, no app names)
"""
from __future__ import annotations

import csv
import re
import sqlite3
import struct
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .app_categories import categorize

ROOT = Path(__file__).resolve().parent.parent
COCOA = 978307200  # 2001-01-01 in Unix time
# protobuf: field3 (varint 0/1 = ended/started), field4 (double, Cocoa seconds), field6 (bundle id)
REC = re.compile(rb"\x18([\x00\x01])\x21(.{8})\x32([\x01-\x7f])", re.S)
IGNORE = {"com.apple.SleepLockScreen", "com.apple.springboard", "com.apple.SpringBoard"}


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).astimezone().isoformat(timespec="seconds")


def parse_segb(data: bytes) -> list[tuple[float, bool, str]]:
    """(unix_time, started, bundle_id) for every App.InFocus record in a SEGB file."""
    out = []
    for m in REC.finditer(data):
        ts = struct.unpack("<d", m.group(2))[0]
        n = m.group(3)[0]
        start = m.end()
        bundle = data[start:start + n]
        if not (7e8 < ts < 9e8) or not re.fullmatch(rb"[A-Za-z0-9.\-_]+", bundle):
            continue
        out.append((ts + COCOA, m.group(1) == b"\x01", bundle.decode()))
    return out


def transitions_to_sessions(events: list[tuple[float, bool, str]], max_s: float = 4 * 3600,
                            single_foreground: bool = True):
    """Pair start/end transitions per app. Unclosed or absurd sessions are dropped.

    single_foreground: on a phone only one app is in front, so when any app
    (including the lock screen) comes forward, every other open app ends there.
    Without this, an app left open when the screen locks is counted for hours.
    """
    events = sorted(set(events))
    open_at: dict[str, float] = {}
    sessions = []
    for t, started, bundle in events:
        if started:
            if single_foreground:
                for other in [b for b in open_at if b != bundle]:
                    t0 = open_at.pop(other)
                    if 0 < t - t0 <= max_s and other not in IGNORE:
                        sessions.append((other, t0, t))
            open_at.setdefault(bundle, t)
        elif bundle in open_at:
            t0 = open_at.pop(bundle)
            if 0 < t - t0 <= max_s and bundle not in IGNORE:
                sessions.append((bundle, t0, t))
    return sessions


def knowledge_sessions(db: Path):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("select ZVALUESTRING, ZSTARTDATE, ZENDDATE from ZOBJECT "
                       "where ZSTREAMNAME='/app/usage' and ZENDDATE > ZSTARTDATE").fetchall()
    return [(b or "", s + COCOA, e + COCOA) for b, s, e in rows]


def device_names(sync_db: Path) -> dict[str, str]:
    names = {}
    try:
        con = sqlite3.connect(f"file:{sync_db}?mode=ro", uri=True)
        for ident, me, platform in con.execute("select device_identifier, me, platform from DevicePeer"):
            kind = {1: "iPad", 2: "iPhone", 4: "Mac"}.get(platform, f"device{platform}")
            names[ident] = "Mac" if me else kind
    except sqlite3.Error:
        pass
    return names


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    base = Path(argv[0]) if argv else max((ROOT / "data/private").glob("screentime_*"))
    names = device_names(base / "Biome/sync/sync.db")
    sessions = []  # (device, source, bundle, t0, t1)

    kdb = base / "Application Support/Knowledge/knowledgeC.db"
    if kdb.exists():
        sessions += [("Mac", "knowledgeC", b, s, e) for b, s, e in knowledge_sessions(kdb)]

    infocus = base / "Biome/streams/restricted/App.InFocus"
    groups = {"Mac": sorted((infocus / "local").glob("[0-9]*"))}
    for d in sorted((infocus / "remote").glob("*")):
        if d.is_dir():
            groups[names.get(d.name, d.name[:8])] = sorted(d.glob("[0-9]*"))
    for device, files in groups.items():
        events = [ev for f in files for ev in parse_segb(f.read_bytes())]
        if device == "Mac" and kdb.exists():
            continue  # knowledgeC already covers the Mac with clean intervals
        sessions += [(device, "biome", b, t0, t1) for b, t0, t1 in transitions_to_sessions(events)]

    priv = ROOT / "data/private/app_sessions.csv"
    with open(priv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["device", "source", "bundle_id", "start_iso", "end_iso", "start_unix", "duration_s"])
        for dev, src, b, t0, t1 in sorted(sessions, key=lambda r: r[3]):
            w.writerow([dev, src, b, _iso(t0), _iso(t1), int(t0), round(t1 - t0)])

    # hourly aggregate (minutes in use per device per hour), split sessions across hours
    minutes = defaultdict(float)
    counts = defaultdict(int)
    cat_minutes = defaultdict(float)
    for dev, _, bundle, t0, t1 in sessions:
        counts[(dev, int(t0 // 3600))] += 1
        cat = categorize(dev, bundle)
        t = t0
        while t < t1:
            h = int(t // 3600)
            end = min(t1, (h + 1) * 3600)
            minutes[(dev, h)] += (end - t) / 60
            cat_minutes[(dev, h, cat)] += (end - t) / 60
            t = end
    pub_dir = ROOT / "data/real/screentime"
    pub_dir.mkdir(parents=True, exist_ok=True)
    pub = pub_dir / "usage_hourly.csv"
    with open(pub, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["device", "hour_iso", "hour_unix", "minutes_in_use", "sessions"])
        for (dev, h) in sorted(minutes, key=lambda k: (k[0], k[1])):
            w.writerow([dev, _iso(h * 3600), h * 3600, round(min(minutes[(dev, h)], 60), 1), counts[(dev, h)]])

    with open(pub_dir / "usage_hourly_category.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["device", "hour_iso", "hour_unix", "category", "minutes"])
        for (dev, h, cat) in sorted(cat_minutes):
            w.writerow([dev, _iso(h * 3600), h * 3600, cat, round(cat_minutes[(dev, h, cat)], 1)])

    by_dev = defaultdict(list)
    for dev, _, _, t0, t1 in sessions:
        by_dev[dev].append((t0, t1))
    for dev, iv in sorted(by_dev.items()):
        first, last = min(a for a, _ in iv), max(b for _, b in iv)
        hours = sum(b - a for a, b in iv) / 3600
        print(f"{dev:7s} {len(iv):6d} 次使用 · {_iso(first)[:10]} → {_iso(last)[:10]} "
              f"({(last - first) / 86400:.1f} 天) · 共 {hours:.0f} 小时")
    print(f"→ {priv}  (含应用名，不上传)")
    print(f"→ {pub}  (按小时汇总，可公开)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
