/* handover_xiao.ino - HANDOVER door host on a Seeed XIAO ESP32-S3 Sense in the Velxio simulator.
 *
 * The SAME board role as the PSOC Edge E84 firmware: the shared v1.2 policy core (ho_core.c, copied
 * from firmware/), the Sound Key decoder + HMAC verify (soundkey/c), CONTRACTS NDJSON frames.
 * Differences, stated honestly:
 *   - presence = a change-detection HEURISTIC against an empty-room reference (hx_vision.c), NOT
 *     an NPU; every diagnostics line says "algorithm":"heuristic";
 *   - transport = MQTT over Velxio's Wi-Fi (<prefix>/up, <prefix>/down on a public broker) to
 *     bridge/serial_bridge.py --mqtt, instead of the KitProg3 UART;
 *   - no speaker: the clip's words are shown on the door card;
 *   - 320x240 ILI9341 door card (colour + pattern + DE/EN word), simplified from the 4.3" design.
 *
 * Tasks: loop() (core 1) owns ALL policy calls, MQTT and the display. camTask (core 0) grabs and
 * converts frames into a triple buffer. micTask (core 0) reads PDM PCM and runs the Sound Key
 * decoder; decoded frames go through a FreeRTOS queue to loop().
 *
 * Libraries (Velxio "Libraries" button / arduino-cli lib install): PubSubClient, Adafruit ILI9341,
 * Adafruit GFX Library, Adafruit BusIO. esp32-camera + ESP_I2S come with the ESP32 core.
 */
#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include "esp_camera.h"
#include "img_converters.h"
#include "esp_timer.h"
#if ESP_ARDUINO_VERSION_MAJOR >= 3
#include <ESP_I2S.h>
#else
#include <I2S.h>
#endif

#include "hx_config.h"
#include "hx_app.h"
#include "hx_audio.h"
#include "hx_card.h"
#include "hx_vision.h"
#if HX_USE_ROOM_KEY_HEADER
#include "sk_room_key.h"
#endif
#if HX_USE_TFLM
extern "C" int hx_tflm_person_score(const uint8_t *gray160x120); /* hx_tflm_person.cpp (unverified) */
#endif

/* ------------------------------------------------------------------ types (before any function) */
struct KeyEvent {
  uint32_t payload;
  int8_t pad;
  uint8_t has;
};

struct RxLine {
  uint16_t len;
  char text[HO_LINE_MAX + 2];
};

/* ------------------------------------------------------------------ globals */
static hx_app app;
static bool appStarted = false;

static WiFiClient net;
static PubSubClient mqtt(net);
static char topicUp[64], topicDown[64], clientId[48];
static bool prefixOk = false;
static uint32_t lastMqttTry = 0, droppedOffline = 0;

#define RXQ 6
static RxLine rxq[RXQ];
static volatile uint8_t rxHead = 0, rxTail = 0;

static Adafruit_ILI9341 tft(HX_PIN_TFT_CS, HX_PIN_TFT_DC, HX_PIN_TFT_RST);
static hx_ops opsA, opsB;
static hx_ops *opsNow = &opsA, *opsPrev = &opsB;
static bool havePrevOps = false;
static int prevColor = -1;
static const char *prevState = "";
static uint32_t lastDraw = 0;

/* camera: triple buffer of 160x120 luma */
#define CAM_W 160
#define CAM_H 120
static uint8_t camBuf[3][CAM_W * CAM_H];
static uint8_t *jpgRgb = nullptr;            /* 160x120 RGB565 when decoding JPEG */
static volatile int camReady = -1;           /* index of the newest complete frame, -1 none */
static int camWrite = 0, camRead = 1;
static volatile int64_t camFrameMs = 0;
static volatile int32_t camInferMs = 0;
static volatile uint32_t camFrames = 0;
static volatile int camMode = 0;             /* 1 grayscale, 2 jpeg, 0 not running */
static portMUX_TYPE camMux = portMUX_INITIALIZER_UNLOCKED;
static volatile int rgbBigEndian = -1;

/* mic */
#if ESP_ARDUINO_VERSION_MAJOR >= 3
static I2SClass i2s;
#endif
static hx_audio audio;
static QueueHandle_t keyQueue;
static volatile int32_t micDbfs10 = -999;
static volatile bool micOk = false;

