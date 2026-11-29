// HANDOVER PWA (CONTRACTS v1.2). Module URLs carry ?v=1.2.10 (bump it in index.html, app.js and
// model.js together) because the backend serves static files without Cache-Control.
// The board is the only authority: this page asks, shows
// "Requesting…" until the board's ack, and never fabricates an ack. No mock mode except the
// explicit dev flag ?devmock=1, which sends nothing and shows a red "MOCK, not the board" banner.

import { ApiError, HandoverApi } from "./api.js?v=1.2.10";
import { COLORS, DESK_ZONES, I18N, KEY_RESULTS, PATTERN_NAMES, REASONS } from "./i18n.js?v=1.2.10";
import {
  LOAN_STATES, colorOf, countdownOf, deskAlertActive, fill, formatSec, hhmmToMin, keyResultId,
  minToHhmm, normalizeRoom, pickSignpost, presenceText, secondsToNextWindow, sublineOf,
} from "./model.js?v=1.2.10";
import { decodeWavBlob, play as playChime, toCode32 } from "./soundkey.js?v=1.2.10";

const params = new URLSearchParams(location.search);
const ROOM = params.get("room") || "Z.2.11b";
const MOCK = params.get("devmock") === "1";
const VIEWS = ["booker", "calendar", "borrower", "corridor", "staff", "inbox"];
const VIEW_ALIASES = { owner: "booker", guest: "borrower", rooms: "corridor" };
const STALE_MS = 5000;          // > 4 missed 1 Hz heartbeats
const ROOMS_FRESH_MS = 60000;   // fixture list older than this = availability not current
const KEY_ANSWER_MS = 8000;     // wait for the board's key result after playback ends
// security review: a borrower session is the loan's handle, so it is random (96 bits), never a name or
// a guessable bookmark; a ?session= value is only taken if it looks like one of ours
const RANDOM_SESSION_RE = /^s-[A-Za-z0-9_-]{16}$/;
const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]", "::1"]);

/** ?api= may only point at this page's own origin or a loopback backend (a crafted link must never send the
 *  tokens held in this tab to another host). */
function safeApiBase(raw) {
  if (raw === null || raw === "") return "";
  try {
    const u = new URL(raw, location.href);
    if ((u.protocol === "http:" || u.protocol === "https:") && (u.origin === location.origin || LOOPBACK.has(u.hostname))) {
      return u.origin + u.pathname.replace(/\/$/, "");
    }
  } catch { /* not a URL */ }
  console.warn("HANDOVER: ignored ?api= (only this origin or a loopback backend)");
  return "";
}

function defaultApiBase() {
  return safeApiBase(params.get("api")); // "" = same origin: the backend serves this app at "/"
}

function randomSession() {
  const b = new Uint8Array(12);                 // 96 bits
  crypto.getRandomValues(b);
  return `s-${btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_")}`;   // 16 base64url chars
}

function sessionId() {
  const fromUrl = params.get("session");
  if (fromUrl && RANDOM_SESSION_RE.test(fromUrl)) return fromUrl;
  try {
    const saved = sessionStorage.getItem("handover.session");
    if (saved && RANDOM_SESSION_RE.test(saved)) return saved;
    const fresh = randomSession();
    sessionStorage.setItem("handover.session", fresh);
    return fresh;
  } catch {
    return randomSession();
  }
}

const api = new HandoverApi(defaultApiBase());
const $ = (id) => document.getElementById(id);

const S = {
  lang: params.get("lang") === "en" ? "en" : "de",
  view: "booker",
  session: sessionId(),
  sse: "connecting",
  bridge: "unknown",
  board: { room: ROOM, state: "CHECKING", presence: "unknown", boot: null, seq: null, rev: null, booking: null, lease: null },
  boardSeen: false,
  lastStateRx: 0,
  link: null,
  policy: null,
  rooms: [],
  roomsAt: 0,
  pending: null,
  // Outcomes of finished requests. The board's ack can reach SSE before the POST's 202 does, so
  // the outcome is kept and shown when the 202 arrives. request_id is unique per backend run;
  // command ids restart at 2 after every board reboot, so acks are keyed by "boot:id".
  reqOutcome: new Map(),
  ackOutcome: new Map(),
  events: [],
  metrics: null,
  key: { phase: "idle", resultId: null, detail: "", startedAt: 0, keyAtStart: null, timer: null, last: null, stash: [], progress: 0 },
  deskFlags: [],
  handoverSince: null,
  restoredAt: null,
  inbox: { items: [], selected: null, seen: new Set(), available: null, timer: null },
  calendar: { bookings: [], myBookings: [], message: "", busy: false, defaultsSet: false },
  found: loadFound(),
  flagForFound: null,
  notices: [],
  syncStale: false,
  restoredLogAt: null,
};

// ---------------------------------------------------------------- i18n + utilities
const I = () => I18N[S.lang];
const t = (key, vars) => fill(I()[key] ?? I18N.en[key] ?? key, vars);
const other = () => (S.lang === "de" ? "en" : "de");
const clockTime = (ms = Date.now()) => new Date(ms).toTimeString().slice(0, 8);

function announce(text, assertive = false) {
  const node = $(assertive ? "sr-assertive" : "sr-polite");
  node.textContent = "";
  requestAnimationFrame(() => { node.textContent = text; });
}

function reasonText(reason) {
  const r = REASONS[reason];
  return r ? r[S.lang] : (reason || "");
}

function loadFound() {
  try { return JSON.parse(localStorage.getItem("handover.found") || "[]"); } catch { return []; }
}

function saveFound() {
  try { localStorage.setItem("handover.found", JSON.stringify(S.found.slice(-50))); } catch { /* ignore */ }
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of children) if (c !== null && c !== undefined) node.append(c);
  return node;
}

function boardStale() {
  if (MOCK) return false;
  if (!S.boardSeen) return true;
  return Date.now() - S.lastStateRx > STALE_MS;
}

function availabilityFresh() {
  return !MOCK && S.sse === "connected" && Date.now() - S.roomsAt < ROOMS_FRESH_MS && !boardStale();
}

function hasBooking() {
  return Boolean(S.board.booking && S.board.booking.start);
}

// ---------------------------------------------------------------- feedback + pending
function showFeedback(ok, title, detail) {
  const b = $("feedback-banner");
  b.hidden = false;
  b.dataset.tone = ok ? "ok" : "err";
  $("feedback-icon").textContent = ok ? "✓" : "!";
  $("feedback-title").textContent = title;
  $("feedback-detail").textContent = detail || "";
  announce(`${title}. ${detail || ""}`, !ok);
}

function setPending(req) {
  if (S.pending && S.pending.timer) clearTimeout(S.pending.timer);
  S.pending = req;
  const banner = $("pending-banner");
  if (!req) {
    banner.hidden = true;
    $("btn-retry-pending").hidden = true;
    renderControls();
    return;
  }
  banner.hidden = false;
  const checking = req.status === "checking";
  $("pending-text").textContent = checking ? t("stillCheckingMsg") : t("pendingMsg");
  $("btn-retry-pending").hidden = !checking || !req.request_id;
  if (!checking) {
    req.timer = setTimeout(() => {
      if (S.pending && S.pending === req) setPending({ ...req, status: "checking", timer: null });
    }, 6000);
  }
  renderControls();
}

function remember(map, key, value) {
  map.set(key, value);
  if (map.size > 256) map.delete(map.keys().next().value);
}

function showOutcome(o) {
  if (o.status === "failed") {
    const reason = String(o.reason || "failed").replace(/^failed:/, "");
    showFeedback(false, t("requestFailed"), reasonText(reason) || reason);
    return;
  }
  const ok = o.status === "acked" || o.ok === true;
  showFeedback(ok, ok ? t("boardConfirmed") : `${t("boardRefused")} (${o.reason})`, reasonText(o.reason));
}

function trackAccepted(resp, action, role) {
  const reqId = resp.request_id ?? null;
  const cmdId = resp.cmd_id ?? null;
  const early = (reqId !== null && S.reqOutcome.get(Number(reqId)))
    || (cmdId !== null && S.board.boot && S.ackOutcome.get(`${S.board.boot}:${cmdId}`));
  if (early) {
    setPending(null);
    showOutcome(early);
    return;
  }
  setPending({ request_id: reqId, cmd_id: cmdId, boot: S.board.boot || null, action, role, status: resp.status || "pending", timer: null });
}

function apiErrorFeedback(err) {
  const detail = err instanceof ApiError ? `${err.code}: ${err.message}` : String(err && err.message ? err.message : err);
  showFeedback(false, t("requestError"), detail);
}

