"""App -> category mapping used for the Screen Time analysis.

Categories were agreed with the user (8 Dec): apps whose use the user described
as split between study and leisure are "mixed" (reported as a range, never
forced into one side); audio apps are separate because they often play in the
background while working; Clock/Calculator are "utility" (purpose unknown).
Anything not listed is "other".
"""
from __future__ import annotations

ORDER = ["study_work", "mixed", "social", "entertainment", "audio", "utility", "other"]
LABELS = {
    "study_work": "Study / work tools",
    "mixed": "Mixed (AI chat, browser)",
    "social": "Messaging",
    "entertainment": "Entertainment",
    "audio": "Music / audio",
    "utility": "Clock / utility",
    "other": "Other",
}

_ALL = {
    # study / work
    "com.openai.codex": "study_work", "com.anthropic.claudefordesktop": "study_work",
    "com.google.GeminiMacOS": "study_work", "de.audiotranskription.f4": "study_work",
    "com.kingsoft.wpsoffice.mac": "study_work", "com.tencent.meeting": "study_work",
    "com.microsoft.skype.teams": "study_work", "notion.id": "study_work",
    "com.apple.finder": "study_work", "com.apple.iphonesimulator": "study_work",
    "com.google.calendar": "study_work", "com.baidu.netdisk": "study_work",
    "com.quark.clouddrive.desktop": "study_work", "au.com.savageinteractive.procreate": "study_work",
    "com.apple.freeform": "study_work", "com.goodnotesapp.x": "study_work",
    "com.apple.sidecar": "study_work", "com.apple.ScreenshotServicesService": "study_work",
    # mixed (user: about half study, half leisure)
    "com.openai.chat": "mixed", "com.microsoft.edgemac": "mixed", "ai.x.GrokApp": "mixed",
    # messaging
    "com.tencent.xin": "social", "com.tencent.xinWeChat": "social",
    "net.whatsapp.WhatsApp": "social", "com.tdesktop.Telegram": "social",
    # entertainment
    "com.miHoYo.wd": "entertainment", "tv.danmaku.bilianime": "entertainment",
    "com.apple.mobileslideshow": "entertainment",
    # audio (often background while working)
    "com.netease.cloudmusic": "audio", "com.missevan.CatEarFM": "audio", "app.podcast.cosmos": "audio",
    # utility / unknown purpose
    "com.apple.mobiletimer": "utility", "com.apple.calculator": "utility",
    "com.apple.systempreferences": "utility", "com.apple.Preferences": "utility",
    "com.apple.control-center": "utility", "com.apple.AppStore": "utility",
}
# Safari: user says mostly leisure on the iPhone; on iPad/Mac it is rare
_BY_DEVICE = {("iPhone", "com.apple.mobilesafari"): "entertainment"}


def categorize(device: str, bundle: str) -> str:
    return _BY_DEVICE.get((device, bundle)) or _ALL.get(bundle, "other")