/* buttons */
static bool btnState[3] = {false, false, false};
static uint32_t btnChange[3] = {0, 0, 0};
static int lastPotMin = -1;

static const char *setupNotice = nullptr;

/* ------------------------------------------------------------------ time */
static int64_t nowMs() { return esp_timer_get_time() / 1000; }

/* ------------------------------------------------------------------ transport (core output) */
static void emitLine(void *ctx, const char *line) {
  (void)ctx;
  bool isFrame = line[0] == '{';
  if (mqtt.connected()) {
    if (!mqtt.publish(topicUp, line, false)) droppedOffline++;
  } else {
    droppedOffline++; /* the bridge tells a same-startup reconnect from seq; heartbeats resume */
  }
  if (HX_SERIAL_ALL_FRAMES || !isFrame || strstr(line, "\"kind\":\"state\"") == nullptr) Serial.println(line);
}

static void onMqtt(char *topic, byte *payload, unsigned int length) {
  (void)topic;
  /* copy now; processed in loop() after mqtt.loop() returns (PubSubClient reuses its buffer) */
  unsigned int start = 0;
  while (start < length) {
    unsigned int end = start;
    while (end < length && payload[end] != '\n') end++;
    unsigned int n = end - start;
    if (n > 0) {
      uint8_t next = (uint8_t)((rxHead + 1) % RXQ);
      if (next == rxTail) {
        Serial.println("# rx queue full: line dropped");
      } else if (n > HO_LINE_MAX) {
        Serial.println("# rx dropped: line > 768 bytes");
      } else {
        memcpy(rxq[rxHead].text, payload + start, n);
        rxq[rxHead].text[n] = 0;
        rxq[rxHead].len = (uint16_t)n;
        rxHead = next;
      }
    }
    start = end + 1;
  }
}

static void mqttService() {
  if (!prefixOk) return;
  if (WiFi.status() != WL_CONNECTED) return;
  if (!mqtt.connected()) {
    uint32_t t = millis();
    if (t - lastMqttTry < 3000 && lastMqttTry != 0) return;
    lastMqttTry = t;
    Serial.printf("# mqtt: connecting to %s:%d as %s\n", HX_MQTT_HOST, HX_MQTT_PORT, clientId);
    if (mqtt.connect(clientId)) {
      /* subscribe to <prefix>/down BEFORE the first evt boot (bridge README section C) */
      bool sub = mqtt.subscribe(topicDown, 1);
      Serial.printf("# mqtt: connected, subscribe %s %s\n", topicDown, sub ? "ok" : "FAILED");
      if (!sub) {
        mqtt.disconnect(); /* never publish evt boot without the down subscription; retry */
        return;
      }
      if (!appStarted) {
        const uint8_t *key = nullptr;
        size_t keylen = 0;
#if HX_USE_ROOM_KEY_HEADER
        key = SK_ROOM_KEY;
        keylen = SK_ROOM_KEY_LEN;
#endif
        hx_app_init(&app, nowMs(), key, keylen, emitLine, nullptr);
        appStarted = true;
        char b[200];
        snprintf(b, sizeof b, "# %s | XIAO ESP32-S3 Sense (Velxio) | presence=heuristic (no NPU) | key=%s | up=%s down=%s",
                 HX_BUILD_ID, keylen ? "configured" : "public_test_key", topicUp, topicDown);
        emitLine(nullptr, b);
      }
    } else {
      Serial.printf("# mqtt: connect failed, state %d (retry in 3 s)\n", mqtt.state());
    }
  }
  mqtt.loop();
}

