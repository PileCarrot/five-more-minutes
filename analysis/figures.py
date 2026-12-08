"""Report figures from real collected data.

    python analysis/figures.py            (from the project root)

Inputs (all real, no simulated values):
  data/real/screentime/usage_hourly.csv   minutes in use per device per hour (from Screen Time)
Outputs:
  report/figures/fig3_daily_usage.(png|pdf)
  report/figures/fig4_iphone_heatmap.(png|pdf)
  report/figures/fig5_hour_profile.(png|pdf)
  report/figures/fig6_category_share.(png|pdf)
  report/figures/summary.json             numbers quoted in the report text
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "figures"

# Palette: categorical slots 1-3 (validated all-pairs, light), sequential blue ramp
SERIES = {"Mac": "#257de0", "iPhone": "#f47230", "iPad": "#00b894"}
SEQ = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
COL_W, FULL_W = 3.33, 6.93  # inches: one column / full width of the 2-column layout

plt.rcParams.update({
    "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.edgecolor": INK2,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6, "savefig.dpi": 300,
    "pdf.fonttype": 42,
})


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{ext}", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def load() -> pd.DataFrame:
    df = pd.read_csv(ROOT / "data/real/screentime/usage_hourly.csv")
    df["t"] = pd.to_datetime(df["hour_iso"].str[:19])  # local wall-clock time
    df["date"] = df["t"].dt.normalize()
    df["hour"] = df["t"].dt.hour
    return df


def full_days(df: pd.DataFrame) -> pd.DatetimeIndex:
    """Days with data from start to end: drop the first and last (partial) day."""
    d0, d1 = df["date"].min(), df["date"].max()
    return pd.date_range(d0 + pd.Timedelta(days=1), d1 - pd.Timedelta(days=1), freq="D")


def fig3_daily(df, days):
    daily = (df.groupby(["device", "date"])["minutes_in_use"].sum() / 60).unstack(0)
    daily = daily.reindex(days).fillna(0)
    fig, ax = plt.subplots(figsize=(FULL_W, 2.0))
    for d in days:  # shade weekends
        if d.dayofweek >= 5:
            ax.axvspan(d - pd.Timedelta(hours=12), d + pd.Timedelta(hours=12), color="#f3f1ec", lw=0, zorder=0)
    for dev in ("iPhone", "Mac", "iPad"):
        if dev not in daily:
            continue
        y = daily[dev]
        ax.plot(daily.index, y, color=SERIES[dev], lw=2, solid_capstyle="round", zorder=3)
        ax.plot(daily.index, y, "o", ms=3, color=SERIES[dev], mec="white", mew=0.8, zorder=4)
        ax.annotate(f"{dev}  {y.mean():.1f} h/day", (daily.index[-1], y.iloc[-1]),
                    xytext=(6, 0), textcoords="offset points", va="center", color=INK, fontsize=7)
    ax.set_ylabel("hours in use per day")
    ax.set_ylim(0, max(16, float(daily.max().max()) * 1.1))
    ax.yaxis.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.set_xlim(days[0] - pd.Timedelta(hours=12), days[-1] + pd.Timedelta(hours=12))
    ax.text(0, 1.02, "Grey bands = weekends", transform=ax.transAxes, color=INK2, fontsize=6.5)
    save(fig, "fig3_daily_usage")
    return daily


def fig4_heatmap(df, days, device="iPhone"):
    sub = df[df["device"] == device].pivot_table(index="date", columns="hour", values="minutes_in_use", aggfunc="sum")
    sub = sub.reindex(index=days, columns=range(24)).fillna(0)
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    fig, ax = plt.subplots(figsize=(COL_W, 3.0))
    im = ax.imshow(sub.values, aspect="auto", cmap=cmap, vmin=0, vmax=60, interpolation="nearest")
    ax.set_xticks(range(0, 24, 3))
    ax.set_xticklabels([f"{h:02d}" for h in range(0, 24, 3)])
    ax.set_xlabel("hour of day")
    step = 3
    ax.set_yticks(range(0, len(days), step))
    ax.set_yticklabels([d.strftime("%a %d %b") for d in days[::step]])
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label(f"{device} minutes in use per hour", color=INK2)
    cb.outline.set_visible(False)
    save(fig, "fig4_iphone_heatmap")
    return sub


def fig5_profile(df, days):
    fig, ax = plt.subplots(figsize=(COL_W, 1.9))
    prof = {}
    for dev in ("iPhone", "Mac"):
        sub = df[df["device"] == dev].pivot_table(index="date", columns="hour", values="minutes_in_use", aggfunc="sum")
        sub = sub.reindex(index=days, columns=range(24)).fillna(0)
        p = sub.mean(axis=0)
        prof[dev] = p
        ax.plot(range(24), p.values, color=SERIES[dev], lw=2, solid_capstyle="round")
        peak = int(p.idxmax())
        ax.annotate(dev, (peak, p.max()), xytext=(0, 5), textcoords="offset points",
                    ha="center", color=INK, fontsize=7)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xticklabels([f"{h:02d}" for h in range(0, 24, 3)])
    ax.set_xlim(-0.5, 23.5)
    ax.set_ylim(0, 60)
    ax.set_xlabel("hour of day")
    ax.set_ylabel("mean minutes in use")
    ax.yaxis.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    save(fig, "fig5_hour_profile")
    return prof


CAT_ORDER = ["study_work", "mixed", "social", "entertainment", "audio", "utility", "other"]
CAT_LABEL = {"study_work": "Study / work tools", "mixed": "Mixed (AI chat, browser)", "social": "Messaging",
             "entertainment": "Entertainment", "audio": "Music / audio", "utility": "Clock / utility", "other": "Other"}
CAT_COLOR = dict(zip(CAT_ORDER, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]))


def fig6_categories(days):
    path = ROOT / "data/real/screentime/usage_hourly_category.csv"
    if not path.exists():
        return None
    c = pd.read_csv(path)
    c["t"] = pd.to_datetime(c["hour_iso"].str[:19])
    c = c[c["t"].dt.normalize().isin(days)]
    hours = c.groupby(["device", "category"])["minutes"].sum().unstack(1).reindex(columns=CAT_ORDER).fillna(0) / 60
    per_day = hours / len(days)
    devices = [d for d in ("iPhone", "Mac", "iPad") if d in hours.index]
    share = hours.loc[devices].div(hours.loc[devices].sum(axis=1), axis=0)
    fig, ax = plt.subplots(figsize=(FULL_W, 1.55))
    for i, dev in enumerate(devices):
        left = 0.0
        for cat in CAT_ORDER:
            w = float(share.loc[dev, cat])
            if w <= 0:
                continue
            ax.barh(i, w, left=left, height=0.62, color=CAT_COLOR[cat], edgecolor="white", linewidth=1.5)
            if w >= 0.07:
                ax.text(left + w / 2, i, f"{w * 100:.0f}%", ha="center", va="center", fontsize=6.5,
                        color="white" if cat in ("utility", "other") else INK)
            left += w
        ax.text(1.01, i, f"{per_day.loc[dev].sum():.1f} h/day", va="center", fontsize=7, color=INK2)
    ax.set_yticks(range(len(devices)))
    ax.set_yticklabels(devices)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v * 100:.0f}%"))
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(handles=[Patch(color=CAT_COLOR[k], label=CAT_LABEL[k]) for k in CAT_ORDER],
              ncol=4, frameon=False, fontsize=6.5, loc="upper center", bbox_to_anchor=(0.5, -0.28))
    save(fig, "fig6_category_share")
    return per_day


def main() -> int:
    df = load()
    days = full_days(df)
    daily = fig3_daily(df, days)
    heat = fig4_heatmap(df, days)
    prof = fig5_profile(df, days)
    wk = daily[daily.index.dayofweek < 5]
    we = daily[daily.index.dayofweek >= 5]
    night = heat[[0, 1, 2]].sum(axis=1)
    summary = {
        "period": f"{days[0]:%Y-%m-%d} to {days[-1]:%Y-%m-%d}",
        "full_days": len(days),
        "mean_hours_per_day": {k: round(float(v), 2) for k, v in daily.mean().items()},
        "weekday_vs_weekend_hours": {k: [round(float(wk[k].mean()), 2), round(float(we[k].mean()), 2)]
                                     for k in daily.columns},
        "iphone_peak_hour": int(prof["iPhone"].idxmax()),
        "mac_peak_hour": int(prof["Mac"].idxmax()),
        "iphone_minutes_00_03_mean": round(float(night.mean()), 1),
        "days_with_iphone_use_after_midnight": int((night > 5).sum()),
    }
    cats = fig6_categories(days)
    if cats is not None:
        summary["hours_per_day_by_category"] = {d: {k: round(float(v), 2) for k, v in cats.loc[d].items()}
                                                for d in cats.index}
        ip = cats.loc["iPhone"]
        summary["iphone_leisure_range_h_per_day"] = [
            round(float(ip["entertainment"] + ip["social"]), 2),
            round(float(ip["entertainment"] + ip["social"] + ip["mixed"]), 2)]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
