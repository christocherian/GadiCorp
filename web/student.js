// student.js - the simple "university room booking" view (web/student.html), Sun 29 Nov 2026.
// One room (the instrumented door), two personas: Leon (has a booking, checks in with the Sound Key)
// and Mira (needs a room, borrows the unclaimed time). It only uses the backend API that the main app
// uses (api.js); the door board decides every state, this page only asks and shows the answer.
// With ?velxio=1 (opened from a Velxio helper) the check-in chime is also handed to the simulated board.
import { HandoverApi } from "./api.js";
import { COLORS } from "./i18n.js";

const ROOM = "Z.2.11b";
const params = new URLSearchParams(location.search);
const VELXIO_LINK = params.get("velxio") === "1";
const api = new HandoverApi("");
const $ = (id) => document.getElementById(id);
const S = { who: "leon", board: {}, link: {}, bookings: [], mine: [], waitKey: null, timer: null };

// ---------------------------------------------------------------- Mira's borrow handle (random, like app.js)
const SESSION_RE = /^s-[A-Za-z0-9_-]{16}$/;
function session() {
  try {
    const saved = sessionStorage.getItem("handover.session");
    if (saved && SESSION_RE.test(saved)) return saved;
  } catch { /* storage blocked */ }
  const b = new Uint8Array(12);
  crypto.getRandomValues(b);
  const s = `s-${btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_")}`;
  try { sessionStorage.setItem("handover.session", s); } catch { /* ignore */ }
  return s;
}
const SESSION = session();

// ---------------------------------------------------------------- time helpers ("HH:MM" on the policy clock)
const toMin = (hhmm) => { const [h, m] = String(hhmm || "0:0").split(":").map(Number); return h * 60 + m; };
const fmt = (min) => `${String(Math.floor(((min % 1440) + 1440) % 1440 / 60)).padStart(2, "0")}:${String(((min % 60) + 60) % 60).padStart(2, "0")}`;
const nowMin = () => (S.board.policy_time ? toMin(S.board.policy_time) : new Date().getHours() * 60 + new Date().getMinutes());
const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

// ---------------------------------------------------------------- what the door says, in student words
function roomLine(b) {
  const until = b.lease && b.lease.until;
  switch (b.state) {
    case "FREE": case "ECO": return "Free right now.";
    case "IN_USE": return "Someone is using it right now.";
    case "BOOKED_HELD": return "Booked. Waiting for the person who booked it.";
    case "OFFERED": return "Booked, but nobody came: free to borrow until the booker arrives.";
    case "LENT": return `Lent${until ? ` until ${until}` : ""}. It goes back to the booker when they arrive.`;
    case "RETURN_NOTICE": return `The booker has arrived. The people inside have ${mmss(b.notice_remaining_s || 0)} to wrap up.`;
    case "DESK_CHECK": return "Please check the window desk before you go.";
    case "OWNER_READY": return "Handed back to the booker.";
    case "HANDOVER_CHECK": return "The hand-back needs a decision (staff or the booker).";
    case "CHECKING": return "Checking the room…";
    default: return b.state ? String(b.state) : "Connecting to the door…";
  }
}

function setNote(id, text, tone = "") { const n = $(id); n.textContent = text; n.dataset.tone = tone; }

// ---------------------------------------------------------------- requests: the board's ack decides
async function ask(action, role, p, noteId, okText) {
  setNote(noteId, "Asking the door…");
  try {
    const r = await api.sendAction(ROOM, action, role, p);
    for (let i = 0; i < 40; i++) {
      const q = await api.getJson(`/api/requests/${encodeURIComponent(r.request_id)}`);
      if (q.status === "acked") { setNote(noteId, okText, "ok"); return true; }
      if (q.status === "refused" || q.status === "failed") { setNote(noteId, `The door said no (${q.reason || q.status}).`, "err"); return false; }
      await new Promise((res) => setTimeout(res, 300));
    }
    setNote(noteId, "No answer from the door yet.", "err");
  } catch (e) { setNote(noteId, `Could not reach the door (${e.message || e}).`, "err"); }
  return false;
}