/* ------------------------------------------------------------------ camera */
static bool camInit(int mode) {
  camera_config_t cfg = {};
  cfg.ledc_channel = LEDC_CHANNEL_0;
  cfg.ledc_timer = LEDC_TIMER_0;
  /* XIAO ESP32-S3 Sense camera pins (Seeed camera_pins.h, CAMERA_MODEL_XIAO_ESP32S3) */
  cfg.pin_d0 = 15; cfg.pin_d1 = 17; cfg.pin_d2 = 18; cfg.pin_d3 = 16;
  cfg.pin_d4 = 14; cfg.pin_d5 = 12; cfg.pin_d6 = 11; cfg.pin_d7 = 48;
  cfg.pin_xclk = 10; cfg.pin_pclk = 13; cfg.pin_vsync = 38; cfg.pin_href = 47;
  cfg.pin_sccb_sda = 40; cfg.pin_sccb_scl = 39;
  cfg.pin_pwdn = -1; cfg.pin_reset = -1;
  cfg.xclk_freq_hz = 20000000;
  cfg.fb_count = 1;
  cfg.fb_location = CAMERA_FB_IN_DRAM;
  if (mode == 1) {
    cfg.pixel_format = PIXFORMAT_GRAYSCALE;
    cfg.frame_size = FRAMESIZE_QQVGA;      /* 160x120 */
  } else {
    cfg.pixel_format = PIXFORMAT_JPEG;
    cfg.frame_size = FRAMESIZE_QVGA;       /* 320x240, decoded at 1/2 scale -> 160x120 */
    cfg.jpeg_quality = 12;
  }
  esp_err_t err = esp_camera_init(&cfg);
  Serial.printf("# camera: init %s -> %s (0x%x)\n", mode == 1 ? "GRAYSCALE QQVGA" : "JPEG QVGA",
                err == ESP_OK ? "ok" : "FAILED", (unsigned)err);
  if (err == ESP_OK) camMode = mode;
  return err == ESP_OK;
}

static void camSwitch() {
  int next = camMode == 1 ? 2 : 1;
  esp_camera_deinit();
  camMode = 0;
  if (!camInit(next)) camInit(next == 1 ? 2 : 1);
}

/* convert one frame buffer into camBuf[camWrite] (160x120 luma); false if unusable */
template <typename R, typename A, typename B, typename C, typename S>
static S hxJpgScale(R (*)(A, B, C, S), int idx) { return static_cast<S>(idx); }

static bool camConvert(camera_fb_t *fb) {
  uint8_t *dst = camBuf[camWrite];
  if (fb->format == PIXFORMAT_GRAYSCALE) {
    if (fb->width < CAM_W || fb->height < CAM_H || fb->len < (size_t)fb->width * fb->height) return false;
    if (fb->width == CAM_W && fb->height == CAM_H) {
      memcpy(dst, fb->buf, CAM_W * CAM_H);
    } else { /* nearest-neighbour down to 160x120 */
      for (int y = 0; y < CAM_H; y++)
        for (int x = 0; x < CAM_W; x++)
          dst[y * CAM_W + x] = fb->buf[(y * fb->height / CAM_H) * fb->width + x * fb->width / CAM_W];
    }
    return true;
  }
  if (fb->format == PIXFORMAT_JPEG) {
    if (!jpgRgb) jpgRgb = (uint8_t *)malloc(CAM_W * CAM_H * 2);
    if (!jpgRgb) return false;
    /* Scale index 0 = 1:1, 1 = 1:2, 2 = 1:4. The enum's name differs between esp32-camera versions
     * (jpg_scale_t / esp_jpeg_image_scale_t), so the type is taken from jpg2rgb565's own signature. */
    int scIdx = fb->width >= 640 ? 2 : fb->width >= 320 ? 1 : 0;
    int ow = fb->width >> scIdx;
    int oh = fb->height >> scIdx;
    if (ow != CAM_W || oh != CAM_H) return false;
    if (!jpg2rgb565(fb->buf, fb->len, jpgRgb, hxJpgScale(jpg2rgb565, scIdx))) return false;
    if (rgbBigEndian < 0) rgbBigEndian = hx_rgb565_guess_big_endian(jpgRgb, CAM_W, CAM_H);
    hx_rgb565_to_gray(jpgRgb, CAM_W, CAM_H, rgbBigEndian, dst);
    return true;
  }
  return false;
}

