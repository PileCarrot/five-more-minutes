"""Settings. Defaults live here; config.json in the project root overrides them.

Rules that are still undecided (grace length, what happens after the phone is
taken early) are all here so they can be changed in one place.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULTS: dict = {
    "timing": {
        # "Five more minutes": phone placed -> this long before the robot leaves
        "grace_s": 300,
        # focus period at the far end of the desk
        "focus_s": 1500,
        # if the robot has not reported arriving after this long, stop it
        "move_timeout_s": 20,
    },
    # used with --fast, for demos and tests
    "fast_timing": {"grace_s": 5, "focus_s": 10, "move_timeout_s": 20},
    "early_removal": {
        # beep pattern when the phone is taken before focus ends ("" = silent)
        "beep": "sad",
        # also beep if the phone is taken during the grace period
        "beep_in_grace": True,
        # what the robot does afterwards: "stay" where it stopped, or "return_home"
        "after": "stay",
        "return_delay_s": 3,
    },
    "sounds": {
        "grace_end": "short",  # cue before leaving
        "done": "happy",  # back home after a full focus period
        "mac_sound": True,  # also play a macOS system sound (no buzzer yet)
    },
    # sitting / water reminders from Mac idle time (see fmm/wellbeing.py)
    "wellbeing": {
        "enabled": True,
        "sit_limit_s": 3000,    # 50 min sitting -> stand up and walk
        "repeat_s": 600,        # repeat every 10 min until a break is seen
        "break_idle_s": 180,    # no keyboard/mouse for 3 min = stood up
        "water_every_s": 3600,  # water reminder every 60 min of sitting
        "show_s": 60,           # how long the face page shows a reminder
        "sample_s": 10,
    },
    "fast_wellbeing": {"enabled": True, "sit_limit_s": 60, "repeat_s": 30, "break_idle_s": 15,
                       "water_every_s": 90, "show_s": 15, "sample_s": 2},
    "sim": {"travel_s": 3.0},
    "serial": {"port": "", "baud": 115200},
    "web": {"host": "127.0.0.1", "port": 8765},
    "data_dir": "data",
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path: Path | None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    if path and path.exists():
        with open(path, encoding="utf-8") as f:
            cfg = _merge(cfg, json.load(f))
    return cfg
