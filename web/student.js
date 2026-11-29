// student.js - "Campus Rooms", the student's phone app (web/student.html).
// One window = one student. Default: Leon (holds the room's booking account). ?as=mira: a second student
// who can borrow unclaimed time. The door board decides every state; this app only asks and shows the
// answer. The check-in chime is also handed to the opener window (the presenter screen relays it to the
// simulated board in Velxio, which has no air path).
import { HandoverApi } from "./api.js";
import { colorOf, deskAlertActive } from "./model.js?v=1.2.10";

const ROOM = "Z.2.11b";
const params = new URLSearchParams(location.search);
const ME = params.get("as") === "mira" ? { id: "mira", name: "Mira", owner: false } : { id: "leon", name: "Leon", owner: true };
const api = new HandoverApi("");
const $ = (id) => document.getElementById(id);
const S = { board: {}, link: {}, bookings: [], mine: [], rooms: [], waitKey: null, keyTimer: null, lastStateAt: 0, pending: false };

// ---------------------------------------------------------------- borrow handle (random per window, like app.js)
const SESSION_RE = /^s-[A-Za-z0-9_-]{16}$/;
const SESSION = (() => {
  const k = `handover.session.${ME.id}`;
  try { const s = sessionStorage.getItem(k); if (s && SESSION_RE.test(s)) return s; } catch { /* blocked */ }
  const b = new Uint8Array(12);
  crypto.getRandomValues(b);
  const s = `s-${btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_")}`;
  try { sessionStorage.setItem(k, s); } catch { /* ignore */ }
  return s;
})();

// ---------------------------------------------------------------- time
const toMin = (t) => { const [h, m] = String(t || "0:0").split(":").map(Number); return h * 60 + m; };
const fmt = (m) => { const x = ((m % 1440) + 1440) % 1440; return `${String(Math.floor(x / 60)).padStart(2, "0")}:${String(x % 60).padStart(2, "0")}`; };
// Calendar/bookings use the real local wall clock. Board decisions still use the
// board policy clock, which may be accelerated during a demo.
const wallNowMin = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes(); };
const nowMin = () => (S.board.policy_time ? toMin(S.board.policy_time) : wallNowMin());
const mmss = (s) => `${Math.floor(Math.max(0, s) / 60)}:${String(Math.max(0, s) % 60).padStart(2, "0")}`;

const stale = () => !S.lastStateAt || Date.now() - S.lastStateAt > 5000;
const protectedNow = () => Boolean(S.board.claimed || S.board.local_hold || S.board.lease)
  || ["CHECKING", "DESK_CHECK", "HANDOVER_CHECK", "RETURN_NOTICE", "OWNER_READY"].includes(S.board.state);

