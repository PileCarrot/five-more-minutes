# Hardware assembly status (as of 10 Dec 2026, 02:40)

Complements `docs/wiring.md` (pin allocation, bring-up order) and `docs/handoff.md` (what is verified).
This file records what was found at the electronics workshop on 9 Dec afternoon: which parts
still need soldering, what is missing, and the problems to expect when wiring. §7 records the
bench tests of the night of 9–10 Dec; everything else in this file is untested.

`docs/wiring.md` is the authoritative pin map. Some pin suggestions given in a chat on 9 Dec
(motors on GPIO4–7, IR on GPIO2–3, switch on GPIO18, "solder only the bottom row") were guesses
made without the repo and are **superseded** by wiring.md.

## 1. Parts on hand and soldering state

| part | state | to do |
|---|---|---|
| FireBeetle 2 ESP32-C6 (robot controller) | **no headers soldered** (works over USB/Wi-Fi only) | solder **both** long rows, see §2 |
| Pololu DRV8833 carrier (md17a) | **not soldered**, came with 2 × 8-pin straight headers | solder both rows (16 pins); label side facing up is easiest to read when wiring |
| DFRobot VL53L3CX module | **not soldered**, 6 holes: VCC GND SCL SDA XSHUT GPIO1 | solder 6 pins (only VCC/GND/SCL/SDA are used) |
| Cytron Maker Reflect IR (3-pin: GND VCC OUT) | **headers already fitted** | none; plug female Dupont wires directly. Two seen mounted on the printed base; wiring.md plans four |
| XIAO ESP32-S3 Sense (spare) | **headers already soldered** | none |
| Phone-stand microswitch (lever switch, spade/quick-connect tabs with holes) | no wires | identify C / NO / NC (silkscreen or continuity meter), use **C + NO**; thread wire through the tab hole and solder (big tab: heat 3–5 s), heat-shrink first. No-solder option: 4.8 mm female spade crimp terminals |
| N20 motors | come with leads or header (per user) | none expected; encoders not checked yet |

Headers on hand on 9 Dec: one 10-pin strip + the two 8-pin strips supplied with the DRV8833 —
**not enough** for FireBeetle (18 + 14 holes) + VL53L3CX (6). Get more strips.

## 2. FireBeetle header rows

Silkscreen (component side, USB-C at the right):

- top row (18): `17 16 8 14 NC 1 18 9 19 20 21 22 23 NC GND NC 3V3 RST`
- bottom row (14): `NC 7 6 15 NC 2 3 4 5 SDA SCL GND 3V3 VIN`

