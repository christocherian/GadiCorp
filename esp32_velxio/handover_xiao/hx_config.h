/* hx_config.h - the only file you normally edit for the Velxio XIAO ESP32-S3 Sense target. */
#ifndef HX_CONFIG_H
#define HX_CONFIG_H

/* ---- 1. MQTT topic prefix: REQUIRED. Use the SAME value as the bridge's --topic-prefix.
 * Make one with:  python bridge/serial_bridge.py --new-topic-prefix   (16 random hex chars).
 * The public broker is readable by anyone who knows the prefix: demo data only, never a name. */
#define HX_TOPIC_PREFIX "CHANGE_ME"

/* ---- 2. Network. Velxio's built-in open access point is "Velxio-GUEST" (NAT to the internet;
 * no inbound, no localhost/LAN). The broker must be on the public internet. */
#define HX_WIFI_SSID "Velxio-GUEST"
#define HX_MQTT_HOST "broker.hivemq.com"
#define HX_MQTT_PORT 1883

/* ---- 3. Sound Key room key. 0 = the PUBLIC TEST KEY (sha256 of a public string). Demo only: anyone
 * can derive it. The backend uses it only when started with SOUNDKEY_DEV=1 and SOUNDKEY_ROOM_KEY_HEX
 * unset; without SOUNDKEY_DEV=1 its chime.wav answers 503 (no key configured).
 * 1 = include sk_room_key.h made by  python soundkey/gen_key_header.py --out <sketch>/sk_room_key.h
 * (never commit it; pasting it into Velxio uploads it to Velxio's servers, so use a key made only
 * for this Velxio demo room). */
#define HX_USE_ROOM_KEY_HEADER 0

/* ---- 4. Pins (XIAO ESP32-S3 Sense; D-label = GPIO). Camera + PDM mic are on the Sense board:
 * mic CLK GPIO42, DATA GPIO41 (fixed). Wire these on the Velxio canvas: */
#define HX_PIN_TFT_CS 2    /* D1 */
#define HX_PIN_TFT_RST 3   /* D2 */
#define HX_PIN_TFT_DC 4    /* D3 */
#define HX_PIN_SCK 7       /* D8 */
#define HX_PIN_MISO 8      /* D9 (optional) */
#define HX_PIN_MOSI 9      /* D10 */
#define HX_PIN_BTN1 5      /* D4 -> pushbutton -> GND ("still here") */
#define HX_PIN_BTN2 6      /* D5 -> pushbutton -> GND ("desk checked" / status; hold 3 s = recalibrate) */
#define HX_PIN_LED 43      /* D6 -> 220 ohm -> LED -> GND */
#define HX_PIN_POT -1      /* optional dial: 1 (= D0/A0) with a potentiometer wiper; -1 = none */
#define HX_PIN_MIC_CLK 42
#define HX_PIN_MIC_DATA 41

/* ---- 5. Camera. 0 = auto (QQVGA grayscale first; switch to JPEG QVGA decoded at 1/2 scale if
 * grayscale fails or delivers no/wrong frames), 1 = grayscale only, 2 = JPEG only. */
#define HX_CAM_MODE 0
#define HX_CAM_PERIOD_MS 200       /* ~5 frames/s are plenty: absence needs >= 5 frames over >= 3 s */
#define HX_CAM_SWITCH_MS 15000     /* auto mode: no frame for this long -> try the other format */

/* ---- 6. Optional TFLite Micro person detection instead of the heuristic (UNVERIFIED, see
 * README: needs a registry TFLite library + the person_detect model data file). */
#define HX_USE_TFLM 0

/* ---- 7. Serial monitor verbosity: 1 = every frame, 0 = events/acks/diagnostics only. */
#define HX_SERIAL_ALL_FRAMES 0

#endif /* HX_CONFIG_H */
