// Static + unit checks for web/ (no browser needed). Run: node web/tests/check_web.mjs
// 1. every $("id") used in app.js exists in index.html
// 2. every data-i18n / data-i18n-aria key exists in DE and EN, and DE/EN have the same keys
// 3. colour derivation per CONTRACTS §11.2
// 4. the Sound Key browser decoder round-trips a chime synthesised from the §11.4 spec
//    (+ noise), and rejects a pad bit of 1
// 5. no ?mock=1 path and no code that fabricates an ack
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const web = path.resolve(here, "..");
const read = (f) => readFileSync(path.join(web, f), "utf8");

let failures = 0, passes = 0;
function check(name, cond, detail = "") {
  if (cond) { passes++; console.log(`PASS ${name}`); }
  else { failures++; console.log(`FAIL ${name} ${detail}`); }
}

const html = read("index.html");
const app = read("app.js");
check("calendar booking inputs allow one-minute precision",
  /id="calendar-start"[^>]*type="time"[^>]*step="60"/.test(html) &&
  /id="calendar-end"[^>]*type="time"[^>]*step="60"/.test(html));
const ids = new Set([...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]));
const used = new Set([...app.matchAll(/\$\("([^"]+)"\)/g)].map((m) => m[1]));
for (const v of ["booker", "borrower", "corridor", "staff", "inbox"]) { used.add(`tab-${v}`); used.add(`panel-${v}`); }
for (const z of ["window", "center", "door"]) used.add(`svg-zone-${z}`);
for (const r of ["borrower", "owner", "staff", "director"]) used.add(`tok-${r}`);
const missing = [...used].filter((id) => !ids.has(id));
check("app.js ids exist in index.html", missing.length === 0, missing.join(", "));

const { I18N, COLORS, KEY_RESULTS, REASONS, SUBLINES } = await import("../i18n.js");
const keys = new Set([...html.matchAll(/data-i18n(?:-aria)?="([^"]+)"/g)].map((m) => m[1]));
for (const m of app.matchAll(/\bt\("([A-Za-z0-9_]+)"/g)) keys.add(m[1]);
const missDe = [...keys].filter((k) => I18N.de[k] === undefined);
const missEn = [...keys].filter((k) => I18N.en[k] === undefined);
check("i18n keys present (DE)", missDe.length === 0, missDe.join(", "));
check("i18n keys present (EN)", missEn.length === 0, missEn.join(", "));
const deOnly = Object.keys(I18N.de).filter((k) => !(k in I18N.en));
const enOnly = Object.keys(I18N.en).filter((k) => !(k in I18N.de));
check("DE and EN have the same keys", !deOnly.length && !enOnly.length, `${deOnly} | ${enOnly}`);
check("SUBLINES DE/EN same keys", Object.keys(SUBLINES.de).join() === Object.keys(SUBLINES.en).join());
check("7 colours, each with word DE/EN + pattern + icon",
  Object.keys(COLORS).length === 7 && Object.values(COLORS).every((c) => c.de && c.en && c.pattern && c.icon));
check("patterns are unique per colour", new Set(Object.values(COLORS).map((c) => c.pattern)).size === 7);
check("key results cover §12.2", ["ok", "replay", "expired", "invalid", "crc", "cooldown", "clock_stale"].every((k) => KEY_RESULTS[k]));
check("reasons cover CONTRACTS §2", ["accepted", "duplicate", "stale_id", "wrong_boot", "unbound", "already_bound", "rev_mismatch",
  "not_offered", "already_lent", "local_hold", "sensor_unknown", "not_fresh", "not_owner", "not_borrower", "not_holder",
  "bad_params", "demo_only", "busy"].every((k) => REASONS[k]));

const M = await import("../model.js");
const c = (st) => M.deriveColor(st);
check("§11.2 FREE -> green", c({ state: "FREE", presence: "none" }) === "green");
check("§11.2 FREE + next booking within soon_s -> yellow", c({ state: "FREE", policy_time: "13:50", next_booking: { start: "14:00" } }) === "yellow");
check("§11.2 FREE + next booking later -> green", c({ state: "FREE", policy_time: "13:00", next_booking: { start: "14:00" } }) === "green");
check("§11.2 BOOKED_HELD unclaimed, nobody -> yellow", c({ state: "BOOKED_HELD", presence: "none", claimed: false }) === "yellow");
check("§11.2 BOOKED_HELD claimed -> red", c({ state: "BOOKED_HELD", presence: "none", claimed: true }) === "red");
check("§11.2 BOOKED_HELD person -> red", c({ state: "BOOKED_HELD", presence: "person", claimed: false }) === "red");
check("§12.6 BOOKED_HELD hold -> red", c({ state: "BOOKED_HELD", presence: "none", local_hold: true }) === "red");
for (const s of ["IN_USE", "LENT", "RETURN_NOTICE"]) check(`§11.2 ${s} -> red`, c({ state: s }) === "red");
check("§11.2 OFFERED -> purple", c({ state: "OFFERED" }) === "purple");
check("OWNER_READY claimed -> red", c({ state: "OWNER_READY", claimed: true, presence: "none" }) === "red");
check("OWNER_READY unclaimed + nobody -> yellow (sim/policy.py)", c({ state: "OWNER_READY", claimed: false, presence: "none" }) === "yellow");
check("§11.2 CHECKING -> grey", c({ state: "CHECKING" }) === "grey");
check("§11.2 HANDOVER_CHECK -> amber", c({ state: "HANDOVER_CHECK" }) === "amber");
check("§11.2 desk alert overlay wins -> coral", c({ state: "OWNER_READY", desk: { zone: "window", status: "changed" } }) === "coral");
check("board color field wins over derivation", M.colorOf({ state: "FREE", color: "yellow" }).color === "yellow" && !M.colorOf({ state: "FREE", color: "yellow" }).derived);
check("unknown color field ignored", M.colorOf({ state: "OFFERED", color: "pink" }).color === "purple");
check("key reason mapping", M.keyResultId("replay") === "replay" && M.keyResultId("expired") === "expired" && M.keyResultId("clock_stale") === "clock_stale" && M.keyResultId("ok", "RETURN_NOTICE") === "ok_handback");
const nw = M.secondsToNextWindow(0, 1_700_000_010_000);
check("next window countdown 1..30 s", nw >= 1 && nw <= 30, String(nw));
check("sub-line never names an object", !JSON.stringify(SUBLINES).match(/umbrella|schirm|forgot|vergessen/i));

// ---- Sound Key: synthesise per §11.4 and decode with the browser decoder
const SKm = await import("../soundkey.js");
function crc8(bytes) { return SKm.crc8(bytes); }
function makePayload(tag, code20) {
  const head = ((tag & 0xf) << 20) | (code20 & 0xfffff);
  const bytes = [(head >> 16) & 0xff, (head >> 8) & 0xff, head & 0xff];
  return ((head << 8) | crc8(bytes)) >>> 0;
}
function synth(payload, { pad = 0, noise = 0, gapS = 0.2, lead = 0.13 } = {}) {
  const sr = 16000, N = 1280, ramp = 160;
  const bits = (payload >>> 0).toString(2).padStart(32, "0") + String(pad);
  const tones = [0, 4, 8];
  let prev = 8;
  for (let i = 0; i < 11; i++) { const v = parseInt(bits.slice(i * 3, i * 3 + 3), 2); prev = (prev + 1 + v) % 9; tones.push(prev); }
  const frame = tones.length * N;
  const total = Math.round(lead * sr) + 2 * frame + Math.round(gapS * sr) + 800;
  const x = new Float32Array(total);
  const amp = 0.25; // ~ -12 dBFS
  let seed = 12345;
  const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff - 0.5; };
  for (let copy = 0; copy < 2; copy++) {
    const base = Math.round(lead * sr) + copy * (frame + Math.round(gapS * sr));
    tones.forEach((k, s) => {
      const f = 1000 + 200 * k;
      for (let n = 0; n < N; n++) {
        const e = n < ramp ? 0.5 - 0.5 * Math.cos(Math.PI * n / ramp) : n > N - ramp ? 0.5 - 0.5 * Math.cos(Math.PI * (N - n) / ramp) : 1;
        x[base + s * N + n] += amp * e * Math.sin(2 * Math.PI * f * n / sr);
      }
    });
  }
  if (noise) for (let i = 0; i < x.length; i++) x[i] += noise * rnd();
  return x;
}
const payload = makePayload(7, 0xABCDE);
const dec = SKm.decodePcm(synth(payload));
check("decoder: clean chime -> 2 copies, exact payload", dec.length === 2 && dec.every((p) => p === payload), JSON.stringify(dec.map(SKm.toCode32)));
const noisy = SKm.decodePcm(synth(payload, { noise: 0.25 }));
check("decoder: noisy chime still decodes", noisy.length >= 1 && noisy[0] === payload, JSON.stringify(noisy.map(SKm.toCode32)));
check("decoder: pad bit 1 rejected (§12.2)", SKm.decodePcm(synth(payload, { pad: 1 })).length === 0);
check("toCode32 format", SKm.toCode32(payload) === `0x${payload.toString(16).toUpperCase().padStart(8, "0")}`);

// ---- honesty: no fabricated acks, mock only behind ?devmock=1 with a red banner
check("no ?mock=1 mode", !/get\("mock"\)/.test(app) && !/[?&]mock=1/.test(app));
check("devmock shows the red MOCK banner", /devmock/.test(app) && /mock-banner/.test(app) && /MOCK, not the board/.test(read("i18n.js")));
check("app never synthesises an ack frame", !/kind:\s*"ack"/.test(app) && !/onAck\(\{/.test(app));
check("no token in URLs", !/[?&]token=/.test(read("api.js") + app));
check("mock mode never shows the REAL BOARD badge", /door-kind"\)\.textContent = MOCK \? "MOCK"/.test(app));
check("mock mode never shows REAL BOARD in the corridor tile either", /function boardKind\(\) \{\s*if \(MOCK\) return "mock";/.test(app) && /text: r\.fixture \? t\("fixtureTag"\) : boardKindLabel\(\)/.test(app));
check("the Velxio link (board_link mqtt) is never labelled the real board", /if \(link === "mqtt"\) return "velxio";/.test(app) && /velxio: \{ badge: "simBoardBadge"/.test(app));
// ---- security review (Sat): random borrower sessions, ?api= limited, the board's own sync_stale first
check("borrower sessions: 96 bits from crypto.getRandomValues, no Math.random",
  /new Uint8Array\(12\)/.test(app) && /crypto\.getRandomValues/.test(app) && !/Math\.random/.test(app));
check("?api= only this origin or a loopback backend", /function safeApiBase/.test(app) && /safeApiBase\(params\.get\("api"\)\)/.test(app));
check("sync-stale badge: the board's own field first", /typeof b\.sync_stale === "boolean" \? b\.sync_stale/.test(app));

// ---- cache-busting: every module/style URL carries the same ?v= token
const versions = new Set([...(html + app + read("model.js")).matchAll(/\.(?:js|css)\?v=([0-9.]+[a-z]?)"/g)].map((m) => m[1]));
const unversioned = [...(app + read("model.js")).matchAll(/from "(\.\/[a-z]+\.js)"/g)].map((m) => m[1]);
check("one ?v= token on every module/style URL", versions.size === 1 && unversioned.length === 0, `${[...versions]} ${unversioned}`);

console.log(`\n${passes} passed, ${failures} failed`);
process.exit(failures ? 1 : 0);
