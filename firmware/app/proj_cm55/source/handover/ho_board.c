/* ho_board.c - CM55 board adapter, CONTRACTS v1.2. NOT YET COMPILED FOR THE TARGET (no ModusToolbox on
 * the build PC); the portable core it drives is host-tested (firmware/tests). See firmware/README.md.
 *
 * Policy task (sole UART writer), every 10 ms = one policy tick in the §12.5 precedence:
 *   1 completed camera observations  2 BTN1/BTN2 (+ pot, TODO ADC)  3 Sound Key payloads
 *   4 complete host lines of this tick, sorted by id  5 timers + heartbeat (ho_batch_end)
 * Audio task (low priority, only with HO_AUDIO_PDM=1): PDM ring -> ho_audio_feed -> key queue.
 */
#include "ho_board.h"
#include "ho_audio.h"
#include "ho_mask.h"
#include "ho_pdm.h"
#include "ho_probe.h"
#include "cybsp.h"
#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"
#include "queue.h"
#include "lcd_task.h"
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#if HO_HAVE_ROOM_KEY
#include "sk_room_key.h" /* generated at build time from SOUNDKEY_ROOM_KEY_HEX; never committed */
#define HO_ROOM_KEY SK_ROOM_KEY
#define HO_ROOM_KEY_LEN SK_ROOM_KEY_LEN
#define HO_ROOM_KEY_FP SK_ROOM_KEY_FINGERPRINT
#else
#define HO_ROOM_KEY NULL
#define HO_ROOM_KEY_LEN 0u
#define HO_ROOM_KEY_FP "none"
#endif

extern vg_lite_buffer_t bgr565; /* lcd_task.c: the 320x240 camera frame the model just used */

typedef struct {
    bool valid, person, desk_ok, global_change;
    uint32_t frame, infer_ms, mask_px;
    float pct;
    int32_t desk[HO_ZONES];
    int32_t luma;
    TickType_t completed_tick;
} observation;
typedef struct { uint32_t payload; int8_t pad; } key_msg;
#define LINES_PER_TICK 8u

static ho_core core;
static ho_audio audio;
static SemaphoreHandle_t lock;
static QueueHandle_t observations, diagnostics, keys;
static StaticSemaphore_t lock_storage;
static StaticQueue_t observation_queue_storage, diagnostic_queue_storage, key_queue_storage;
static uint8_t observation_storage[4 * sizeof(observation)], diagnostic_storage[8 * 192], key_storage[8 * sizeof(key_msg)];
static StaticTask_t task_storage, audio_task_storage;
static StackType_t policy_stack[4096], audio_stack[2048];
static char rx[HO_LINE_MAX + 1];
static size_t rx_len;
static bool rx_discard;
static char lines[LINES_PER_TICK][HO_LINE_MAX + 1];
static size_t line_len[LINES_PER_TICK];
static unsigned nlines;
static uint32_t completed;
static volatile uint32_t mute_request_ms; /* clip hook -> audio task */
static volatile bool audio_running;
/* Debugger-only TTL qualification: set while running, then resume immediately. No serial command can
   change this flag. Do not halt the scheduler for TTL tests (hardware_checks/slot2.md S2.4). */
volatile bool ho_debug_drop_observations = false;

static void uart(const char *s) {
    size_t n = strlen(s), sent = 0;
    while (sent < n) {
        sent += Cy_SCB_UART_PutArray(CYBSP_DEBUG_UART_HW, (void *)(s + sent), (uint32_t)(n - sent));
        if (sent < n && xTaskGetSchedulerState() == taskSCHEDULER_RUNNING) vTaskDelay(1);
    }
}
static void emit(void *ctx, const char *s) { (void)ctx; uart(s); uart("\n"); }
int __wrap_printf(const char *fmt, ...) {
    char b[192];
    va_list ap;
    int n;
    unsigned i;
    /* SDK IRQ priorities may be above the RTOS syscall ceiling. Drop IRQ-only diagnostics instead of
       touching a task queue or interleaving UART TX. */
    if (__get_IPSR()) return 0;
    b[0] = '#'; b[1] = ' ';
    va_start(ap, fmt);
    n = vsnprintf(b + 2, sizeof b - 3, fmt, ap);
    va_end(ap);
    for (i = 2; b[i]; ++i) if (b[i] == '\n' || b[i] == '\r') b[i] = ' ';
    if (diagnostics && xTaskGetSchedulerState() == taskSCHEDULER_RUNNING) (void)xQueueSend(diagnostics, b, 0);
    else { uart(b); uart("\n"); }
    return n;
}
int __wrap_puts(const char *s) { return __wrap_printf("%s", s); }
int __wrap_putchar(int c) { return __wrap_printf("%c", c); }

