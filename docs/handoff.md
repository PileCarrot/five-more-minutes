# Handoff — state of the project, 10 Dec 2026 01:15 (deadline 16:00 today)

Complements `CLAUDE.md` (hardware, build plan, working rules). This file: what is verified, where the data is, what the numbers are, what is left. Read `docs/coursework.md` for the brief.

## 0. Time budget (~15 h)
Biggest risk is **the report: not a word written yet**. Order of work:

| prio | item | state |
|---|---|---|
| P0 | Report text, 6 body pages + cover + refs → PDF | Figma layout only (see §5) |
| P0 | Demo video ≤ 5 min | not started; script in §6 |
| P0 | Submission links: make repo public (or share), data link, AI-use statement | repo is **private**; no data link |
| P0 | Hardware: at least board + 1 sensor + motors in the air, filmed | firmware v3 compiled, **not flashed** |
| P1 | Final camera-experiment figure (more labelled video data) | preliminary only |
| P2 | Gesture control, iOS app | drop unless everything above is done |

## 1. Verified on real hardware (8–9 Dec, logs in `data/real/2026-12-0*/events_*.csv`)
- **Wi-Fi link**: FireBeetle C6 on dorm Wi-Fi (`fmm-robot.local`, was 10.134.39.7), TCP 3333. Full session over Wi-Fi with the BOOT button as the phone switch: placed → 5 s grace → go_away → far → 10 s focus → return → home → completed (`--fast`).
- **Command latency**: Mac `go_away` → board `ack` ≈ **108 ms** over Wi-Fi.
- **Local safety stop**: phone lifted while moving → board stops itself in **4 ms** (`motion,state=stopped,reason=phone_removed`), Mac sends backup `stop` + sad beep.
- **iPhone → Mac → robot**: iOS Shortcuts automation (`GET /api/event?k=…&type=app_open&app=Safari`) → nudge + beep on the robot, **≈120 ms** to robot ack. LAN page works on the phone.
- `data/real/sessions.csv`: 4 real sessions (3 completed, 1 interrupted).
- Board ran **firmware v2** (Wi-Fi, no motors) until 10 Dec; v3 compiled OK in Arduino IDE (Huge APP partition, 40 % flash) but **ToF driver not linked yet**: the stm32duino VL53L3CX library is declared stm32-only, so copy it into the sketch once, then re-upload:
  **Done 10 Dec 01:40**: driver sources vendored in `firmware/fmm_robot_c6/src/` (include of ComponentObject.h changed to quotes so arduino-cli does not also link the installed library), v3 flashed with arduino-cli, boot shows `fw=fmm_c6_v3`, `motors=1`, `tof=absent` (sensor not wired yet).
- Not tested on hardware: motors, encoders, IR edge guard (threshold disabled = -1), microswitch, buzzer (none bought; Mac plays sounds via `mac_sound`).

## 2. Data inventory (all real; nothing simulated goes into the report)
| source | period | where | public? |
|---|---|---|---|
| Screen Time, Mac + iPhone + iPad app usage | 10 Nov – 8 Dec (27 full days) | private: `data/private/app_sessions.csv`; public hourly aggregates: `data/real/screentime/usage_hourly*.csv` | aggregates only |
| Edge browser history joined with Mac foreground time | history from 12 Oct; join from 10 Nov | `data/private/BrowserHistory_*.csv`; public: `data/real/screentime/mac_browser_hourly_category.csv` | aggregates only |
| macOS power log (sleep/wake/display) | 1–8 Dec | `data/real/history/pmset_events_2026-12-08.csv` | yes |
| Mac activity (idle s, front app, power) every 10 s | 8 Dec 21:36 → now | `data/real/collect/mac_activity_*.csv` | front_app = app names, check before publishing |
| Camera presence/behaviour every 2–5 s (numbers only) | 8 Dec 21:39 → now | `data/real/collect/camera_*.csv` | yes |
| Labelled face crops (64×64 grey) | 8–9 Dec | `data/private/faces/{work,video}` (797 / 1275) | **never** |
| Robot events, heartbeats | 8–9 Dec | `data/real/<date>/events_*.csv`, `sensors_*.csv` | yes |
| Qualitative N=1 background | Aug 2025 – Dec 2026 | `docs/background_self_reports.md` (coarse), full in `data/private/` | coarse only |

Parser validation: parsed iPhone use 1–7 Dec = 9.2 h/day vs the phone's own Screen Time weekly average 9 h 38 min (≈ 5 % low; long/unclosed sessions dropped).