// ---------------------------------------------------------------- Leon: I'm here (Sound Key)
async function imHere() {
  setNote("leon-note", "Getting your check-in sound…");
  let chime;
  try { chime = await api.fetchChime(ROOM, "owner"); } catch (e) { setNote("leon-note", `No check-in sound (${e.message || e}).`, "err"); return; }
  if (VELXIO_LINK && window.opener && !window.opener.closed) {
    try { window.opener.postMessage({ type: "handover-chime", wav: await chime.blob.arrayBuffer() }, "https://velxio.dev"); } catch { /* tab gone */ }
  }
  const audio = $("chime");
  audio.src = URL.createObjectURL(chime.blob);
  setNote("leon-note", "Playing your check-in sound… hold your phone near the door.");
  S.waitKey = Date.now();
  try { await audio.play(); } catch { /* autoplay blocked: the board may still hear the linked copy */ }
  clearTimeout(S.timer);
  S.timer = setTimeout(() => { if (S.waitKey) { S.waitKey = null; setNote("leon-note", "The door did not hear it. Try again, or use the tap below.", "err"); } }, 9000);
}
const KEY_TEXT = {
  replay: "That sound was already used. Wait a few seconds and try again.",
  expired: "That sound was too old. Try again.",
  cooldown: "Too many tries. Wait a minute, or use the tap below.",
  invalid: "The door could not check that sound. Use the tap below.",
  crc: "The door heard it badly. Try again, closer to the door.",
};
function onEvt(e) {
  if (!e || !S.waitKey) return;
  if (e.type === "key_ok") {
    S.waitKey = null; clearTimeout(S.timer);
    setNote("leon-note", "Checked in. The room now asks the people inside to wrap up.", "ok");
  } else if (e.type === "key_bad") {
    S.waitKey = null; clearTimeout(S.timer);
    setNote("leon-note", KEY_TEXT[e.reason] || `The door said: ${e.reason}.`, "err");
  }
}

// ---------------------------------------------------------------- rendering
function render() {
  const b = S.board || {};
  const color = b.color || "grey";
  const c = COLORS[color] || COLORS.grey;
  const st = $("room-status");
  st.dataset.color = color;
  st.textContent = `${c.icon} ${c.en}`;
  $("room-line").textContent = roomLine(b);

  // footer: say what is simulated
  const link = S.link.board_link;
  $("board-kind").textContent = link === "mqtt" ? "Door: XIAO ESP32-S3 in the Velxio simulator"
    : link === "tcp" ? "Door: host simulator" : link ? "Door: board" : "Door: connecting…";
  $("camera-kind").textContent = b.source === "injected_observation" ? "Camera: injected (demo)"
    : b.scene === "recorded_scene" ? "Camera: prepared pictures" : b.source ? "Camera: live" : "";

  const leon = S.who === "leon";
  $("who-chip").textContent = leon ? "L" : "M";
  $("who-leon").setAttribute("aria-selected", String(leon));
  $("who-mira").setAttribute("aria-selected", String(!leon));
  $("leon-card").hidden = !leon;
  $("mira-card").hidden = leon;
  renderLeon(b);
  renderMira(b);
  renderSlots();
}

function activeBookings(list) {
  return list.filter((e) => e.kind !== "loan" && e.status !== "cancelled" && e.status !== "released");
}