async function dispatch(action, role, actionParams = {}) {
  if (MOCK) {
    showFeedback(false, "MOCK", t("mockBanner"));
    return;
  }
  if (S.pending) return;
  setPending({ request_id: null, cmd_id: null, action, role, status: "sending", timer: null });
  try {
    trackAccepted(await api.sendAction(ROOM, action, role, actionParams), action, role);
  } catch (err) {
    setPending(null);
    apiErrorFeedback(err);
  }
}

async function directorCall(fn, action) {
  if (MOCK) { showFeedback(false, "MOCK", t("mockBanner")); return; }
  if (S.pending) return;
  setPending({ request_id: null, cmd_id: null, action, role: "director", status: "sending", timer: null });
  try {
    trackAccepted(await fn(), action, "director");
  } catch (err) {
    setPending(null);
    apiErrorFeedback(err);
  }
}

// ---------------------------------------------------------------- event log
function logEvent(type, detail, seq, rev) {
  S.events.unshift({ ts: clockTime(), seq, rev, type, detail });
  if (S.events.length > 60) S.events.pop();
  if (S.view === "staff") renderStaff();
}

// ---------------------------------------------------------------- render: door
// What feeds this page? Never claim the real board / the E84 unless the link says so (found in the
// live Velxio run, Sat 28 Nov). board_link: "mqtt" = the Velxio XIAO simulator; "tcp" (or source
// "simulator") = the host simulator sim/ or firmware/host; "serial" / "tcp-listen" = a real board;
// unknown (no rooms fetch / bridge message yet) = no claim.
function boardKind() {
  if (MOCK) return "mock";
  const link = S.link && S.link.board_link;
  if (link === "mqtt") return "velxio";
  if (link === "tcp" || (S.board && S.board.source === "simulator")) return "hostsim";
  if (link === "serial" || link === "tcp-listen") return "real";
  return "unknown";
}
const KIND_TEXT = {
  real: { badge: "liveBoardBadge", tag: "campusTag", explain: "fixtureExplain", here: "hereLive" },
  velxio: { badge: "simBoardBadge", tag: "campusTagSim", explain: "fixtureExplainSim", here: "hereSim" },
  hostsim: { badge: "hostSimBadge", tag: "campusTagHostSim", explain: "fixtureExplainHostSim", here: "hereHostSim" },
  unknown: { badge: "unknownBoardBadge", tag: "campusTagNeutral", explain: "fixtureExplainUnknown", here: "hereUnknown" },
  mock: { badge: null, tag: "campusTagNeutral", explain: "fixtureExplainMock", here: "hereMock" },
};
function kindText(field, vars) {
  const key = KIND_TEXT[boardKind()][field];
  return key ? t(key, vars) : "MOCK";
}
function boardKindLabel() { return kindText("badge"); }

function renderDoor() {
  const b = S.board;
  const { color } = colorOf(b);
  const c = COLORS[color];
  const door = $("door");
  door.dataset.color = color;
  door.dataset.pattern = c.pattern;
  $("door-icon").textContent = c.icon;
  const simpleState = new Set(["CHECKING", "FREE", "BOOKED_HELD", "OFFERED", "OWNER_READY", "IN_USE"]).has(b.state)
    ? b.booking_status : null;
  const displayWord = simpleState ? bookingStatusText(simpleState) : c[S.lang];
  $("door-word").textContent = displayWord;
  $("door-word-alt").textContent = simpleState ? displayWord : c[other()];
  $("door-word-alt").lang = other();
  $("door-room").textContent = b.room || ROOM;
  // Never claim "real board" for sample data.
  $("door-kind").textContent = MOCK ? "MOCK" : boardKindLabel();
  $("door-kind").dataset.mock = String(MOCK);
  const tag = document.querySelector(".brand-sub");
  if (tag) tag.textContent = kindText("tag");
  $("door-sub").textContent = sublineOf(b, S.lang);

  const bk = b.booking || nextOwnedBooking();
  $("m-booking").textContent = bk && bk.start ? `${bk.start}–${bk.end}${b.claimed ? ` · ${t("claimedYes")}` : ""}` : "—";
  const cd = countdownOf(b);
  $("m-remaining").textContent = cd ? `${formatSec(cd.remaining)}${b.lease && b.lease.until ? ` → ${b.lease.until}` : ""}` : "—";
  $("door-progress-wrap").hidden = !cd;
  if (cd) $("door-progress").value = Math.max(0, Math.min(100, Math.round((cd.remaining / cd.total) * 100)));
  $("m-presence").textContent = `${presenceText(b.presence, I())}${b.local_hold ? ` · ${t("holdSuffix")}` : ""}`;
  $("m-key").textContent = b.key && b.key.last ? b.key.last : "—";

  // Provenance strip: how the observation reached the policy (never hidden).
  const prov = $("prov-source");
  if (MOCK) {
    prov.textContent = "MOCK";
    prov.dataset.mock = "true";
  } else {
    const src = b.source || "—";
    // The Velxio ESP32-S3 target (bridge --mqtt) uses a change-detection heuristic, no NPU: never "+U55".
    // While the link mode is unknown (no rooms fetch yet, or an old bridge) no NPU suffix is claimed.
    const npu = !S.link || !S.link.board_link ? "" : S.link.board_link === "mqtt" ? " HEURISTIC" : "+U55";
    prov.textContent = src === "camera_live_optical" ? (b.scene === "recorded_scene" ? `REC SCENE${npu}` : `LIVE CAM${npu}`)
      : src === "recorded_input_on_board" ? "ONBOARD REC"
      : src === "injected_observation" ? "INJECTED OBS"
      : src === "simulator" ? "HOST SIM" : String(src).toUpperCase();
    prov.dataset.sim = String(src !== "camera_live_optical" && src !== "recorded_input_on_board");
    delete prov.dataset.mock;
  }
  $("prov-clock").textContent = `${b.policy_time ? `${b.policy_time} ` : ""}×${b.clock_scale || 1}`;
  $("prov-rev").textContent = `rev ${b.rev ?? "—"}`;
  // R14: the board's own sync_stale is the authority (it counts time_sync too); the backend's view only
  // when the frame has no such field (older firmware)
  const syncStale = typeof b.sync_stale === "boolean" ? b.sync_stale : (S.syncStale || (b.sync && b.sync.stale === true));
  $("prov-sync").hidden = !syncStale;
  $("prov-sync").textContent = t("syncStaleBadge");
  const stale = boardStale() && S.boardSeen;
  $("prov-stale").hidden = !stale;
  $("prov-stale").textContent = t("staleBadge");

  renderSignposts();
  renderConn();
  renderStaleBanner();
  document.title = `${c[S.lang]} · ${b.room || ROOM} | HANDOVER`;
}

function renderConn() {
  const pill = $("conn-pill");
  if (MOCK) {
    pill.dataset.status = "mock";
    $("conn-label").textContent = t("connMock");
  } else if (S.sse === "connected" && S.bridge !== "serial_lost" && !boardStale()) {
    pill.dataset.status = "connected";
    $("conn-label").textContent = t("connConnected");
  } else if (S.sse === "connected") {
    pill.dataset.status = "error";
    $("conn-label").textContent = t("connBridgeLost");
  } else {
    pill.dataset.status = S.sse === "connecting" ? "connecting" : "error";
    $("conn-label").textContent = S.sse === "connecting" ? t("connConnecting") : t("connOffline");
  }
}

function renderStaleBanner() {
  const banner = $("stale-banner");
  const stale = S.boardSeen && boardStale();
  banner.hidden = !stale;
  if (stale) banner.textContent = t("staleBanner", { n: Math.round((Date.now() - S.lastStateRx) / 1000) });
}

function renderSignposts() {
  const fresh = availabilityFresh();
  const pick = fresh ? pickSignpost(S.rooms, ROOM) : null;
  const text = !fresh ? t("signpostHidden")
    : pick ? `${t("signpostPrefix")} ${pick.room}${pick.step_free ? ` · ${t("stepFree")}` : ""}${pick.distance ? ` · ${pick.distance}` : ""}${pick.fixture ? ` (${t("fixtureTag")})` : ""}`
    : t("signpostNone");
  // The signpost is hidden when availability is stale (only a short notice stays).
  $("door-signpost").textContent = text;
  $("door-signpost").dataset.hidden = String(!fresh);
  $("corridor-signpost").textContent = text;
  $("borrow-signpost-desc").textContent = text;
  $("btn-jump-corridor").hidden = !fresh;
}

