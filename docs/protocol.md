# Serial protocol v1

Two links carry the same protocol at the same time:
- USB serial, 115200 baud (ignored by the ESP32-C6's native USB)
- Wi-Fi TCP: the robot joins a network from `secrets.h`, is reachable as `fmm-robot.local`, listens on port 3333 (one controller; the newest connection wins)

ASCII, one message per line ending in `\n`.

```
type[,key=value]*
```

Values never contain commas or newlines. `t` is the board's `millis()` when the line was sent. Lines that don't match (ESP32 boot messages, debug prints) are logged as `text` and otherwise ignored.

## Board → Mac

| type | fields | meaning |
|---|---|---|
| `hello` | `t, fw, board, proto` | sent at boot and in reply to `status` |
| `hb` | `t, n, motion, phone, sw, btn, sim, heap, wifi, rssi, link` | heartbeat every 1 s; Mac resyncs phone state from it; `link` = tcp or usb |
| `wifi` | `t, state, ssid, ip, rssi` | joined a Wi-Fi network |
| `phone` | `t, v` (0/1), `src` (switch/button/sim) | debounced change of "phone on the dock" |
| `motion` | `t, state, reason` | robot position changed. state: `home`, `moving_away`, `far`, `returning`, `stopped`. reason: `cmd`, `arrived`, `phone_removed`, `edge` (IR saw no table), `timeout`, `already_far`, `already_home` |
| `sensors` | `t, tof, motors, edge_threshold` | at boot: which parts were found (`tof=ok/absent/no_library`) |
| `tof` | `t, mm, status` | nearest valid ToF distance (status 0 = valid; mm=-1 none); 5 Hz moving, 1 Hz idle |
| `ir` | `t, fl, fr, rl, rr` | raw 12-bit IR reflectance, front/rear left/right |
| `enc` | `t, l, r` | cumulative encoder pulses (channel A) |
| `ack` | `t, cmd` | command accepted |
| `nack` | `t, cmd, reason` | command refused (`no_phone`, `unknown`) |
| `pong` | `t` | reply to `ping` |

Reserved for sensor data (logged to `sensors_*.csv`): `imu`, `tof`, `ir`, `enc`, `raw`.
Suggested shapes: `imu,t=..,ax=..,ay=..,az=..` · `tof,t=..,mm=..` · `ir,t=..,a=..,b=..,c=..,d=..` · `enc,t=..,l=..,r=..`.

## Mac → Board

| command | fields | effect |
|---|---|---|
| `go_away` | – | drive to the far end (refused with `no_phone` if no phone) |
| `return` | – | drive back home |
| `stop` | – | stop now |
| `beep` | `pattern` = `short` / `sad` / `happy` | buzzer + LED pattern |
| `sim_phone` | `v` = 0/1 | pretend the phone is placed/taken (web page buttons) |
| `status` | – | board replies `hello` + `hb` |
| `drive` | `l, r` (-100..100 %), `ms` (≤ 5000) | bench test of the motors; refused while travelling |
| `sensors` | – | report `ir`, `enc`, `tof` now |
| `ping` | – | board replies `pong` |

## Safety rule

The board stops by itself when the phone is lifted while `moving_away` or `returning`; it does not wait for the Mac. The Mac's `stop` is only a backup.

## iPhone → Mac (HTTP, LAN mode)

`python -m fmm --tcp fmm-robot.local --lan` prints a URL with a random token `k`.

- `GET /?k=…` — the dashboard on the phone (Safari → Share → Add to Home Screen)
- `GET or POST /api/event?k=…&type=app_open&app=Safari` (parameters in the URL, simplest for Shortcuts), or JSON body `{"type": "app_open", "app": "bilibili"}` — sent by an iPhone Shortcuts automation ("When <app> is opened → Get contents of URL"). Idle: short beep + "five more minutes?" prompt. During focus: sad beep. Logged as `iphone` events.
