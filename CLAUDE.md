# Five More Minutes — notes for Claude Code

Read README.md, docs/wiring.md and docs/coursework.md before changing anything.
**Then read docs/handoff.md and README_hardware.md**: what is verified on hardware, data inventory, key numbers, report status, and the prioritised list of what is left before the deadline.

## Project
- Imperial DESE71003 Sensing and IoT. Desk robot / phone dock. Core idea: when starting a task is hard, physical interaction lowers the barrier and encourages "just five minutes". It is not just a Pomodoro timer.
- Repo: PileCarrot/five-more-minutes. Local folder: ~/Documents/ChatGPT/"DE IoT". Python lives in `.venv/` (`.venv/bin/python`).
- **Deadline: Thu 10 Dec 2026, 16:00 UK, on Canvas.** Report PDF (max 6 body pages) + code link + data link + video (max 5 min).

## Working rules
- Get a minimal version running first, then add features. Keep the existing architecture (fmm/ package, line protocol in docs/protocol.md, SimTransport/SerialTransport).
- Actually run it and test it (`.venv/bin/python -m unittest discover -s tests -v`). Say clearly what was not tested on real hardware.
- Never commit secrets: `firmware/**/secrets.h`, `data/` (incl. `data/private/`) are git-ignored; keep it that way.
- Long-running processes (controller, collector) are started by the user in their own Terminal window so they can Ctrl+C. Only one program can open a serial port; close Arduino Serial Monitor first.

## Hardware
- Robot controller: FireBeetle 2 ESP32-C6 at /dev/cu.usbmodem1101 (check with `.venv/bin/python -m fmm --list-ports`). Spare: XIAO ESP32-S3 Sense at /dev/cu.usbmodem101.
- Arduino IDE: board DFRobot FireBeetle 2 ESP32-C6, USB CDC On Boot: Enabled, Partition: Huge APP (3MB No OTA). Firmware: firmware/fmm_robot_c6 (v3).
- Planned build: 3D-printed box car (Bambu X1 Carbon), two N20 motors via DRV8833, phone stand whose microswitch is pressed by the docked phone, 4 IR edge sensors (anti-fall), VL53L3CX ToF. Robot is tethered on a ~1.5 m USB-C cable, no battery; all boards inside the car.
- Phone: iPhone 13. App: `ios/` (SwiftUI, sideloaded), bundle id com.pilecarrot.fivemoreminutes. Team ID only in `ios/Local.xcconfig` (git-ignored).
- Parcel is a separate, later commercial app: **do not change its code for this project**. Read it through its MCP server only (`fmm/parcel.py`, list_tasks).

## Status (night of 9–10 Dec)
- Done: Mac controller + simulator + web page, CSV logging, tests, data collector (Mac activity 10 s, camera presence 5 s), Screen Time parsing, analysis figures in report/figures/, firmware v3 with pins for everything.
- Not done: motors, encoders, IR, ToF, buzzer wiring on real hardware. (23 Dec: iOS app done; coursework submitted 10 Dec.)
- Wiring was about to start, following docs/wiring.md bring-up order: (1) flash board alone, `hello` → `fw=fmm_c6_v3`; (2) DRV8833 + motors, wheels in the air, `drive,l=40,r=40,ms=1000`; (3) encoders on GPIO1 / GPIO6; then IR, microswitch, ToF, buzzer.
- **10 Dec 02:40**: v3 flashed (arduino-cli, ToF driver vendored), motors not working through the unsoldered DRV8833 yet. Results and the 10 Dec schedule: README_hardware.md §7–§8. User has a viva 12:00–14:00 on 10 Dec; lab opens 09:00.
- Open question: motor supply. wiring.md says separate 4×AA into DRV8833 VIN; with USB-only, VIN could come from the board's VCC pin (~5 V on USB) but motor inrush may brown out / reset the board.

## Findings from chat
- `python -m fmm.collect` uses camera index 0; macOS Continuity Camera can make that the iPhone (a "Mac wants to use the camera" prompt appears on the phone). For desk-presence data use the Mac's built-in camera: `--camera-index 1` (the script prints the camera list).
- Idea: gesture control. Quick prototype = Continuity Camera + Python on the Mac. Limits: iPhone must be locked, stable, rear camera facing the user (so the screen can't show faces) and it shouldn't move. Longer term: do hand-pose detection in the iOS app with the front camera (Apple Vision) and send gestures over Wi-Fi.
