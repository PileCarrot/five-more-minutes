"""Build the public data package for the report's data link.

    .venv/bin/python analysis/export_public.py   ->  data/export/fmm_data_public.zip

Copies data/real/ minus anything personal: no app names (mac_activity front_app
dropped, iPhone app_open events redacted), no LAN IP, no pmset process details,
nothing from data/private/. Screen Time is published only as hourly totals per
device and per category, as the report says.
"""
from __future__ import annotations

import csv
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "real"
OUT = ROOT / "data" / "export" / "fmm_data_public"

README = """# Five More Minutes - public data (DESE71003)

One participant (the author), Nov-Dec 2026. Times are ISO 8601 with offset plus Unix seconds.
Removed before publishing: app names, browser history, LAN IP, camera images/face crops,
pmset process details. Code that produced and analyses these files:
https://github.com/PileCarrot/five-more-minutes

| folder / file | source | rate | columns |
|---|---|---|---|
| screentime/usage_hourly.csv | A Screen Time (Mac, iPhone, iPad), 11 Nov - 7 Dec | hourly | device, hour, minutes_in_use, sessions |
| screentime/usage_hourly_category.csv | A, mapped to 7 categories | hourly | device, hour, category, minutes |
| screentime/mac_browser_hourly_category.csv | A + Edge history, by site category | hourly | hour, web_category, minutes |
| collect/mac_activity_*.csv | B Mac idle time and power | 10 s | idle_s, power, battery_pct |
| collect/camera_*.csv | C webcam, Haar face detector (numbers only) | 5 s (2 s in the experiment) | faces, face width/position, brightness, smiles, label (work/video, self-reported) |
| <date>/events_*.csv, sensors_*.csv | D robot (ESP32-C6) over Wi-Fi + Mac controller | events + 1 Hz | line-protocol messages, state transitions |
| sessions.csv | D, one row per session | per session | outcome, grace and focus times |
| gesture/gestures_*.csv | Mac camera, MediaPipe Hands, dry run | per gesture | gesture, action, first sight -> action (ms) |
| history/pmset_events_*.csv | macOS power log | per event | sleep / wake / display on/off |
| diary/diary_hourly.csv | E hand-kept hourly time diary (activity by cell colour), Nov-Dec 2025, Mar 2026 | hourly | date, hour, category (no notes) |
| tomato/tomato_monthly.csv, tomato_hourly.csv | author's own Pomodoro app, Nov 2025 - Nov 2026 | per month / start hour | sessions, hours, active days, planned blocks (no task titles) |
| figures/ | report figures and summary.json | | |
"""


def rewrite(src: Path, dst: Path, fix_row) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, newline="", encoding="utf-8") as f, open(dst, "w", newline="", encoding="utf-8") as g:
        r = csv.reader(f)
        w = csv.writer(g)
        header = next(r)
        new_header, fix = fix_row(header)
        w.writerow(new_header)
        for row in r:
            w.writerow(fix(row))


def drop(cols):
    def make(header):
        keep = [i for i, h in enumerate(header) if h not in cols]
        return [header[i] for i in keep], lambda row: [row[i] for i in keep if i < len(row)]
    return make


IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
APP = re.compile(r"app=[^,\"]*")
APP_NOTE = re.compile(r"app_open \S+")


def scrub_text(header):
    return header, lambda row: [APP_NOTE.sub("app_open <redacted>", APP.sub("app=<redacted>", IP.sub("<ip>", c))) for c in row]


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    for p in sorted(SRC.rglob("*.csv")):
        rel = p.relative_to(SRC)
        dst = OUT / rel
        name = p.name
        if name.startswith("mac_activity"):
            rewrite(p, dst, drop({"front_app"}))
        elif name.startswith("pmset_events"):
            rewrite(p, dst, drop({"message"}))
        elif name.startswith(("events_", "sensors_")) or name == "sessions.csv":
            rewrite(p, dst, scrub_text)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
    figs = ROOT / "report" / "figures"
    shutil.copytree(figs, OUT / "figures", ignore=shutil.ignore_patterns("*.pdf"))
    (OUT / "README.md").write_text(README, encoding="utf-8")
    # final check: nothing personal left
    bad = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b|front_app|/Users/|app_open (?!<redacted>)|app=(?!<redacted>)")
    for p in OUT.rglob("*.csv"):
        text = p.read_text(encoding="utf-8")
        m = bad.search(text)
        if m:
            raise SystemExit(f"personal data left in {p}: {m.group(0)}")
    z = OUT.with_suffix(".zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(OUT.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(OUT.parent))
    n = sum(1 for _ in OUT.rglob("*.csv"))
    print(f"{n} CSV files -> {z} ({z.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
