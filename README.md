# Five More Minutes

Imperial · Sensing and the Internet of Things. A desk robot / phone dock: put your phone on it, get five more minutes, then it carries the phone to the far end of the desk for a focus session and brings it back when time is up. Taking the phone early makes the robot stop and whimper.

## Layout

```
fmm/                       Mac side (Python 3.10, stdlib + pyserial)
  controller.py            session state machine
  sim_robot.py             Python copy of the firmware, for --sim and tests
  transports.py            SimTransport / SerialTransport, same interface
  protocol.py              line protocol parser/formatter
  datalog.py               CSV logs
  web.py, page.html        local web page
  collect.py               Mac activity + camera presence logger
  gesture.py               hand gestures (MediaPipe) -> stop / recall / reset
  wellbeing.py             sitting (stand up and walk) and water reminders from Mac idle time
  face.html                robot face for the docked iPhone (/face)
  pmset_history.py         export past sleep/wake/display events
  parcel.py                read-only task list from Parcel through its MCP server
ios/                       iPhone app (SwiftUI): the robot's face, controls, task picker
firmware/fmm_robot_c6/     FireBeetle 2 ESP32-C6 firmware (Arduino), v4: anti-fall + anti-collision guards
firmware/fmm_cam_xiao/     XIAO ESP32-S3 Sense camera node: Wi-Fi MJPEG stream for the Mac
docs/protocol.md           serial message format
docs/wiring.md             pin allocation and bring-up order
docs/coursework.md         coursework brief, deadline, report plan, checklist
docs/background_self_reports.md  qualitative N=1 background (coarse, no personal detail)
tests/                     end-to-end tests with a fake clock, collector parsers
config.json                all timings and undecided rules
data/real/, data/sim/      logs (git-ignored)
```

## Run

From this folder in Terminal:

```bash
cd ~/Documents/ChatGPT/"DE IoT"

# simulator, short timers (5 s grace, 10 s focus, 3 s travel)
.venv/bin/python -m fmm --sim --fast

# real board
.venv/bin/python -m fmm --list-ports
.venv/bin/python -m fmm --port /dev/cu.usbmodem1101 --fast
```

Open http://127.0.0.1:8765. Ctrl+C to quit.

Over Wi-Fi (board only needs power): copy `firmware/fmm_robot_c6/secrets.example.h` to `secrets.h`, fill in the dorm Wi-Fi and the phone hotspot, upload, then

```bash
.venv/bin/python -m fmm --tcp fmm-robot.local          # or the IP printed by the board
.venv/bin/python -m fmm --tcp fmm-robot.local --lan    # also serve the page to the iPhone (token in URL)
```

Close Arduino IDE's Serial Monitor first: a port can only be opened by one program.

**Robot face on the docked iPhone**: with `--lan`, open `http://<Mac LAN IP>:8765/face?k=<token>` in Safari on the iPhone (token in `data/private/lan_token.txt`), Share → Add to Home Screen for full screen, tap once to keep the screen on. The face follows the session state: neutral (idle), happy with countdown (grace), determined (departing), calm with focus timer (focus), happy (returning / done), sad with a tear (taken early), surprised for 3 s on an iPhone nudge, dizzy when the Mac is unreachable. On the Mac: http://127.0.0.1:8765/face.

## Data collection (runs alongside the controller)

```bash
# once: camera support (the controller itself only needs pyserial)
.venv/bin/pip install "opencv-python<5"   # 5.x has no Haar face detector

# terminal 1 - robot + dock events
.venv/bin/python -m fmm --port /dev/cu.usbmodem1101
# terminal 2 - Mac activity every 10 s + camera presence every 5 s
.venv/bin/python -m fmm.collect
# once - export past sleep/wake/display events already stored by macOS
.venv/bin/python -m fmm.pmset_history
# once - copy Screen Time stores (Mac + synced iPhone) to data/private/ (needs Full Disk Access)
.venv/bin/python -m fmm.screentime_copy
```

