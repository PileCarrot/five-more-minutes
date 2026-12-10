// Five More Minutes - camera node for the Seeed XIAO ESP32-S3 Sense
//
// Role: the robot's eye. It only captures and streams; recognition runs on the
// Mac (python -m fmm.gesture --source http://fmm-cam.local/stream), where
// MediaPipe has the compute. Planned uses: hand gestures to control the robot,
// and later finding the user and the desk corners, so the robot knows where to
// drive to and how far it can go.
//
//   http://fmm-cam.local/          status page
//   http://fmm-cam.local/capture   one JPEG
//   http://fmm-cam.local/stream    MJPEG stream (OpenCV can read it directly)
//
// Frames are never stored on the board. Stream only on a trusted network.
//
// Arduino IDE / arduino-cli settings:
//   Board: "XIAO_ESP32S3"   PSRAM: "OPI PSRAM"   USB CDC On Boot: Enabled
//   Partition: Huge APP (3MB No OTA/1MB SPIFFS)
// Wi-Fi: copy secrets.example.h to secrets.h (git-ignored), same format as the robot.
// Pin map: camera_pins.h of the esp32 core's CameraWebServer, CAMERA_MODEL_XIAO_ESP32S3.

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <ESPmDNS.h>
#include "esp_camera.h"
#include "esp_http_server.h"
#if __has_include("secrets.h")
#include "secrets.h"
#define HAVE_WIFI 1
#else
#define HAVE_WIFI 0
#endif

const char *FW_NAME = "fmm_cam_xiao_v1";
const char *MDNS_NAME = "fmm-cam";

// XIAO ESP32-S3 Sense (OV2640 / OV3660)
#define PWDN_GPIO_NUM  -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM  10
#define SIOD_GPIO_NUM  40
#define SIOC_GPIO_NUM  39
#define Y9_GPIO_NUM    48
#define Y8_GPIO_NUM    11
#define Y7_GPIO_NUM    12
#define Y6_GPIO_NUM    14
#define Y5_GPIO_NUM    16
#define Y4_GPIO_NUM    18
#define Y3_GPIO_NUM    17
#define Y2_GPIO_NUM    15
#define VSYNC_GPIO_NUM 38
#define HREF_GPIO_NUM  47
#define PCLK_GPIO_NUM  13
const int PIN_LED = 21;  // user LED, active LOW

WiFiMulti wifiMulti;
httpd_handle_t server = nullptr;
volatile uint32_t framesServed = 0;
volatile int streamClients = 0;

#define BOUNDARY "fmmframe"
static const char *STREAM_TYPE = "multipart/x-mixed-replace;boundary=" BOUNDARY;
static const char *STREAM_SEP = "\r\n--" BOUNDARY "\r\n";
static const char *PART_HDR = "Content-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n";

bool cameraBegin() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM; c.pin_d1 = Y3_GPIO_NUM; c.pin_d2 = Y4_GPIO_NUM; c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM; c.pin_d5 = Y7_GPIO_NUM; c.pin_d6 = Y8_GPIO_NUM; c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM; c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM; c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size = FRAMESIZE_VGA;        // 640x480: enough for MediaPipe hands at desk distance
  c.jpeg_quality = 12;
  c.fb_count = psramFound() ? 2 : 1;
  c.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  c.grab_mode = CAMERA_GRAB_LATEST;    // always the newest frame: lower latency
  if (!psramFound()) c.frame_size = FRAMESIZE_QVGA;
  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("camera,state=error,code=0x%x\n", err);
    return false;
  }
  sensor_t *s = esp_camera_sensor_get();
  s->set_vflip(s, 0);  // upright with the XIAO Sense held lens-up (checked 10 Dec); set 1 if mounted flipped
  Serial.printf("camera,state=ok,psram=%d,pid=0x%x\n", psramFound() ? 1 : 0, s->id.PID);
  return true;
}