// ---------------------------------------------------------------- render: booker
function renderBooker() {
  const b = S.board;
  const bk = b.booking;
  $("booker-title").textContent = t("yourBooking", { room: ROOM });
  $("booker-detail").textContent = bk && bk.start ? `${bk.start}–${bk.end}${bk.lend_ok === false ? " · lend_ok: off" : ""}` : t("noBooking");
  if (!b.booking && bk && bk.start) {
    const now = hhmmToMin(b.policy_time);
    const start = hhmmToMin(bk.start);
    const mins = now !== null && start !== null ? Math.max(0, start - now) : null;
    $("booker-detail").textContent = `${bk.start}-${bk.end} · ${mins === null ? t("bookingUpcoming") : t("bookingStartsIn", { n: mins })}`;
  }
  const claimed = $("booker-claimed");
  claimed.textContent = b.claimed ? t("claimedYes") : t("claimedNo");
  claimed.dataset.on = String(Boolean(b.claimed));
  $("booker-handover").hidden = b.state !== "HANDOVER_CHECK";
  const inLoan = LOAN_STATES.has(b.state);
  // §12.9 item 5: without a desk baseline nothing may claim the desk was checked.
  $("release-hint").textContent = inLoan ? t("releaseBlockedLoan")
    : (b.desk && b.desk.status === "no_baseline" ? t("releaseHintNoDesk") : t("releaseHint"));
  renderKeyStatus();
}

function nextOwnedBooking() {
  const now = hhmmToMin(S.board.policy_time);
  return S.calendar.myBookings
    .filter((entry) => entry.status === "booked" && hhmmToMin(entry.end) !== null && (now === null || hhmmToMin(entry.end) > now))
    .sort((a, b) => (hhmmToMin(a.start) ?? 1440) - (hhmmToMin(b.start) ?? 1440))[0] || null;
}

function renderKeyStatus() {
  const k = S.key;
  const box = $("key-status");
  const prog = $("key-progress");
  box.hidden = k.phase === "idle";
  prog.hidden = k.phase !== "playing";
  prog.value = Math.round(k.progress * 100);
  let text = "", tone = "info";
  if (k.phase === "fetching") text = t("keyFetching");
  else if (k.phase === "playing") text = t("keyPlaying");
  else if (k.phase === "waiting") text = t("keyWaiting");
  else if (k.phase === "result" && k.resultId) {
    let id = k.resultId;
    if (id === "ok" && S.board.state === "RETURN_NOTICE") id = "ok_handback";
    const r = KEY_RESULTS[id] || KEY_RESULTS.invalid;
    tone = r.tone;
    const wait = id === "replay" ? secondsToNextWindow(k.last ? k.last.serverOffsetMs : api.lastServerOffsetMs) : null;
    text = fill(r[S.lang], { n: wait });
    if (k.detail) text += ` (${k.detail})`;
  } else if (k.phase === "error") {
    tone = "err";
    text = k.detail;
  }
  box.dataset.tone = tone;
  const p = $("key-status-text");
  if (p.textContent !== text) p.textContent = text;
}

function setKey(phase, extra = {}) {
  Object.assign(S.key, { phase }, extra);
  renderKeyStatus();
  renderControls();
}

function finishKey(resultId, detail = "") {
  if (S.key.timer) clearTimeout(S.key.timer);
  S.key.timer = null;
  setKey("result", { resultId, detail });
  const r = KEY_RESULTS[resultId] || KEY_RESULTS.invalid;
  announce($("key-status-text").textContent, r.tone === "err");
}

// Velxio demo link: when this page was opened from the Velxio tab by esp32_velxio/tools/velxio_page_helpers.js
// (?velxio=1), the simulator has no air path, so the chime the phone plays is also handed, as the same WAV,
// to the simulated board's microphone. Only to an opener on velxio.dev; the board decodes and checks it.
const VELXIO_ORIGIN = "https://velxio.dev";
const VELXIO_LINK = new URLSearchParams(location.search).get("velxio") === "1";
async function forwardChimeToVelxio(blob) {
  if (!VELXIO_LINK || !window.opener || window.opener.closed) return;
  try { window.opener.postMessage({ type: "handover-chime", wav: await blob.arrayBuffer() }, VELXIO_ORIGIN); } catch { /* the tab is gone */ }
}

async function playAndAwait(chime) {
  S.key.last = chime;
  setKey("playing", { startedAt: Date.now(), keyAtStart: S.board.key ? S.board.key.at_ms : null, progress: 0, resultId: null, detail: "" });
  announce(t("keyPlaying"));
  forwardChimeToVelxio(chime.blob);
  try {
    await playChime($("sk-audio"), chime.blob, (cur, dur) => {
      S.key.progress = dur > 0 ? cur / dur : 0;
      $("key-progress").value = Math.round(S.key.progress * 100);
    });
  } catch (err) {
    setKey("error", { detail: t("keyNoAudio", { err: err && err.message ? err.message : "?" }) });
    return;
  }
  chime.playedAt = Date.now();
  if (S.key.phase === "playing") {
    setKey("waiting");
    S.key.timer = setTimeout(() => { if (S.key.phase === "waiting") finishKey("no_answer"); }, KEY_ANSWER_MS);
  }
}

async function imHere() {
  if (MOCK) { showFeedback(false, "MOCK", t("mockBanner")); return; }
  if (VELXIO_LINK && (!window.opener || window.opener.closed)) {
    finishKey("unavailable", "This phone is not linked to the Velxio board. Open it from the Presenter screen.");
    return;
  }
  setKey("fetching", { resultId: null, detail: "" });
  let chime;
  try {
    chime = await api.fetchChime(ROOM, "owner");
  } catch (err) {
    const detail = err instanceof ApiError ? `${err.code}${err.message && err.message !== err.code ? `: ${err.message}` : ""}` : String(err.message || err);
    if (err instanceof ApiError && (err.status === 404 || err.status === 501)) finishKey("unavailable", detail);
    else if (err instanceof ApiError && err.status === 429) finishKey("cooldown", detail);
    else finishKey("unavailable", detail);
    return;
  }
  await playAndAwait(chime);
}

function onKeyResult(reason) {
  if (!["playing", "waiting"].includes(S.key.phase)) return;
  finishKey(keyResultId(reason, S.board.state));
}

// ---------------------------------------------------------------- render: borrower
function renderBorrower() {
  const b = S.board;
  const mine = Boolean(b.lease && b.lease.session === S.session);
  const showLoan = mine && (LOAN_STATES.has(b.state) || b.state === "DESK_CHECK");
  $("loan-card").hidden = !showLoan;
  $("borrow-card").hidden = showLoan;

  const bk = b.booking || {};
  $("term2").textContent = t("term2", { end: bk.end || "—" });
  $("dur-legend").textContent = t("durationLegend", { dial: b.dial_min || 20 });
  const now = hhmmToMin(b.policy_time);
  const end = hhmmToMin(bk.end);
  for (const small of document.querySelectorAll(".dur-until")) {
    const d = Number(small.dataset.min);
    small.textContent = now !== null ? t("untilPreview", { until: minToHhmm(end !== null ? Math.min(now + d, end) : now + d) }) : "";
  }

  if (showLoan) {
    const cd = countdownOf(b);
    if (b.state === "RETURN_NOTICE") {
      $("loan-big").textContent = t("noticeRunning", { t: formatSec(b.notice_remaining_s) });
    } else if (b.state === "HANDOVER_CHECK") {
      $("loan-big").textContent = t("handoverRunning");
    } else {
      $("loan-big").textContent = t("lentUntil", { until: (b.lease && b.lease.until) || "—" });
    }
    $("loan-sub").textContent = cd ? t("lentRemaining", { t: formatSec(cd.remaining) }) : "";
    $("loan-progress").hidden = !cd;
    if (cd) $("loan-progress").value = Math.round((cd.remaining / cd.total) * 100);
  }

  // Desk check callout (coral). Wording per §12.7: a change in a desk zone, never an object.
  const alert = deskAlertActive(b);
  $("desk-callout").hidden = !alert;
  if (alert) {
    const zone = (b.desk && b.desk.zone) || "window";
    $("desk-title").textContent = b.desk && b.desk.status === "no_baseline"
      ? t("deskNoBaseline")
      : t("deskTitle", { zone: (DESK_ZONES[zone] || DESK_ZONES.window)[S.lang] });
    for (const z of ["window", "center", "door"]) $(`svg-zone-${z}`).classList.toggle("is-alert", zone === z);
  }
}

