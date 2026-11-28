# HANDOVER: 800×480 door card specification, v1.2 (`design/door_card_spec.md`)

**Target:** Infineon `KIT_PSE84_EVAL` + the 4.3" MIPI-DSI **800×480** panel (seen live on Live Lab **Cam 2**).
**Firmware base:** `mtb-example-psoc-edge-ml-aihub-deploy-vision` (`proj_cm55/source/lcd_task.c` + `ifx_gui_render.h`).
**Contract:** `01_plan/CONTRACTS.md` **§11.2 (colours) and §12 v1.2 (wording, Sound Key results, buttons) win** over anything older. **No names, no images, never colour alone.**

> **What changed from v1.0 (read this first, Codex):**
> 1. The card is now driven by the **door colour** (the state frame's `color`, derived on the board per §11.2), not by the state alone. Seven colours: green, yellow, red, purple + the overlays grey, amber, coral.
> 2. Each colour has its **own border pattern, icon shape and word**, so the card is readable without colour (two new patterns: `BORDER_DOTTED`, `BORDER_CORNERS`; `BORDER_STRIPED` is now diagonal).
> 3. **BTN1 = "still here" everywhere. BTN2 = "desk checked" in DESK_CHECK.** The hint row in DESK_CHECK must say `BTN2: Tisch geprueft / desk checked` (v1.0 said BTN1).
> 4. New **Sound Key result banner** and the **"SYNC VERALTET / STALE"** footer badge.
> 5. Desk wording is a **change in a desk zone**: "Fensterplatz: bitte pruefen / Window desk: please check". Never "forgotten" or an object name.
> 6. `handover_card_palette.h` stays source-compatible: `CARD_STATE_STYLES` keeps every v1.0 field (now with the v1.2 default colour of each state) and adds `default_color`. The new tables are `CARD_COLOR_STYLES`, `CARD_SUBLINES`, `CARD_KEY_BANNERS`.

---

## 1. Framebuffer and pixel format

| Parameter | Value | Notes |
|---|---|---|
| Visible resolution | **800 × 480 px** | draw only inside `x ∈ [0, 799]`, `y ∈ [0, 479]` |
| Framebuffer stride | **832 px** (`DISPLAY_WIDTH`, 1664 bytes/row) | `x ∈ [800, 831]` is off-screen padding |
| **Pixel format** | **16-bit 5-6-5, red in the high bits**: `R[15:11] G[10:5] B[4:0]` = `((r & 0xF8) << 8) \| ((g & 0xFC) << 3) \| (b >> 3)` | The same as `ifx_pixel_RGB888_to_RGB565()`. **VGLite calls this `VG_LITE_BGR565`** because Vivante lists channels from the LSB. Our header is named `handover_assets_rgb565.h`; the `vg_lite_buffer_t.format` enum is `VG_LITE_BGR565`. Both describe the same bits. |
| Font | stock `font_16x36` (ASCII `0x20..0x7E`) | every string in the headers is ASCII: umlauts are spelled `ue/ae/oe` (`PRUEFE`, `KLAEREN`) |
| Assets | `generated/handover_assets_rgb565.h` (primary, packed rows), `generated/handover_assets_bgra8888.h` (optional, 64-byte stride for a VGLite blit), `generated/handover_card_palette.h` | `const` → `.rodata` in external XIP flash; no RAM copy |

> Keep the stock `lcd_task.c` pipeline (`vg_lite_blit(&bgr565, &usb_yuv_frames[...])`, `usb_semaphore`/`model_semaphore`) untouched. Replace **only** the final draw onto `renderTarget` with the door card. Our firmware never draws the camera image on the card.

---

## 2. Layout: three reading distances (unchanged grid)

```text
x=0       12                                                    588      788 800
y=0  +========================================================================+
     |  12 px PATTERNED FRAME (pattern = the colour's pattern, §4)            |
y=12 |  +------------------------------------------------------------------+  |
     |  | ZONE 1 (5 m): colour fill, 64x64 icon SHAPE, WORD DE big / EN     |  |
     |  |               small, room pill Z.2.11b                            |  |
y=132|  +------------------------------------------------------------------+  |
     |  | ZONE 2 (1 m): sub-line DE / EN, timer + ring/bar, or the dial,   |  |
     |  |   or the desk pictogram, or the Sound Key banner; BTN hint row;  |  |
     |  |   QR card on the right                                            |  |
y=404|  +------------------------------------------------------------------+  |
     |  | ZONE 3: signpost (hidden when stale) · provenance · xN rN        |  |
y=468|  +------------------------------------------------------------------+  |
y=480+========================================================================+
```

| Element | x | y | w | h | Primitive |
|---|---:|---:|---:|---:|---|
| Background | 0 | 0 | 800 | 480 | fill `CARD_COL_BG_DARK` `#0F172A` |
| Frame | 0 | 0 | 800 | 480 | 12 px, `CARD_COLOR_STYLES[c].pattern` (§4) |
| Zone 1 fill | 12 | 12 | 776 | 120 | fill `bg_565` |
| Icon | 28 | 40 | 64 | 64 | blit `asset_icon_c_<colour>_rgb565` |
| Word DE (big) | 108 | 20 | 500 | 72 | `de_word`, `fg_565`, font 2× scaled |
| Word EN (small) | 108 | 92 | 500 | 36 | `en_word`, `fg_565` |
| Room pill | 624 | 38 | 148 | 68 | dark fill + 2 px white border, `Z.2.11b` |
| Zone 2 fill | 12 | 132 | 776 | 272 | dark |
| Sub-line DE | 28 | 148 | 544 | 36 | `CARD_SUBLINES[key].de`, `#F8FAFC`, ≤ 33 chars |
| Sub-line EN | 28 | 190 | 544 | 36 | `CARD_SUBLINES[key].en`, `#94A3B8`, ≤ 33 chars |
| Timer / value | 28 | 238 | 540 | 40 | `border_565` (dark-text colours use `bg_565`) |
| Ring / bar | 28 | 286 | 540 | 28 | track `#1E293B`, fill `540 × remaining/total` |
| Dial strip (purple) | 28 | 242 | 540 | 68 | 3 pills `10m/20m/30m`, the `dial_min` pill filled |
| Desk pictogram (coral) | 28 | 154 | 320 | 180 | blit `asset_desk_pictogram_<zone>_rgb565` |
| Desk text (coral) | 364 | 156 | 208 | 160 | `MOMENT!` / `Fensterplatz` / `bitte pruefen` / `Window desk` / `please check` |
| Sound Key banner | 28 | 224 | 544 | 98 | `CARD_KEY_BANNERS[r]`: fill = its colour, 3 px white border, 2 lines (§6) |
| Button hint row | 28 | 352 | 544 | 36 | `BTN1: Noch hier / still here \| BTN2: Info`; **DESK_CHECK: `BTN2: Tisch geprueft / desk checked`** |
| QR card | 588 | 144 | 184 | 246 | white + 3 px `border_565`; QR 160×160 at (600,154); `Z.2.11b · Web` / `Scan · keine App` |
| Zone 3 fill | 12 | 404 | 776 | 64 | `#1E293B`, 2 px divider `#334155` |
| Signpost | 28 | 418 | 450 | 36 | `Frei: Smart Box 1 · barrierefrei` (**hidden** when the sync is stale, replaced by the badge) |
| Sync-stale badge | 24 | 414 | 276 | 44 | `CARD_COL_STALE_BADGE` + amber outline, `SYNC VERALTET / STALE` |
| Provenance badge | 488 | 416 | 168 | 40 | §7 |
| Clock + rev | 664 | 416 | 116 | 40 | `x20 r18` |

---

## 3. The seven door colours (CONTRACTS §11.2)

The board derives `color` and sends it in every state frame. The card draws zone 1, the frame and the word from `CARD_COLOR_STYLES[card_color_from_name(color)]`. An unknown or missing name falls back to **grey** (never a free colour by accident).

| Colour | When (§11.2) | Fill / text (565) | Contrast | Frame pattern | Icon shape | Word DE / EN | RGB LED |
|---|---|---|---|---|---|---|---|
| **green** | FREE (no booking soon); ECO uses the dimmed fill `#166534` | `#15803D` `0x1407` / white | 5.0:1 | **SOLID** | ✓ tick in a circle | `FREI` / `FREE` | green |
| **yellow** | FREE + next booking within `soon_s` (15 min); BOOKED_HELD or OWNER_READY not claimed, nobody present, no hold (grace) | `#FACC15` `0xFE62` / `#0F172A` | 11.7:1 | **DASHED** | clock face | `BALD BELEGT` / `STARTING SOON` | yellow |
| **red** | BOOKED_HELD / OWNER_READY claimed, a person present or a hold; IN_USE; LENT; RETURN_NOTICE | `#B91C1C` `0xB8E3` / white | 6.5:1 | **DOUBLE** | person in a door frame | `BELEGT` / `OCCUPIED` | red |
| **purple** | OFFERED (booked, unclaimed, empty → lendable) | `#7E22CE` `0x7919` / white | 7.0:1 | **CORNERS** | open door | `NICHT ABGEHOLT` / `UNCLAIMED` | magenta |
| **grey** (overlay) | CHECKING (boot, unbound, no fresh sensor data). **Never green.** | `#475569` `0x42AD` / white | 7.6:1 | **DOTTED** | three dots | `PRUEFE` / `CHECKING` | dim white |
| **amber** (overlay) | HANDOVER_CHECK: an unclear hand-back, a person decides | `#F59E0B` `0xF4E1` / `#0F172A` | 8.3:1 | **STRIPED** (diagonal hazard) | diamond with `!` | `KLAEREN` / `PLEASE RESOLVE` | amber, slow blink 1 Hz |
| **coral** (overlay, wins) | an active desk alert (DESK_CHECK or `desk.status = changed`) | `#FB7185` `0xFB90` / `#0F172A` | 6.6:1 | **PULSING** coral ↔ white, 500 ms | triangle with `!` | `TISCH PRUEFEN` / `CHECK DESK` | red/white fast flash 2 Hz |

All text/fill pairs pass WCAG AA (≥ 4.5:1); `generate_assets.py` asserts it on every run.

### Sub-line per case (`CARD_SUBLINES`, key → DE / EN; `%s` = HH:MM)

| Colour | Case (what the board knows) | Key | DE | EN |
|---|---|---|---|---|
| green | FREE | `green_free` | Frei - jetzt buchbar | Free - bookable now |
| green | ECO | `green_eco` | Frei - Energiesparmodus | Free - eco standby |
| yellow | FREE, next booking soon | `yellow_soon` | Buchung beginnt um %s | Booking starts at %s |
| yellow | BOOKED_HELD, grace running | `yellow_grace` | Gebucht - warte auf Bucher | Booked - waiting for booker |
| red | BOOKED_HELD claimed (Sound Key / owner tap / presence) | `red_claimed` | Gebucht - eingecheckt | Booked - checked in |
| red | BOOKED_HELD, a person present, not claimed | `red_person` | Bucher noch nicht eingecheckt | Booker not checked in yet |
| red | `local_hold` (BTN1) and no loan | `red_hold` | Jemand drueckte 'Noch hier' | Someone pressed 'still here' |
| red | IN_USE | `red_in_use` | Belegt - keine Buchung | Occupied - no booking |
| red | LENT (timer = `lease.until`, bar = remaining) | `red_lent` | Verliehen bis %s | Lent until %s |
| red | RETURN_NOTICE (timer = `notice_remaining_s`) | `red_return` | Bucher da - bitte abschliessen | Booker here - please wrap up |
| red | OWNER_READY | `red_owner_ready` | Uebergeben - geschuetzt | Handed back - booking held |
| purple | OFFERED (dial strip) | `purple_offered` | Nicht abgeholt - leihbar | Unclaimed - can be borrowed |
| grey | CHECKING | `grey_checking` | Status wird geprueft | Checking - never shown free |
| amber | HANDOVER_CHECK | `amber_handover` | Uebergabe unklar | Unclear hand-back |
| coral | desk alert, zone window / center / door | `coral_desk_<zone>` | Fensterplatz: bitte pruefen … | Window desk: please check … |
| coral | `desk.status = no_baseline` (§12.7: lighting changed, no call-back claim) | `coral_no_baseline` | Bitte Sachen mitnehmen | Please take your belongings |

Rules: **roles only, never names**; presence means *someone is in the camera's desk zone*; a desk alert reports *a change in a zone*, never an object.

---

## 4. Border patterns (12 px frame, filled rects or a per-pixel test)

With `uint16_t *fb = (uint16_t *)renderTarget->memory` and `fb[y * 832 + x] = c565`; `i` = the position along the edge (x on the top/bottom edges, y on the left/right edges); `on` → `border_565`, off → `border_alt_565`.

| Pattern | Colour | Rule |
|---|---|---|
| `BORDER_SOLID` | green | 4 rects, 12 px |
| `BORDER_DASHED` | yellow | `on = (i % 44) < 28` (28 on / 16 off) |
| `BORDER_DOUBLE` | red | with `d` = the distance to the outer edge: `on = d < 5 \|\| d >= 8` (5 px + 3 px gap + 4 px) |
| `BORDER_CORNERS` | purple | a 2 px line on the inner edge everywhere, plus 72 × 12 px brackets at all 4 corners (both arms) |
| `BORDER_DOTTED` | grey | `on = (i % 24) < 12` (12 px squares) |
| `BORDER_STRIPED` | amber | diagonal hazard stripes: `on = ((x + y) % 40) < 20`, off = dark |
| `BORDER_PULSING` | coral | the full frame; the colour toggles `border_565` ↔ white every 500 ms (`(real_ms / 500) & 1`) |

The reference implementation of every rule is `draw_border()` in `design/generate_assets.py` (it renders the previews).

---

## 5. Zone 2 content per colour

| Colour | Left area (x 28..572) |
|---|---|
| green | sub-line + the current time |
| yellow | sub-line + `14:00-15:00 \| mm:ss` grace remaining + bar (grace) or `in N min` (soon) |
| red | sub-line; LENT/RETURN_NOTICE: big countdown + bar; hold: `BTN1: BELEGT` |
| purple | sub-line + the dial strip (`dial_min` 10/20/30) |
| grey | sub-line + `...` |
| amber | sub-line + `Staff / Bucher klaert` |
| coral | the desk pictogram of the changed zone (coral + hatched = pattern cue) + the desk text column |

---

## 6. Sound Key result banner (`CARD_KEY_BANNERS`, CONTRACTS §12.2)

Shown in zone 2 for **~5 s** after each decode result, over the timer area (x 28, y 224, 544 × 98), filled with the banner's colour, 3 px white border. The zone-1 colour still follows `color` (e.g. after `key_ok` with someone inside, the card is red RETURN_NOTICE and the banner says the booker is here).

| `key.last` | Banner colour | DE | EN | Clip |
|---|---|---|---|---|
| `ok` (empty room) | green | WILLKOMMEN | WELCOME - checked in | `key_welcome` |
| `ok` (someone inside → RETURN_NOTICE) | red | BUCHER IST DA | Please wrap up within 5 min | `key_handback` |
| `replay` | amber | SCHON BENUTZT | ALREADY USED | `key_rejected` (+ optional `key_replay`) |
| `expired` | amber | CODE ABGELAUFEN | CODE EXPIRED | `key_rejected` (+ optional `key_expired`) |
| `invalid` | amber | CODE UNGUELTIG | INVALID - use the app | `key_rejected` |
| `crc` | amber | NICHT LESBAR | NOT READABLE - try again | `key_rejected` |
| cooldown (5 non-ok in 60 s) | amber | BITTE 1 MIN WARTEN | PLEASE WAIT 1 MIN - use the app | `key_rejected` (+ optional `key_cooldown`) |
| `clock_stale` | grey | APP NUTZEN | SOUND KEY OFF - use the app | `key_rejected` |

A second identical decode in the same playback (the second copy of the chime) shows nothing new.

---

## 7. Footer: provenance (honesty) and staleness

| `source` (+ `scene`) | Badge | Fill |
|---|---|---|
| `camera_live_optical` + `live_webcam` | `LIVE CAM+U55` | `#065F46` |
| `camera_live_optical` + `recorded_scene` | `REC SCENE+U55` | `#1E40AF` |
| `recorded_input_on_board` | `ONBOARD REC` | `#6D28D9` |
| `injected_observation` | `INJECTED OBS` | `#9A3412` |
| `simulator` | `HOST SIM` | `#9A3412` |

- `x{clock_scale} r{rev}` always shows, so a ×20 demo clock is never hidden.
- **Sync stale** (no `sync_policy`/`time_sync` for > 5 real min, CONTRACTS §12.5 R14): the signpost is replaced by the badge `SYNC VERALTET / STALE`; the colours still show; no new offers or loans.
- `presence = unknown` adds ` ?` after the provenance text.

---

## 8. Assets and C API

| File | Contents |
|---|---|
| `assets/icon_c_<colour>.png` (×7) | 64×64, the colour's own icon shape on its fill. **Use these with `CARD_COLOR_STYLES`.** |
| `assets/icon_<state>.png` (×11) | v1.0 names, redrawn in the v1.2 default colour of each state (`icon_booked` is new for BOOKED_HELD) |
| `assets/desk_pictogram_{clear,window,center,door}.png` | 320×180 abstract top view, the changed zone coral + hatched, no photo |
| `assets/qr_z211b.png` | 160×160 QR → `http://127.0.0.1:8000/?room=Z.2.11b&view=corridor` (change the URL in `generate_qr()` for a hosted backend) |
| `generated/handover_card_palette.h` | `card_color_t`, `CARD_COLOR_STYLES[]`, `card_color_from_name()`, `CARD_SUBLINES[]`, `CARD_KEY_BANNERS[]`, `CARD_STATE_STYLES[]` (v1.0 fields + `default_color`), border enum |
| `generated/handover_assets_rgb565.h` | `asset_<name>_rgb565[]` + `ASSET_<NAME>_WIDTH/HEIGHT/STRIDE` (23 assets, 644 KB) |
| `generated/handover_assets_bgra8888.h` | the same at 32 bpp, 64-byte stride (optional) |

Minimal renderer change for the firmware (sketch):

```c
#include "handover_card_palette.h"
#include "handover_assets_rgb565.h"

static const uint16_t *const COLOR_ICONS[CARD_COLOR_COUNT] = {
    asset_icon_c_green_rgb565, asset_icon_c_yellow_rgb565, asset_icon_c_red_rgb565, asset_icon_c_purple_rgb565,
    asset_icon_c_grey_rgb565, asset_icon_c_amber_rgb565, asset_icon_c_coral_rgb565,
};

static inline bool card_border_on(card_border_pattern_t p, int x, int y, int i, int d) {
    switch (p) {
    case BORDER_DASHED:  return (i % 44) < 28;
    case BORDER_DOTTED:  return (i % 24) < 12;
    case BORDER_STRIPED: return ((x + y) % 40) < 20;
    case BORDER_DOUBLE:  return d < 5 || d >= 8;
    default:             return true;   /* SOLID, PULSING (colour toggles), CORNERS (see §4) */
    }
}
/* const card_color_style_t *cs = &CARD_COLOR_STYLES[card_color_from_name(view->color)];
 * zone 1: fill cs->bg_565, blit COLOR_ICONS[c], text cs->de_word (2x) and cs->en_word in cs->fg_565. */
```

After CPU drawing into `renderTarget->memory`, clean the D-cache for the framebuffer (`SCB_CleanDCache_by_Addr(fb, 832 * 480 * 2)`) before `vg_switch_frame()`.

---

## 9. Previews (Cam 2 check)

`previews/all_colours.png` is the contact sheet. One 800×480 PNG per case: `preview_green_free`, `preview_yellow_soon`, `preview_yellow_grace`, `preview_red_claimed` (+ WELCOME banner), `preview_red_lent`, `preview_red_return_notice` (+ "booker is here" banner), `preview_red_hold`, `preview_purple_offered`, `preview_grey_checking`, `preview_amber_handover`, `preview_coral_desk_check`, `preview_red_key_replay` (ALREADY USED banner), `preview_red_sync_stale`.

The web app (`web/`) mirrors the same table: the same seven colours, words and patterns (CSS border styles + corner brackets + diagonal stripes + a pulse that stops under `prefers-reduced-motion`).
