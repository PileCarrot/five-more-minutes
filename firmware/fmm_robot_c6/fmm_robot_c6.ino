// Five More Minutes - robot firmware v3 for DFRobot FireBeetle 2 ESP32-C6
//
// Drives two N20 motors through a DRV8833, counts encoder pulses, reads a
// VL53L3CX ToF sensor and Maker Reflect IR edge sensors. Every part is
// optional: with nothing connected the firmware behaves like v2 (timed
// motion, same protocol - docs/protocol.md; wiring - docs/wiring.md).
// ToF uses the stm32duino VL53L3CX driver vendored in ./src; without it the
// firmware still builds and reports tof=no_library.
//
// Arduino IDE settings:
//   Board: "DFRobot FireBeetle 2 ESP32-C6" (or "ESP32C6 Dev Module")
//   Tools > USB CDC On Boot: Enabled   (otherwise Serial does not reach USB)
//
// Phone detection tonight: press the BOOT button to toggle "phone on / off".
// Real detection: lever microswitch between PIN_PHONE_SWITCH and GND.
//
// Links: USB serial and Wi-Fi TCP carry the same line protocol at the same
// time. Wi-Fi joins whichever network in secrets.h is in range (dorm Wi-Fi,
// phone hotspot), announces itself as fmm-robot.local and listens on TCP 3333.
// Copy secrets.example.h to secrets.h and fill it in; secrets.h is git-ignored.
// Without secrets.h the firmware still builds and runs on USB only.

#include <Arduino.h>
#include <stdarg.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <ESPmDNS.h>
#include <Wire.h>
#include <Preferences.h>  // NVS: guard thresholds survive a reset
// The stm32duino VL53L3CX library is declared "stm32 only", so the IDE skips it
// for the ESP32. Its sources are vendored in ./src (BSD-3, see src/LICENSE_VL53L3CX.md):
//   cp ~/Documents/Arduino/libraries/STM32duino_VL53L3CX/src/* firmware/fmm_robot_c6/src/
// No fallback to <vl53lx_class.h>: arduino-cli would then also link the
// installed library and every VL53LX symbol would be defined twice.
#if __has_include("src/vl53lx_class.h")
#include "src/vl53lx_class.h"
#define HAVE_TOF 1
#else
#define HAVE_TOF 0
#endif
#if __has_include("secrets.h")
#include "secrets.h"
#define HAVE_WIFI 1
#else
#define HAVE_WIFI 0
#endif

// ---------------- pins ----------------
const int PIN_LED = 15;           // onboard LED (IO15 / D13)
const int PIN_BOOT_BUTTON = 9;    // BOOT button, LOW when pressed
const int PIN_PHONE_SWITCH = 7;   // microswitch to GND, INPUT_PULLUP; -1 = not fitted
const int PIN_BUZZER = 14;        // buzzer signal; -1 = not fitted
const int PIN_SDA = 19, PIN_SCL = 20;   // I2C: VL53L3CX
const int PIN_AIN1 = 21, PIN_AIN2 = 22; // DRV8833 channel A = left motor
const int PIN_BIN1 = 23, PIN_BIN2 = 18; // DRV8833 channel B = right motor
const int PIN_ENC_L = 1, PIN_ENC_R = 6; // encoder channel A of each motor
const int PIN_IR[] = {2, 3, 4, 5};      // Maker Reflect OUT: front L, front R, rear L, rear R
const int N_IR = 4;

// ---------------- behaviour ----------------
const bool BOOT_TOGGLES_PHONE = true;
const uint32_t SIM_TRAVEL_MS = 3000;  // travel time when no encoder target is set
// ---- motion tuning (calibrate on the real desk) ----
const bool MOTORS_ENABLED = true;     // false = timed motion only, outputs stay off
const int DRIVE_DUTY = 55;            // % PWM while travelling (100:1 N20)
const int TRIM_RIGHT = 0;             // % added to the right motor to drive straight
const long TRAVEL_COUNTS = 0;         // >0: arrive after this many encoder pulses (avg L/R)
const uint32_t TRAVEL_TIMEOUT_MS = 8000;
// IR edge guard (anti-fall): a front sensor past the threshold while moving forward,
// or a rear sensor while reversing, means "no table" -> stop. Defaults below; the
// live values are set over the link and kept in NVS:  set,edge=2500,edge_above=1
// (edge=-1 = off until calibrated; edge_above=0 if the reading DROPS over the edge).
const int IR_EDGE_THRESHOLD = -1;
const bool IR_EDGE_ABOVE = true;
// ToF obstacle guard (anti-collision): ToF on the front wall; nearer than this while
// moving forward -> stop.  set,obstacle=100  (0 = off). Ignored when the ToF is absent.
const int TOF_OBSTACLE_MM = 100;
const uint32_t SENSOR_PERIOD_MS = 200;
const uint32_t DEBOUNCE_MS = 30;
const uint32_t HEARTBEAT_MS = 1000;
const char *FW_NAME = "fmm_c6_v4";
const uint16_t TCP_PORT = 3333;
const char *MDNS_NAME = "fmm-robot";