// ---------------------------------------------------------------- render: controls (enable/disable)
function renderControls() {
  const b = S.board;
  const busy = Boolean(S.pending) || MOCK;
  const keyBusy = ["fetching", "playing", "waiting"].includes(S.key.phase);
  const booking = hasBooking();
  const inLoan = LOAN_STATES.has(b.state);
  const mine = Boolean(b.lease && b.lease.session === S.session);

  $("btn-im-here").disabled = MOCK || keyBusy || !booking;
  $("btn-no-sound").disabled = busy || !booking;
  // R11: "on my way" also counts while the room is OFFERED but not yet borrowed (late reply to the email).
  // R2/R11: the extension is anchored at the booking start; past start + grace_s + on_way_s it changes nothing.
  const pol = S.policy || {};
  const nowMin = hhmmToMin(b.policy_time), startMin = hhmmToMin(b.booking && b.booking.start);
  const onWayOver = b.state === "OFFERED" && nowMin !== null && startMin !== null
    && nowMin >= startMin + ((pol.grace_s ?? 600) + (pol.on_way_s ?? 600)) / 60;
  $("btn-on-way").disabled = busy || !["BOOKED_HELD", "OFFERED"].includes(b.state) || Boolean(b.claimed) || onWayOver;
  $("btn-release").disabled = busy || !booking || inLoan || !["BOOKED_HELD", "OFFERED", "OWNER_READY"].includes(b.state);
  $("btn-take-over").disabled = busy || b.state !== "HANDOVER_CHECK";
  $("btn-extend").disabled = busy || b.state !== "HANDOVER_CHECK";

  const terms = $("chk-terms").checked;
  const offered = b.state === "OFFERED";
  const lentOther = inLoan && !mine;
  $("btn-borrow").disabled = busy || !terms || !(offered || lentOther);
  const hint = $("borrow-hint");
  hint.textContent = S.pending ? t("pendingMsg")
    : !terms ? t("borrowNeedTerms")
    : offered ? t("borrowReady")
    : lentOther ? t("borrowLentOther")
    : b.local_hold ? reasonText("local_hold")
    : b.presence === "unknown" ? reasonText("sensor_unknown")
    : t("borrowNotOffered");
  $("btn-still-here").disabled = busy;
  $("btn-still-here-2").disabled = busy;
  $("btn-left").disabled = busy || !inLoan || !mine;
  $("btn-desk-checked").disabled = busy || b.state !== "DESK_CHECK";

  $("btn-clear-hold").disabled = busy || !b.local_hold || !api.hasToken("staff");

  const dir = api.hasToken("director") && !MOCK;
  $("dir-fields").disabled = !dir;
  $("director-locked").hidden = dir || MOCK;
}

// ---------------------------------------------------------------- render: corridor
function renderCorridor() {
  $("fixture-explain").textContent = kindText("explain", { room: ROOM });
  const stepOnly = $("chk-stepfree").checked;
  const live = {
    room: ROOM, label: "", seats: null, fixture: false, distance: kindText("here"),
    step_free: Boolean(S.link && S.link.step_free === true), st: S.board,
  };
  const all = [live, ...S.rooms.filter((r) => r.room !== ROOM)].filter((r) => !stepOnly || r.step_free);
  const list = $("corridor-list");
  list.replaceChildren();
  if (!all.length) list.append(el("li", { class: "muted", text: t("roomsEmpty") }));
  for (const r of all) {
    const { color } = colorOf(r.st);
    const c = COLORS[color];
    const head = el("div", { class: "room-tile-head" },
      el("span", { class: "tile-icon", "aria-hidden": "true", text: c.icon }),
      el("p", { class: "room-tile-word" }, c[S.lang], el("small", { lang: other(), text: c[other()] })));
    const body = el("div", { class: "room-tile-body" },
      el("div", { class: "room-tile-top" },
        el("strong", { class: "mono", text: r.room }),
        el("span", { class: `pill ${r.fixture ? "pill-fixture" : "pill-live"}`, text: r.fixture ? t("fixtureTag") : boardKindLabel() })),
      el("span", { text: sublineOf(r.st, S.lang) }),
      el("div", { class: "room-tile-top" },
        el("span", { class: "muted", text: [r.distance, r.seats ? `${r.seats} ${t("seats")}` : ""].filter(Boolean).join(" · ") }),
        r.step_free ? el("span", { class: "pill pill-stepfree", text: t("stepFree") }) : null),
      !r.fixture && boardStale() && S.boardSeen ? el("span", { class: "tag-warn", text: t("staleBadge") }) : null);
    list.append(el("li", { class: "room-tile", "data-color": color, "data-pattern": c.pattern }, head, body));
  }
  const legend = $("legend-list");
  if (!legend.childElementCount || legend.dataset.lang !== S.lang) {
    legend.replaceChildren();
    for (const [name, c] of Object.entries(COLORS)) {
      legend.append(el("li", { class: "legend-item" },
        el("span", { class: "legend-swatch", "data-color": name, "data-pattern": c.pattern, "aria-hidden": "true", text: c.icon }),
        el("span", {}, el("strong", { text: `${c.de} · ${c.en}` }), el("br"), el("small", { class: "muted", text: PATTERN_NAMES[c.pattern][S.lang] }))));
    }
    legend.dataset.lang = S.lang;
  }
}

// ---------------------------------------------------------------- render: staff
function renderStaff() {
  const b = S.board;
  const m = S.metrics || {};
  $("kpi-reclaimed").textContent = `${m.reclaimed_min ?? 0} min`;
  $("kpi-desk").textContent = String(m.desk_checks_resolved ?? 0);
  $("kpi-conflicts").textContent = String(m.conflicts ?? 0);

  $("restored-banner").hidden = !S.restoredAt;
  if (S.restoredAt) $("restored-banner").textContent = t("restoredBanner", { t: S.restoredLogAt || clockTime(S.restoredAt) });

  const nl = $("notice-list");
  nl.replaceChildren();
  if (!S.notices.length) nl.append(el("li", { class: "muted", text: t("noticesNone") }));
  for (const n of S.notices.slice(-8).reverse()) {
    nl.append(el("li", { class: "flag-item", "data-open": String(/fail|conflict/.test(n.kind || "")) },
      el("span", {}, el("strong", { class: "mono", text: n.kind || "notice" }), " · ",
        n[`text_${S.lang}`] || n.text_en || n.text || "", " · ", clockTime(n.created_ms || Date.now()))));
  }
  // a manual restore only makes sense while the board is CHECKING (after a reset); elsewhere a mis-click
  // would put a red error banner on every connected device, phones on stage included
  $("btn-restore").disabled = MOCK || Boolean(S.pending) || !api.hasToken("director") || b.state !== "CHECKING";

  $("hold-status").textContent = b.local_hold ? t("holdActive") : t("holdNone");

  const ul = $("unresolved-list");
  ul.replaceChildren();
  if (b.state === "HANDOVER_CHECK") {
    const dir = api.hasToken("director") && !MOCK;
    ul.append(el("div", { class: "flag-item", "data-open": "true" },
      el("span", { text: t("unresolvedItem", { t: S.handoverSince ? clockTime(S.handoverSince) : "—" }) }),
      el("div", { class: "action-row" },
        el("button", { type: "button", class: "btn-primary", disabled: !dir || Boolean(S.pending), text: t("btnTakeOver"),
          onclick: () => dispatch("resolve_handover", "director", { outcome: "owner_takes_over" }) }),
        el("button", { type: "button", class: "btn-secondary", disabled: !dir || Boolean(S.pending), text: t("btnExtend"),
          onclick: () => dispatch("resolve_handover", "director", { outcome: "borrower_extends" }) }))));
  } else {
    ul.append(el("p", { class: "muted", text: t("unresolvedNone") }));
  }

  const flags = $("desk-flags");
  flags.replaceChildren();
  if (!S.deskFlags.length) flags.append(el("li", { class: "muted", text: t("deskFlagsNone") }));
  for (const f of S.deskFlags.slice().reverse()) {
    const zone = (DESK_ZONES[f.zone] || DESK_ZONES.window)[S.lang];
    const recorded = S.found.some((x) => x.flag_id === f.id);
    flags.append(el("li", { class: "flag-item", "data-open": String(f.status === "open") },
      el("span", {}, el("strong", { text: t("deskFlagItem", { zone, t: clockTime(f.at) }) }), " · ",
        f.status === "open" ? t("deskFlagOpen") : t("deskFlagResolved", { by: f.by || "?" })),
      el("button", { type: "button", class: "btn-outline", disabled: recorded, text: t("btnConfirmFound"),
        onclick: () => openFoundDialog(f) })));
  }

  const fl = $("found-list");
  fl.replaceChildren();
  if (!S.found.length) fl.append(el("li", { class: "muted", text: t("foundNone") }));
  for (const r of S.found.slice().reverse()) {
    fl.append(el("li", { class: "flag-item" },
      el("span", { text: `${r.room} · ${(DESK_ZONES[r.zone] || DESK_ZONES.window)[S.lang]} · ${r.category} · ${new Date(r.confirmed_at).toLocaleString(S.lang === "de" ? "de-AT" : "en-GB")}` })));
  }

  const tbody = $("event-log-body");
  tbody.replaceChildren();
  for (const row of S.events.slice(0, 25)) {
    tbody.append(el("tr", {},
      el("td", { class: "mono", text: row.ts }),
      el("td", { class: "mono", text: `${row.seq ?? "—"} / ${row.rev ?? "—"}` }),
      el("td", { class: "mono", text: row.type }),
      el("td", { text: row.detail })));
  }
}

