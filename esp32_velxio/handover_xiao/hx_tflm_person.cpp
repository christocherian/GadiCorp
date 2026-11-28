/* hx_tflm_person.cpp - OPTIONAL TFLite Micro person detection (HX_USE_TFLM=1 in hx_config.h).
 *
 * UNVERIFIED: this file was not compiled here (no ESP32 toolchain on the build PC) and the
 * registry library is an assumption. It follows the classic TFLM "person_detection" example as
 * shipped by the Arduino library "TensorFlowLite_ESP32" (tanakamasayuki); other ports (e.g.
 * "Chirale_TensorFlowLite", "tflm_esp32") use slightly different headers/constructors.
 * To try it:
 *   1. Velxio "Libraries": add TensorFlowLite_ESP32 (or adapt the includes below to your port).
 *   2. Copy person_detect_model_data.cpp/.h from that library's examples/person_detection folder
 *      into the sketch (the ~300 KB model is not part of this repo).
 *   3. Set HX_USE_TFLM 1. The door card / diagnostics still say "heuristic" for the desk zones;
 *      presence then comes from the 96x96 model (label it so in the pitch, it is NOT the E84 NPU).
 * Default build: HX_USE_TFLM 0, so nothing below is compiled.
 */
#include "hx_config.h"

#if HX_USE_TFLM
#include <Arduino.h>
#include <TensorFlowLite_ESP32.h>
#include "tensorflow/lite/micro/all_ops_resolver.h"
#include "tensorflow/lite/micro/micro_error_reporter.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "person_detect_model_data.h"

namespace {
constexpr int kTensorArena = 136 * 1024;
uint8_t *arena = nullptr;
tflite::MicroInterpreter *interp = nullptr;
TfLiteTensor *input = nullptr;
bool failed = false;

bool setup_once() {
  if (interp || failed) return interp != nullptr;
  static tflite::MicroErrorReporter reporter;
  const tflite::Model *model = tflite::GetModel(g_person_detect_model_data);
  if (model->version() != TFLITE_SCHEMA_VERSION) { failed = true; return false; }
  arena = (uint8_t *)heap_caps_malloc(kTensorArena, MALLOC_CAP_8BIT);
  if (!arena) { failed = true; return false; }
  static tflite::AllOpsResolver resolver;
  static tflite::MicroInterpreter static_interp(model, resolver, arena, kTensorArena, &reporter);
  interp = &static_interp;
  if (interp->AllocateTensors() != kTfLiteOk) { failed = true; interp = nullptr; return false; }
  input = interp->input(0);
  return true;
}
}  // namespace

/* 0..100 person score for a 160x120 luma frame (centre-cropped to 120x120, resized to 96x96), -1 on error */
extern "C" int hx_tflm_person_score(const uint8_t *gray) {
  if (!setup_once()) return -1;
  for (int y = 0; y < 96; y++)
    for (int x = 0; x < 96; x++) {
      int sx = 20 + x * 120 / 96, sy = y * 120 / 96;
      input->data.int8[y * 96 + x] = (int8_t)((int)gray[sy * 160 + sx] - 128);
    }
  if (interp->Invoke() != kTfLiteOk) return -1;
  TfLiteTensor *out = interp->output(0);
  int person = out->data.int8[1] + 128, nobody = out->data.int8[0] + 128; /* kPersonIndex = 1 */
  return person + nobody > 0 ? person * 100 / (person + nobody) : -1;
}
#endif /* HX_USE_TFLM */