// ---------------- types (declared before any function) ----------------
enum Motion { M_HOME, M_MOVING_AWAY, M_FAR, M_RETURNING, M_STOPPED };

struct Debounced {
  int pin;
  bool stable;
  bool lastRaw;
  uint32_t lastChange;
  void begin(int p) {
    pin = p;
    stable = false;
    lastRaw = false;
    lastChange = millis();
    if (pin < 0) return;
    pinMode(pin, INPUT_PULLUP);
    lastRaw = stable = (digitalRead(pin) == LOW);
  }
  // true when the debounced state changed
  bool update() {
    if (pin < 0) return false;
    bool raw = (digitalRead(pin) == LOW);
    uint32_t now = millis();
    if (raw != lastRaw) {
      lastRaw = raw;
      lastChange = now;
    }
    if (raw != stable && now - lastChange >= DEBOUNCE_MS) {
      stable = raw;
      return true;
    }
    return false;
  }
};

// Beep patterns: pairs of {frequency Hz (0 = silence), duration ms}
const uint16_t PAT_SHORT[][2] = { { 1000, 120 } };
const uint16_t PAT_SAD[][2] = { { 880, 110 }, { 0, 40 }, { 622, 240 } };  // "whimper"
const uint16_t PAT_HAPPY[][2] = { { 660, 90 }, { 0, 30 }, { 880, 90 }, { 0, 30 }, { 1175, 150 } };

// ---------------- state ----------------
Debounced phoneSwitch;
Debounced bootButton;
bool bootToggle = false;
bool simPhone = false;
bool phone = false;
Motion motion = M_HOME;
uint32_t motionSince = 0;
String rxBuf;
uint32_t lastHb = 0;
uint32_t hbCount = 0;

const uint16_t (*seq)[2] = nullptr;
int seqLen = 0;
int seqIdx = 0;
uint32_t noteEnd = 0;

// ---------------- motors / sensors state ----------------
volatile long encL = 0, encR = 0;
long encAtStart = 0;
uint32_t lastSensor = 0, lastReport = 0;
uint32_t manualUntil = 0;  // manual 'drive' command active until this time
int irRaw[4] = {0, 0, 0, 0};
bool tofOk = false;
int tofMm = -1, tofStatus = -1;
int edgeThreshold = IR_EDGE_THRESHOLD;  // live guard settings (NVS, see 'set')
bool edgeAbove = IR_EDGE_ABOVE;
int obstacleMm = TOF_OBSTACLE_MM;
int manualL = 0, manualR = 0;           // duties of the running manual 'drive'
Preferences prefs;
#if HAVE_TOF
VL53LX tof(&Wire, -1);  // XSHUT not connected (pulled up on the breakout)
#endif

void IRAM_ATTR isrEncL() { encL++; }
void IRAM_ATTR isrEncR() { encR++; }

// ---------------- links ----------------
WiFiMulti wifiMulti;
WiFiServer tcpServer(TCP_PORT);
WiFiClient tcpClient;
String tcpBuf;
bool mdnsStarted = false;
uint32_t lastWifiTry = 0;

// ---------------- prototypes ----------------
void emit(const char *fmt, ...);
const char *motionName(Motion m);
void setMotion(Motion m, const char *reason);
void emitMotion(const char *reason);
void motorsApply();
void driveLR(int left, int right);
void sensorsBegin();
void readSensors();
void reportSensors();
void updateMotion();
void updatePhone(const char *src);
void startSeq(const uint16_t (*s)[2], int n);
void updateSeq();
void sendHello();
void sendHeartbeat();
void handleCommand(String line);
void wifiBegin();
void wifiLoop();
String argValue(const String &args, const char *key);