function openFoundDialog(flag) {
  S.flagForFound = flag;
  $("found-flag-desc").textContent = t("deskFlagItem", { zone: (DESK_ZONES[flag.zone] || DESK_ZONES.window)[S.lang], t: clockTime(flag.at) });
  $("found-confirm").checked = false;
  $("found-dialog").showModal();
}

// ---------------------------------------------------------------- render: inbox
function msgId(m, i) { return String(m.id ?? m.message_id ?? `${m.subject || ""}-${m.created_at || m.ts || i}`); }
function msgTime(m) {
  const v = m.created_ms ?? m.created_at ?? m.created ?? m.ts ?? m.sent_at ?? m.time ?? null;
  if (v === null) return "";
  const ms = typeof v === "number" ? (v > 1e12 ? v : v * 1000) : Date.parse(v);
  return Number.isNaN(ms) ? String(v) : clockTime(ms);
}
function msgBody(m) { return m.body ?? m.text ?? m.text_body ?? m.plain ?? ""; }
// Absolute http(s) links pass through unchanged (links come from the backend). A relative link
// never leaves the backend's origin: "//host", "\host", "\t//host" etc. resolve to a same-origin
// path, and anything that would leave the origin (or fails to parse) becomes "#".
function absUrl(u) {
  const s = String(u);
  if (/^https?:\/\//i.test(s)) return s;
  const base = new URL(api.baseUrl || location.origin, location.href);
  let url;
  try { url = new URL(s.replace(/^[\s\/\\]+/, ""), base.href.replace(/\/?$/, "/")); } catch { return "#"; }
  return url.origin === base.origin ? url.href : "#";
}
function msgLinks(m) {
  const links = [];
  const raw = Array.isArray(m.links) ? m.links : (m.actions && Array.isArray(m.actions) ? m.actions : []);
  for (const l of raw) {
    // Prefer the relative path: same origin as this page, whatever base_url the backend assumed.
    const url = typeof l === "string" ? l : (l.path || l.url || l.href || l.link);
    if (url) links.push({ url, used: Boolean(l && l.used), label: (typeof l === "object" && (l.label || l.text || l.action)) || url });
  }
  if (!links.length) {
    for (const match of String(msgBody(m)).matchAll(/(https?:\/\/[^\s<>"]+|\/(?:m|magic|api\/magic)\/[^\s<>"]+)/g)) {
      links.push({ url: match[1], label: match[1] });
    }
  }
  return links;
}

function renderInbox() {
  const ib = S.inbox;
  const list = $("inbox-list");
  list.replaceChildren();
  if (ib.available === false) {
    list.append(el("li", { class: "muted", text: t("inboxUnavailable") }));
  } else if (!ib.items.length) {
    list.append(el("li", { class: "muted", text: t("inboxEmpty") }));
  }
  ib.items.forEach((m, i) => {
    const id = msgId(m, i);
    list.append(el("li", {}, el("button", {
      type: "button", class: "inbox-item", "aria-current": String(ib.selected === id), "data-unread": String(!ib.seen.has(id)),
      onclick: () => { ib.selected = id; ib.seen.add(id); renderInbox(); },
    }, el("span", { class: "subj", text: m.subject || "(no subject)" }),
      el("span", { class: "meta", text: [m.to, msgTime(m)].filter(Boolean).join(" · ") }))));
  });
  const unread = ib.items.filter((m, i) => !ib.seen.has(msgId(m, i))).length;
  $("inbox-count").hidden = unread === 0;
  $("inbox-count").textContent = String(unread);

  const detail = $("inbox-detail");
  const idx = ib.items.findIndex((m, i) => msgId(m, i) === ib.selected);
  detail.replaceChildren();
  if (idx < 0) {
    detail.append(el("p", { class: "muted", text: t("inboxSelect") }));
    return;
  }
  const m = ib.items[idx];
  detail.append(
    el("h3", { text: m.subject || "(no subject)" }),
    el("p", { class: "muted", text: `${t("inboxTo")}: ${m.to || "—"}${msgTime(m) ? ` · ${msgTime(m)}` : ""}` }),
    el("pre", { class: "inbox-body", text: msgBody(m) || (m.html ? m.html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim() : "") }));
  const links = msgLinks(m);
  if (links.length) {
    const row = el("div", { class: "inbox-links" });
    for (const l of links) row.append(el("a", { class: "link-btn", href: absUrl(l.url), target: "_blank", rel: "noopener noreferrer", text: l.used ? `${l.label} (${t("linkUsed")})` : l.label }));
    detail.append(row, el("p", { class: "hint-text", text: t("inboxLinkNote") }));
  }
}

async function refreshInbox() {
  if (MOCK) return;
  try {
    const items = await api.fetchInbox();
    const when = (m) => Number(m.created_ms) || Date.parse(m.created_at || "") || Number(m.id) || 0;
    items.sort((a, b) => when(b) - when(a));
    const before = S.inbox.items.length;
    S.inbox.items = items;
    S.inbox.available = true;
    if (items.length > before && before > 0) announce(`${t("inboxHeading")}: ${items[0].subject || ""}`);
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 405)) S.inbox.available = false;
  }
  renderInbox();
}

// ---------------------------------------------------------------- render: judge drawer
function renderTelemetry() {
  const b = S.board;
  const { color, derived } = colorOf(b);
  const n = (v, unit = "") => (typeof v === "number" ? `${v}${unit}` : "—");
  $("tel-infer").textContent = n(b.infer_ms, " ms");
  $("tel-mask").textContent = typeof b.mask_pct === "number" ? `${b.mask_pct.toFixed(2)} %` : "—";
  $("tel-age").textContent = b.sensor_age_ms === null ? "null (no valid observation)" : n(b.sensor_age_ms, " ms");
  $("tel-frame").textContent = n(b.frame_id);
  $("tel-boot").textContent = b.boot || "—";
  $("tel-seq-rev").textContent = `${b.seq ?? "—"} / ${b.rev ?? "—"}`;
  $("tel-source").textContent = `${b.source || "—"} / ${b.scene || "—"}`;
  $("tel-key").textContent = b.key ? `${b.key.last ?? "—"} / ${b.key.at_ms ?? "—"}` : "—";
  $("tel-color").textContent = `${b.state} / ${color}${derived ? ` (${t("derivedNote")})` : ""}`;
  $("tel-claimed").textContent = `${b.claimed === undefined ? "—" : String(b.claimed)} / ${b.presence || "—"}`;
  $("tel-desk").textContent = `${String(Boolean(b.local_hold))} / ${b.desk ? `${b.desk.zone} (${b.desk.status})` : "—"}`;
  $("tel-clock").textContent = `${b.policy_time || "—"} / ×${b.clock_scale || 1} / ${b.dial_min ?? "—"} min`;
  const age = S.lastStateRx ? `${Math.round((Date.now() - S.lastStateRx) / 100) / 10} s` : "—";
  $("tel-link").textContent = `${S.bridge} / sse ${S.sse} / state age ${age}`;
}

// ---------------------------------------------------------------- render all
function renderAll() {
  renderDoor();
  renderBooker();
  renderCalendar();
  renderBorrower();
  renderControls();
  if (S.view === "corridor") renderCorridor();
  if (S.view === "staff") renderStaff();
  if (S.view === "inbox") renderInbox();
  if ($("judge-dialog").open) renderTelemetry();
}

function applyLanguage() {
  document.documentElement.lang = S.lang;
  $("btn-lang-de").setAttribute("aria-pressed", String(S.lang === "de"));
  $("btn-lang-en").setAttribute("aria-pressed", String(S.lang === "en"));
  for (const node of document.querySelectorAll("[data-i18n]")) {
    const key = node.getAttribute("data-i18n");
    if (I()[key] !== undefined) node.textContent = I()[key];
  }
  for (const node of document.querySelectorAll("[data-i18n-aria]")) {
    const key = node.getAttribute("data-i18n-aria");
    if (I()[key] !== undefined) node.setAttribute("aria-label", I()[key]);
  }
  renderAll();
  renderCorridor();
  renderStaff();
  renderInbox();
}

// ---------------------------------------------------------------- incoming frames
function onState(frame) {
  if (!frame || typeof frame !== "object" || frame.fixture) return;
  if (frame.room && frame.room !== ROOM) return;
  const prev = S.board;
  const prevColor = colorOf(prev).color;
  S.board = { ...frame };
  S.boardSeen = true;
  S.lastStateRx = Date.now();
  if (frame.state === "HANDOVER_CHECK" && prev.state !== "HANDOVER_CHECK") S.handoverSince = Date.now();
  if (frame.state !== "HANDOVER_CHECK") S.handoverSince = null;
  // A key result also shows in the state frame (key.last + at_ms), in case the evt was missed.
  if (["playing", "waiting"].includes(S.key.phase) && frame.key && frame.key.at_ms !== S.key.keyAtStart && frame.key.last && frame.key.last !== "none") {
    onKeyResult(frame.key.last);
  }
  const color = colorOf(S.board).color;
  if (frame.state !== prev.state || color !== prevColor) {
    const c = COLORS[color];
    announce(`${ROOM}: ${c[S.lang]}. ${sublineOf(S.board, S.lang)}`, color === "coral" || color === "amber");
    logEvent("state", `${prev.state} → ${frame.state} (${color})`, frame.seq, frame.rev);
    refreshMetrics();
  }
  if (deskAlertActive(S.board) && !S.deskFlags.some((f) => f.status === "open")) {
    S.deskFlags.push({ id: `${frame.boot || "b"}-${frame.seq}`, zone: (frame.desk && frame.desk.zone) || "window", at: Date.now(), status: "open" });
  }
  renderAll();
}