/* The board's own clip playback must mute the decoder (+300 ms). There is no speaker driver in this
   image yet (TODO Tier 1: TLV320DAC3100 via I2S, see hardware_checks/slot2.md S2.6), so nothing plays
   and nothing is muted; the clip evt still reaches the host (browser fallback, labelled). */
#ifndef HO_AUDIO_OUT
#define HO_AUDIO_OUT 0
#endif
static void on_clip(void *ctx, ho_clip clip) {
    (void)ctx;
    (void)clip;
#if HO_AUDIO_OUT
    mute_request_ms = 3000u; /* TODO: the real clip length from the player */
#endif
}

#if HO_PROBE
/* "#P {...}" (ho_probe.c): a '#' diagnostic for the protocol (never forwarded by the bridge), NDJSON for
   probe.py. Through the diagnostics queue, so the policy task stays the only UART writer. */
static void probe(const char *line) {
    char b[192];
    size_t n = strlen(line);
    if (!n) return;
    if (n > sizeof b - 1) n = sizeof b - 1;
    memcpy(b, line, n);
    b[n] = 0;
    if (diagnostics && xTaskGetSchedulerState() == taskSCHEDULER_RUNNING) (void)xQueueSend(diagnostics, b, 0);
}
#endif
static void key_sink(void *ctx, bool has, uint32_t payload, int pad) {
    key_msg m;
    (void)ctx;
    m.payload = payload;
    m.pad = (int8_t)(has ? pad : 1);
    if (keys) (void)xQueueSend(keys, &m, 0);
#if HO_PROBE
    {
        char b[HO_PROBE_LINE];
        if (ho_probe_key(b, sizeof b, payload, pad)) probe(b);
    }
#endif
}

#if HO_PROBE
static void probe_tone_line(uint32_t hops) {
    float e[SK_NUM_TONES];
    unsigned top;
    uint32_t rms, peak, rl, rr, ovr, hop;
    char b[HO_PROBE_LINE];
    if (!ho_probe_tone_due(&audio, hops)) return;
    hop = ho_audio_tones(&audio, e, &top);
    ho_audio_level(&audio, &rms, &peak);
    ho_pdm_levels(&rl, &rr, &ovr);
    if (ho_probe_tone(b, sizeof b, hop, e, top, rms, peak, rl, rr, ovr)) probe(b);
}
#endif