static void camTask(void *arg) {
  (void)arg;
  uint32_t lastFrame = millis(), badFrames = 0;
  for (;;) {
    if (camMode == 0) { vTaskDelay(pdMS_TO_TICKS(500)); continue; }
    uint32_t t0 = millis();
    camera_fb_t *fb = esp_camera_fb_get();
    if (fb) {
      bool ok = camConvert(fb);
      int fmt = (int)fb->format;
      unsigned fw = fb->width, fh = fb->height;
      esp_camera_fb_return(fb);
      if (ok) {
        /* triple buffer: publish the filled buffer, take the stale ready one (or the free one) */
        portENTER_CRITICAL(&camMux);
        int done = camWrite, old = camReady;
        camReady = done;
        camWrite = old >= 0 ? old : 3 - done - camRead;
        camFrameMs = nowMs();
        camInferMs = (int32_t)(millis() - t0);
        camFrames = camFrames + 1;
        portEXIT_CRITICAL(&camMux);
        lastFrame = millis();
        badFrames = 0;
      } else if (++badFrames >= 5 && HX_CAM_MODE == 0) {
        Serial.printf("# camera: 5 unusable frames (format %d, %ux%u) -> switching format\n", fmt, fw, fh);
        camSwitch();
        badFrames = 0;
      }
    } else if (HX_CAM_MODE == 0 && millis() - lastFrame > HX_CAM_SWITCH_MS) {
      Serial.println("# camera: no frames (Velxio: click 'Camera' in the canvas toolbar) -> trying the other format");
      camSwitch();
      lastFrame = millis();
    }
    uint32_t spent = millis() - t0;
    vTaskDelay(pdMS_TO_TICKS(spent < HX_CAM_PERIOD_MS ? HX_CAM_PERIOD_MS - spent : 10));
  }
}

/* take the newest frame if there is one; returns the buffer or nullptr */
static const uint8_t *camTake(int64_t *t, int32_t *infer) {
  const uint8_t *p = nullptr;
  portENTER_CRITICAL(&camMux);
  if (camReady >= 0) {
    int r = camReady;
    camReady = -1;
    camRead = r;
    *t = camFrameMs;
    *infer = camInferMs;
    p = camBuf[r];
  }
  portEXIT_CRITICAL(&camMux);
  return p;
}

/* ------------------------------------------------------------------ microphone (PDM) */
static void onKey(void *user, bool has, uint32_t payload, int pad) {
  (void)user;
  KeyEvent ev;
  ev.payload = payload;
  ev.pad = (int8_t)pad;
  ev.has = has ? 1 : 0;
  xQueueSend(keyQueue, &ev, 0);
}

static bool micInit() {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  i2s.setPinsPdmRx(HX_PIN_MIC_CLK, HX_PIN_MIC_DATA);
  bool ok = i2s.begin(I2S_MODE_PDM_RX, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO);
#else
  I2S.setAllPins(-1, HX_PIN_MIC_CLK, HX_PIN_MIC_DATA, -1, -1);
  bool ok = I2S.begin(PDM_MONO_MODE, 16000, 16);
#endif
  Serial.printf("# mic: PDM RX CLK=%d DATA=%d 16 kHz mono -> %s\n", HX_PIN_MIC_CLK, HX_PIN_MIC_DATA, ok ? "ok" : "FAILED");
  return ok;
}

static void micTask(void *arg) {
  (void)arg;
  static int16_t buf[320]; /* 20 ms */
  for (;;) {
    if (!micOk) { vTaskDelay(pdMS_TO_TICKS(1000)); continue; }
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    size_t got = i2s.readBytes((char *)buf, sizeof buf);
#else
    int r = I2S.read(buf, sizeof buf);
    size_t got = r > 0 ? (size_t)r : 0;
#endif
    if (got >= 2) {
      hx_audio_feed(&audio, buf, got / 2);
      micDbfs10 = hx_audio_peak_dbfs10(&audio);
    } else {
      vTaskDelay(pdMS_TO_TICKS(5));
    }
  }
}

/* ------------------------------------------------------------------ display */
static bool overlaps(const hx_op &a, int x, int y, int w, int h) {
  return a.x < x + w && x < a.x + a.w && a.y < y + h && y < a.y + a.h;
}

static void drawOp(const hx_op &o) {
  if (o.kind == HX_OP_RECT) {
    tft.fillRect(o.x, o.y, o.w, o.h, o.fg);
  } else if (o.kind == HX_OP_TEXT) {
    tft.setTextSize(o.size);
    tft.setTextColor(o.fg, o.bg);
    tft.setCursor(o.x, o.y);
    tft.print(o.text);
  }
}