function onAck(ack) {
  if (!ack || typeof ack !== "object") return;
  const outcome = { status: ack.ok ? "acked" : "refused", ok: Boolean(ack.ok), reason: ack.reason };
  if (ack.id !== undefined && ack.id !== null && ack.boot) remember(S.ackOutcome, `${ack.boot}:${ack.id}`, outcome);
  const p = S.pending;
  if (p && p.cmd_id !== null && Number(ack.id) === Number(p.cmd_id) && (!p.boot || !ack.boot || p.boot === ack.boot)) {
    setPending(null);
    showOutcome(outcome);
  }
  logEvent("ack", `id=${ack.id} ok=${ack.ok} ${ack.reason || ""}`, ack.seq, ack.rev);
}

function onRequest(req) {
  if (!req || typeof req !== "object") return;
  const terminal = ["acked", "refused", "failed"].includes(req.status);
  if (terminal && req.request_id !== undefined && req.request_id !== null) {
    remember(S.reqOutcome, Number(req.request_id), { status: req.status, ok: req.ok, reason: req.reason });
  }
  if (req.status === "acked" && req.action === "sync_policy" && req.params && req.params.restore) {
    S.restoredAt = Date.now();
    if (S.view === "staff") renderStaff();
  }
  const p = S.pending;
  if (!p || p.request_id === null || Number(req.request_id) !== Number(p.request_id)) return;
  if (p.cmd_id === null && req.cmd_id !== undefined) p.cmd_id = req.cmd_id;
  if (req.status === "checking") setPending({ ...p, status: "checking", timer: null });
  else if (terminal) {
    setPending(null);
    showOutcome(req);
  }
}

function onEvt(evt) {
  if (!evt || typeof evt !== "object") return;
  const type = evt.type || "evt";
  const bits = [];
  for (const k of ["zone", "reason", "booking", "by", "clip", "source"]) if (evt[k] !== undefined) bits.push(`${k}=${evt[k]}`);
  logEvent(type, bits.join(" "), evt.seq, evt.rev);
  if (type === "key_ok") onKeyResult("ok");
  else if (type === "key_bad") onKeyResult(evt.reason);
  else if (type === "restored") S.restoredAt = Date.now();
  else if (type === "desk_changed") {
    S.deskFlags.push({ id: `${evt.boot || "b"}-${evt.seq}`, zone: evt.zone || "window", at: Date.now(), status: "open" });
    announce(t("deskTitle", { zone: (DESK_ZONES[evt.zone] || DESK_ZONES.window)[S.lang] }), true);
  } else if (type === "desk_resolved") {
    for (const f of S.deskFlags) if (f.status === "open") { f.status = "resolved"; f.by = evt.by || "?"; }
  } else if (type === "no_show_suspected" || type === "early_leave_suspected") {
    setTimeout(refreshInbox, 800);
  } else if (type === "scenario_reset" || type === "boot") {
    S.deskFlags = S.deskFlags.filter((f) => f.status !== "open");
  }
  if (S.view === "staff") renderStaff();
}

function onNotice(n, replayed = false) {
  if (!n || typeof n !== "object") return;
  S.notices.push(n);
  if (S.notices.length > 50) S.notices.shift();
  if (n.kind === "restored") {
    S.restoredAt = n.created_ms || Date.now();
    const m = /at ([0-9:]+)/.exec(n.text_en || "");
    S.restoredLogAt = m ? m[1] : null;
  }
  logEvent("notice", `${n.kind}: ${n[`text_${S.lang}`] || n.text_en || ""}`, null, null);
  if (!replayed && (n.kind === "restore_failed" || n.kind === "writeback_conflict" || n.kind === "writeback_reverted")) {
    showFeedback(false, n.kind, n[`text_${S.lang}`] || n.text_en || "");
  }
  if (S.view === "staff") renderStaff();
}

function onBridge(msg) {
  if (!msg || typeof msg !== "object") return;
  S.bridge = msg.bridge || S.bridge;
  // The bridge names its board link in "connected"/"serial_lost": use it at once, not on the next rooms poll.
  if (typeof msg.link === "string") S.link = { ...(S.link || {}), board_link: msg.link };
  if (msg.bridge === "board_unbound") {
    if (S.pending) {
      setPending(null);
      showFeedback(false, t("requestFailed"), reasonText("board_reset"));
    }
  }
  logEvent("bridge", `${msg.bridge || "?"}${msg.boot ? ` boot=${String(msg.boot).slice(0, 8)}…` : ""}`, S.board.seq, S.board.rev);
  renderDoor();
}

async function refreshRooms() {
  if (MOCK) return;
  try {
    const rooms = await api.fetchRooms();
    if (!Array.isArray(rooms)) return;
    S.rooms = rooms.map(normalizeRoom);
    S.roomsAt = Date.now();
    const live = rooms.find((r) => (r.room || r.id) === ROOM);
    if (live) {
      S.link = { ...(live.link || {}), step_free: live.step_free };
      S.policy = (live.policy && live.policy.policy) || null;   // the acked sync_policy's policy params
      S.syncStale = Boolean(live.sync && live.sync.sync_stale);
      if (live.booking_status) S.board = { ...S.board, booking_status: live.booking_status };
      if (!S.boardSeen && live.state && typeof live.state === "object" && live.link && !live.link.stale) onState(live.state);
    }
  } catch { /* SSE + the next poll will retry */ }
  if (S.view === "corridor") renderCorridor();
  renderSignposts();
  renderDoor();   // the badge/header follow the link mode
}

async function refreshMetrics() {
  if (MOCK) return;
  const m = await api.fetchMetrics();
  if (m && typeof m === "object") S.metrics = m;
  if (S.view === "staff") renderStaff();
}

// ---------------------------------------------------------------- director: Sound Key helpers
function windowOf(chime, nowMs = Date.now()) {
  const off = chime.serverOffsetMs || 0;
  return { fetched: Math.floor((chime.fetchedAt + off) / 30000), now: Math.floor((nowMs + off) / 30000) };
}

function directorMsg(text, ok = true) {
  $("director-msg").textContent = text;
  if (!ok) announce(text, true);
}

async function directorInjectHeard() {
  const chime = S.key.last;
  if (!chime) { directorMsg(t("keyNoChimeYet"), false); return; }
  let payloads;
  try { payloads = await decodeWavBlob(chime.blob); } catch { payloads = []; }
  if (!payloads.length) { directorMsg(t("keyDecodeFail"), false); return; }
  // The exact code the played chime carried, decoded in this browser: no key material here.
  const code32 = toCode32(payloads[0]);
  directorMsg(`inject_key ${code32} (injected_observation)`);
  if (!["playing", "waiting"].includes(S.key.phase)) setKey("waiting", { keyAtStart: S.board.key ? S.board.key.at_ms : null, resultId: null, detail: "" });
  if (S.key.timer) clearTimeout(S.key.timer);
  S.key.timer = setTimeout(() => { if (S.key.phase === "waiting") finishKey("no_answer"); }, KEY_ANSWER_MS);
  await directorCall(() => api.injectKey({ code32 }), "inject_key");
}

async function directorStash() {
  try {
    const chime = await api.fetchChime(ROOM, api.hasToken("owner") ? "owner" : "director");
    S.key.stash.push(chime);
    directorMsg(`${t("btnStashChime")}: ${clockTime(chime.fetchedAt)}`);
  } catch (err) { apiErrorFeedback(err); }
}

async function directorExpired() {
  // An expired code = window w-2 or w-3 (§12.2). Prefer a stashed chime of that age.
  const candidate = S.key.stash.find((c) => { const w = windowOf(c); return w.now - w.fetched >= 2 && w.now - w.fetched <= 3; });
  let chime = candidate || null;
  if (!chime) {
    try { chime = await api.fetchChime(ROOM, "director", "expired.wav"); } catch { chime = null; }
  }
  if (!chime) { directorMsg(t("keyExpiredUnavailable"), false); return; }
  S.key.stash = S.key.stash.filter((c) => c !== chime);
  await playAndAwait(chime);
}