// ---------------- helpers ----------------
// Every protocol line goes to USB serial and, if connected, the TCP client.
void emit(const char *fmt, ...) {
  char buf[256];
  va_list ap;
  va_start(ap, fmt);
  int n = vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  if (n <= 0) return;
  if (n >= (int)sizeof(buf)) n = sizeof(buf) - 1;
  Serial.write((const uint8_t *)buf, n);
  if (tcpClient && tcpClient.connected()) tcpClient.write((const uint8_t *)buf, n);
}

unsigned long ms() {
  return (unsigned long)millis();
}

const char *motionName(Motion m) {
  switch (m) {
    case M_HOME: return "home";
    case M_MOVING_AWAY: return "moving_away";
    case M_FAR: return "far";
    case M_RETURNING: return "returning";
    default: return "stopped";
  }
}

void emitMotion(const char *reason) {
  emit("motion,t=%lu,state=%s,reason=%s\n", ms(), motionName(motion), reason);
}

void motorOut(int in1, int in2, int duty) {
  // DRV8833: forward = PWM on IN1, IN2 low; reverse = IN1 low, PWM on IN2; 0 = coast
  if (!MOTORS_ENABLED) return;
  int d = constrain(abs(duty), 0, 100) * 1023 / 100;
  if (duty > 0) { ledcWrite(in1, d); ledcWrite(in2, 0); }
  else if (duty < 0) { ledcWrite(in1, 0); ledcWrite(in2, d); }
  else { ledcWrite(in1, 0); ledcWrite(in2, 0); }
}

void driveLR(int left, int right) {
  motorOut(PIN_AIN1, PIN_AIN2, left);
  motorOut(PIN_BIN1, PIN_BIN2, right);
}

void motorsApply() {
  int d = DRIVE_DUTY;
  if (motion == M_MOVING_AWAY) driveLR(d, d + TRIM_RIGHT);
  else if (motion == M_RETURNING) driveLR(-d, -(d + TRIM_RIGHT));
  else driveLR(0, 0);
  encAtStart = (encL + encR) / 2;
}

void setMotion(Motion m, const char *reason) {
  motion = m;
  motionSince = millis();
  motorsApply();
  emitMotion(reason);
}

// Direction of travel: +1 forward (front sensors matter), -1 reverse (rear), 0 still.
int travelDir() {
  if (motion == M_MOVING_AWAY) return 1;
  if (motion == M_RETURNING) return -1;
  if (manualUntil) {
    if (manualL > 0 || manualR > 0) return 1;  // forward or turning: watch the front
    if (manualL < 0 || manualR < 0) return -1;
  }
  return 0;
}

bool pastEdge(int raw) { return edgeAbove ? raw > edgeThreshold : raw < edgeThreshold; }

bool edgeAhead() {  // anti-fall
  if (edgeThreshold < 0) return false;
  int d = travelDir();
  if (d > 0) return pastEdge(irRaw[0]) || pastEdge(irRaw[1]);
  if (d < 0) return pastEdge(irRaw[2]) || pastEdge(irRaw[3]);
  return false;
}

bool obstacleAhead() {  // anti-collision: ToF looks forward only
  return tofOk && obstacleMm > 0 && travelDir() > 0 && tofMm > 0 && tofMm < obstacleMm;
}

// Called after every sensor read: stop locally, without waiting for the Mac.
void guardCheck() {
  const char *why = edgeAhead() ? "edge" : (obstacleAhead() ? "obstacle" : nullptr);
  if (!why) return;
  if (manualUntil) {
    manualUntil = 0; manualL = manualR = 0;
    driveLR(0, 0);
    emit("guard,t=%lu,reason=%s,ir=%d/%d/%d/%d,tof=%d\n", ms(), why,
         irRaw[0], irRaw[1], irRaw[2], irRaw[3], tofMm);
  } else if (motion == M_MOVING_AWAY || motion == M_RETURNING) {
    emit("guard,t=%lu,reason=%s,ir=%d/%d/%d/%d,tof=%d\n", ms(), why,
         irRaw[0], irRaw[1], irRaw[2], irRaw[3], tofMm);
    setMotion(M_STOPPED, why);
  }
}

void emitConfig() {
  emit("config,t=%lu,edge=%d,edge_above=%d,obstacle=%d\n", ms(), edgeThreshold, edgeAbove ? 1 : 0, obstacleMm);
}

void configLoad() {
  prefs.begin("fmm", false);
  edgeThreshold = prefs.getInt("edge", IR_EDGE_THRESHOLD);
  edgeAbove = prefs.getBool("edge_above", IR_EDGE_ABOVE);
  obstacleMm = prefs.getInt("obstacle", TOF_OBSTACLE_MM);
}

