"""Serial line protocol, version 1 (see docs/protocol.md).

Every message is one ASCII line:  type[,key=value]*
The same format is used in both directions and by the simulator.
"""
from __future__ import annotations

from dataclasses import dataclass, field

PROTO_VERSION = 1

# Message types the device sends that carry sensor / health data.
# They go to sensors_*.csv instead of the event log.
SENSOR_TYPES = {"hb", "imu", "tof", "ir", "raw", "enc"}


@dataclass
class Msg:
    type: str
    fields: dict = field(default_factory=dict)
    raw: str = ""

    def get(self, key: str, default=None):
        return self.fields.get(key, default)

    def get_int(self, key: str, default: int | None = None) -> int | None:
        try:
            return int(self.fields[key])
        except (KeyError, ValueError):
            return default


def _valid_token(s: str) -> bool:
    return bool(s) and all(ch.isalnum() or ch in "_-" for ch in s)


def parse_line(line: str) -> Msg | None:
    """Parse one line. Returns None for blank lines.

    Lines that do not look like protocol messages (ESP32 boot noise, debug
    prints) come back as Msg(type="text") so they can still be logged.
    """
    line = line.strip()
    if not line:
        return None
    parts = line.split(",")
    mtype = parts[0].strip()
    if not _valid_token(mtype):
        return Msg("text", {}, line)
    fields: dict = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            fields[k.strip()] = v.strip()
        elif p.strip():
            fields.setdefault("_args", []).append(p.strip())
    return Msg(mtype, fields, line)


def _clean(v) -> str:
    return str(v).replace(",", ";").replace("\n", " ").replace("\r", " ")


def format_msg(mtype: str, **fields) -> str:
    """Build a line (without newline)."""
    if not _valid_token(mtype):
        raise ValueError(f"bad message type: {mtype!r}")
    parts = [mtype] + [f"{k}={_clean(v)}" for k, v in fields.items()]
    return ",".join(parts)
