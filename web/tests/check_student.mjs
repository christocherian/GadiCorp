// Exercise the shipped student renderer through scenario transitions, not a copy of its rules.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { colorOf, deskAlertActive, hhmmToMin } from "../model.js";

class Element {
  constructor(tag = "div") { this.tagName = tag; this.children = []; this.dataset = {}; this.textContent = ""; this.disabled = false; this.className = ""; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(name, value) { this[name] = value; }
  querySelectorAll(selector) { return this.children.flatMap((c) => c instanceof Element ? [...(c.tagName === selector ? [c] : []), ...c.querySelectorAll(selector)] : []); }
  querySelector() { return null; }
  get childElementCount() { return this.children.length; }
}
const nodes = new Map();
const document = {
  getElementById: (id) => { if (!nodes.has(id)) nodes.set(id, new Element()); return nodes.get(id); },
  createElement: (tag) => new Element(tag),
  createTextNode: (text) => ({ textContent: text }),
};
const context = vm.createContext({
  document, colorOf, deskAlertActive, HandoverApi: class {},
  location: { search: "", origin: "http://127.0.0.1:8000" },
  sessionStorage: { getItem: () => null, setItem() {} },
  crypto: globalThis.crypto, btoa: globalThis.btoa, URLSearchParams, Date,
  setTimeout: () => 1, clearTimeout() {}, window: { opener: null },
});
const source = readFileSync(new URL("../student.js", import.meta.url), "utf8")
  .replace(/^import .*;\r?\n/gm, "").replace(/main\(\);\s*$/, "");
vm.runInContext(source, context);
const run = (code) => vm.runInContext(code, context);
const text = (node) => node.textContent + node.children.map(text).join("");
let passed = 0;
function check(name, fn) { fn(); passed++; console.log(`PASS ${name}`); }
function state(data) { context.frame = { room: "Z.2.11b", presence: "none", desk: { status: "clear" }, policy_time: "12:00", ...data }; run("onState(frame)"); }

for (const [name, data, expected] of [
  ["free room", { state: "FREE", color: "green" }, "green"],
  ["booking starts soon", { state: "FREE", color: "yellow" }, "yellow"],
  ["on-time reservation", { state: "BOOKED_HELD", color: "yellow", booking: { id: 7, start: "12:00", end: "13:00" } }, "yellow"],
  ["on-time check-in", { state: "BOOKED_HELD", color: "red", claimed: true, booking: { id: 7, start: "12:00", end: "13:00" } }, "red"],
  ["no-show offered", { state: "OFFERED", color: "purple" }, "purple"],
  ["borrowed", { state: "LENT", color: "red" }, "red"],
  ["late booker wrap-up", { state: "RETURN_NOTICE", color: "red", notice_remaining_s: 300 }, "red"],
  ["handed back", { state: "OWNER_READY", color: "red", claimed: true }, "red"],
  ["walk-in occupied", { state: "IN_USE", color: "red", presence: "person" }, "red"],
  ["early release", { state: "FREE", color: "green" }, "green"],
  ["forgotten item", { state: "DESK_CHECK", color: "coral", desk: { status: "changed", zone: "window" } }, "coral"],
  ["desk overlay during hand-back", { state: "RETURN_NOTICE", color: "coral", desk: { status: "changed", zone: "window" } }, "coral"],
  ["hand-back needs resolution", { state: "HANDOVER_CHECK", color: "amber" }, "amber"],
  ["unknown camera", { state: "CHECKING", color: "grey" }, "grey"],
]) check(name, () => { state(data); assert.equal(nodes.get("hero").dataset.tone, expected); });

check("desk overlay wording follows the warning", () => {
  state({ state: "RETURN_NOTICE", color: "coral", desk: { status: "changed", zone: "window" } });
  assert.equal(nodes.get("hero-status").textContent, "Check the desk");
});
check("presence before check-in is occupied, not reserved", () => {
  state({ state: "BOOKED_HELD", color: "red", presence: "person", booking: { id: 7, start: "12:00", end: "13:00" } });
  assert.equal(nodes.get("hero-status").textContent, "In use");
});
check("another room's SSE cannot recolour this room", () => {
  state({ state: "LENT", color: "red" });
  run('onState({room:"Smart Box 1",state:"FREE",color:"green",fixture:true})');
  assert.equal(nodes.get("hero").dataset.tone, "red");
});
check("an old HTTP snapshot cannot roll back a newer board update", () => {
  state({ boot: "same", seq: 30, state: "LENT", color: "red" });
  run('onState({room:"Z.2.11b",boot:"same",seq:29,state:"OFFERED",color:"purple"})');
  assert.equal(nodes.get("hero").dataset.tone, "red");
});
check("nearby room changes update even when count is unchanged", () => {
  run('S.rooms=[{room:"Other",state:{state:"FREE",color:"green"}}];renderRooms()');
  assert.match(text(nodes.get("rooms")), /available/);
  run('S.rooms=[{room:"Other",state:{state:"IN_USE",color:"red"}}];renderRooms()');
  assert.match(text(nodes.get("rooms")), /in use/);
});
check("stale room stops claiming live availability and disables actions", () => {
  state({ state: "FREE", color: "green" });
  run("S.lastStateAt = Date.now()-6000;render()");
  assert.equal(nodes.get("hero").dataset.tone, "grey");
  assert.equal(nodes.get("door-live").textContent, "Door disconnected");
  assert(nodes.get("hero-actions").querySelectorAll("button").every((b) => b.disabled));
  assert(nodes.get("slots").children.every((b) => b.disabled));
});
check("fresh board update recovers the display", () => {
  state({ state: "FREE", color: "green" });
  assert.equal(nodes.get("hero").dataset.tone, "green");
  assert.equal(nodes.get("door-live").textContent, "Live from the door");
});

// The operator calendar must reject a conflicting time without disabling all future bookings.
const calendarState = { board: {}, rooms: [], calendar: { bookings: [], myBookings: [], busy: false, message: "" } };
let calendarStale = false;
const calendarContext = vm.createContext({
  S: calendarState, ROOM: "Z.2.11b", colorOf, hhmmToMin,
  $: document.getElementById, t: (key) => key, bookingStatusText: (s) => s,
  boardStale: () => calendarStale,
  el: (tag, attrs = {}, ...children) => { const e = new Element(tag); Object.assign(e, attrs); e.append(...children); return e; },
});
const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
vm.runInContext(app.slice(app.indexOf("function renderCalendar()"), app.indexOf("async function deleteBooking")), calendarContext);
function calendar(start, end) {
  document.getElementById("calendar-start").value = start;
  document.getElementById("calendar-end").value = end;
  vm.runInContext("renderCalendar()", calendarContext);
  return nodes.get("calendar-create").disabled;
}
check("an occupied booking is unavailable for an overlapping request", () => {
  calendarState.board = { state: "BOOKED_HELD", claimed: true, color: "red", policy_time: "12:00" };
  calendarState.calendar.bookings = [{ id: 7, start: "12:00", end: "13:00", status: "booked" }];
  assert.equal(calendar("12:00", "12:30"), true);
  assert.match(nodes.get("calendar-current-status").textContent, /OCCUPIED/);
});
check("occupancy now does not block an unrelated future booking", () => {
  assert.equal(calendar("14:00", "14:30"), false);
});
check("a stale door disables new calendar requests", () => {
  calendarStale = true;
  assert.equal(calendar("14:00", "14:30"), true);
  assert.equal(nodes.get("calendar-message").textContent, "calendarDoorUnavailable");
  calendarStale = false;
});
check("a walk-in can book on the spot under the documented free-room scenario", () => {
  calendarState.board = { state: "IN_USE", presence: "person", color: "red", policy_time: "12:00" };
  calendarState.calendar.bookings = [];
  assert.equal(calendar("12:00", "12:30"), false);
});
check("a desk warning keeps the current time unavailable", () => {
  calendarState.board = { state: "DESK_CHECK", color: "coral", policy_time: "12:00" };
  assert.equal(calendar("12:00", "12:30"), true);
});
console.log(`\n${passed} passed, 0 failed`);