// ---------------------------------------------------------------- tabs + dialogs
function selectView(name, focus = false) {
  if (!VIEWS.includes(name)) name = "booker";
  S.view = name;
  for (const v of VIEWS) {
    const tab = $(`tab-${v}`);
    const on = v === name;
    tab.setAttribute("aria-selected", String(on));
    tab.tabIndex = on ? 0 : -1;
    $(`panel-${v}`).hidden = !on;
    if (on && focus) tab.focus();
  }
  const u = new URL(location.href);
  u.searchParams.set("view", name);
  u.searchParams.delete("tab");
  history.replaceState(null, "", u);
  if (name === "corridor") { renderCorridor(); refreshRooms(); }
  if (name === "calendar") { renderCalendar(); refreshCalendar(); }
  if (name === "staff") { renderStaff(); refreshMetrics(); }
  if (name === "inbox") { renderInbox(); refreshInbox(); }
  clearInterval(S.inbox.timer);
  if (name === "inbox") S.inbox.timer = setInterval(refreshInbox, 4000);
}

function bookingStatusText(status) {
  return t({ FREE: "calendarFree", BOOKED: "calendarBooked", UNCLAIMED: "calendarUnclaimed",
    OCCUPIED: "calendarOccupied", CHECKING: "calendarChecking" }[status] || "calendarChecking");
}

function setCalendarDefaults() {
  if (S.calendar.defaultsSet) return;
  const now = new Date();
  const localMinutes = now.getHours() * 60 + now.getMinutes();
  $("calendar-start").value = minToHhmm(localMinutes);
  $("calendar-end").value = minToHhmm(localMinutes + 15);
  S.calendar.defaultsSet = true;
}

function renderCalendar() {
  const list = $("calendar-list");
  if (!list) return;
  list.replaceChildren();
  const live = S.rooms.find((r) => r.room === ROOM);
  const status = colorOf(S.board).color === "red" ? "OCCUPIED"
    : (live && live.booking_status ? live.booking_status : (S.board.booking ? "BOOKED" : "CHECKING"));
  $("calendar-current-status").textContent = `${t("calendarCurrentStatus")}: ${bookingStatusText(status)}`;
  if (!S.calendar.bookings.length) {
    list.append(el("li", { class: "muted", text: t("calendarNoBookings") }));
  } else {
    for (const b of S.calendar.bookings) {
      const current = live && live.store_booking && live.store_booking.id === b.id;
      const mine = S.calendar.myBookings.some((owned) => owned.id === b.id && owned.status === "booked");
      list.append(el("li", { class: "calendar-row" },
        el("strong", { class: "mono", text: `${b.start}–${b.end}` }),
        el("span", { text: current ? bookingStatusText(status) : (b.status || "booked") })));
    }
  }
  S.calendar.bookings.forEach((b, index) => {
    const mine = S.calendar.myBookings.some((owned) => owned.id === b.id && owned.status === "booked");
    if (mine && list.children[index]) list.children[index].append(el("button", {
      type: "button", class: "btn-outline calendar-delete", text: t("calendarDeleteButton"),
      onclick: () => deleteBooking(b.id, `${b.start}-${b.end}`),
    }));
  });
  const create = $("calendar-create");
  const selectedStart = hhmmToMin($("calendar-start").value);
  const selectedEnd = hhmmToMin($("calendar-end").value);
  const policyNow = hhmmToMin(S.board.policy_time);
  const overlaps = S.calendar.bookings.some((b) => b.status !== "cancelled" && b.status !== "released"
    && hhmmToMin(b.start) < selectedEnd && hhmmToMin(b.end) > selectedStart);
  const occupied = overlaps || (selectedStart <= policyNow && selectedEnd > policyNow
    && (S.board.claimed || S.board.local_hold || S.board.lease
      || ["CHECKING", "DESK_CHECK", "RETURN_NOTICE", "HANDOVER_CHECK", "OWNER_READY"].includes(S.board.state)));
  if (create) {
    create.disabled = Boolean(S.pending) || S.calendar.busy || boardStale() || occupied;
    create.title = occupied ? t("calendarUnavailable") : boardStale() ? t("calendarDoorUnavailable") : "";
  }
  const msg = $("calendar-message");
  if (msg) msg.textContent = boardStale() ? t("calendarDoorUnavailable") : occupied ? t("calendarUnavailable") : S.calendar.message || "";
}

async function deleteBooking(bookingId, label) {
  if (S.pending || S.calendar.busy) return;
  if (!window.confirm(t("calendarDeleteConfirm", { booking: label }))) return;
  S.calendar.busy = true;
  S.calendar.message = t("calendarDeleteWorking");
  renderCalendar();
  try {
    await api.cancelBooking(bookingId);
    S.calendar.message = t("calendarDeleteDone");
    await refreshRooms();
    await refreshCalendar();
  } catch (err) {
    S.calendar.message = `${t("requestError")}: ${err.message || err}`;
    await refreshCalendar();
  } finally {
    S.calendar.busy = false;
    renderCalendar();
  }
}

async function refreshCalendar() {
  if (MOCK) return;
  try {
    const data = await api.fetchBookings(ROOM);
    const mine = await api.fetchMyBookings();
    S.calendar.bookings = Array.isArray(data.bookings)
      ? data.bookings.filter((booking) => booking.status === "booked")
      : [];
    S.calendar.myBookings = Array.isArray(mine.bookings) ? mine.bookings : [];
    renderCalendar();
  } catch (err) {
    S.calendar.message = `${t("calendarLoadError")}: ${err.message || err}`;
    renderCalendar();
  }
}

function initTabs() {
  const tabs = VIEWS.map((v) => $(`tab-${v}`));
  tabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => selectView(VIEWS[idx]));
    tab.addEventListener("keydown", (e) => {
      const next = { ArrowRight: (idx + 1) % tabs.length, ArrowLeft: (idx - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key];
      if (next !== undefined) { e.preventDefault(); selectView(VIEWS[next], true); }
    });
  });
  const wanted = params.get("view") || params.get("tab") || "booker";
  selectView(VIEW_ALIASES[wanted] || wanted);
}

function lightDismiss(dlg) {
  // close only when the press also started on the backdrop: a text selection dragged out of an input must not close it
  let downOnBackdrop = false;
  dlg.addEventListener("pointerdown", (e) => { downOnBackdrop = e.target === dlg; });
  dlg.addEventListener("click", (e) => { if (e.target === dlg && downOnBackdrop) dlg.close(); downOnBackdrop = false; });
}

function initDialogs() {
  const judge = $("judge-dialog");
  $("btn-open-judge").addEventListener("click", () => {
    $("input-api").value = api.baseUrl;
    renderTelemetry();
    renderControls();
    judge.showModal();
  });
  lightDismiss(judge);
  const found = $("found-dialog");
  lightDismiss(found);
  $("found-form").addEventListener("submit", (e) => {
    const action = e.submitter ? e.submitter.value : "cancel";
    if (action !== "save") return;
    if (!$("found-confirm").checked) { e.preventDefault(); $("found-confirm").focus(); return; }
    const f = S.flagForFound;
    const cat = (new FormData($("found-form")).get("found-cat")) || "keys_documents";
    if (f) {
      S.found.push({ flag_id: f.id, room: ROOM, zone: f.zone, category: cat, flagged_at: f.at, confirmed_at: Date.now(), confirmed_by: "staff (human confirmation)" });
      saveFound();
      logEvent("found_record", `${f.zone} ${cat} (human-confirmed)`, null, null);
    }
    S.flagForFound = null;
    setTimeout(renderStaff, 0);
  });
}