// ---------------------------------------------------------------- helpers
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
function note(text, tone = "") { $("hero-note").textContent = text; $("hero-note").dataset.tone = tone; }
let toastTimer = null;
function toast(text) {
  const t = $("toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 6000);
}
const active = (list) => list.filter((e) => e.kind !== "loan" && e.status !== "cancelled" && e.status !== "released");
function myBooking() {
  if (!ME.owner) return null;
  const now = nowMin();
  return active(S.mine).filter((e) => toMin(e.end) > now).sort((a, b) => toMin(a.start) - toMin(b.start))[0] || null;
}

// The board's ack decides: poll the request until acked / refused.
async function ask(action, role, p, okText) {
  if (S.pending || stale()) return;
  S.pending = true; render();
  note("Asking the door…");
  try {
    const r = await api.sendAction(ROOM, action, role, p);
    for (let i = 0; i < 40; i++) {
      const q = await api.getJson(`/api/requests/${encodeURIComponent(r.request_id)}`);
      if (q.status === "acked") { await refresh(); note(okText, "ok"); return true; }
      if (q.status === "refused" || q.status === "failed") {
        note(q.reason === "busy" ? "The door says not yet: the room is not empty or a desk still needs a check." : `The door said no (${q.reason || q.status}).`, "err");
        return false;
      }
      await new Promise((res) => setTimeout(res, 300));
    }
    note("No answer from the door yet.", "err");
  } catch (e) { note(`Could not reach the door (${e.message || e}).`, "err"); }
  finally { S.pending = false; render(); }
  return false;
}

// ---------------------------------------------------------------- actions
async function bookNow(start = nowMin(), len = 30) {
  if (S.pending || stale() || (start <= nowMin() && protectedNow())) return;
  S.pending = true; render();
  note("Booking…");
  try {
    await api.createBooking(ROOM, fmt(start), fmt(start + len));
    note(`Booked ${fmt(start)}–${fmt(start + len)}. Check in at the door with "I'm here".`, "ok");
    await refresh();
  } catch (e) { note(`Could not book (${e.message || e}).`, "err"); }
  finally { S.pending = false; render(); }
}

async function imHere(btn) {
  if (S.pending || S.waitKey || stale()) return;
  if (!window.opener || window.opener.closed) {
    note("This phone is not linked to the Velxio board. Open it from the Presenter screen.", "err");
    return;
  }
  S.waitKey = Date.now(); render();
  note("Getting your one-time check-in sound…");
  let chime;
  try { chime = await api.fetchChime(ROOM, "owner"); } catch (e) { S.waitKey = null; render(); note(`No check-in sound (${e.message || e}).`, "err"); return; }
  if (window.opener && !window.opener.closed) {
    try {
      const wav = await chime.blob.arrayBuffer();
      window.opener.postMessage({ type: "handover-chime", wav }, "https://velxio.dev");   // opened by the Velxio helper
      window.opener.postMessage({ type: "handover-chime", wav }, location.origin);       // opened by the presenter screen
    } catch { /* opener gone */ }
  }
  const audio = $("chime");
  if (audio.src.startsWith("blob:")) URL.revokeObjectURL(audio.src);
  audio.src = URL.createObjectURL(chime.blob);
  if (btn) btn.classList.add("playing");
  note("Playing your check-in sound… hold the phone near the door.");
  try { await audio.play(); } catch { /* autoplay blocked; the door still gets the linked copy */ }
  setTimeout(() => btn && btn.classList.remove("playing"), 2600);
  clearTimeout(S.keyTimer);
  S.keyTimer = setTimeout(() => { if (S.waitKey) { S.waitKey = null; render(); note("The door didn't hear it. Try again, or check in without sound.", "err"); } }, 9000);
}

const KEY_TEXT = {
  replay: "That sound was already used. Wait a moment and try again.",
  expired: "That sound was too old. Try again.",
  cooldown: "Too many tries. Wait a minute.",
  invalid: "The door could not verify that sound.",
  crc: "The door heard it badly. Try again, closer to the door.",
};
function onEvt(e) {
  if (!e || e.fixture || (e.room && e.room !== ROOM)) return;
  if (S.waitKey && e.type === "key_ok") {
    S.waitKey = null; clearTimeout(S.keyTimer);
    note("Checked in. The room is yours.", "ok");
    toast("✓ Checked in. Welcome!");
    refresh();
  } else if (S.waitKey && e.type === "key_bad") {
    S.waitKey = null; clearTimeout(S.keyTimer);
    render();
    note(KEY_TEXT[e.reason] || `The door said: ${e.reason}.`, "err");
  } else if (!ME.owner && e.type === "return_notice") {
    toast("The booking holder has arrived. Please wrap up within 5 minutes.");
  } else if (e.type === "desk_changed") {
    toast("Something changed on a desk. Please check before you go.");
  } else if (ME.owner && e.type === "early_leave_suspected") {
    toast("Did you leave early? Release the rest of your booking so others can use it.");
  }
}

// ---------------------------------------------------------------- what the student sees
function heroView(b) {
  if (stale()) return { status: "Room status unavailable", sub: "The door is disconnected. Waiting for a fresh update." };
  if (deskAlertActive(b)) return { status: "Check the desk", sub: `Please check the ${({ window: "window", center: "middle", door: "door" })[(b.desk || {}).zone] || "changed"} desk before you go` };
  const mine = myBooking();
  const isMineNow = mine && b.booking && b.booking.id === mine.id;
  const lease = b.lease && b.lease.session === SESSION;
  const until = b.lease && b.lease.until;
  const bk = b.booking;
  switch (b.state) {
    case "FREE": case "ECO":
      return { tone: "green", status: "Available now", sub: b.next_booking ? `Free until ${b.next_booking.start}` : "Free for the rest of the day" };
    case "IN_USE":
      return { tone: "red", status: "In use", sub: "Someone is in the room without a booking" };
    case "BOOKED_HELD":
      if (b.claimed) return { tone: "red", status: isMineNow ? "You're in" : "In use", sub: `Booked ${bk.start}–${bk.end} · checked in` };
      if (b.presence === "person" || b.local_hold) return { status: "In use", sub: `Reserved ${bk.start}–${bk.end} · ${isMineNow ? "check in at the door" : "unavailable"}` };
      return { tone: "amber", status: isMineNow ? "Your room is ready" : "Reserved", sub: `${bk.start}–${bk.end} · ${isMineNow ? "check in at the door" : "waiting for the booker"}` };
    case "OFFERED":
      return { tone: "violet", status: "Free to borrow", sub: `The booker hasn't arrived. Borrow it until they come.` };
    case "LENT":
      return { tone: "red", status: lease ? "Yours for now" : "Lent out", sub: `Until ${until || "…"} · goes back to the booker when they arrive` };
    case "RETURN_NOTICE":
      return { tone: "orange", status: "Booker has arrived", sub: `The people inside have ${mmss(b.notice_remaining_s || 0)} to wrap up` };
    case "DESK_CHECK":
      return { tone: "orange", status: "Check the desk", sub: `Something changed on the ${({ window: "window", center: "middle", door: "door" })[(b.desk || {}).zone] || ""} desk` };
    case "OWNER_READY":
      return { tone: "red", status: isMineNow ? "Handed back to you" : "In use", sub: bk ? `Booked ${bk.start}–${bk.end}` : "" };
    case "HANDOVER_CHECK":
      return { tone: "amber", status: "Hand-back pending", sub: "The booker or staff will sort it out" };
    default:
      return { tone: "grey", status: "Checking the room…", sub: "Never shown as free while unsure" };
  }
}

function heroActions(b) {
  const box = $("hero-actions");
  const mine = myBooking();
  const now = nowMin();
  const current = mine && toMin(mine.start) <= now;
  const isMineNow = mine && b.booking && b.booking.id === mine.id;
  const lease = b.lease && b.lease.session === SESSION;
  const out = [];
  if (ME.owner) {
    if (current && isMineNow && !b.claimed && ["BOOKED_HELD", "OFFERED", "LENT"].includes(b.state)) {
      const here = el("button", "btn big", "");
      here.append(el("span", "wave", "🔊"), document.createTextNode("I'm here"));
      here.onclick = () => imHere(here);
      const tap = el("button", "btn link", "Check in without sound (no presence proof)");
      tap.onclick = () => ask("owner_arrived", "owner", {}, "Checked in by tap.");
      out.push(here, tap);
    } else if (isMineNow && b.claimed && (b.state === "BOOKED_HELD" || b.state === "OWNER_READY")) {
      const rel = el("button", "btn ghost", "I'm leaving early · release the room");
      rel.onclick = () => ask("release", "owner", { fresh: true }, "Released. Thanks for freeing the room!");
      out.push(rel);
    } else if (!current && (b.state === "FREE" || b.state === "ECO" || b.state === "IN_USE")) {
      const book = el("button", "btn big", "Book now · 30 min");
      book.onclick = () => bookNow();
      out.push(book);
    }
  } else {
    if (b.state === "OFFERED") {
      const row = el("div", "row");
      for (const m of [15, 30]) {
        const x = el("button", "btn", `Borrow ${m} min`);
        x.onclick = () => ask("borrow", "borrower", { session: SESSION, duration_s: m * 60 }, "It's yours. The door shows until when.");
        row.append(x);
      }
      out.push(row);
    } else if (lease) {
      if (b.state === "RETURN_NOTICE") out.push(el("div", "alert", `Please wrap up within ${mmss(b.notice_remaining_s || 0)}.`));
      const left = el("button", "btn big", "I've left the room");
      left.onclick = () => ask("borrower_left", "borrower", { session: SESSION }, "Thanks! The door checks the room.");
      out.push(left);
    } else if (b.state === "DESK_CHECK") {
      const ok = el("button", "btn ghost", "I checked the desk");
      ok.onclick = () => ask("resolve_desk", "borrower", {}, "Thanks, the desk is checked.");
      out.push(ok);
    }
  }
  return out;
}

let actionSig = "";
function render() {
  const b = S.board || {};
  const v = heroView(b);
  $("hero").dataset.tone = stale() ? "grey" : colorOf(b).color;
  $("door-live").textContent = stale() ? "Door disconnected" : "Live from the door";
  $("hero-status").textContent = v.status;
  $("hero-sub").textContent = v.sub;
  $("meta-cam").textContent = b.presence === "person" ? "● someone inside" : b.presence === "none" ? "○ nobody inside" : "◌ camera checking";
  const d = b.desk || {};
  $("meta-desk").textContent = d.status === "changed" ? "▲ a desk changed" : d.status === "no_baseline" ? "◌ desks not referenced" : "✓ desks clear";

  // rebuild the buttons only when the situation changes (a rebuild under a finger swallows the tap)
  const mine = myBooking();
  const sig = JSON.stringify([b.state, b.claimed, b.local_hold, b.booking && b.booking.id, b.lease && b.lease.session, mine && mine.id, mine && toMin(mine.start) <= nowMin(), stale(), S.pending, Boolean(S.waitKey)]);
  if (sig !== actionSig) { actionSig = sig; $("hero-actions").replaceChildren(...heroActions(b)); }
  for (const button of $("hero-actions").querySelectorAll("button")) button.disabled = stale() || S.pending || Boolean(S.waitKey);
  const alert = $("hero-actions").querySelector(".alert");
  if (alert) alert.textContent = `Please wrap up within ${mmss(b.notice_remaining_s || 0)}.`;

  renderTicket(b, mine);
  renderSlots(mine);
  renderRooms();
  const link = S.link.board_link;
  $("foot").textContent = `${link === "mqtt" ? "Door: XIAO ESP32-S3 in the Velxio simulator" : link === "tcp" ? "Door: host simulator" : link ? "Door: board" : "Door: connecting…"}`
    + `${b.scene === "recorded_scene" ? " · camera: prepared pictures" : b.source === "camera_live_optical" ? " · camera: live" : ""}`;
}

function renderTicket(b, mine) {
  const t = $("ticket");
  if (!mine) { t.hidden = true; return; }
  t.hidden = false;
  $("ticket-time").textContent = `${mine.start} – ${mine.end}`;
  const now = b.booking && b.booking.id === mine.id;
  const pill = $("ticket-pill");
  if (now && b.claimed) { pill.textContent = "checked in"; pill.className = "pill ok"; }
  else if (toMin(mine.start) <= nowMin()) { pill.textContent = "check in now"; pill.className = "pill wait"; }
  else { pill.textContent = "upcoming"; pill.className = "pill"; }
  $("ticket-sub").textContent = now && b.state === "LENT" ? "You're late, so the room was lent out. Check in and it comes back to you."
    : `Room ${ROOM} · group room · 2nd floor`;
}

let slotSig = "";
function renderSlots(mine) {
  const now = wallNowMin();
  const first = Math.floor(now / 30) * 30;
  const busy = active(S.bookings);
  const blocked = stale() || S.pending;
  const occupied = protectedNow();
  const sig = JSON.stringify([first, busy.map((e) => [e.id, e.start, e.end]), mine && mine.id, blocked, occupied, nowMin()]);
  if (sig === slotSig) return;
  slotSig = sig;
  const box = $("slots");
  box.replaceChildren();
  for (let i = 0; i < 8; i++) {
    const start = first + i * 30, end = start + 30;
    const hit = busy.find((e) => toMin(e.start) < end && toMin(e.end) > start);
    const isMine = hit && mine && active(S.mine).some((m) => m.id === hit.id);
    const unavailable = !hit && (blocked || (start <= nowMin() && end > nowMin() && occupied));
    const s = el("button", `slot ${hit ? (isMine ? "mine" : "busy") : unavailable ? "busy" : "free"}`);
    s.type = "button";
    s.setAttribute("role", "listitem");
    s.append(document.createTextNode(fmt(start)), el("small", "", hit ? (isMine ? "yours" : "booked") : unavailable ? "unavailable" : "free"));
    if (!hit && !unavailable && ME.owner) { s.onclick = () => bookNow(Math.max(start, now), end - Math.max(start, now)); s.title = "Book this slot"; }
    else s.disabled = true;
    box.append(s);
  }
}

let roomsSig = "";
function renderRooms() {
  const ul = $("rooms");
  const others = S.rooms.filter((r) => (r.room || r.id) !== ROOM).slice(0, 4);
  const sig = JSON.stringify(others);
  if (roomsSig === sig) return;
  roomsSig = sig;
  ul.replaceChildren(...others.map((r) => {
    const li = el("li");
    const left = el("span");
    left.append(el("b", "", r.room || r.id), el("span", "muted", r.label || r.distance || ""));
    const color = r.link && r.link.stale ? "grey" : colorOf(r.state || r).color;
    const cls = color === "green" ? "free" : color === "yellow" ? "soon" : color === "red" ? "busy" : "";
    li.append(left, el("span", `dot ${cls}`, cls === "free" ? "available" : cls === "soon" ? "soon" : cls === "busy" ? "in use" : "unknown"));
    return li;
  }));
}

// ---------------------------------------------------------------- data
function onState(f, ageMs = 0) {
  if (!f || f.fixture || f.room !== ROOM) return;
  if (f.boot === S.board.boot && Number.isFinite(f.seq) && Number.isFinite(S.board.seq) && f.seq < S.board.seq) return;
  S.board = f;
  S.lastStateAt = Date.now() - ageMs;
  render();
}

async function refresh() {
  try { const r = await api.fetchRoom(ROOM); if (r.state) onState(r.state, r.link?.stale ? 6000 : r.link?.state_age_ms || 0); S.link = r.link || {}; } catch { /* SSE keeps it fresh */ }
  try { S.bookings = (await api.fetchBookings(ROOM)).bookings || []; } catch { /* keep */ }
  if (ME.owner) { try { S.mine = (await api.fetchMyBookings()).bookings || []; } catch { /* keep */ } }
  try { const rs = await api.fetchRooms(); if (Array.isArray(rs)) S.rooms = rs; } catch { /* keep */ }
  render();
}

async function main() {
  $("hello").textContent = `Hi, ${ME.name}`;
  $("avatar").textContent = ME.name[0];
  $("today-date").textContent = new Date().toLocaleDateString("en", { weekday: "long", day: "numeric", month: "short" });
  document.title = `Campus Rooms · ${ME.name}`;
  await api.loadDemoTokens();
  api.on("state", onState);
  api.on("evt", onEvt);
  api.on("bookings", () => refresh());
  api.on("bridge", (m) => { if (m && typeof m.link === "string") S.link = { ...S.link, board_link: m.link }; render(); });
  api.connectSse();
  await refresh();
  setInterval(render, 1000);
  setInterval(refresh, 10000);
}
main();