static void audio_task(void *arg) {
    int16_t block[HO_PDM_BLOCK];
    uint32_t hops = 0;
    (void)arg;
    for (;;) {
        uint32_t m = mute_request_ms;
        if (m) { mute_request_ms = 0; ho_audio_mute_for_clip(&audio, m); }
        while (ho_pdm_read_block(block)) {
            ho_audio_feed(&audio, block, HO_PDM_BLOCK);
            ++hops;
#if HO_PROBE
            probe_tone_line(hops);
#endif
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

#if HO_DESK_ENABLED || HO_PROBE
static int32_t luma16(uint16_t c) { /* 5-6-5, red in the high bits -> luma x16 (0..4080) */
    int32_t r = (c >> 11) & 31, g = (c >> 5) & 63, b = c & 31;
    return (r * 8 * 77 + g * 4 * 150 + b * 8 * 29) >> 4;
}
/* Mean luma (x16) of 3 desk zones (window | center | door) in the lower part of the camera frame,
   person-mask pixels excluded; plus the whole-frame mean. Reads the frame the model just used. */
static bool desk_zones(const uint8_t *mask, unsigned mask_stride, int32_t out[HO_ZONES], int32_t *global) {
    const uint16_t *px;
    unsigned x, y, stride;
    uint64_t sum[HO_ZONES] = {0, 0, 0}, gsum = 0;
    uint32_t cnt[HO_ZONES] = {0, 0, 0}, gcnt = 0;
    if (!bgr565.memory || bgr565.width != 320 || bgr565.height != 240 || bgr565.stride < 640) return false;
    stride = (unsigned)bgr565.stride / 2u;
    {
        uintptr_t first = (uintptr_t)bgr565.memory & ~(uintptr_t)31;
        size_t bytes = (size_t)bgr565.stride * 240u;
        size_t length = (((uintptr_t)bgr565.memory + bytes + 31) & ~(uintptr_t)31) - first;
        SCB_CleanInvalidateDCache_by_Addr((void *)first, (int32_t)length); /* GPU wrote it; CPU may have too */
    }
    px = (const uint16_t *)bgr565.memory;
    for (y = 0; y < 240u; ++y) {
        for (x = 0; x < 320u; ++x) {
            int32_t l = luma16(px[y * stride + x]);
            const uint8_t *m = mask ? mask + (size_t)y * mask_stride + x * 4u : NULL;
            gsum += (uint64_t)l;
            ++gcnt;
            if (y < HO_DESK_Y0 || y >= HO_DESK_Y1) continue;
            if (m && (m[0] | m[1] | m[2] | m[3])) continue; /* person pixels never count for the desk */
            {
                unsigned z = x < 107u ? 0u : x < 213u ? 1u : 2u;
                sum[z] += (uint64_t)l;
                ++cnt[z];
            }
        }
    }
    for (x = 0; x < HO_ZONES; ++x) out[x] = cnt[x] ? (int32_t)(sum[x] / cnt[x]) : -1;
    *global = gcnt ? (int32_t)(gsum / gcnt) : 0;
    return true;
}

#endif

static void collect_rx(void) {
    unsigned i;
    for (i = 0; i < 256u && Cy_SCB_UART_GetNumInRxFifo(CYBSP_DEBUG_UART_HW); ++i) {
        char c = (char)Cy_SCB_UART_Get(CYBSP_DEBUG_UART_HW);
        if (c == '\n') {
            if (!rx_discard && rx_len) {
                if (nlines < LINES_PER_TICK) {
                    memcpy(lines[nlines], rx, rx_len);
                    line_len[nlines++] = rx_len;
                } else __wrap_printf("rx dropped: more than %u lines in one tick", LINES_PER_TICK);
            } else if (rx_discard) __wrap_printf("rx dropped: line > 768 bytes");
            rx_len = 0;
            rx_discard = false;
        } else if (rx_discard) {
            /* wait for the end of the overlong line */
        } else if (rx_len < HO_LINE_MAX + 1u) {
            rx[rx_len++] = c; /* ho_line() applies the 768-byte rule after stripping \r */
        } else {
            rx_discard = true;
            rx_len = 0;
        }
    }
}
static bool line_before(const bool *has, const int64_t *ids, unsigned a, unsigned b) {
    /* key = (no id ? 1 : 0, id, arrival): id lines in id order (bind = 1 first), the rest after them */
    if (has[a] != has[b]) return has[a];
    if (has[a] && ids[a] != ids[b]) return ids[a] < ids[b];
    return a < b;
}
static void sort_lines_by_id(void) { /* §12.5 precedence 4 */
    int64_t ids[LINES_PER_TICK];
    bool has[LINES_PER_TICK];
    unsigned order[LINES_PER_TICK], i, j;
    for (i = 0; i < nlines; ++i) {
        has[i] = ho_line_id(lines[i], line_len[i], &ids[i]);
        order[i] = i;
    }
    for (i = 1; i < nlines; ++i) {
        unsigned k = order[i];
        for (j = i; j > 0 && line_before(has, ids, k, order[j - 1]); --j) order[j] = order[j - 1];
        order[j] = k;
    }
    for (i = 0; i < nlines; ++i) ho_line(&core, lines[order[i]], line_len[order[i]]);
}

static void task(void *arg) {
    TickType_t prev = xTaskGetTickCount();
    uint64_t ticks = 0;
    bool candidate[2] = {false, false}, stable[2] = {false, false}, pressed[2];
    int64_t since[2] = {0, 0};
    char diag[192];
    observation o;
    key_msg k;
    (void)arg;
    /* Explicit CM55 ownership, active-low pull-ups, polled debounce (no interrupt). */
    Cy_GPIO_Pin_FastInit(CYBSP_USER_BTN1_PORT, CYBSP_USER_BTN1_PIN, CY_GPIO_DM_PULLUP, 1, HSIOM_SEL_GPIO);
    Cy_GPIO_Pin_FastInit(CYBSP_USER_BTN2_PORT, CYBSP_USER_BTN2_PIN, CY_GPIO_DM_PULLUP, 1, HSIOM_SEL_GPIO);
    Cy_GPIO_SetInterruptEdge(CYBSP_USER_BTN1_PORT, CYBSP_USER_BTN1_PIN, CY_GPIO_INTR_DISABLE);
    Cy_GPIO_SetInterruptEdge(CYBSP_USER_BTN2_PORT, CYBSP_USER_BTN2_PIN, CY_GPIO_INTR_DISABLE);
    Cy_GPIO_ClearInterrupt(CYBSP_USER_BTN1_PORT, CYBSP_USER_BTN1_PIN);
    Cy_GPIO_ClearInterrupt(CYBSP_USER_BTN2_PORT, CYBSP_USER_BTN2_PIN);
    Cy_SCB_UART_ClearRxFifo(CYBSP_DEBUG_UART_HW); /* §1: RX cleared before accepting input */
    uart("# HANDOVER build=" HO_BUILD_ID " contract=" HO_CONTRACT);
    {
        char b[160];
        snprintf(b, sizeof b, " mask_validated=%u desk=%u pdm=%u probe=%u demo=%u key_fp=%s\n", (unsigned)HO_MASK_VALIDATED,
                 (unsigned)HO_DESK_ENABLED, (unsigned)HO_AUDIO_PDM, (unsigned)HO_PROBE, (unsigned)HO_DEMO, HO_ROOM_KEY_FP);
        uart(b);
    }
    xSemaphoreTake(lock, portMAX_DELAY);
    ho_init(&core, HO_DEMO != 0, HO_SRC_CAMERA, HO_ROOM_KEY, HO_ROOM_KEY_LEN, 20, 0, emit, NULL);
    ho_set_clip_hook(&core, on_clip, NULL);
    xSemaphoreGive(lock);
    for (;;) {
        TickType_t now = xTaskGetTickCount();
        int64_t now_ms;
        unsigned i;
        ticks += (TickType_t)(now - prev);
        prev = now;
        now_ms = (int64_t)(ticks * 1000u / configTICK_RATE_HZ);
        nlines = 0;
        collect_rx();
        xSemaphoreTake(lock, portMAX_DELAY);
        ho_set_now(&core, now_ms);
        ho_batch_begin(&core);
        /* 1. sensor freshness: completed observations, stamped with their completion time */
        while (xQueueReceive(observations, &o, 0) == pdPASS) {
            ho_obs ob;
            int64_t age = (int64_t)(TickType_t)(now - o.completed_tick) * 1000 / configTICK_RATE_HZ;
            memset(&ob, 0, sizeof ob);
            ob.frame_id = o.frame;
            ob.t_ms = now_ms - age;
            ob.presence = o.valid ? (o.person ? HO_PERSON : HO_NONE) : HO_UNKNOWN;
            ob.has_mask = o.valid;
            ob.mask_pct = o.pct;
            ob.infer_ms = (int32_t)o.infer_ms;
#if HO_DESK_ENABLED
            if (o.desk_ok) {
                ob.has_desk = true;
                ob.desk_mask = (uint8_t)((o.desk[0] >= 0 ? 1u : 0u) | (o.desk[1] >= 0 ? 2u : 0u) | (o.desk[2] >= 0 ? 4u : 0u));
                memcpy(ob.desk, o.desk, sizeof ob.desk);
                ob.global_change = o.global_change;
            }
#endif
            ho_observe(&core, &ob);
        }
        /* 2. hardware buttons (30 ms debounce, press edge) */
        pressed[0] = Cy_GPIO_Read(CYBSP_USER_BTN1_PORT, CYBSP_USER_BTN1_PIN) == 0;
        pressed[1] = Cy_GPIO_Read(CYBSP_USER_BTN2_PORT, CYBSP_USER_BTN2_PIN) == 0;
        for (i = 0; i < 2; ++i) {
            if (pressed[i] != candidate[i]) { candidate[i] = pressed[i]; since[i] = now_ms; }
            if (pressed[i] != stable[i] && now_ms - since[i] >= 30) {
                stable[i] = pressed[i];
                if (pressed[i]) { if (i == 0) ho_btn1(&core); else ho_btn2(&core); }
            }
        }
        /* TODO(Tier 1B): pot on P15[1] via the AutAnalog SAR ADC -> ho_pot(&core, minutes). */
        /* 3. Sound Key payloads from the audio task */
        while (keys && xQueueReceive(keys, &k, 0) == pdPASS) ho_key_event(&core, true, k.payload, k.pad, -1);
        /* 4. host commands of this tick, in id order */
        sort_lines_by_id();
        /* 5. timers, automatic transitions, heartbeat */
        ho_batch_end(&core);
        xSemaphoreGive(lock);
        /* Diagnostics also use this writer: never interleave JSON with printf. */
        while (xQueueReceive(diagnostics, diag, 0) == pdPASS) { uart(diag); uart("\n"); }
        vTaskDelay(pdMS_TO_TICKS(10) ? pdMS_TO_TICKS(10) : 1);
    }
}

bool ho_board_start(void) {
    lock = xSemaphoreCreateMutexStatic(&lock_storage);
    observations = xQueueCreateStatic(4, sizeof(observation), observation_storage, &observation_queue_storage);
    diagnostics = xQueueCreateStatic(8, 192, diagnostic_storage, &diagnostic_queue_storage);
    keys = xQueueCreateStatic(8, sizeof(key_msg), key_storage, &key_queue_storage);
    if (!lock || !observations || !diagnostics || !keys) return false;
    if (!ho_audio_init(&audio, key_sink, NULL)) return false;
    if (xTaskCreateStatic(task, "handover", 4096, NULL, configMAX_PRIORITIES - 2, policy_stack, &task_storage) == NULL) return false;
    if (ho_pdm_start()) { /* stub returns false: no audio task, no key from the mic on this image */
        audio_running = xTaskCreateStatic(audio_task, "ho_audio", 2048, NULL, tskIDLE_PRIORITY + 1, audio_stack,
                                          &audio_task_storage) != NULL;
    }
    return true;
}

void ho_board_pipeline_complete(uint32_t elapsed_ms) {
    static int32_t ref_luma = -1;
    observation o;
    const uint8_t *mask = NULL;
    unsigned mask_stride = 0;
    bool measured = false, person = false;
    float pct = 0.0f;
    if (ho_debug_drop_observations) return;
    memset(&o, 0, sizeof o);
    o.frame = ++completed;
    o.infer_ms = elapsed_ms;
#if HO_MASK_VALIDATED || HO_PROBE
    /* Slot 1 MUST prove: the producer clears each frame, correct mask memory and stride, coherent memory
       type, task/GPU ownership, frame correspondence. Postprocess returning alone is NOT evidence of GPU
       completion. The probe measures it anyway (labelled validated=0) so S1.2 has numbers to judge. */
    if (mask_buffer.memory && mask_buffer.width == 320 && mask_buffer.height == 240 && mask_buffer.stride > 0) {
        uintptr_t first;
        size_t bytes, length;
        vg_lite_finish();
        first = (uintptr_t)mask_buffer.memory & ~(uintptr_t)31;
        bytes = (size_t)mask_buffer.stride * (unsigned)mask_buffer.height;
        length = (((uintptr_t)mask_buffer.memory + bytes + 31) & ~(uintptr_t)31) - first;
        /* clean + invalidate: safe whether the GPU or the CPU wrote the mask (S1.2 decides which) */
        SCB_CleanInvalidateDCache_by_Addr((void *)first, (int32_t)length);
        measured = ho_mask_measure(mask_buffer.memory, bytes, 320, 240, (unsigned)mask_buffer.stride,
                                   HO_MASK_MIN_PIXELS, &person, &pct);
        mask = (const uint8_t *)mask_buffer.memory;
        mask_stride = (unsigned)mask_buffer.stride;
    }
#endif
#if HO_MASK_VALIDATED
    o.valid = measured;
    o.person = person;
    o.pct = pct;
#endif
#if HO_DESK_ENABLED || HO_PROBE
    o.desk_ok = desk_zones(mask, mask_stride, o.desk, &o.luma);
    if (o.desk_ok) {
        if (ref_luma < 0) ref_luma = o.luma;
        o.global_change = (o.luma > ref_luma ? o.luma - ref_luma : ref_luma - o.luma) > HO_DESK_GMAX;
        ref_luma += (o.luma - ref_luma) / 64; /* slow reference: a lasting light change stays flagged ~1 min */
    }
#endif
#if HO_PROBE
    {
        char b[HO_PROBE_LINE];
        uint32_t tenths = (uint32_t)(pct * 10.0f + 0.5f);
        if (ho_probe_frame(b, sizeof b, o.frame, elapsed_ms, measured, tenths, person, o.desk, o.luma, o.global_change,
                           HO_MASK_VALIDATED != 0)) probe(b);
    }
#endif
    (void)measured; (void)person; (void)pct; (void)mask; (void)mask_stride; (void)ref_luma;
    o.completed_tick = xTaskGetTickCount();
    if (observations) (void)xQueueSend(observations, &o, 0);
}

bool ho_board_view(ho_view *v) {
    if (!lock || xSemaphoreTake(lock, pdMS_TO_TICKS(100)) != pdPASS) return false;
    ho_view_from_core(&core, v);
    xSemaphoreGive(lock);
    return true;
}

unsigned ho_board_inference_delay_ms(void) {
    unsigned delay = 0;
    if (lock && xSemaphoreTake(lock, pdMS_TO_TICKS(10)) == pdPASS) {
        if (core.state == HO_ECO) delay = 1000; /* duty cycle; power effect NOT measured */
        xSemaphoreGive(lock);
    }
    return delay;
}
