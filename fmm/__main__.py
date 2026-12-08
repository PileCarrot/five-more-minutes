"""Five More Minutes - Mac side.

    python -m fmm --sim --fast              simulator, short timers
    python -m fmm --port /dev/cu.usbmodem1101
    python -m fmm --list-ports
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import config
from .app import App
from .web import serve_in_background

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fmm", description="Five More Minutes - Mac side")
    ap.add_argument("--sim", action="store_true", help="use the simulated robot")
    ap.add_argument("--port", default="", help="serial port, e.g. /dev/cu.usbmodem1101")
    ap.add_argument("--fast", action="store_true", help="short timers from fast_timing")
    ap.add_argument("--config", default=str(ROOT / "config.json"))
    ap.add_argument("--http-port", type=int, default=None)
    ap.add_argument("--list-ports", action="store_true")
    args = ap.parse_args(argv)

    if args.list_ports:
        from .transports import list_ports
        for dev, desc in list_ports():
            print(f"{dev}\t{desc}")
        return 0

    cfg = config.load(Path(args.config))
    port = args.port or cfg["serial"]["port"]
    if not args.sim and not port:
        print("需要 --sim 或 --port /dev/cu.usbmodemXXXX（可用 --list-ports 查看）", file=sys.stderr)
        return 2

    app = App(cfg, "sim" if args.sim else "serial", port=port, fast=args.fast, root=ROOT)
    host = cfg["web"]["host"]
    http_port = args.http_port or cfg["web"]["port"]
    serve_in_background(app, host, http_port)
    print(f"Five More Minutes · {'模拟' if args.sim else '串口 ' + port}"
          f"{' · 快速计时' if args.fast else ''}")
    print(f"网页: http://{host}:{http_port}")
    print(f"数据: {app.log.run_dir}")
    print("Ctrl+C 退出")
    try:
        app.run_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