/* repaint one dirty rectangle: its local background, then every later op that touches it */
static void repaint(const hx_ops *ops, int x, int y, int w, int h) {
  int bg = -1;
  for (unsigned i = 0; i < ops->n; i++) {
    const hx_op &o = ops->op[i];
    if (o.kind == HX_OP_RECT && o.x <= x && o.y <= y && o.x + o.w >= x + w && o.y + o.h >= y + h) bg = (int)i;
  }
  tft.fillRect(x, y, w, h, bg >= 0 ? ops->op[bg].fg : 0);
  for (unsigned i = bg >= 0 ? (unsigned)bg + 1 : 0; i < ops->n; i++)
    if (overlaps(ops->op[i], x, y, w, h)) drawOp(ops->op[i]);
}

static void renderCard(bool linkUp) {
  hx_view v;
  if (appStarted) {
    hx_app_view(&app, &v, linkUp, setupNotice);
  } else {
    memset(&v, 0, sizeof v);
    v.state = "CHECKING";
    v.color = 4;
    v.link_up = linkUp;
    v.policy_time = "--:--";
    v.clock_scale = 1;
    v.source_badge = "CAM HEUR";
    v.source_live = true;
    v.now_ms = (uint32_t)millis();
    v.notice = setupNotice;
  }
  hx_card_layout(&v, opsNow);
  bool full = !havePrevOps || v.color != prevColor || strcmp(v.state ? v.state : "", prevState) != 0 ||
              opsNow->n != opsPrev->n;
  if (full) {
    for (unsigned i = 0; i < opsNow->n; i++) drawOp(opsNow->op[i]);
  } else {
    for (unsigned i = 0; i < opsNow->n; i++) {
      const hx_op &a = opsNow->op[i], &b = opsPrev->op[i];
      if (memcmp(&a, &b, sizeof a) == 0) continue;
      /* clear what the old op covered (if it was bigger), then the new one */
      if (b.w != a.w || b.h != a.h || b.x != a.x || b.y != a.y) repaint(opsNow, b.x, b.y, b.w, b.h);
      repaint(opsNow, a.x, a.y, a.w, a.h);
    }
  }
  prevColor = v.color;
  prevState = v.state ? v.state : "";
  havePrevOps = true;
  hx_ops *t = opsPrev; opsPrev = opsNow; opsNow = t;
}

/* ------------------------------------------------------------------ LED + buttons + dial */
static void ledService() {
  int color = appStarted ? (int)ho_color_now(&app.core) : 4;
  uint32_t t = millis();
  bool on;
  switch (color) {
    case 0: on = false; break;                         /* green: off */
    case 1: case 2: on = true; break;                  /* yellow / red: on */
    case 3: on = (t / 1000) % 2 == 0; break;           /* purple: 0.5 Hz */
    case 5: on = (t / 500) % 2 == 0; break;            /* amber: 1 Hz */
    case 6: on = (t / 200) % 2 == 0; break;            /* coral: 2.5 Hz */
    default: on = (t % 2000) < 100; break;             /* grey: short flash */
  }
  digitalWrite(HX_PIN_LED, on ? HIGH : LOW);
}

static void buttonService() {
  static const int pins[3] = {-1, HX_PIN_BTN1, HX_PIN_BTN2};
  uint32_t t = millis();
  for (int b = 1; b <= 2; b++) {
    bool down = digitalRead(pins[b]) == LOW;
    if (down != btnState[b] && t - btnChange[b] > 30) {
      btnState[b] = down;
      btnChange[b] = t;
      if (appStarted) hx_app_button(&app, b, down);
    }
  }
  if (HX_PIN_POT >= 0 && appStarted) {
    static uint32_t lastPot = 0;
    if (t - lastPot > 200) {
      lastPot = t;
      int mv = analogRead(HX_PIN_POT); /* 0..4095 -> 10..30 min */
      int minutes = 10 + (mv * 20 + 2047) / 4095;
      if (lastPotMin < 0 || abs(minutes - lastPotMin) >= 3) {
        lastPotMin = minutes;
        hx_app_pot(&app, (double)minutes);
      }
    }
  }
}