function renderLeon(b) {
  const now = nowMin();
  const mine = activeBookings(S.mine).filter((e) => toMin(e.end) > now).sort((x, y) => toMin(x.start) - toMin(y.start))[0];
  const box = $("my-booking");
  const current = mine && toMin(mine.start) <= now;
  const boardBooking = b.booking && mine && b.booking.id === mine.id;
  if (!mine) {
    box.innerHTML = '<p class="muted">No booking yet. Pick a free time below.</p>';
    $("leon-actions").hidden = true;
    return;
  }
  const checkedIn = boardBooking && b.claimed;
  box.innerHTML = "";
  const t = document.createElement("p");
  t.className = "big-time";
  t.textContent = `${ROOM} · ${mine.start}–${mine.end}`;
  const s = document.createElement("p");
  s.className = "muted";
  s.textContent = checkedIn ? "You're checked in. The room is yours."
    : current ? (b.state === "LENT" || b.state === "OFFERED" ? "You're late, so the room was lent out. Check in and it comes back to you."
      : "It's your time. Check in at the door.")
    : `Starts at ${mine.start}. Check in when you arrive.`;
  box.append(t, s);
  $("leon-actions").hidden = !current || checkedIn;
}

let miraSig = "";
function renderMira(b) {
  const box = $("mira-body");
  const mine = b.lease && b.lease.session === SESSION;
  // rebuild the buttons only when something changes (a rebuild under a finger would swallow the tap);
  // the wrap-up countdown is updated in place
  const sig = JSON.stringify([b.state, mine, b.lease && b.lease.until]);
  const left = $("mira-countdown");
  if (sig === miraSig) {
    if (left) left.textContent = `The booker has arrived. Please wrap up within ${mmss(b.notice_remaining_s || 0)}.`;
    return;
  }
  miraSig = sig;
  box.innerHTML = "";
  if (mine) {
    const t = document.createElement("p");
    t.className = "big-time";
    t.textContent = `Yours until ${b.lease.until || "…"}`;
    box.append(t);
    if (b.state === "RETURN_NOTICE") {
      const a = document.createElement("p");
      a.className = "alert";
      a.id = "mira-countdown";
      a.textContent = `The booker has arrived. Please wrap up within ${mmss(b.notice_remaining_s || 0)}.`;
      box.append(a);
    }
    const left = document.createElement("button");
    left.type = "button"; left.className = "primary big"; left.textContent = "I've left the room";
    left.onclick = () => ask("borrower_left", "borrower", { session: SESSION }, "mira-note", "Thanks! The door checks the room.");
    box.append(left);
    return;
  }
  if (b.state === "DESK_CHECK") {
    const a = document.createElement("p");
    a.className = "alert";
    a.textContent = "The door asks you to check the window desk before you go.";
    const ok = document.createElement("button");
    ok.type = "button"; ok.className = "secondary"; ok.textContent = "I checked the desk";
    ok.onclick = () => ask("resolve_desk", "borrower", {}, "mira-note", "Thanks, the desk is checked.");
    box.append(a, ok);
    return;
  }
  if (b.state !== "OFFERED") {
    box.innerHTML = '<p class="muted">This room is not free to borrow right now.</p>';
    return;
  }
  const p = document.createElement("p");
  p.textContent = "Booked, but nobody came. You can use it until the booker arrives, then you get 5 minutes to pack up.";
  const row = document.createElement("div");
  row.className = "row";
  for (const min of [10, 20, 30]) {
    const btn = document.createElement("button");
    btn.type = "button"; btn.className = "primary"; btn.textContent = `Borrow ${min} min`;
    btn.onclick = () => ask("borrow", "borrower", { session: SESSION, duration_s: min * 60 }, "mira-note", "It's yours. The door shows until when.");
    row.append(btn);
  }
  box.append(p, row);
}