// ---------------------------------------------------------------- controls
function bindControls() {
  $("btn-lang-de").addEventListener("click", () => { S.lang = "de"; applyLanguage(); });
  $("btn-lang-en").addEventListener("click", () => { S.lang = "en"; applyLanguage(); });
  $("btn-dismiss-feedback").addEventListener("click", () => { $("feedback-banner").hidden = true; });
  $("btn-retry-pending").addEventListener("click", async () => {
    const p = S.pending;
    if (!p || !p.request_id) return;
    try {
      const resp = await api.retryRequest(p.request_id, p.role);
      setPending({ ...p, status: resp.status || "pending", timer: null });
    } catch (err) { apiErrorFeedback(err); }
  });

  // Booker
  $("btn-im-here").addEventListener("click", imHere);
  $("btn-no-sound").addEventListener("click", () => dispatch("owner_arrived", "owner", {}));
  $("btn-on-way").addEventListener("click", () => dispatch("owner_on_way", "owner", {}));
  $("btn-release").addEventListener("click", () => dispatch("release", "owner", {}));
  $("calendar-create").addEventListener("click", async () => {
    if (S.pending || S.calendar.busy || $("calendar-create").disabled) return;
    const start = $("calendar-start").value;
    const end = $("calendar-end").value;
    S.calendar.busy = true;
    S.calendar.message = t("pendingMsg");
    renderCalendar();
    try {
      await api.createBooking(ROOM, start, end);
      S.calendar.message = t("calendarBookingCreated");
      await refreshRooms();
      await refreshCalendar();
    } catch (err) {
      S.calendar.message = `${t("requestError")}: ${err.message || err}`;
    } finally {
      S.calendar.busy = false;
      renderCalendar();
    }
  });
  for (const id of ["calendar-start", "calendar-end"]) $(id).addEventListener("input", () => { S.calendar.message = ""; renderCalendar(); });
  $("calendar-go-booker").addEventListener("click", () => selectView("booker", true));
  $("btn-take-over").addEventListener("click", () => dispatch("resolve_handover", "owner", { outcome: "owner_takes_over" }));
  $("btn-extend").addEventListener("click", () => dispatch("resolve_handover", "owner", { outcome: "borrower_extends" }));

  // Borrower
  $("chk-terms").addEventListener("change", renderControls);
  $("btn-borrow").addEventListener("click", () => {
    const checked = document.querySelector('input[name="borrow-dur"]:checked');
    const duration_s = checked ? Number(checked.value) : (S.board.dial_min || 20) * 60;
    dispatch("borrow", "borrower", { session: S.session, duration_s });
  });
  $("btn-still-here").addEventListener("click", () => dispatch("still_here", "borrower", {}));
  $("btn-still-here-2").addEventListener("click", () => dispatch("still_here", "borrower", {}));
  $("btn-left").addEventListener("click", () => dispatch("borrower_left", "borrower", { session: S.session }));
  $("btn-desk-checked").addEventListener("click", () => dispatch("resolve_desk", "borrower", {}));
  $("btn-jump-corridor").addEventListener("click", () => selectView("corridor", true));

  // Corridor + staff
  $("chk-stepfree").addEventListener("change", renderCorridor);
  $("btn-clear-hold").addEventListener("click", () => dispatch("checkout", "staff", {}));
  $("btn-restore").addEventListener("click", () => directorCall(() => api.restore(), "sync_policy"));

  // Director
  $("btn-dir-scenario").addEventListener("click", () => directorCall(
    () => api.runScenario($("dir-scenario").value.trim() || "hero", { reset: $("dir-reset-first").checked }), "sync_policy"));
  $("btn-dir-reset").addEventListener("click", () => dispatch("reset_scenario", "director", {}));
  $("btn-dir-clock").addEventListener("click", () => directorCall(() => api.setClock($("dir-time").value || "14:00", Number($("dir-scale").value)), "set_clock"));
  $("btn-dir-source").addEventListener("click", () => dispatch("set_source_mode", "director", { source: "injected_observation", scene: "na" }));
  // Scenes played into a real camera path (Velxio helper, OBS clip): the badge then says REC SCENE, never LIVE CAM.
  $("btn-dir-recscene").addEventListener("click", () => dispatch("set_source_mode", "director", { source: "camera_live_optical", scene: "recorded_scene" }));
  for (const [id, presence] of [["btn-dir-none", "none"], ["btn-dir-person", "person"], ["btn-dir-unknown", "unknown"]]) {
    $(id).addEventListener("click", () => dispatch("inject_observation", "director", { presence, ttl_ms: 5000 }));
  }
  $("btn-dir-heard").addEventListener("click", directorInjectHeard);
  $("btn-dir-replay").addEventListener("click", () => {
    if (!S.key.last) { directorMsg(t("keyNoChimeYet"), false); return; }
    playAndAwait(S.key.last);
  });
  $("btn-dir-stash").addEventListener("click", directorStash);
  $("btn-dir-expired").addEventListener("click", directorExpired);
  $("btn-dir-baseline").addEventListener("click", () => {
    if (window.confirm(t("baselineConfirm"))) dispatch("capture_baseline", "director", { confirmed_clean: true });
  });
  $("btn-dir-query").addEventListener("click", () => dispatch("query_state", "director", {}));
  $("btn-dir-say").addEventListener("click", () => dispatch("say", "director", { clip: $("dir-clip").value }));
  $("btn-dir-tokens").addEventListener("click", async () => {
    const ok = await api.loadDemoTokens();
    directorMsg(ok ? t("tokensLoaded") : t("tokensUnavailable"), ok);
    renderControls();
  });
  $("btn-save-tokens").addEventListener("click", () => {
    const map = {};
    for (const r of ["borrower", "owner", "staff", "director"]) map[r] = $(`tok-${r}`).value;
    api.setTokens(map, true);
    for (const r of ["borrower", "owner", "staff", "director"]) $(`tok-${r}`).value = "";
    directorMsg(t("tokensLoaded"));
    renderControls();
  });
  $("btn-apply-api").addEventListener("click", () => {
    const raw = $("input-api").value.trim();
    const safe = safeApiBase(raw);
    // another host only on purpose: this tab's role tokens would be sent there (security review)
    if (raw && !safe && !window.confirm(`Use ${raw} as the backend? This tab's role tokens will be sent to it.`)) return;
    api.setBaseUrl(safe || raw);
    bootstrap();
  });
}

// ---------------------------------------------------------------- dev-only mock preview
function startMock() {
  // Sample frames for layout review only. Nothing is sent, no ack is ever shown.
  $("mock-banner").hidden = false;
  const samples = {
    CHECKING: { state: "CHECKING", presence: "unknown" },
    FREE: { state: "FREE", presence: "none" },
    SOON: { state: "FREE", presence: "none", next_booking: { id: 8, start: "14:10", end: "15:00" }, policy_time: "14:00" },
    BOOKED_HELD: { state: "BOOKED_HELD", presence: "none", claimed: false, booking: { id: 7, start: "14:00", end: "15:00", lend_ok: true } },
    OFFERED: { state: "OFFERED", presence: "none", booking: { id: 7, start: "14:00", end: "15:00", lend_ok: true } },
    LENT: { state: "LENT", presence: "person", booking: { id: 7, start: "14:00", end: "15:00", lend_ok: true }, lease: { id: "L1", session: S.session, until: "14:45", remaining_s: 1140 } },
    RETURN_NOTICE: { state: "RETURN_NOTICE", presence: "person", notice_remaining_s: 240, booking: { id: 7, start: "14:00", end: "15:00", lend_ok: true }, lease: { id: "L1", session: S.session, until: "14:35", remaining_s: 240 } },
    HANDOVER_CHECK: { state: "HANDOVER_CHECK", presence: "unknown", booking: { id: 7, start: "14:00", end: "15:00", lend_ok: true } },
    DESK_CHECK: { state: "DESK_CHECK", presence: "none", desk: { zone: "window", status: "changed" }, booking: { id: 7, start: "14:00", end: "15:00", lend_ok: true } },
    OWNER_READY: { state: "OWNER_READY", presence: "none", claimed: true, booking: { id: 7, start: "14:00", end: "15:00", lend_ok: true } },
  };
  const pick = samples[params.get("mockstate")] || samples.OFFERED;
  S.board = { room: ROOM, boot: "MOCK", seq: 0, rev: 0, source: "simulator", scene: "na", policy_time: "14:13", clock_scale: 20, dial_min: 20, ...pick };
  S.boardSeen = true;
  S.lastStateRx = Date.now();
  renderAll();
}

// ---------------------------------------------------------------- bootstrap
let sseBound = false;
async function bootstrap() {
  if (MOCK) { startMock(); return; }
  await api.loadDemoTokens();
  renderControls();
  await refreshRooms();
  setCalendarDefaults();
  await refreshCalendar();
  refreshMetrics();
  const notices = await api.fetchNotices();
  if (Array.isArray(notices) && !S.notices.length) for (const n of notices.slice().reverse()) onNotice(n, true);   // replayed: list only, no banner
  if (!sseBound) {
    api.on("status", ({ state }) => { S.sse = state === "connected" ? "connected" : "error"; renderDoor(); });
    api.on("state", onState);
    api.on("ack", onAck);
    api.on("request", onRequest);
    api.on("evt", onEvt);
    api.on("bridge", onBridge);
    api.on("inbox", () => refreshInbox());
    api.on("email", () => refreshInbox());
    api.on("notice", onNotice);
    api.on("bookings", () => { refreshRooms(); refreshCalendar(); });
    sseBound = true;
  }
  api.connectSse();
}

initTabs();
initDialogs();
bindControls();
applyLanguage();
bootstrap();
setInterval(() => {
  // 1 Hz: staleness, replay countdown, clocks in the drawer. Board frames drive everything else.
  renderConn();
  renderStaleBanner();
  renderSignposts();
  if (S.key.phase === "result" && S.key.resultId === "replay") renderKeyStatus();
  if ($("judge-dialog").open) renderTelemetry();
}, 1000);
setInterval(refreshRooms, 15000);