void updateMotion() {
  if (motion != M_MOVING_AWAY && motion != M_RETURNING) return;
  uint32_t el = millis() - motionSince;
  long travelled = (encL + encR) / 2 - encAtStart;
  if (TRAVEL_COUNTS > 0 ? travelled >= TRAVEL_COUNTS : el >= SIM_TRAVEL_MS) {
    setMotion(motion == M_MOVING_AWAY ? M_FAR : M_HOME, "arrived");
  } else if (el >= TRAVEL_TIMEOUT_MS) {
    setMotion(M_STOPPED, "timeout");
  }
}

void readSensors() {
  for (int i = 0; i < N_IR; i++) irRaw[i] = analogRead(PIN_IR[i]);
#if HAVE_TOF
  if (tofOk) {
    uint8_t ready = 0;
    if (tof.VL53LX_GetMeasurementDataReady(&ready) == 0 && ready) {
      VL53LX_MultiRangingData_t data;
      if (tof.VL53LX_GetMultiRangingData(&data) == 0) {
        tofMm = -1;
        tofStatus = data.NumberOfObjectsFound > 0 ? data.RangeData[0].RangeStatus : -1;
        for (int j = 0; j < data.NumberOfObjectsFound; j++) {  // nearest valid object
          if (data.RangeData[j].RangeStatus == 0 &&
              (tofMm < 0 || data.RangeData[j].RangeMilliMeter < tofMm)) {
            tofMm = data.RangeData[j].RangeMilliMeter;
            tofStatus = 0;
          }
        }
      }
      tof.VL53LX_ClearInterruptAndStartMeasurement();
    }
  }
#endif
}

void reportSensors() {
  emit("ir,t=%lu,fl=%d,fr=%d,rl=%d,rr=%d\n", ms(), irRaw[0], irRaw[1], irRaw[2], irRaw[3]);
  emit("enc,t=%lu,l=%ld,r=%ld\n", ms(), (long)encL, (long)encR);
  if (tofOk) emit("tof,t=%lu,mm=%d,status=%d\n", ms(), tofMm, tofStatus);
}

void sensorsBegin() {
  analogReadResolution(12);
  for (int i = 0; i < N_IR; i++) pinMode(PIN_IR[i], INPUT);
  pinMode(PIN_ENC_L, INPUT_PULLUP);
  pinMode(PIN_ENC_R, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_L), isrEncL, RISING);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_R), isrEncR, RISING);
  if (MOTORS_ENABLED) {
    const int pins[] = {PIN_AIN1, PIN_AIN2, PIN_BIN1, PIN_BIN2};
    for (int p : pins) ledcAttach(p, 20000, 10);  // 20 kHz PWM: inaudible
    driveLR(0, 0);
  }
  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setClock(400000);
#if HAVE_TOF
  Wire.beginTransmission(0x29);
  if (Wire.endTransmission() == 0) {  // only start the driver if the sensor answers
    tof.begin();
    tof.VL53LX_Off();
    tofOk = tof.InitSensor(0x12) == 0;
    if (tofOk) tof.VL53LX_StartMeasurement();
  }
#endif
  emit("sensors,t=%lu,tof=%s,motors=%d,edge_threshold=%d,obstacle=%d\n", ms(),
       HAVE_TOF ? (tofOk ? "ok" : "absent") : "no_library", MOTORS_ENABLED ? 1 : 0, edgeThreshold, obstacleMm);
}

void updatePhone(const char *src) {
  bool p = phoneSwitch.stable || bootToggle || simPhone;
  if (p == phone) return;
  phone = p;
  emit("phone,t=%lu,v=%d,src=%s\n", ms(), phone ? 1 : 0, src);
  // Safety is local: if the phone is lifted while driving, stop at once.
  if (!phone && (motion == M_MOVING_AWAY || motion == M_RETURNING)) {
    setMotion(M_STOPPED, "phone_removed");
  }
  if (!seq) digitalWrite(PIN_LED, phone ? HIGH : LOW);
}

void startSeq(const uint16_t (*s)[2], int n) {
  seq = s;
  seqLen = n;
  seqIdx = -1;
  noteEnd = 0;
}

