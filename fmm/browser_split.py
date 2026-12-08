"""Split the Mac browser's "mixed" time into website categories.

    python -m fmm.browser_split

Joins two real sources:
  data/private/BrowserHistory_*.csv   Edge history export (DateTime, NavigatedToUrl, PageTitle)
  data/private/app_sessions.csv       Mac foreground intervals (from fmm.screentime_parse)
Every second Edge is in the foreground is credited to the site of the most
recent navigation before that second. Navigation times alone have no duration;
foreground intervals alone have no site; together they give time per site.

Writes (category only, no URLs, safe to publish):
  data/real/screentime/mac_browser_hourly_category.csv  hour_iso, web_category, minutes
"""
from __future__ import annotations

import bisect
import csv
import sys
import urllib.parse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BROWSER = "com.microsoft.edgemac"

# Suffix match on the host. Agreed categories; unknown sites stay "unclassified".
WEB = {
    "study_work": [
        "figma.com", "imperial.ac.uk", "imperiallondon-my.sharepoint.com", "imperiallondon.sharepoint.com",
        "instructure.com", "outlook.cloud.microsoft", "teams.cloud.microsoft", "teams.microsoft.com",
        "word.cloud.microsoft", "office.com", "microsoftonline.com", "login.microsoft.com", "calendar.google.com",
        "drive.google.com", "docs.google.com", "mail.google.com", "github.com", "notion.com", "notion.site",
        "chatgpt.com", "claude.ai", "claude.com", "gemini.google.com", "grok.com", "researchgate.net",
        "translate.google.com.hk", "translate.google.com", "immersivetranslate.com", "thepihut.com",
        "southco.com", "ppms.eu", "overleaf.com", "orcid.org", "academic.oup.com", "pubmed.ncbi.nlm.nih.gov",
        "huggingface.co", "autodesk.com", "developer.apple.com", "box.com", "pan.quark.cn", "pan.baidu.com",
        "shimo.im", "targetconnect.net", "luma.com", "themechanismindex.com", "red-dot.org",
        "german-design-award.com", "coolcomponents.co.uk", "pimoroni.com", "bambulab.com", "dfrobot.com",
        "pololu.com", "santanderopenacademy.com", "powerapps.com", "csdn.net", "behance.net", "linkedin.com",
        "chatgpt.site", "audiotranskription.de", "wikipedia.org", "wikimedia.org",
    ],
    "social_media": ["xiaohongshu.com", "weibo.com", "reddit.com", "x.com", "twitter.com", "pinterest.com",
                     "zhihu.com", "discord.com", "huaban.com"],
    "video_entertainment": ["bilibili.com", "youtube.com", "archiveofourown.org", "guazimanhua.com",
                            "hanabimanga.com", "gequbao.com"],
    "admin_personal": ["france-visas.gouv.fr", "tlscontact.com", "imperialcollegeunion.org", "goofish.com",
                       "mi.com", "pureelectric.com", "eventbrite.com", "wearehomesforstudents.com",
                       "myaccount.google.com", "accounts.google.com", "account.live.com", "163.com"],
    "search": ["bing.com", "google.com", "baidu.com"],
}
ORDER = ["study_work", "social_media", "video_entertainment", "admin_personal", "search", "unclassified"]


def host_of(url: str) -> str:
    h = urllib.parse.urlparse(url).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def web_category(host: str) -> str:
    for cat in ("study_work", "social_media", "video_entertainment", "admin_personal", "search"):
        for suffix in WEB[cat]:
            if host == suffix or host.endswith("." + suffix):
                return cat
    return "unclassified"


def load_history(path: Path) -> tuple[list[float], list[str]]:
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            t = datetime.fromisoformat(r["DateTime"].replace("Z", "+00:00")).timestamp()
            rows.append((t, web_category(host_of(r["NavigatedToUrl"]))))
    rows.sort()
    return [t for t, _ in rows], [c for _, c in rows]


def credit(intervals, nav_t, nav_c):
    """Seconds per (hour, category) for foreground intervals, by last navigation."""
    out = defaultdict(float)
    for t0, t1 in intervals:
        t = t0
        while t < t1:
            i = bisect.bisect_right(nav_t, t) - 1
            cat = nav_c[i] if i >= 0 else "unclassified"
            nxt = nav_t[i + 1] if i + 1 < len(nav_t) else t1
            h_end = (int(t // 3600) + 1) * 3600
            end = min(t1, max(nxt, t + 1e-6), h_end)
            out[(int(t // 3600), cat)] += end - t
            t = end
    return out


def main() -> int:
    priv = ROOT / "data/private"
    hist = sorted(priv.glob("BrowserHistory*.csv"))
    if not hist:
        print("把 Edge 导出的 BrowserHistory_*.csv 放进 data/private/", file=sys.stderr)
        return 1
    nav_t, nav_c = load_history(hist[-1])
    intervals = []
    with open(priv / "app_sessions.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["device"] == "Mac" and r["bundle_id"] == BROWSER:
                t0 = float(r["start_unix"])
                if t0 >= nav_t[0]:  # only where history exists
                    intervals.append((t0, t0 + float(r["duration_s"])))
    sec = credit(intervals, nav_t, nav_c)
    pub = ROOT / "data/real/screentime/mac_browser_hourly_category.csv"
    with open(pub, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["hour_iso", "hour_unix", "web_category", "minutes"])
        for (h, cat) in sorted(sec):
            iso = datetime.fromtimestamp(h * 3600, timezone.utc).astimezone().isoformat(timespec="seconds")
            w.writerow([iso, h * 3600, cat, round(sec[(h, cat)] / 60, 1)])
    tot = defaultdict(float)
    for (_, cat), s in sec.items():
        tot[cat] += s
    all_s = sum(tot.values())
    print(f"Edge 前台 {all_s / 3600:.0f} 小时，{len(nav_t)} 次访问：")
    for cat in ORDER:
        print(f"  {cat:20s} {tot[cat] / 3600:6.1f} h  {tot[cat] / all_s * 100:4.0f}%")
    print(f"→ {pub}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
