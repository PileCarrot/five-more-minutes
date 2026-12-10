# Video script (≤ 5 min)

Wizard-of-Oz demo: **robot motion is moved by hand** (the DRV8833 driver failed). Everything else is real: the Mac controller, web dashboard, phone face page, gestures, buzzer/Mac sounds and logs.
Put a caption on every hand-moved shot: **"Robot motion simulated by hand — motor driver failed, see report §6.3"**.

## Setup (before recording)
```bash
cd ~/Documents/ChatGPT/"DE IoT"
.venv/bin/python -m fmm --sim --fast --lan        # terminal 1: controller, 5 s grace / 10 s focus
.venv/bin/python -m fmm.gesture --camera-index 1  # terminal 2: gestures (after the controller)
```
- iPhone on the same Wi-Fi: terminal 1 prints `http://<ip>:8765/?k=<token>`; open the same address with `/face` before `?k=`, tap once (keeps the screen on). The gesture tool picks the token up from `data/private/lan_token.txt`.
- Mac: dashboard `http://127.0.0.1:8765/` in a browser window next to the camera view.
- With `--sim` the dock is the **Sim: place phone / Sim: lift phone** buttons. If the FireBeetle is on Wi-Fi, use `--tcp fmm-robot.local` instead and the BOOT button as the phone switch.
- Fixed faces for cut-aways: `/face?look=stand`, `?look=water`, `?look=interrupted`, `?look=nudge`.
- Demo reminders: `--fast` makes sitting/water reminders come after 1 min / 90 s of Mac use.

## Shots

| # | time | picture | voice-over |
|---|---|---|---|
| 1 | 0:00–0:25 | You at the desk, phone in hand, scrolling. Title card. | "Starting work is the hard part. My Screen Time says I used my phone 10.4 hours a day for four weeks — and after midnight on 24 of 27 nights." |
| 2 | 0:25–0:50 | Fig. 3 / Fig. 5 from the report, full screen. | "Phone use peaks at five in the afternoon, the Mac only at nine at night. The hours before work starts go to the phone. That's the moment this robot is for." |
| 3 | 0:50–1:20 | The robot on the desk, close-up of the phone stand. | "Five More Minutes is a small desk robot and phone dock. You don't have to quit your phone — you just put it down. The robot gives you five more minutes." |
| 4 | 1:20–1:50 | Place the phone (Sim: place phone). Face page: happy, countdown. Dashboard: *grace*. | "Placing the phone presses a switch. The face counts down the grace period; the dashboard and log record every event." |
| 5 | 1:50–2:25 | **[hand-moved]** Grace ends, short beep; push the robot to the far end. Face: determined → calm. Dashboard: *departing → focus*. | "When the time is up, it beeps and carries the phone to the far end of the desk for a 25-minute focus block. In this video the motion is moved by hand — the motor driver failed during the build." |
| 6 | 2:25–2:55 | **[hand-moved]** Focus ends, robot returns. Face: happy, green. Dashboard: *completed*. | "When the block is over it brings the phone back, and the session is logged as completed." |
| 7 | 2:55–3:25 | New session; lift the phone during focus. Sad face + tear, sad beep. Dashboard: *interrupted*. | "You can always take the phone back. The robot stops by itself — on the board this takes 4 ms, without the network — and plays a sad beep. No locks, no penalties." |
| 8 | 3:25–3:55 | Your hand to the camera: open palm → stop, V sign → recall. Dashboard event log updates. | "Hand gestures, recognised on the Mac camera with MediaPipe: open palm stops the robot, V sign calls it back. First sight to action is under 0.9 s, most of it a deliberate hold." |
| 9 | 3:55–4:15 | `/face?look=stand`, then `?look=water`. | "Two helpers need no extra hardware: after 50 minutes of sitting it tells you to stand up and walk, and every hour to drink water — but never during a focus block." |
| 10 | 4:15–4:45 | Fig. A1 wiring diagram, then the camera node / IR sensors. | "The full build adds anti-fall IR sensors, a time-of-flight sensor against collisions, and a camera node so the robot can find you and the desk corners." |
| 11 | 4:45–5:00 | Robot with phone docked; end card with GitHub link. | "Next: a battery, self-docking to charging contacts on the wall, and wireless charging for the phone. Five more minutes — then start." |

Keep under 5:00 total; cut shot 2 or 10 short if needed.
