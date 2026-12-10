# Wiring — FireBeetle 2 ESP32-C6 (firmware v3)

Pin numbers are GPIOs (silkscreen D-labels where known). All sensor VCC = 3V3; all GNDs common.

| part | part pin | FireBeetle |
|---|---|---|
| VL53L3CX ToF | VCC / GND / SDA / SCL | 3V3 / GND / GPIO19 / GPIO20 (XSHUT, GPIO1 not connected) |
| phone microswitch | 2 legs | GPIO7 (D1) and GND (INPUT_PULLUP, pressed = phone on) |
| buzzer (optional) | signal / GND | GPIO14 (D3) / GND |
| DRV8833 | AIN1 / AIN2 (left motor) | GPIO21 / GPIO22 |
| | BIN1 / BIN2 (right motor) | GPIO23 / GPIO18 (D7) |
| | VIN / GND | separate motor supply 2.7–10.8 V (4×AA = 6 V) / GND shared with the board |
| | AOUT1-2 / BOUT1-2 | left motor / right motor |
| | nSLEEP | leave open (pulled high on the carrier) |
| left encoder | VCC / GND / A | 3V3 / GND / GPIO1 (D6) |
| right encoder | VCC / GND / A | 3V3 / GND / GPIO6 (D12) |
| Maker Reflect ×4 | VCC / GND / OUT | 3V3 / GND / GPIO2 (front L), GPIO3 (front R), GPIO4 (rear L), GPIO5 (rear R) |

Not used: GPIO9 (BOOT button = phone toggle for testing), GPIO15 (LED), GPIO0 (battery sense), GPIO12/13 (USB), GPIO8 (strapping), GPIO16/17 (UART0).

## Bring-up order
1. Board alone over USB: `hello` shows `fw=fmm_c6_v4` (v3 before 10 Dec), then `sensors,...,tof=…,motors=1`.
2. ToF: the stm32duino **VL53L3CX** driver is declared STM32-only, so it is vendored into `firmware/fmm_robot_c6/src/` (BSD-3). Boot shows `tof=ok`, then `tof,mm=…` at 1 Hz (5 Hz while moving). Tools → Partition Scheme: **Huge APP (3MB No OTA)**.
3. Anti-fall, one IR sensor on GPIO2 first: read `ir,fl=…` on the desk and held over the edge (`sensors` prints it now). Pick a value half way and send `set,edge=<value>,edge_above=1` (use `edge_above=0` if the reading *drops* over the edge). It is stored on the board; check with `config`. Test with `drive,l=40,r=40,ms=3000` towards the edge (hand ready): the board stops itself and prints `guard,reason=edge`.
4. Motors with wheels in the air: send `drive,l=40,r=40,ms=1000`, then `drive,l=-40,r=-40,ms=1000`. Swap a motor's two wires if it turns the wrong way. Watch `enc,l=…,r=…` rise.
5. Measure encoder pulses for the desk distance, set `TRAVEL_COUNTS`; adjust `TRIM_RIGHT` if it veers.
6. Anti-collision (needs the ToF on the front wall): default stop distance 100 mm. Hold a hand in front while `drive,l=40,r=40,ms=3000`: `guard,reason=obstacle`. Change with `set,obstacle=<mm>` (0 = off).

## Camera node (XIAO ESP32-S3 Sense, optional)

Mounted at the front of the car, facing the user: XIAO 5V ← FireBeetle VCC (≈5 V on USB), GND ← GND; no data wires (video goes over Wi-Fi to the Mac). For bench tests it can also run on its own USB. `firmware/fmm_cam_xiao`: copy `secrets.example.h` to `secrets.h`, board **XIAO_ESP32S3**, **PSRAM: OPI PSRAM**, USB CDC On Boot: Enabled, Huge APP. It serves `http://fmm-cam.local/stream`; the Mac runs the recognition (`python -m fmm.gesture --source http://fmm-cam.local/stream`). User LED on = someone is watching the stream.

## Route (how the car moves)

Docked, the phone faces the user.

- **Leaving:** turn 45° on the spot → drive ~30 cm → turn another 45° → drive ~40 cm into the far wall corner, stop when the front ToF reads ~10 cm.
- **Returning:** the same legs backwards (reverse ~40 cm, turn back 45°, reverse ~30 cm, turn back 45°), so the phone faces the user again.
- Turns and distances are encoder counts (differential drive: a 45° spin turns each wheel by π·track/8). Distances are rough; measure them on the real desk.
- Always on the board: IR stops at any desk edge, ToF at obstacles, the switch when the phone is lifted.
- **Status:** firmware v4 drives only the straight legs (`TRAVEL_COUNTS`, `TRIM_RIGHT`); the two 45° turns are the next firmware change. Later (v2) the XIAO camera on the car finds the user's face and the Mac picks the corner farthest from them.