esp_err_t indexHandler(httpd_req_t *req) {
  char buf[512];
  snprintf(buf, sizeof(buf),
           "<!doctype html><meta name=viewport content='width=device-width'>"
           "<title>fmm-cam</title><body style='font-family:sans-serif;background:#000;color:#ccc'>"
           "<p>%s &middot; %s &middot; frames %lu &middot; viewers %d</p>"
           "<img src='/stream' style='width:100%%;max-width:640px'></body>",
           FW_NAME, WiFi.localIP().toString().c_str(), (unsigned long)framesServed, streamClients);
  httpd_resp_set_type(req, "text/html");
  return httpd_resp_send(req, buf, HTTPD_RESP_USE_STRLEN);
}

esp_err_t captureHandler(httpd_req_t *req) {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) { httpd_resp_send_500(req); return ESP_FAIL; }
  httpd_resp_set_type(req, "image/jpeg");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  esp_err_t r = httpd_resp_send(req, (const char *)fb->buf, fb->len);
  esp_camera_fb_return(fb);
  framesServed++;
  return r;
}

esp_err_t streamHandler(httpd_req_t *req) {
  if (httpd_resp_set_type(req, STREAM_TYPE) != ESP_OK) return ESP_FAIL;
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  streamClients++;
  digitalWrite(PIN_LED, LOW);  // LED on while someone is watching (privacy cue)
  char hdr[64];
  esp_err_t r = ESP_OK;
  while (r == ESP_OK) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) { r = ESP_FAIL; break; }
    size_t n = snprintf(hdr, sizeof(hdr), PART_HDR, (unsigned)fb->len);
    r = httpd_resp_send_chunk(req, STREAM_SEP, strlen(STREAM_SEP));
    if (r == ESP_OK) r = httpd_resp_send_chunk(req, hdr, n);
    if (r == ESP_OK) r = httpd_resp_send_chunk(req, (const char *)fb->buf, fb->len);
    esp_camera_fb_return(fb);
    framesServed++;
  }
  if (--streamClients <= 0) { streamClients = 0; digitalWrite(PIN_LED, HIGH); }
  return r;
}

void serverBegin() {
  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
  cfg.server_port = 80;
  if (httpd_start(&server, &cfg) != ESP_OK) { Serial.println("http,state=error"); return; }
  httpd_uri_t idx = {"/", HTTP_GET, indexHandler, nullptr};
  httpd_uri_t cap = {"/capture", HTTP_GET, captureHandler, nullptr};
  httpd_uri_t str = {"/stream", HTTP_GET, streamHandler, nullptr};
  httpd_register_uri_handler(server, &idx);
  httpd_register_uri_handler(server, &cap);
  httpd_register_uri_handler(server, &str);
  Serial.println("http,state=up,port=80");
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, HIGH);
  uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 2000) delay(10);
  Serial.printf("hello,fw=%s,board=xiao_esp32s3_sense\n", FW_NAME);
  if (!cameraBegin()) return;
#if HAVE_WIFI
  for (auto &n : WIFI_NETWORKS)
    if (n[0][0]) wifiMulti.addAP(n[0], n[1]);
  WiFi.setSleep(false);  // lower stream latency
  Serial.println("wifi,state=connecting");
  while (wifiMulti.run(10000) != WL_CONNECTED) Serial.println("wifi,state=retry");
  Serial.printf("wifi,state=up,ip=%s,rssi=%d\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
  if (MDNS.begin(MDNS_NAME)) MDNS.addService("http", "tcp", 80);
  serverBegin();
  Serial.printf("stream,url=http://%s.local/stream\n", MDNS_NAME);
#else
  Serial.println("wifi,state=no_secrets (copy secrets.example.h to secrets.h)");
#endif
}

void loop() {
#if HAVE_WIFI
  static uint32_t last = 0;
  if (millis() - last > 5000) {
    last = millis();
    if (WiFi.status() != WL_CONNECTED) wifiMulti.run(5000);
    Serial.printf("hb,t=%lu,frames=%lu,viewers=%d,rssi=%d\n", millis(),
                  (unsigned long)framesServed, streamClients, WiFi.RSSI());
  }
#endif
  delay(20);
}
