// Pure helpers (no DOM): colour derivation (CONTRACTS §11.2), sub-lines, time formatting,
// Sound Key result mapping (§12.2). Kept DOM-free so tests can import it in Node.

import { COLORS, SUBLINES, DESK_ZONES } from "./i18n.js?v=1.2.10";

export const LOAN_STATES = new Set(["LENT", "RETURN_NOTICE", "HANDOVER_CHECK"]);
export const COLOR_NAMES = Object.keys(COLORS);

export function hhmmToMin(s) {
  if (typeof s !== "string") return null;
  const m = /^(\d{1,2}):(\d{2})$/.exec(s);
  return m ? Number(m[1]) * 60 + Number(m[2]) : null;
}

export function minToHhmm(min) {
  if (min === null || min === undefined || Number.isNaN(min)) return "—";
  const m = ((Math.round(min) % 1440) + 1440) % 1440;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

export function formatSec(sec) {
  if (sec === null || sec === undefined || Number.isNaN(Number(sec))) return "—";
  const s = Math.max(0, Math.floor(Number(sec)));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export function fill(template, vars = {}) {
  return String(template).replace(/\{(\w+)\}/g, (_, k) => (vars[k] !== undefined && vars[k] !== null ? String(vars[k]) : "—"));
}

export function deskAlertActive(st) {
  if (!st) return false;
  return st.state === "DESK_CHECK" || Boolean(st.desk && st.desk.status === "changed");
}

/**
 * The door colour. Uses the board's own `color` (v1.1+) when present; otherwise derives it
 * from the state exactly per CONTRACTS §11.2 and reports derived=true (shown in the judge drawer).
 */
export function colorOf(st) {
  if (st && typeof st.color === "string" && COLORS[st.color]) return { color: st.color, derived: false };
  return { color: deriveColor(st), derived: true };
}

export function deriveColor(st) {
  if (!st || typeof st !== "object") return "grey";
  if (deskAlertActive(st)) return "coral";
  const presence = st.presence || "unknown";
  switch (st.state) {
    case "CHECKING": return "grey";
    case "HANDOVER_CHECK": return "amber";
    case "OFFERED": return "purple";
    case "IN_USE":
    case "LENT":
    case "RETURN_NOTICE":
      return "red";
    case "BOOKED_HELD":
    case "OWNER_READY": // same rule as the reference policy (sim/policy.py color())
      return !st.claimed && presence !== "person" && !st.local_hold ? "yellow" : "red";
    case "FREE":
    case "ECO": {
      const nb = st.next_booking;
      const now = hhmmToMin(st.policy_time);
      const start = nb ? hhmmToMin(nb.start) : null;
      const soonMin = st.policy && typeof st.policy.soon_s === "number" ? st.policy.soon_s / 60 : 15;
      if (start !== null && now !== null && start - now >= 0 && start - now <= soonMin) return "yellow";
      return "green";
    }
    case "DESK_CHECK": return "coral";
    default: return "grey";
  }
}

/** Remaining seconds that matter for the countdown, plus the total for the progress bar. */
export function countdownOf(st) {
  if (!st) return null;
  if (st.state === "RETURN_NOTICE" && Number(st.notice_remaining_s) > 0) {
    const total = st.policy && st.policy.notice_s ? st.policy.notice_s : 300;
    return { kind: "notice", remaining: Number(st.notice_remaining_s), total };
  }
  if (st.lease && typeof st.lease.remaining_s === "number") {
    const total = st.policy && st.policy.max_loan_s ? st.policy.max_loan_s : 1800;
    return { kind: "lease", remaining: st.lease.remaining_s, total: Math.max(total, st.lease.remaining_s) };
  }
  return null;
}

export function sublineOf(st, lang) {
  const S = SUBLINES[lang] || SUBLINES.en;
  const { color } = colorOf(st);
  const bk = (st && st.booking) || {};
  const zone = st && st.desk && DESK_ZONES[st.desk.zone] ? DESK_ZONES[st.desk.zone][lang] : DESK_ZONES.window[lang];
  const vars = {
    start: bk.start, end: bk.end,
    until: st && st.lease ? st.lease.until : bk.end,
    t: formatSec(st && st.notice_remaining_s),
    zone,
  };
  const state = st ? st.state : "CHECKING";
  let key;
  if (color === "coral") key = st && st.desk && st.desk.status === "no_baseline" ? "coral_no_baseline" : "coral_DESK_CHECK";
  else if (color === "green") key = state === "ECO" || (st && st.eco) ? "green_ECO" : "green_FREE";
  else if (color === "yellow") {
    if (state === "FREE" || state === "ECO") {
      key = "yellow_soon";
      vars.start = st.next_booking ? st.next_booking.start : vars.start;
    } else key = "yellow_grace";
  } else if (color === "red") {
    if (st && st.local_hold && !LOAN_STATES.has(state)) key = "red_hold";
    else if (state === "BOOKED_HELD") key = st && st.claimed ? "red_claimed" : "red_person_unclaimed";
    else key = `red_${state}`;
  } else if (color === "purple") key = "purple_OFFERED";
  else if (color === "amber") key = "amber_HANDOVER_CHECK";
  else key = "grey_CHECKING";
  return fill(S[key] || S.grey_CHECKING, vars);
}

/** Map a key_bad reason (board vocabulary may vary slightly) to a KEY_RESULTS id. */
export function keyResultId(reason, stateAfter) {
  const r = String(reason || "").toLowerCase();
  if (r === "ok" || r === "key_ok") return stateAfter === "RETURN_NOTICE" ? "ok_handback" : "ok";
  if (r === "replay" || r === "already_used") return "replay";
  if (r === "expired") return "expired";
  if (["cooldown", "rate_limited", "rate_limit", "limit", "locked", "too_many", "attempt_limit"].includes(r)) return "cooldown";
  if (r === "clock_stale") return "clock_stale";
  if (r === "crc" || r === "garbled" || r === "pad") return "crc";
  if (r === "invalid" || r === "no_booking" || r === "wrong_booking") return "invalid";
  return "invalid";
}

/** Seconds until the next 30-real-s Sound Key window (§12.2), using a server clock offset. */
export function secondsToNextWindow(serverOffsetMs = 0, nowMs = Date.now()) {
  const epoch = (nowMs + serverOffsetMs) / 1000;
  return Math.max(1, Math.ceil(30 - (epoch % 30)));
}

export function presenceText(p, I) {
  return I[`presence_${p || "unknown"}`] || p || "unknown";
}

/** Normalise a room entry from GET /api/rooms (instrumented or fixture). */
export function normalizeRoom(r) {
  const st = r && typeof r.state === "object" && r.state ? r.state : { state: typeof r.state === "string" ? r.state : "CHECKING" };
  return {
    room: r.room || r.id || st.room || "?",
    label: r.label || r.room || "",
    seats: r.seats ?? null,
    step_free: r.step_free === true,
    distance: r.distance || "",
    fixture: Boolean(r.fixture),
    link: r.link || null,
    booking_status: r.booking_status || null,
    store_booking: r.store_booking || null,
    st: { ...st, booking: st.booking ?? r.booking ?? null },
  };
}

/** Pick the signpost room: a green fixture, step-free preferred, nearest first. */
export function pickSignpost(rooms, excludeRoom, stepFreeFirst = true) {
  const dist = (x) => {
    const m = /(\d+)/.exec(x.distance || "");
    return m ? Number(m[1]) : 9999;
  };
  const free = rooms
    .filter((x) => x.room !== excludeRoom && colorOf(x.st).color === "green")
    .sort((a, b) => (stepFreeFirst ? Number(b.step_free) - Number(a.step_free) : 0) || dist(a) - dist(b));
  return free[0] || null;
}