| file | rate | fields |
|---|---|---|
| `data/real/collect/mac_activity_<date>.csv` | 10 s | idle seconds, frontmost app, AC/battery |
| `data/real/collect/camera_<date>.csv` | 5 s | faces detected, largest face width (distance proxy), mean brightness (ambient light) |
| `data/real/history/pmset_events_<date>.csv` | events | past sleep / wake / display on / off |
| `data/real/<date>/events_*.csv`, `sensors_*.csv` | events + 1 Hz | phone dock, robot motion, heartbeat |

The camera collector analyses each frame in memory and keeps only the numbers above; no image is saved. macOS asks once for camera permission for Terminal.

## Boards (as of 2026-12-08)

| board | port seen | role |
|---|---|---|
| FireBeetle 2 ESP32-C6 | `/dev/cu.usbmodem1101` | robot controller (19 GPIO, Li-ion charger) |
| XIAO ESP32-S3 Sense | `/dev/cu.usbmodem101` | spare / later camera work |

Port names can change when boards are re-plugged; check with `--list-ports`.

### FireBeetle pins used

| GPIO | use |
|---|---|
| 15 | onboard LED (phone present; flashes beep patterns) |
| 9 | BOOT button: toggles "phone on/off" until the microswitch is fitted |
| 7 (D1) | phone microswitch to GND (INPUT_PULLUP) |
| 14 (D3) | buzzer (not bought yet; LED shows the pattern meanwhile) |
| 19 / 20 | I2C SDA / SCL, reserved for the VL53L3CX ToF |

Arduino IDE: board DFRobot FireBeetle 2 ESP32-C6 (or ESP32C6 Dev Module), **USB CDC On Boot: Enabled**.

## Defaults for undecided rules (config.json)

| setting | tonight's default | meaning |
|---|---|---|
| `timing.grace_s` | 300 | five more minutes after the phone is placed |
| `timing.focus_s` | 1500 | 25-minute focus period |
| `early_removal.beep` | `sad` | whimper when the phone is taken before focus ends |
| `early_removal.beep_in_grace` | `true` | also whimper if taken during the five minutes |
| `early_removal.after` | `stay` | robot stays where it stopped; `return_home` sends it back after `return_delay_s` |
| placing the phone again | new session | partial focus is recorded, not resumed |
| `sounds.mac_sound` | `true` | Mac plays a system sound for each beep (no buzzer yet) |

Stop button: robot stops, session is recorded as `stopped`, nothing moves until **Reset**. **Recall** sends the robot home.

## Data

- `data/real/<date>/events_<time>.csv` and `sensors_<time>.csv`: one pair per run with the real board. Every row has the Mac's ISO timestamp, Unix time and the board's `t` (ms).
- `data/sim/...`: same layout for simulator runs, kept separate.
- `data/<mode>/sessions.csv`: one row per session: outcome (`completed`, `interrupted`, `cancelled_in_grace`, `stopped`, `failed`, `reset`), grace used, focus target vs actual.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Covers: full session, early removal in grace / while driving / during focus, stop button, `return_home` policy, log separation and timestamps.

## Not done yet

Hardware status and the plan for 10 Dec: `README_hardware.md` (§7 bench results, §8 schedule).
Board runs firmware v3 (flashed 10 Dec). **Written but not yet run on hardware**: firmware v4 guards (anti-fall IR, anti-collision ToF; compiles), gesture control (unit-tested, not tried on a live camera), XIAO camera node (compiles, not flashed). Not working yet: motors through the DRV8833 (module probably damaged, both motors run on 5 V). Not wired: IR, ToF, encoders, buzzer; no battery. Locating the user / desk corners with the camera are later. Future hardware: battery, self-docking to charging contacts on the wall, Qi wireless charging pad for the phone on the robot.

## iPhone app

`ios/` is a small SwiftUI app (iOS 17+, sideloaded with Xcode, not on the App Store). It shows the same face as `/face`, full screen, with the screen kept on. Tap the face for the controls.

- **This phone**: the whole session (5 min, focus, back) runs on the phone, no Mac needed, no robot moves.
- **Mac**: shows and controls the controller on the Mac, and through it the robot (simulated, USB or Wi-Fi). Start it with `--lan`; it prints an `fmm://connect?...` link. Open or paste that link in the app. It uses the Mac's `.local` name, so it survives a change of network. The link contains the access code: keep it private.
- Leaving the app during focus sends the same event as the iPhone Shortcut, and the robot reacts.