## 3. Key numbers for the report (`report/figures/summary.json`)
- Mean use per day (27 days): **iPhone 10.4 h, Mac 6.6 h, iPad 2.1 h**.
- iPhone peaks at **17:00**, Mac at **21:00**: hours of phone use before sitting down to work.
- iPhone use 00:00–03:00 on **24 of 27 days**, mean **89 min/night**.
- Weekday vs weekend iPhone: 10.6 vs 9.8 h (no weekend effect).
- iPhone by category (user-agreed mapping, `fmm/app_categories.py`): entertainment 13 % + messaging 17 % ≈ **3.1 h/day** clear leisure; "mixed" (ChatGPT, ~half study) 38 % → leisure range **3.1–7.0 h/day**; music/audio 9 % (background while working). Mac and iPad: almost no app-level entertainment.
- **But Mac browser time** (Edge, 98 h): video/entertainment **48 %**, social media **18 %**, study/work 32 %. Interpretation: after uninstalling phone feeds, distraction **moved to the laptop browser** (user confirmed they close videos when switching to work, so tab-switch bias is small).
- Outlier: Mon 23 Nov iPhone 18 h — real (all-nighter for a DEP deadline, music playing).

Figures (real data): `fig3_daily_usage`, `fig4_iphone_heatmap`, `fig5_hour_profile`, `fig6_category_share` in `report/figures/` (PNG + PDF). Regenerate: `python -m fmm.screentime_parse && python analysis/figures.py`.

## 4. Camera experiment (preliminary, `docs/experiments/camera_behaviour.md`)
Work vs watching videos, labelled live (`python -m fmm.collect --save-faces`, keys w / v / o). Per-minute behaviour features, model tested on unseen segments, brightness-only control.
- Smiles: work 8 %, video **43 %** of frames. Head movement: work 2.7, video 1.2 (% face width/s). Presence 75 % vs 97 %. Video → closer to screen (393 vs 338 px face width).
- Behaviour model balanced accuracy **71 %** (folds 65/86/63) vs brightness control **46 %**.
- Since then: more work data (797 crops) but **no new video segments**; lighting not yet varied. To finalise: record ≥ 2 more video segments (day light), then `python analysis/expression.py` on the Mac (face-image model needs the private crops; `pip install scikit-learn`).
- Caveats: Haar smile detector not validated (talking may count), one user, short segments.
- Design conclusion: camera = supporting signal, not a judge; keeps the core interaction voluntary.

## 5. Report status
- Figma: https://www.figma.com/design/1CoKSR1J42QLDtUtYAIiOk/IoT — A4 frames: cover, pages 1–6, references; IBM Plex text styles `Report/*`; two-column layout; grey figure placeholders with writing notes and word budgets. **No body text, no figures placed.** Body size 9.5 pt is our choice; check the Coursework Outline for required font/size.
- Page plan → evidence:
  1. Intro & rationale — problem, concept, goals G1–G4, design-iteration chain from `docs/background_self_reports.md`.
  2. Sensing — sources table (§2), acquisition pipeline, storage/schema, privacy split.
  3. Analysis — fig3–6, numbers §3, parser validation, data → rules (grace 5 min, focus 25 min, voluntary docking).
  4. IoT architecture — board ⇄ Wi-Fi TCP / USB line protocol ⇄ Mac controller ⇄ web/iPhone; safety on the board; `docs/protocol.md`.
  5. Prototype — photos, web UI, state machine (`fmm/controller.py` docstring), firmware.
  6. Evaluation — tests (24 automated, all pass), latencies §1, camera experiment §4, limitations (N=1, short live collection, Haar, motors/battery), privacy, future work (gesture, iOS app, battery).
- Faster path if Figma is slow: write the text in Markdown/Docs, then paste.

## 6. Video (≤ 5 min) suggested shots
1. Problem in 20 s (fig3/fig6). 2. Dock phone → countdown on the web page (Mac + iPhone). 3. Robot leaves / returns (real motors if working, else board LED + log). 4. Lift phone early → instant stop + sad sound (show 4 ms log line). 5. iPhone opens Safari → robot nudges. 6. Data/camera experiment in 30 s. 7. Limitations.

## 7. Practical notes
- Run (Terminal, user starts them):
  - robot over Wi-Fi + phone page: `.venv/bin/python -m fmm --tcp fmm-robot.local --lan` (`--fast` for 5 s / 10 s timers; IP if mDNS fails)
  - collector: `.venv/bin/python -m fmm.collect` (lab: `--no-camera`; experiment: `--save-faces`)
- iPhone Shortcut URL contains the Mac's LAN IP and the token in `data/private/lan_token.txt`; the IP changes on another network (school: phone hotspot, enable "Maximise Compatibility" — board is 2.4 GHz only).
- Board Wi-Fi credentials: `firmware/fmm_robot_c6/secrets.h` (git-ignored, user fills it).
- CAD: `cad/five_more_minutes_car.scad` (has **uncommitted** micro-switch / ledge changes); export STLs with `bash cad/export_stl.sh [part]` (finds the running OpenSCAD; parts test/base/shell/stand → `cad/stl/`).
- Git: local folder is the clone of PileCarrot/five-more-minutes; `data/`, `secrets.h`, `cad/stl/` are ignored. Before making the repo public, check nothing personal is tracked (it should not be).
- Tests: `.venv/bin/python -m unittest discover -s tests -v` (24 pass: flow, protocol, Wi-Fi TCP with a fake robot, LAN token, iPhone events, collectors' parsers, Screen Time SEGB parser, browser split).