void updateSeq() {
  if (!seq) return;
  uint32_t now = millis();
  if (seqIdx >= 0 && now < noteEnd) return;
  seqIdx++;
  if (seqIdx >= seqLen) {
    if (PIN_BUZZER >= 0) noTone(PIN_BUZZER);
    seq = nullptr;
    digitalWrite(PIN_LED, phone ? HIGH : LOW);
    return;
  }
  uint16_t f = seq[seqIdx][0];
  if (PIN_BUZZER >= 0) {
    if (f) tone(PIN_BUZZER, f);
    else noTone(PIN_BUZZER);
  }
  digitalWrite(PIN_LED, f ? HIGH : LOW);  // visible even without a buzzer
  noteEnd = now + seq[seqIdx][1];
}

void sendHello() {
  emit("hello,t=%lu,fw=%s,board=firebeetle2_c6,proto=1,ip=%s\n", ms(), FW_NAME,
       WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString().c_str() : "none");
}

void sendHeartbeat() {
  bool up = WiFi.status() == WL_CONNECTED;
  emit("hb,t=%lu,n=%lu,motion=%s,phone=%d,sw=%d,btn=%d,sim=%d,heap=%lu,wifi=%d,rssi=%d,link=%s\n",
       ms(), (unsigned long)hbCount, motionName(motion), phone ? 1 : 0,
       phoneSwitch.stable ? 1 : 0, bootToggle ? 1 : 0, simPhone ? 1 : 0,
       (unsigned long)ESP.getFreeHeap(), up ? 1 : 0, up ? (int)WiFi.RSSI() : 0,
       (tcpClient && tcpClient.connected()) ? "tcp" : "usb");
  hbCount++;
}

String argValue(const String &args, const char *key) {
  String k = String(key) + "=";
  int i = 0;
  while (i <= (int)args.length()) {
    int j = args.indexOf(',', i);
    if (j < 0) j = args.length();
    String part = args.substring(i, j);
    if (part.startsWith(k)) return part.substring(k.length());
    i = j + 1;
  }
  return "";
}

void ack(const String &cmd) {
  emit("ack,t=%lu,cmd=%s\n", ms(), cmd.c_str());
}

void nack(const String &cmd, const char *reason) {
  emit("nack,t=%lu,cmd=%s,reason=%s\n", ms(), cmd.c_str(), reason);
}

void handleCommand(String line) {
  line.trim();
  if (line.length() == 0) return;
  int c = line.indexOf(',');
  String cmd = c < 0 ? line : line.substring(0, c);
  String args = c < 0 ? "" : line.substring(c + 1);

  if (cmd == "ping") {
    emit("pong,t=%lu\n", ms());
  } else if (cmd == "status") {
    sendHello();
    sendHeartbeat();
  } else if (cmd == "go_away") {
    if (!phone) {
      nack(cmd, "no_phone");
    } else if (motion == M_FAR) {
      ack(cmd);
      emitMotion("already_far");
    } else if (motion == M_MOVING_AWAY) {
      ack(cmd);
    } else {
      ack(cmd);
      setMotion(M_MOVING_AWAY, "cmd");
    }
  } else if (cmd == "return") {
    if (motion == M_HOME) {
      ack(cmd);
      emitMotion("already_home");
    } else if (motion == M_RETURNING) {
      ack(cmd);
    } else {
      ack(cmd);
      setMotion(M_RETURNING, "cmd");
    }
  } else if (cmd == "stop") {
    ack(cmd);
    if (motion == M_MOVING_AWAY || motion == M_RETURNING) setMotion(M_STOPPED, "cmd");
  } else if (cmd == "beep") {
    String p = argValue(args, "pattern");
    if (p == "sad") startSeq(PAT_SAD, 3);
    else if (p == "happy") startSeq(PAT_HAPPY, 5);
    else startSeq(PAT_SHORT, 1);
    ack(cmd);
  } else if (cmd == "drive") {
    // bench test: drive,l=40,r=40,ms=1000  (duty -100..100; wheels off the ground!)
    int l = argValue(args, "l").toInt(), r = argValue(args, "r").toInt();
    int dur = argValue(args, "ms").toInt();
    if (dur <= 0) dur = 1000;
    if (motion == M_MOVING_AWAY || motion == M_RETURNING) {
      nack(cmd, "busy");
    } else {
      driveLR(l, r);
      manualL = l; manualR = r;
      manualUntil = millis() + (uint32_t)min(dur, 5000);
      ack(cmd);
    }
  } else if (cmd == "sensors") {
    reportSensors();
  } else if (cmd == "set") {
    // guard calibration, kept in NVS: set,edge=2500,edge_above=1,obstacle=100
    String v;
    if ((v = argValue(args, "edge")) != "") { edgeThreshold = v.toInt(); prefs.putInt("edge", edgeThreshold); }
    if ((v = argValue(args, "edge_above")) != "") { edgeAbove = v != "0"; prefs.putBool("edge_above", edgeAbove); }
    if ((v = argValue(args, "obstacle")) != "") { obstacleMm = v.toInt(); prefs.putInt("obstacle", obstacleMm); }
    ack(cmd);
    emitConfig();
  } else if (cmd == "config") {
    ack(cmd);
    emitConfig();
  } else if (cmd == "sim_phone") {
    simPhone = (argValue(args, "v") == "1");
    ack(cmd);
    updatePhone("sim");
  } else {
    nack(cmd, "unknown");
  }
}