Build: put `DEVELOPMENT_TEAM = <your team id>` in `ios/Local.xcconfig` (git-ignored), open `ios/FiveMoreMinutes.xcodeproj`, choose the iPhone, Run. Checks for the phone-only session:

```bash
xcrun swiftc ios/App/Model.swift ios/App/PhoneSession.swift ios/Tests/main.swift -o /tmp/fmm-checks && /tmp/fmm-checks
```

## Tasks from Parcel (read only)

[Parcel](https://github.com/PileCarrot/Parcel) is a separate app and is not changed by this project. The controller asks Parcel's own MCP server (`mcp/parcel-mcp.mjs`, logged in on this Mac) for the open tasks, only when the app's task list is opened, at most every 5 min. Put the path of that file in `data/private/parcel_mcp.txt` or `$FMM_PARCEL_MCP`; without it the link is off. `fmm/parcel.py` only allows `list_tasks`, so nothing is ever written to Parcel. Focus time per task is kept locally in `data/private/focus_by_task.csv`; event logs never contain task titles.

## Sitting and water reminders

Built into the controller, no extra hardware or command. Every 10 s the Mac's keyboard/mouse idle time is read (`ioreg HIDIdleTime`, the same value the collector logs). Input within the last 3 min = sitting; 3 min without input = a break, which resets the timer.

- 50 min of continuous sitting → "stand up and walk", repeated every 10 min until a break is seen.
- Every 60 min of sitting → "time for some water".
- Never during departing / focus / returning: a reminder that falls due then is given when the focus block ends.
- Each reminder: short beep (robot buzzer + Mac sound), a note on the dashboard, its own face on `/face` for 60 s; **OK (reminder)** on the dashboard clears it. Logged as `remind` / `remind_ok` events.
- All numbers are in `config.json` → `wellbeing`; `--fast` uses 1 min / 90 s for demos. Tested with a fake clock (`tests/test_wellbeing.py`); not yet tried over a full working day.

## Gesture control

```bash
.venv/bin/pip install "mediapipe==0.10.21"            # once; brings opencv-contrib-python and numpy<2
.venv/bin/python -m fmm.gesture --list                  # which camera index is which
.venv/bin/python -m fmm.gesture --camera-index 1 --preview --dry-run   # try it, nothing is sent
.venv/bin/python -m fmm.gesture --camera-index 1        # with the controller running
.venv/bin/python -m fmm.gesture --source http://fmm-cam.local/stream   # XIAO camera node instead
```

Open palm → `stop`, V sign → `recall` (robot comes back), thumbs up → `reset`; each held 0.8 s, then 3 s cooldown. Sent through the controller's own `/api/action`, so it works the same with `--sim`, USB or Wi-Fi. Log: `data/real/gesture/gestures_<date>.csv` (gesture, action, HTTP status, first sight → reply in ms). Frames stay in memory. Classifier and debouncer are unit-tested on synthetic landmarks; not yet tried with a real hand on camera.

Why a camera at all: for the robot to drive away *to a useful place* or come and find the user, it needs to know where the user sits and where the desk ends. Gestures are the first use; locating the user and the desk corners from the same stream is future work.

## Analysis

```bash
.venv/bin/pip install pandas matplotlib     # once
.venv/bin/python -m fmm.screentime_parse    # Screen Time copies -> sessions (private) + hourly usage (public)
.venv/bin/python analysis/figures.py        # -> report/figures/*.png|pdf + summary.json
```

Figures use only real data from `data/real/`. Validation: parsed iPhone use for 1–7 Dec (9.2 h/day) vs the iPhone's own Screen Time weekly average (9 h 38 min): within ~5%.

## Expression experiment (work vs videos)

```bash
.venv/bin/pip install scikit-learn                  # once
.venv/bin/python -m fmm.collect --save-faces        # type w / v / o + Enter to label
.venv/bin/python analysis/expression.py             # -> report/figures/fig7_expression.*
```

Protocol: same seat and lighting, alternate ~15 min work / ~15 min video at least twice.
Saved: 64x64 grey face crops in `data/private/faces/` (never committed). Evaluation holds out whole
recording segments (adjacent frames are near-identical) and compares against a brightness-only control.