wiring.md uses pins on **both** rows (top: 1, 14, 18, 19, 20, 21, 22, 23; bottom: 2–7), so both
rows must be soldered before motors/sensors can be connected. Long pins down, solder on top,
use a jig (or another board's female header) to keep the rows parallel.

## 3. Missing / not available

- **No breadboard.** All connections are Dupont wires board-to-board.
- **No resistors, no capacitors.** Resistors are not needed (see §4).
- Soldering irons were unavailable on 9 Dec; soldering moves to 10 Dec.

## 4. No resistors needed

- DRV8833: GPIO straight to xIN pins. nSLEEP/SLP left open (pulled high on the carrier),
  FLT, AISEN, BISEN, VMM not connected. Re-check nSLEEP default against the Pololu page.
- Maker Reflect: resistors on the module.
- VL53L3CX (DFRobot): I2C pull-ups on the module (assumed; confirm if I2C scan fails).
- Microswitch: INPUT_PULLUP on GPIO7, other leg to GND.

## 5. Problems to expect

1. **Power/ground fan-out without a breadboard.** 3V3 consumers per wiring.md: ToF, 4 × IR,
   2 × encoders = 7 VCC + 7 GND, but the FireBeetle has only 2 × 3V3 and 2 × GND pins (plus the
   GND on the 2-pin JST). Options: a soldered Y/star harness, or a short header strip on a scrap
   of stripboard as a 3V3/GND bus. Decide before soldering day ends.
2. **Motor supply (still open, see CLAUDE.md).** Robot is USB-tethered. Feeding DRV8833 VIN
   from the board's VIN (USB 5 V) may brown out / reset the ESP32 on motor start. No bulk
   capacitor on hand; if resets happen, add 470–1000 µF across DRV8833 VIN–GND and 0.1 µF across
   each motor's terminals, or use the 4×AA pack from wiring.md.
3. IR sensors must be on **3V3**, not 5 V (OUT would swing to 5 V on an ESP32 input).
4. Encoders: wiring and soldering state not checked.

## 6. Original order for 10 Dec (superseded by §8)

Matches the handoff P0 "board + 1 sensor + motors in the air, filmed":

1. Solder DRV8833 (16 pins).
2. Solder FireBeetle both rows.
3. Flash firmware v3 (copy VL53L3CX driver into `firmware/fmm_robot_c6/src/` first, see handoff §1),
   check `hello` → `fw=fmm_c6_v3`.
4. DRV8833 + motors, wheels in the air: `drive,l=40,r=40,ms=1000` — film it.
5. One Maker Reflect on GPIO2 via female–female Dupont (no soldering): read `ir,fl=…` desk vs edge.
6. Microswitch wires → GPIO7 / GND.
7. VL53L3CX only if time remains (not needed for the minimal version).

Fallback if FireBeetle soldering fails: the XIAO already has headers and enough GPIO for a
sensor-only test, but the firmware targets the C6, so this is a test bench only.

## 7. Bench results, 10 Dec 01:30–02:40 (no soldering, headers pushed in by hand)

| test | result |
|---|---|
| Flash v3 with arduino-cli (FQBN `esp32:esp32:dfrobot_firebeetle2_esp32c6:CDCOnBoot=cdc,PartitionScheme=huge_app`) | **OK**. Boot: `hello,…,fw=fmm_c6_v3`, `sensors,…,tof=absent,motors=1,edge_threshold=-1`; Wi-Fi joins the dorm network |
| ToF driver | vendored in `firmware/fmm_robot_c6/src/`; `RangeSensor.h` now includes `"ComponentObject.h"` (quotes), otherwise arduino-cli also links the installed library and every VL53LX symbol is defined twice. `tof=absent` = driver linked, sensor not wired |
| Onboard LED (GPIO15) via `sim_phone,v=1` and `beep,pattern=happy` | **OK** |
| `drive,l=40,r=0,ms=2000`, then `drive,l=±100,r=0,ms=1500` through the green DRV8833 module | board acks, **no reset** (heartbeat `t` continuous), but **left motor did not turn** |
| Motor straight onto FireBeetle VIN/GND (USB 5 V), driver bypassed | **right motor turns**; left motor does not |

Interpretation (not confirmed):
- USB 5 V on VIN is enough to spin one N20 with no brown-out on the board.
- Left motor: most likely its leads, stripped with scissors (strands cut), or encoder wires picked instead of M1/M2. Re-strip and re-test on 5 V before blaming the motor.
- DRV8833 path not proven yet: it was tested only with the left motor, and SLP / AISEN / BISEN were left open. On this green module (labels: GND VCC / IN, OUT × A1 A2 B1 B2 / AISEN BISEN SLP FLT) these may need SLP → 3V3 and AISEN, BISEN → GND.
- Motors have encoders (6 wires): M1/M2 to the driver; encoder VCC/GND/A not wired yet (A → GPIO1 left, GPIO6 right).

### Later the same night (all pins on both boards soldered)
- Left motor re-stripped: **both motors turn on 5 V directly** (tested on the XIAO 5V/GND pins).
- Through the green DRV8833 with SLP → 3V3 and GND–AISEN–BISEN bridged: **no motion**, also with IN A1 tied to 3V3 and IN A2 to GND (firmware bypassed). Firmware `drive` path checked in code: correct.
- A wire was accidentally connected to the DRV8833 chip during soldering: treat the module as **probably damaged**. Next step: borrow any 2-channel driver (DRV8833 / TB6612 / L9110S / L298N); same two-pins-per-motor control, firmware unchanged.

## 8. Plan for 10 Dec (lab opens 09:00; viva 12:00–14:00; Canvas deadline 16:00)

| time | task | done when |
|---|---|---|
| 09:00–09:40 | solder: DRV8833 (all), FireBeetle pins 18 21 22 23 GND (top), GND 3V3 VIN (bottom); a small GND/3V3 bus (stripboard or soldered Y-harness) for SLP, AISEN, BISEN; re-strip left motor leads | continuity OK |
| 09:40–10:00 | SLP → 3V3, AISEN/BISEN → GND; **right (known-good) motor on channel A first**: `drive,l=100,r=0,ms=1500`; then both motors; swap leads so `l>0`/`r>0` = forward | both wheels turn forward and back |
| 10:00–10:20 | lower duty until it still starts (40 → 60?), set `DRIVE_DUTY`; timed travel across the desk (no encoders) | car moves away and back on the desk |
| 10:20–10:50 | film: dock phone → countdown → car leaves → lift phone early → instant stop + sad beep → return | raw clips saved |
| 10:50–11:50 | report pages 5–6 with the real results | text in |
| 14:00–15:15 | finish report PDF, cut video ≤ 5 min | files exported |
| 15:15–15:45 | repo public/shared, data link, AI statement, check links logged out | links open |
| by 15:45 | upload to Canvas | submission confirmed |

Fallback if motors still fail at 10:20: stop hardware. Video shows the full flow over Wi-Fi with simulated motion + onboard LED, plus the right motor turning on 5 V; report lists motors as the main limitation.