// ---------------- Wi-Fi ----------------
void wifiBegin() {
#if HAVE_WIFI
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(MDNS_NAME);
  for (size_t i = 0; i < sizeof(WIFI_NETWORKS) / sizeof(WIFI_NETWORKS[0]); i++) {
    if (WIFI_NETWORKS[i][0][0]) wifiMulti.addAP(WIFI_NETWORKS[i][0], WIFI_NETWORKS[i][1]);
  }
#endif
}

void wifiLoop() {
#if HAVE_WIFI
  if (WiFi.status() != WL_CONNECTED) {
    mdnsStarted = false;
    if (millis() - lastWifiTry > 5000) {
      lastWifiTry = millis();
      wifiMulti.run(2000);  // tries the known networks; returns quickly if none
      if (WiFi.status() == WL_CONNECTED) {
        emit("wifi,t=%lu,state=up,ssid=%s,ip=%s,rssi=%d\n", ms(), WiFi.SSID().c_str(),
             WiFi.localIP().toString().c_str(), (int)WiFi.RSSI());
      }
    }
    return;
  }
  if (!mdnsStarted) {
    tcpServer.begin();
    tcpServer.setNoDelay(true);
    if (MDNS.begin(MDNS_NAME)) MDNS.addService("fmm", "tcp", TCP_PORT);
    mdnsStarted = true;
  }
  WiFiClient incoming = tcpServer.accept();
  if (incoming) {
    if (tcpClient) tcpClient.stop();  // one controller at a time: newest wins
    tcpClient = incoming;
    tcpClient.setNoDelay(true);
    tcpBuf = "";
    sendHello();
    sendHeartbeat();
  }
  while (tcpClient && tcpClient.connected() && tcpClient.available()) {
    char ch = (char)tcpClient.read();
    if (ch == '\n') {
      handleCommand(tcpBuf);
      tcpBuf = "";
    } else if (ch != '\r' && tcpBuf.length() < 200) {
      tcpBuf += ch;
    }
  }
#endif
}

// ---------------- main ----------------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);
  phoneSwitch.begin(PIN_PHONE_SWITCH);
  bootButton.begin(PIN_BOOT_BUTTON);
  uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 2000) delay(10);
  phone = phoneSwitch.stable || bootToggle || simPhone;
  configLoad();
  wifiBegin();
  sendHello();
  sensorsBegin();
  emitConfig();
}

void loop() {
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n') {
      handleCommand(rxBuf);
      rxBuf = "";
    } else if (ch != '\r' && rxBuf.length() < 200) {
      rxBuf += ch;
    }
  }
  wifiLoop();
  if (phoneSwitch.update()) updatePhone("switch");
  if (BOOT_TOGGLES_PHONE && bootButton.update() && bootButton.stable) {
    bootToggle = !bootToggle;
    updatePhone("button");
  }
  if (manualUntil && (int32_t)(millis() - manualUntil) >= 0) {
    manualUntil = 0;
    manualL = manualR = 0;
    motorsApply();  // back to what the motion state says (normally: stopped)
  }
  if (millis() - lastSensor >= SENSOR_PERIOD_MS) {
    lastSensor = millis();
    readSensors();
    guardCheck();
    bool moving = motion == M_MOVING_AWAY || motion == M_RETURNING || manualUntil;
    if (moving || millis() - lastReport >= 1000) {  // 5 Hz while moving, 1 Hz idle
      lastReport = millis();
      reportSensors();
    }
  }
  updateMotion();
  updateSeq();
  if (millis() - lastHb >= HEARTBEAT_MS) {
    lastHb = millis();
    sendHeartbeat();
  }
}