/* ------------------------------------------------------------------ setup / loop */
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.printf("# %s booting (XIAO ESP32-S3 Sense, Velxio)\n", HX_BUILD_ID);

  pinMode(HX_PIN_BTN1, INPUT_PULLUP);
  pinMode(HX_PIN_BTN2, INPUT_PULLUP);
  pinMode(HX_PIN_LED, OUTPUT);
  digitalWrite(HX_PIN_LED, LOW);

  SPI.begin(HX_PIN_SCK, HX_PIN_MISO, HX_PIN_MOSI, HX_PIN_TFT_CS);
  tft.begin();
  tft.setRotation(1); /* landscape 320x240 */
  tft.fillScreen(ILI9341_BLACK);

  prefixOk = strcmp(HX_TOPIC_PREFIX, "CHANGE_ME") != 0 && strlen(HX_TOPIC_PREFIX) > 0 &&
             strlen(HX_TOPIC_PREFIX) < 40;
  snprintf(topicUp, sizeof topicUp, "%s/up", HX_TOPIC_PREFIX);
  snprintf(topicDown, sizeof topicDown, "%s/down", HX_TOPIC_PREFIX);
  snprintf(clientId, sizeof clientId, "hx-%s", HX_TOPIC_PREFIX); /* never br-/pr- (the bridge's) */
  if (!prefixOk) {
    setupNotice = "Set HX_TOPIC_PREFIX in hx_config.h (= bridge --topic-prefix)";
    Serial.println("# SETUP: set HX_TOPIC_PREFIX in hx_config.h to the bridge's --topic-prefix");
  }
  renderCard(false);

  keyQueue = xQueueCreate(8, sizeof(KeyEvent));
  if (hx_audio_init(&audio, onKey, nullptr) == 0) micOk = micInit();
  xTaskCreatePinnedToCore(micTask, "mic", 6144, nullptr, 3, nullptr, 0);

  bool camOk = HX_CAM_MODE == 2 ? camInit(2) : camInit(1);
  if (!camOk && HX_CAM_MODE == 0) camOk = camInit(2);
  if (!camOk) Serial.println("# camera: not available -> presence stays 'unknown' (never shown free)");
  xTaskCreatePinnedToCore(camTask, "cam", 8192, nullptr, 2, nullptr, 0);

  mqtt.setServer(HX_MQTT_HOST, HX_MQTT_PORT);
  mqtt.setBufferSize(1024);
  mqtt.setKeepAlive(30);
  mqtt.setSocketTimeout(5);
  mqtt.setCallback(onMqtt);

  WiFi.mode(WIFI_STA);
  WiFi.begin(HX_WIFI_SSID);
  Serial.printf("# wifi: joining %s\n", HX_WIFI_SSID);
}

void loop() {
  static bool wifiWasUp = false;
  int64_t now = nowMs();
  bool wifiUp = WiFi.status() == WL_CONNECTED;
  if (wifiUp != wifiWasUp) {
    wifiWasUp = wifiUp;
    if (wifiUp) Serial.printf("# wifi: connected, IP %s\n", WiFi.localIP().toString().c_str());
    else Serial.println("# wifi: disconnected");
  }
  if (prefixOk) setupNotice = wifiUp ? (mqtt.connected() || appStarted ? nullptr : "Connecting to the MQTT broker ...")
                                     : "Joining Wi-Fi Velxio-GUEST ...";

  mqttService();

  if (appStarted) {
    hx_app_tick(&app, now);
    /* host lines, in arrival order */
    while (rxTail != rxHead) {
      hx_app_line(&app, rxq[rxTail].text, rxq[rxTail].len);
      rxTail = (uint8_t)((rxTail + 1) % RXQ);
    }
    /* the newest camera frame */
    int64_t ft;
    int32_t infer;
    const uint8_t *frame = camTake(&ft, &infer);
    if (frame) {
#if HX_USE_TFLM
      hx_app_set_person_score(&app, hx_tflm_person_score(frame));
#endif
      hx_app_frame(&app, frame, CAM_W, CAM_H, CAM_W, ft, infer);
    }
    /* decoded Sound Key frames */
    KeyEvent ev;
    while (xQueueReceive(keyQueue, &ev, 0) == pdTRUE) hx_app_key(&app, ev.has != 0, ev.payload, ev.pad);
    app.mic_dbfs10 = micDbfs10;
  }
  buttonService();
  ledService();
  if (millis() - lastDraw >= 200) {
    lastDraw = millis();
    renderCard(mqtt.connected());
  }
  delay(5);
}
