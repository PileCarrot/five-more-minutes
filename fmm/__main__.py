"""Five More Minutes - Mac side.

    python -m fmm --sim --fast              simulator, short timers
    python -m fmm --port /dev/cu.usbmodem1101
    python -m fmm --tcp fmm-robot.local       robot over Wi-Fi
    python -m fmm --tcp fmm-robot.local --lan phone can open the page (token in URL)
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


def lan_token() -> str:
    """Stable access token for the LAN page and iPhone Shortcuts, kept out of git."""
    import secrets
    path = ROOT / "data" / "private" / "lan_token.txt"
    if path.exists() and path.read_text().strip():
        return path.read_text().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(6)
    path.write_text(token)
    return token


def lan_ip() -> str:
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; picks the LAN interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def lan_name() -> str:
    """The Mac's Bonjour name: unlike the IP address it stays the same on every network."""
    import subprocess
    try:
        name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True,
                              text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        name = ""
    return f"{name}.local" if name else lan_ip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fmm", description="Five More Minutes - Mac side")
    ap.add_argument("--sim", action="store_true", help="use the simulated robot")
    ap.add_argument("--port", default="", help="serial port, e.g. /dev/cu.usbmodem1101")
    ap.add_argument("--tcp", default="", help="robot over Wi-Fi, e.g. fmm-robot.local or 192.168.1.23[:3333]")
    ap.add_argument("--lan", action="store_true", help="serve the page on the local network (for the iPhone)")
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
    if not args.sim and not port and not args.tcp:
        print("需要 --sim、--port /dev/cu.usbmodemXXXX 或 --tcp fmm-robot.local", file=sys.stderr)
        return 2

    mode = "sim" if args.sim else ("wifi" if args.tcp else "serial")
    app = App(cfg, mode, port=args.tcp or port, fast=args.fast, root=ROOT)
    http_port = args.http_port or cfg["web"]["port"]
    token = ""
    if args.lan:
        token = lan_token()
        host = "0.0.0.0"
    else:
        host = cfg["web"]["host"]
    serve_in_background(app, host, http_port, token)
    where = {"sim": "模拟", "serial": "USB 串口 " + port, "wifi": "Wi-Fi " + args.tcp}[mode]
    print(f"Five More Minutes · {where}{' · 快速计时' if args.fast else ''}")
    print(f"网页: http://127.0.0.1:{http_port}" + (f"/?k={token}" if token else ""))
    if args.lan:
        ip = lan_ip()
        print(f"手机（同一个 Wi-Fi）: http://{ip}:{http_port}/?k={token}")
        print(f"iPhone App 连接: fmm://connect?url=http://{lan_name()}:{http_port}&k={token}")
        print(f"快捷指令发送到: http://{ip}:{http_port}/api/event?k={token}")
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
