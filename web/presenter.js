// presenter.js - the presenter's control screen (web/presenter.html): demo setup, scenario helpers, the
// door voice (the board's `audio` events spoken by the laptop with an on-device system voice) and the
// relay of the phones' check-in chime to the simulated board (this window is opened by the Velxio helper).
import { HandoverApi } from "./api.js";

const ROOM = "Z.2.11b";
const api = new HandoverApi("");
const $ = (id) => document.getElementById(id);
const S = { board: {}, lastStateAt: 0 };
const WORD = { green: "FREE", yellow: "RESERVED", red: "IN USE", purple: "FREE TO BORROW", coral: "CHECK DESK", amber: "PLEASE RESOLVE", grey: "CHECKING" };

const note = (t, tone = "") => { $("note").textContent = t; $("note").dataset.tone = tone; };
const wallClockText = () => new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
function renderClocks(policyTime = "—", scale = 1) {
  $("wall-clock").textContent = wallClockText();
  $("policy-clock").textContent = `${policyTime} ×${scale} (demo)`;
}
function log(text) {
  const li = document.createElement("li");
  li.textContent = `${new Date().toLocaleTimeString()}  ${text}`;
  $("log").prepend(li);
  while ($("log").childElementCount > 80) $("log").lastChild.remove();
}

// ---------------------------------------------------------------- door voice
const CLIP_TEXT = {
  lent: "This room is now lent out.",
  refused: "Sorry, that is not possible right now.",
  return_notice: "The booking holder has arrived. Please wrap up within five minutes.",
  key_handback: "The booking holder has arrived. Please wrap up within five minutes.",
  check_desk_window: "Moment! Please check the window desk before you go.",
  check_desk_center: "Moment! Please check the middle desk before you go.",
  take_belongings: "Please take your belongings with you.",
  desk_clear: "No change detected in the checked zones. Thank you.",
  owner_ready: "The room is handed back to the booking holder.",
  status_free: "This room is free.",
  status_in_use: "This room is in use.",
  status_lent: "This room is lent out.",
  key_welcome: "Welcome. You are checked in.",
  key_rejected: "Sorry, that code was not accepted.",
};
let voiceOn = true, voice = null;
const pickVoice = () => { const vs = speechSynthesis.getVoices(); voice = vs.find((v) => v.localService && /^en/i.test(v.lang)) || vs.find((v) => v.localService) || null; };
if (window.speechSynthesis) { pickVoice(); speechSynthesis.onvoiceschanged = pickVoice; }
function say(text) {
  if (!voiceOn || !window.speechSynthesis || !text) return;
  const u = new SpeechSynthesisUtterance(text);
  if (voice) u.voice = voice;
  u.rate = 0.95;
  speechSynthesis.speak(u);
}

// ---------------------------------------------------------------- chime relay: phones -> this window -> Velxio
window.addEventListener("message", (e) => {
  if (e.origin !== location.origin || !e.data || e.data.type !== "handover-chime") return;
  if (window.opener && !window.opener.closed) {
    try { window.opener.postMessage(e.data, "https://velxio.dev"); log("chime handed to the board's microphone"); } catch { /* gone */ }
  } else log("no Velxio window linked: open this screen from the Velxio helper");
});

// ---------------------------------------------------------------- live door
function onState(f) {
  if (!f || f.fixture || f.room !== ROOM) return;
  const prev = S.board.state;
  S.board = f;
  S.lastStateAt = Date.now();
  $("door").dataset.c = f.color || "grey";
  $("door").textContent = WORD[f.color] || f.state || "…";
  $("door-sub").textContent = `${f.state || ""} · ${f.presence || "?"} · desks ${(f.desk && f.desk.status) || "?"} · ${f.policy_time || ""} ×${f.clock_scale || 1}`;
  renderClocks(f.policy_time || "—", f.clock_scale || 1);
  if (prev && prev !== f.state) log(`state ${prev} → ${f.state}`);
}
const EVT_TEXT = { key_ok: "Sound Key verified", key_bad: "Sound Key refused", desk_changed: "a desk changed", desk_resolved: "desk checked again",
  early_leave_suspected: "booker seems to have left early", no_show_suspected: "booker has not arrived", claimed: "booking claimed" };
function onEvt(e) {
  if (!e || !e.type || e.fixture || (e.room && e.room !== ROOM)) return;
  if (e.type === "audio") { log(`door says: ${CLIP_TEXT[e.clip] || e.clip}`); say(CLIP_TEXT[e.clip]); return; }
  log(`${EVT_TEXT[e.type] || e.type}${e.reason ? ` (${e.reason})` : ""}${e.zone ? ` · ${e.zone}` : ""}${e.source === "injected_observation" ? " · INJECTED" : ""}`);
}