let slotSig = "";
function renderSlots() {
  const now = nowMin();
  const first = Math.floor(now / 30) * 30 - 30;
  const busy = activeBookings(S.bookings);
  // "Your booking" only in Leon's view; Mira sees it as "Booked"
  const mineIds = new Set(S.who === "leon" ? activeBookings(S.mine).map((e) => e.id) : []);
  const sig = JSON.stringify([S.who, first, now, busy.map((e) => [e.id, e.start, e.end]), [...mineIds]]);
  if (sig === slotSig) return;
  slotSig = sig;
  const ol = $("slots");
  ol.replaceChildren();
  for (let i = 0; i < 10; i++) {
    const start = first + i * 30, end = start + 30;
    const hit = busy.find((e) => toMin(e.start) < end && toMin(e.end) > start);
    const li = document.createElement("li");
    li.className = "slot";
    const what = document.createElement("span");
    what.className = "what";
    const t = document.createElement("span");
    t.className = "t";
    t.textContent = `${fmt(start)} – ${fmt(end)}`;
    const where = document.createElement("span");
    where.className = "where";
    const right = document.createElement("span");
    if (end <= now) li.classList.add("past");
    if (hit) {
      li.classList.add(mineIds.has(hit.id) ? "mine" : "busy");
      where.textContent = mineIds.has(hit.id) ? `Your booking · Z.2.11b · ${hit.start}–${hit.end}` : "Booked · Z.2.11b";
    } else if (end <= now) {
      where.textContent = "";
    } else if (S.who === "leon") {
      where.textContent = "Free · tap Book";
      const btn = document.createElement("button");
      btn.type = "button"; btn.className = "secondary"; btn.textContent = "Book";
      btn.onclick = () => book(Math.max(start, now), end);
      right.append(btn);
    } else {
      where.textContent = "Free";
    }
    what.append(t, where);
    li.append(what, right);
    ol.append(li);
  }
}

async function book(start, end) {
  setNote("leon-note", "Booking…");
  try {
    await api.createBooking(ROOM, fmt(start), fmt(end));
    setNote("leon-note", `Booked ${fmt(start)}–${fmt(end)}.`, "ok");
    await refresh();
  } catch (e) { setNote("leon-note", `Could not book (${e.message || e}).`, "err"); }
}

// ---------------------------------------------------------------- data
async function refresh() {
  try {
    const r = await api.fetchRoom(ROOM);
    if (r.state) S.board = r.state;
    S.link = r.link || {};
  } catch { /* SSE keeps the board fresh */ }
  try { S.bookings = (await api.fetchBookings(ROOM)).bookings || []; } catch { /* keep */ }
  try { S.mine = (await api.fetchMyBookings()).bookings || []; } catch { /* keep */ }
  render();
}

async function main() {
  const closeMenu = () => { $("menu").hidden = true; $("btn-menu").setAttribute("aria-expanded", "false"); };
  $("btn-menu").onclick = () => { const open = $("menu").hidden; $("menu").hidden = !open; $("btn-menu").setAttribute("aria-expanded", String(open)); };
  $("who-leon").onclick = () => { S.who = "leon"; miraSig = ""; closeMenu(); render(); };
  $("who-mira").onclick = () => { S.who = "mira"; miraSig = ""; closeMenu(); render(); };
  for (const tab of document.querySelectorAll(".tabs [data-tab]")) {
    tab.onclick = () => {
      for (const t of document.querySelectorAll(".tabs [data-tab]")) t.setAttribute("aria-selected", String(t === tab));
      for (const p of document.querySelectorAll("[data-pane]")) p.hidden = p.dataset.pane !== tab.dataset.tab;
    };
  }
  const d = new Date();
  $("cal-dow").textContent = d.toLocaleDateString("en", { weekday: "short" }).toUpperCase();
  $("cal-dnum").textContent = String(d.getDate());
  $("btn-here").onclick = imHere;
  $("btn-here-tap").onclick = () => ask("owner_arrived", "owner", {}, "leon-note", "Checked in by tap (no sound, so no proof that you are at the door).");
  await api.loadDemoTokens();
  api.on("state", (f) => { S.board = f; render(); });
  api.on("evt", onEvt);
  api.on("bookings", () => refresh());
  api.on("bridge", (m) => { if (m && typeof m.link === "string") S.link = { ...S.link, board_link: m.link }; render(); });
  api.connectSse();
  await refresh();
  setInterval(refresh, 15000);
}
main();
