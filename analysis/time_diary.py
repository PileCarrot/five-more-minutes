"""Hand-kept hourly time diary (Excel, one colour per activity), Nov-Dec 2025 and Mar 2026.

    .venv/bin/python analysis/time_diary.py <diary.xlsx>

Each cell is one hour of one day; the fill colour is the activity. Only colours
are read: the cell text (personal notes) is never copied. Writes
  data/real/diary/diary_hourly.csv   date, hour, category       (no notes)
  report/figures/fig0_time_diary.png day x hour raster
and prints mean hours per day over complete days (>= 20 of 24 hours filled).
"""
from __future__ import annotations

import csv
import sys
from datetime import date, timedelta
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
import numpy as np  # noqa: E402
import openpyxl  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# fill colour -> category (from the diary's own colour use)
CAT = {"007B7F83": "phone / drifting", "0098C091": "sleep", "0079C6CD": "meals / routine",
       "00D7D8D9": "study / admin", "00FAA573": "work (projects)", "0085604A": "work + drifting"}
ORDER = ["sleep", "phone / drifting", "work + drifting", "work (projects)", "study / admin",
         "meals / routine", "other"]
COLOURS = ["#98C091", "#7B7F83", "#85604A", "#FAA573", "#D7D8D9", "#79C6CD", "#C9B8E8"]
# sheet, first day; columns are consecutive days (headers like "11.2" lost their trailing zero)
SHEETS = [("时间记录", date(2025, 11, 5)), ("3月", date(2026, 3, 4))]


def read(path: Path):
    wb = openpyxl.load_workbook(path)
    days = []
    for name, start in SHEETS:
        ws = wb[name]
        k = 0
        for c in range(2, ws.max_column + 1):
            head = ws.cell(1, c).value
            if not head or head == "时间段":
                continue
            day = (start + timedelta(days=k)).isoformat()
            k += 1
            cats = []
            for r in range(3, 27):
                cell = ws.cell(r, c)
                rgb = cell.fill.fgColor.rgb if cell.fill.fill_type else None
                cats.append(None if rgb is None else CAT.get(rgb, "other"))
            days.append((day, cats))
    return days


def main(argv) -> int:
    days = read(Path(argv[0]))
    out = ROOT / "data" / "real" / "diary"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "diary_hourly.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "hour", "category"])
        for date, cats in days:
            for h, cat in enumerate(cats):
                w.writerow([date, h, cat or ""])
    for label, pref in (("Nov-Dec 2025", "2025"), ("Mar 2026", "2026")):
        part = [(d, c) for d, c in days if d.startswith(pref)]
        full = [(d, c) for d, c in part if sum(x is not None for x in c) >= 20]
        tot = Counter(x for _, c in full for x in c if x)
        n = len(full)
        print(f"{label}: {len(part)} day columns, {n} complete ({full[0][0]} .. {full[-1][0]})")
        for k in ORDER:
            if tot[k]:
                print(f"  {k:18s} {tot[k] / n:4.1f} h/day")
        late = sum(1 for _, c in full if any(c[h] == "phone / drifting" for h in range(3)))
        print(f"  phone/drifting between 00:00 and 03:00 on {late} of {n} days")

    # figure: the 2025 block (Nov-Dec), every logged day, blank = not logged
    block = [(d, c) for d, c in days if d.startswith("2025")]
    grid = np.full((24, len(block)), np.nan)
    for j, (_, c) in enumerate(block):
        for h, cat in enumerate(c):
            if cat:
                grid[h, j] = ORDER.index(cat)
    fig, ax = plt.subplots(figsize=(7.6, 1.9), dpi=200)
    ax.imshow(grid, aspect="auto", cmap=ListedColormap(COLOURS), vmin=-0.5, vmax=len(ORDER) - 0.5,
              interpolation="nearest")
    ax.set_yticks([0, 6, 12, 18, 23], ["00", "06", "12", "18", "23"])
    ax.set_ylabel("hour of day", fontsize=7)
    idx = list(range(0, len(block), 7))
    ax.set_xticks(idx, [block[i][0][5:] for i in idx])
    ax.tick_params(labelsize=6.5)
    for s in ax.spines.values():
        s.set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLOURS[i]) for i in range(len(ORDER) - 1)]
    ax.legend(handles, ORDER[:-1], fontsize=6, ncol=6, loc="upper center", bbox_to_anchor=(0.5, -0.13),
              frameon=False, handlelength=1, columnspacing=1)
    fig.tight_layout()
    dst = ROOT / "report" / "figures" / "fig0_time_diary.png"
    fig.savefig(dst, bbox_inches="tight")
    print("figure:", dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
