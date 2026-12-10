"""Transports: the simulator and the USB serial port share one interface.

    start(on_line)   begin delivering received lines to on_line(str)
    send(line)       send one protocol line to the robot
    poll()           called often from the main loop
    close()
    info() -> dict   for the web page
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from .sim_robot import SimRobot


class SimTransport:
    is_real = False

    def __init__(self, clock: Callable[[], float], travel_s: float):
        self.robot = SimRobot(clock, travel_s)
        self._on_line: Callable[[str], None] | None = None

    def start(self, on_line: Callable[[str], None]) -> None:
        self._on_line = on_line
        self.robot.hello()
        self._flush()

    def send(self, line: str) -> None:
        self.robot.handle_line(line)
        self._flush()

    def poll(self) -> None:
        self.robot.tick()
        self._flush()

    def _flush(self) -> None:
        for line in self.robot.drain():
            if self._on_line:
                self._on_line(line)

    def close(self) -> None:
        pass

    def info(self) -> dict:
        return {"kind": "sim", "port": "simulated robot", "connected": True}


class SerialTransport:
    is_real = True

    def __init__(self, port: str, baud: int = 115200):
        self.port = port
        self.baud = baud
        self._ser = None
        self._on_line: Callable[[str], None] | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.connected = False
        self.last_error = ""

    def start(self, on_line: Callable[[str], None]) -> None:
        self._on_line = on_line
        self._thread = threading.Thread(target=self._run, name="serial-reader", daemon=True)
        self._thread.start()

    def _open(self):
        import serial  # pyserial, imported lazily so --sim works without it

        ser = serial.Serial()
        ser.port = self.port
        ser.baudrate = self.baud
        ser.timeout = 0.2
        ser.dtr = False  # do not reset the board on open
        ser.rts = False
        ser.open()
        return ser

    def _run(self) -> None:
        buf = b""
        while not self._stop.is_set():
            if self._ser is None:
                try:
                    self._ser = self._open()
                    self.connected = True
                    self.last_error = ""
                    if self._on_line:
                        self._on_line(f"_link,state=up,port={self.port}")
                    self.send("status")
                except Exception as e:  # port missing, busy, ...
                    self.connected = False
                    if str(e) != self.last_error and self._on_line:
                        self._on_line(f"_link,state=down,err={str(e)[:80]}")
                    self.last_error = str(e)
                    time.sleep(2)
                    continue
            try:
                chunk = self._ser.read(256)
            except Exception as e:
                self._drop(e)
                continue
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("utf-8", errors="replace").strip()
                if line and self._on_line:
                    self._on_line(line)

    def _drop(self, e: Exception) -> None:
        with self._lock:
            try:
                if self._ser:
                    self._ser.close()
            except Exception:
                pass
            self._ser = None
        self.connected = False
        if self._on_line:
            self._on_line(f"_link,state=down,err={str(e)[:80]}")

    def send(self, line: str) -> None:
        with self._lock:
            if self._ser is None:
                raise IOError("serial port not open")
            self._ser.write((line + "\n").encode("ascii", errors="replace"))

    def poll(self) -> None:
        pass

    def close(self) -> None:
        self._stop.set()
        with self._lock:
            if self._ser:
                try:
                    self._ser.close()
                except Exception:
                    pass

    def info(self) -> dict:
        return {"kind": "serial", "port": self.port, "connected": self.connected,
                "error": self.last_error}


class TcpTransport(SerialTransport):
    """Same line protocol over Wi-Fi: the robot listens on TCP 3333 (fmm-robot.local)."""

    def __init__(self, host: str, port: int = 3333):
        super().__init__(f"{host}:{port}")
        self.host, self.tcp_port = host, port

    def _open(self):
        import socket

        sock = socket.create_connection((self.host, self.tcp_port), timeout=5)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(0.2)
        return _SockAdapter(sock)

    def info(self) -> dict:
        d = super().info()
        d["kind"] = "wifi"
        return d


class _SockAdapter:
    """Gives a socket the small part of the pyserial API SerialTransport uses."""

    def __init__(self, sock):
        self.sock = sock

    def read(self, n: int) -> bytes:
        import socket

        try:
            data = self.sock.recv(n)
        except socket.timeout:
            return b""
        if data == b"":
            raise ConnectionError("robot closed the connection")
        return data

    def write(self, data: bytes) -> None:
        self.sock.sendall(data)

    def close(self) -> None:
        self.sock.close()


def list_ports() -> list[tuple[str, str]]:
    from serial.tools import list_ports as lp

    return [(p.device, p.description or "") for p in lp.comports()]
