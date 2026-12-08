"""Copy (read-only) the Mac's Screen Time stores into data/private/ for analysis.

    python -m fmm.screentime_copy

Needs Full Disk Access for Terminal (System Settings > Privacy & Security >
Full Disk Access), then quit and reopen Terminal.

Copies:
  ~/Library/Application Support/Knowledge/knowledgeC.db (+ -wal, -shm)  Mac app usage
  ~/Library/Biome/streams/restricted/App.InFocus/                      app-in-focus, incl. remote/ = synced iPhone/iPad
  ~/Library/Biome/sync/sync.db                                          device list

Nothing is modified at the source. data/ is git-ignored: these files stay on
this Mac. Only aggregated results go into the report.
"""
from __future__ import annotations

import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
SOURCES = [
    HOME / "Library/Application Support/Knowledge/knowledgeC.db",
    HOME / "Library/Application Support/Knowledge/knowledgeC.db-wal",
    HOME / "Library/Application Support/Knowledge/knowledgeC.db-shm",
    HOME / "Library/Biome/streams/restricted/App.InFocus",
    HOME / "Library/Biome/sync/sync.db",
]


def main() -> int:
    dest = ROOT / "data" / "private" / f"screentime_{datetime.now():%Y-%m-%d_%H%M}"
    dest.mkdir(parents=True, exist_ok=True)
    copied, denied, missing = [], [], []
    for src in SOURCES:
        target = dest / src.relative_to(HOME / "Library")
        try:
            if src.is_dir():
                shutil.copytree(src, target, dirs_exist_ok=True)
                n = sum(1 for p in target.rglob("*") if p.is_file())
                copied.append(f"{src.name}/ ({n} files)")
            elif src.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
                copied.append(f"{src.name} ({target.stat().st_size // 1024} KB)")
            else:
                missing.append(src.name)
        except PermissionError:
            denied.append(src.name)
        except OSError as e:
            if e.errno == 1:  # EPERM: macOS privacy protection
                denied.append(src.name)
            else:
                raise
    print("已复制:", ", ".join(copied) or "无")
    if missing:
        print("不存在:", ", ".join(missing))
    if denied:
        print("没有权限:", ", ".join(denied))
        print("→ 系统设置 → 隐私与安全性 → 完全磁盘访问权限 → 打开“终端”，然后退出并重新打开终端再运行")
        return 1
    print(f"→ {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