// ---------------------------------------------------------------- helpers
async function action(name, p, ok) {
  try {
    const r = await api.sendAction(ROOM, name, "director", p);
    for (let i = 0; i < 40; i++) {
      const q = await api.getJson(`/api/requests/${encodeURIComponent(r.request_id)}`);
      if (q.status === "acked") { note(ok); return true; }
      if (q.status === "refused" || q.status === "failed") { note(`The door said no (${q.reason || q.status}).`, "err"); return false; }
      await new Promise((res) => setTimeout(res, 300));
    }
    note("No answer from the door. Check the Velxio connection.", "err");
  } catch (e) { note(`Failed: ${e.message || e}`, "err"); }
  return false;
}
const setClock = (scale) => api.setClock(S.board.policy_time || "12:00", scale);
async function fastUntil(test, label, limitS = 90) {
  note(`Fast-forward ×20: ${label}…`);
  try {
    await setClock(20);
    const t0 = Date.now();
    while (Date.now() - t0 < limitS * 1000) {
      if (Date.now() - S.lastStateAt > 5000) throw new Error("The door is disconnected");
      if (test()) break;
      await new Promise((r) => setTimeout(r, 400));
    }
    note(test() ? `Done: ${label}. Clock back to ×1.` : `Stopped after ${limitS} s. Clock back to ×1.`, test() ? "" : "err");
  } catch (e) {
    note(`Stopped: ${e.message || e}`, "err");
  } finally {
    try { await setClock(1); } catch { note("Could not restore ×1. Check the door connection before continuing.", "err"); }
  }
}
let sawEarly = false;

async function main() {
  renderClocks();
  setInterval(() => {
    renderClocks(S.board.policy_time || "—", S.board.clock_scale || 1);
    if (Date.now() - S.lastStateAt > 5000) {
      $("door").dataset.c = "grey";
      $("door").textContent = "DISCONNECTED";
    }
  }, 1000);
  await api.loadDemoTokens();
  api.on("state", onState);
  api.on("evt", (e) => { if (e && e.type === "early_leave_suspected") sawEarly = true; onEvt(e); });
  api.connectSse();
  try { const r = await api.fetchRoom(ROOM); if (r.state) onState(r.state); } catch { /* SSE fills it */ }

  $("s-fresh").onclick = async () => {
    const d = new Date();
    const now = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    for (let i = 0; i < 2; i++) {
      // Omit policy_time so the backend creates the hero booking from the real
      // local minute. Passing a fixed time here makes the demo drift from the
      // booking calendar and is unsafe for a live presentation.
      try { await api.runScenario("hero", { reset: true }); note(`Fresh demo day at ${now}: Leon's booking starts now. Empty the view, then take the desk reference. Use this booking for check-in or the no-show scenario.`); log("fresh demo day"); return; }
      catch (e) { note(`Retrying (${e.message || e})…`); await new Promise((r) => setTimeout(r, 2500)); }
    }
    note("Could not start: is the board running and connected?", "err");
  };
  $("s-clean").onclick = () => action("capture_baseline", { confirmed_clean: true }, "Clean desk reference taken.");
  const cam = async (scene, text) => {
    try { await api.postJson("/api/demo/source_mode", { source: "camera_live_optical", scene, token: api.tokens.director || "" }); note(text); }
    catch (e) { note(`Failed: ${e.message || e}`, "err"); }
  };
  $("s-live").onclick = () => cam("live_webcam", "Camera labelled: live webcam.");
  $("s-rec").onclick = () => cam("recorded_scene", "Camera labelled: prepared pictures.");
  $("s-voice").onclick = () => {
    voiceOn = !voiceOn;
    $("s-voice").setAttribute("aria-pressed", String(voiceOn));
    $("s-voice").textContent = voiceOn ? "🔊 Door voice: on" : "🔇 Door voice: off";
    if (voiceOn) say("Door voice on.");
  };
  // phone-sized windows by default; ?tabs=1 opens them as normal tabs instead
  const features = new URLSearchParams(location.search).get("tabs") === "1" ? undefined : "width=440,height=900";
  const tag = features ? "phone" : "tab";
  $("s-leon").onclick = () => window.open("student.html?as=leon", `leon-${tag}`, features);
  $("s-mira").onclick = () => window.open("student.html?as=mira", `mira-${tag}`, features);
  $("x-grace").onclick = () => fastUntil(() => S.board.state === "OFFERED", "free to borrow");
  $("x-early").onclick = () => { sawEarly = false; fastUntil(() => sawEarly, "the door noticed he left"); };
}
main();
