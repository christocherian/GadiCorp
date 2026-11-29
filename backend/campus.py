"""The campus side of HANDOVER v1.2 (CONTRACTS §11 + §12), on top of hub.py's command pipeline.

hub.py stays the transport: bridge link, sessions, ids, expect_rev, pending -> ack. This module
adds what the backend owns as the campus system:
- the MRBS-like booking store (bookings.py): sync_policy with booking{id..}, next_booking,
  epoch_s and the §11.1 policy; a refresh every RESYNC_S real s; time_sync every TIME_SYNC_S;
- the write-back of board outcomes (loan, release, cancel) and the conflict path (keep the
  store's truth, revert the board, tell the user);
- email on evt no_show_suspected / early_leave_suspected (demo inbox, optional SMTP), magic
  links (GET confirms, POST acts; single-use, owner-scoped, expire at the booking end; R11/R12);
- Sound Key: the chime payload for the current booking, which (booking, window) was used,
  last_key_window for restore;
- restore after a board reset (§12.4) from the last board-reported state it logged;
- the policy-clock estimate, the booking-ownership check, diagnostics.

The board remains the only authority: nothing here marks a command as succeeded; it reads the
board's acks/states/evts. Refused intents are never re-sent under a new id (v1.0.2); periodic
time_sync / refresh messages are new periodic intents, not re-sends.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime
from collections import deque
from typing import TYPE_CHECKING, Any

from .bookings import ACTIVE, BookingStore, WritebackConflict, minutes_between
from .mail import Mailroom, SmtpSender, mask_email
from . import magic_pages as pages
from .protocol import (
    HERO_CLOCK_SCALE, HERO_POLICY, HERO_POLICY_TIME, LOAN_STATES, RELEASE_STATES, SYNC_BUSY_STATES,
    UNBOUND, code32_hex, hhmm_to_min, hms_to_s, min_to_hhmm, s_to_hms,
)
from . import soundkey_glue as sk

if TYPE_CHECKING:  # pragma: no cover
    from .hub import Hub, Request

log = logging.getLogger("backend.campus")

RESTORE_WINDOW_S = 60.0        # §12.3: restore only within 60 real s of bound
SYNC_STALE_S = 300.0           # R14: > 5 real min without sync -> stale
SNAPSHOT_PERSIST_EVERY_S = 5.0
FINAL = ("acked", "refused", "failed")
OPEN = ("pending", "checking")
STRONG_CLAIMS = ("sound_key", "owner_tap")   # booker proof the backend can see (POLICY_SPEC I5)
CLAIM_KINDS = ("presence", "sound_key", "owner_tap")
BASELINE_STATUSES = ("clear", "changed", "resolved")   # desk.status values that mean "a baseline exists"


def now_ms() -> int:
    return int(time.time() * 1000)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _booking_id_of(v: Any) -> int | None:
    if _is_int(v):
        return v
    if isinstance(v, dict) and _is_int(v.get("id")):
        return v["id"]
    return None


def local_hms(ms: int) -> str:
    return time.strftime("%H:%M:%S", time.localtime(ms / 1000))


# ---------------------------------------------------------------- policy clock
class PolicyClock:
    """Estimate of the board's (scaled) policy clock, to the second.

    A sync_policy/set_clock ack anchors it exactly (the board took `policy_time` when it processed
    the command: anchored at the midpoint of send and ack). State frames only give HH:MM, so they
    only correct an estimate that left the frame's minute; a sub-minute estimate inside the
    frame's minute is kept (v1.2 review: re-anchoring to HH:MM:00 at every minute change threw
    away up to a heartbeat x clock_scale and made restores/refreshes rewind the board)."""

    def __init__(self) -> None:
        self.anchor_s: float | None = None
        self.anchor_mono = 0.0
        self.scale = 1
        self.last_min: int | None = None

    def set(self, hms: str, scale: int, at_mono: float | None = None) -> None:
        s = hms_to_s(hms)
        if s is None:
            return
        self.anchor_s = float(s)
        self.anchor_mono = time.monotonic() if at_mono is None else at_mono
        self.scale = scale if _is_int(scale) and scale >= 1 else self.scale
        self.last_min = s // 60

    def on_frame(self, hhmm: Any, scale: Any) -> None:
        m = hhmm_to_min(hhmm)
        if m is None:
            return
        scale = scale if _is_int(scale) and scale >= 1 else self.scale
        est = self.now_s()
        mono = time.monotonic()
        if est is None or scale != self.scale:
            base = est if est is not None and int(est // 60) == m else m * 60.0
            self.anchor_s, self.anchor_mono, self.scale = base, mono, scale
        elif est < m * 60.0:
            self.anchor_s, self.anchor_mono = m * 60.0, mono          # the board's minute changed first
        elif est >= (m + 1) * 60.0 + scale * 1.0:                    # ahead beyond one heartbeat in transit
            self.anchor_s, self.anchor_mono = (m + 1) * 60.0 - 0.5, mono
        self.last_min = m

    def now_s(self) -> float | None:
        if self.anchor_s is None:
            return None
        return min(self.anchor_s + self.scale * (time.monotonic() - self.anchor_mono), 24 * 3600 - 1.0)

    def now_hhmm(self) -> str | None:
        s = self.now_s()
        return None if s is None else min_to_hhmm(s / 60.0)

    def now_hms(self) -> str | None:
        s = self.now_s()
        return None if s is None else s_to_hms(s)

    def view(self) -> dict:
        s = self.now_s()
        return {"estimate": None if s is None else time.strftime("%H:%M:%S", time.gmtime(s)),
                "clock_scale": self.scale if self.anchor_s is not None else None}


# ---------------------------------------------------------------- campus
class Campus:
    def __init__(self, hub: "Hub", settings) -> None:
        self.hub = hub
        self.s = settings
        self.room = hub.room
        self.store = BookingStore(self.room, settings.owner_account, settings.demo_owner_email)
        self.mail = Mailroom(settings.public_base_url)
        self.smtp = SmtpSender(settings.smtp_host, settings.smtp_port, settings.smtp_user,
                               settings.smtp_pass, settings.smtp_from)
        self.clock = PolicyClock()
        self.policy: dict = dict(HERO_POLICY)
        self.notices: deque[dict] = deque(maxlen=200)
        self._notice_id = 1

        # per-session sync bookkeeping
        self.session_synced = False
        self.session_synced_inferred = False
        self.bound_mono: float | None = None
        self.bound_fresh = False
        self.synced_booking: dict | None = None
        self.synced_next: dict | None = None
        self.synced_versions: dict[int, int] = {}
        self.last_sync_ok_ms: int | None = None
        self.last_sync_ok_mono: float | None = None
        self.last_time_sync_ok_ms: int | None = None
        self.last_time_sync_ok_mono: float | None = None
        self.last_epoch_sent_mono = 0.0
        self.last_resync_mono = 0.0
        self._sent_mono: dict[int, float] = {}         # request_id -> send time (clock anchoring)
        # a fresh bind that nothing synced (no restore / restore skipped or refused): §12.5 R14
        self.fallback_blocked = False                  # a deliberate reset_scenario keeps CHECKING
        self._fallback_last_mono = 0.0
        self._fallback_noticed_boot: str | None = None

        # per-booking facts the board loses on a reset (§12.4 restore scope, R11), from its own frames
        self.claim_kind: dict[int, str] = {}           # booking -> last evt claimed.by
        self.strong_claim_ms: dict[int, int] = {}      # booking -> last booker proof (key_ok / claimed / owner_arrived)
        self.on_way_used: set[int] = set()             # bookings whose owner_on_way the board acked
        self.suspect_ms: dict[int, int] = {}           # booking -> last no-show/early-leave email created_ms
        self.email_boot: dict[int, str | None] = {}    # email id -> board session it was created in

        # Sound Key
        self.served: dict[tuple[int, int], int] = {}   # (booking, window) -> payload served/injected
        self.used: set[tuple[int, int]] = set()        # (booking, window) the board accepted
        self.last_key_window: dict[int, int] = {}
        self.key_last_evt: dict | None = None

        # restore
        self.snapshot: dict | None = None
        self._snapshot_saved: str | None = None
        self._snapshot_saved_mono = 0.0
        self._restore_attempted_boot: str | None = None
        self.restore_info: dict | None = None
        self.baseline_lost = False                     # a reset dropped the board's desk baseline (§12.4)

        # write-back
        self.recorded_leases: set[tuple[int, int, str]] = set()
        self.pending_revert: dict | None = None
        self.req_ctx: dict[int, dict] = {}

        self._tasks: set[asyncio.Task] = set()

    # ------------------------------------------------------------ lifecycle
    def start(self) -> None:
        raw = self.hub.log.get_meta(self._snapshot_key)
        if raw:
            try:
                snap = json.loads(raw)
                if isinstance(snap, dict) and snap.get("room") == self.room:
                    self.snapshot = snap
                    self._snapshot_saved = raw
            except ValueError:
                pass
        if self.s.time_sync_s > 0 or self.s.resync_s > 0:
            self._spawn(self._periodic())

    def stop(self) -> None:
        self._persist_snapshot(force=True)
        for t in list(self._tasks):
            t.cancel()

    def _spawn(self, coro) -> asyncio.Task | None:
        try:
            t = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            coro.close()
            return None
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    @property
    def _snapshot_key(self) -> str:
        return f"restore_snapshot:{self.room}"

    # ------------------------------------------------------------ publish helpers
    def notice(self, kind: str, text_en: str, text_de: str, audience: dict, **data) -> dict:
        n = {"id": self._notice_id, "kind": kind, "audience": audience, "text_en": text_en, "text_de": text_de,
             "created_ms": now_ms(), "data": data}
        self._notice_id += 1
        self.notices.append(n)
        self.hub.log.write("notice", n)
        self.hub.bus.publish("notice", n)
        return n

    def publish_bookings(self) -> None:
        self.hub.bus.publish("bookings", {"room": self.room, "generation": self.store.generation,
                                          "bookings": [e.public() for e in self.store.bookings(self.room)]})

    # ------------------------------------------------------------ board views
    def board_state(self) -> dict | None:
        st = self.hub.state
        return st if isinstance(st, dict) and st.get("boot") not in (None, UNBOUND) else None

    def board_booking_id(self) -> int | None:
        st = self.board_state()
        return _booking_id_of(st.get("booking")) if st else None

    def board_policy_hhmm(self) -> str | None:
        st = self.board_state() if self.session_synced else None  # unsynced clocks mean nothing
        t = st.get("policy_time") if st else None
        return t if hhmm_to_min(t) is not None else None

    def current_entry(self):
        """The booking the room is in now: the board's booking id if it reports one, else the
        store's current booking at the board's policy time."""
        bid = self.board_booking_id()
        if bid is not None:
            return self.store.get(bid)
        now = self.board_policy_hhmm() or self.clock.now_hhmm()
        if now is None:
            return None
        cur, _ = self.store.current_and_next(self.room, now)
        return cur

    # ------------------------------------------------------------ hub hooks
    def on_session(self, boot: str, fresh: bool) -> None:
        self.session_synced = False
        self.session_synced_inferred = False
        self.bound_mono = time.monotonic()
        self.bound_fresh = fresh
        self.restore_info = None
        self.synced_booking = self.synced_next = None
        self.last_sync_ok_ms = self.last_sync_ok_mono = None
        self.last_time_sync_ok_mono = None
        self.last_epoch_sent_mono = 0.0
        self.fallback_blocked = False
        self._fallback_last_mono = 0.0

    def on_board_reset(self) -> None:
        self.session_synced = False
        self._persist_snapshot(force=True)

    def on_sent(self, req: "Request") -> None:
        if req.action in ("sync_policy", "time_sync"):
            self.last_epoch_sent_mono = time.monotonic()
        if req.action in ("sync_policy", "set_clock"):
            self._sent_mono[req.request_id] = time.monotonic()
            while len(self._sent_mono) > 64:
                self._sent_mono.pop(next(iter(self._sent_mono)))

    def _reset_booking_facts(self) -> None:
        self.claim_kind.clear()
        self.strong_claim_ms.clear()
        self.on_way_used.clear()
        self.suspect_ms.clear()
        self.email_boot.clear()

    def on_state(self, f: dict) -> None:
        boot = f.get("boot")
        if boot in (None, UNBOUND) or boot != self.hub.boot:
            return
        if not self.session_synced and not self.bound_fresh and f.get("state") not in (None, "CHECKING"):
            # adopted session (backend restarted while the board stayed bound): the board was synced by
            # an earlier backend run, so its state counts as synced (snapshot + periodic refresh resume)
            self.session_synced = True
            self.session_synced_inferred = True
        if self.session_synced:
            # only a synced board's policy_time means anything: after a reset the CHECKING frames carry
            # the board's default clock, which must not drag the estimate used for restore
            self.clock.on_frame(f.get("policy_time"), f.get("clock_scale"))
            self._update_snapshot(f)
            desk = f.get("desk") if isinstance(f.get("desk"), dict) else {}
            if self.baseline_lost and desk.get("status") in BASELINE_STATUSES:
                self.baseline_lost = False             # staff captured a new baseline
        self._writeback_lease(f)
        self._try_revert()
        self._maybe_auto_restore(f)

    def on_evt(self, f: dict) -> None:
        if f.get("boot") in (None, UNBOUND) or f.get("boot") != self.hub.boot:
            return
        t = f.get("type")
        if t in ("key_ok", "key_bad"):
            self._on_key_evt(f)
            if t == "key_ok":
                self._note_strong_claim(_booking_id_of(f.get("booking")))
        elif t in ("no_show_suspected", "early_leave_suspected"):
            bid = _booking_id_of(f.get("booking"))
            if bid is None:
                bid = self.board_booking_id()
            self._email_for(t, bid)
        elif t == "claimed":
            bid = _booking_id_of(f.get("booking"))
            if bid is None:
                bid = self.board_booking_id()
            if bid is not None and f.get("by") in CLAIM_KINDS:
                self.claim_kind[bid] = f["by"]
                if f["by"] in STRONG_CLAIMS:
                    self._note_strong_claim(bid)
        elif t == "grace_extended":
            bid = _booking_id_of(f.get("booking"))
            if bid is None:
                bid = self.board_booking_id()
            if bid is not None:
                self.on_way_used.add(bid)
        elif t == "scenario_reset":
            self.session_synced = False
            self.fallback_blocked = True

    def _note_strong_claim(self, bid: int | None) -> None:
        if bid is None:
            bid = self.board_booking_id()
        if bid is not None:
            self.strong_claim_ms[bid] = now_ms()

    def on_request_final(self, req: "Request") -> None:
        ctx = self.req_ctx.pop(req.request_id, {})
        sent = self._sent_mono.pop(req.request_id, None)
        ok = req.status == "acked" and req.ok is True
        same_session = req.boot == self.hub.boot
        # the board took policy_time when it processed the command: between our send and its ack
        at_mono = None if sent is None else (sent + time.monotonic()) / 2.0
        if req.action == "sync_policy":
            if ok and same_session:
                p = req.params
                if "policy_time" in p:
                    self.session_synced = True
                    self.clock.set(p["policy_time"], p.get("clock_scale", self.clock.scale), at_mono)
                self.synced_booking = p.get("booking")
                self.synced_next = p.get("next_booking")
                for bid, ver in (ctx.get("versions") or {}).items():
                    self.synced_versions[bid] = ver
                if isinstance(p.get("policy"), dict):
                    self.policy = dict(p["policy"])
                self.last_sync_ok_ms, self.last_sync_ok_mono = now_ms(), time.monotonic()
            if ctx.get("restore_from") is not None or str(req.origin).endswith(":restore"):
                self._restore_done(req, ctx)
            elif ctx.get("fallback"):
                self._fallback_done(req, ctx)
        elif req.action == "time_sync" and ok and same_session:
            self.last_time_sync_ok_ms, self.last_time_sync_ok_mono = now_ms(), time.monotonic()
        elif req.action == "set_clock" and ok and same_session:
            self.clock.set(req.params.get("policy_time"), req.params.get("clock_scale"), at_mono)
        elif req.action == "owner_arrived" and ok:
            self._note_strong_claim(ctx.get("booking_id"))
        elif req.action == "owner_on_way" and ok:
            bid = ctx.get("booking_id")
            bid = bid if _is_int(bid) else self.board_booking_id()
            if bid is not None:
                self.on_way_used.add(bid)
        elif req.action == "reset_scenario" and ok:
            self.session_synced = False
            self.fallback_blocked = True
            self.snapshot = None
            self.hub.log.set_meta(self._snapshot_key, "")
            self._reset_booking_facts()
        elif req.action == "release":
            if ok and not str(req.origin).startswith("writeback_revert"):
                self._writeback_release(req, ctx)
            if str(req.origin).startswith("writeback_revert") and self.pending_revert is not None \
                    and self.pending_revert.get("request_id") == req.request_id:
                self._revert_done(req)
        if str(req.origin).startswith("writeback_revert:resync") and self.pending_revert is not None \
                and self.pending_revert.get("request_id") == req.request_id:
            self._revert_done(req)

    # ------------------------------------------------------------ sync
    def sync_params(self, *, policy_time: str | None, clock_scale: int | None,
                    restore: dict | None = None, at_hhmm: str | None = None) -> tuple[dict, dict]:
        """booking/next_booking from the store at `at_hhmm` (default: policy_time, else the board's
        reported policy time, else the estimate). Without policy_time the board keeps its clock."""
        at = at_hhmm or policy_time or self.board_policy_hhmm() or self.clock.now_hhmm() or HERO_POLICY_TIME
        at_s = hms_to_s(at) if isinstance(at, str) else None
        at = min_to_hhmm(at_s / 60.0) if at_s is not None else at   # the store works in HH:MM
        cur, nxt = self.store.current_and_next(self.room, at)
        params: dict = {"booking": self.store.booking_param(cur), "next_booking": self.store.next_param(nxt),
                        "policy": dict(self.policy)}
        if policy_time is not None:
            params["policy_time"] = policy_time
            params["clock_scale"] = clock_scale if clock_scale is not None else self.clock.scale
        if restore is not None:
            params["restore"] = restore
        versions = {e.id: e.version for e in (cur, nxt) if e is not None}
        return params, {"versions": versions}

    async def submit(self, action: str, role: str, params: dict, *, origin: str, internal: bool,
                     ctx: dict | None = None):
        return await self.hub.submit(action=action, role=role, params=params, origin=origin, internal=internal,
                                     ctx=ctx)

    async def sync_store_to_board(self, origin: str = "calendar:create"):
        """Best-effort schedule refresh for calendar changes; periodic sync remains the fallback."""
        if self.hub.state and self.hub.state.get("state") in SYNC_BUSY_STATES:
            return None
        if self.hub._has_open():
            return None
        now = self.board_policy_hhmm() or self.clock.now_hhmm() or HERO_POLICY_TIME
        params, ctx = self.sync_params(policy_time=now, clock_scale=self.clock.scale, at_hhmm=now)
        try:
            return await self.submit("sync_policy", "director", params, origin=origin, internal=True, ctx=ctx)
        except Exception:
            log.exception("calendar booking could not be synced immediately; periodic sync will retry")
            return None

    async def hero_scenario(self, policy_time: Any = None, clock_scale: Any = None, reset: bool = False):
        from .fixtures import default_fixtures
        from .hub import ApiError
        from .protocol import ParamError, validate_params

        # The interactive demo should be immediately testable on the laptop running the
        # backend. Keep explicit policy_time overrides for deterministic judge scenarios,
        # but otherwise start the hero booking at the current local minute for 45 minutes (room for the grace skip and the whole story).
        realtime_start = None
        if policy_time is None:
            now = datetime.now().astimezone()
            start_min = now.hour * 60 + now.minute
            realtime_start = min_to_hhmm(start_min)
        pt = realtime_start or HERO_POLICY_TIME if policy_time is None else policy_time
        # A real-time booking must not be accelerated by the hero scenario's x20 clock;
        # explicit clock_scale overrides remain available for scripted demos.
        cs = 1 if realtime_start is not None and clock_scale is None else (
            HERO_CLOCK_SCALE if clock_scale is None else clock_scale
        )
        self.policy = dict(HERO_POLICY)
        params, ctx = self.sync_params(policy_time=pt, clock_scale=cs, at_hhmm=pt if isinstance(pt, str) else None)
        try:
            validate_params("sync_policy", "director", params)
        except ParamError as e:
            raise ApiError(400, "bad_params", str(e)) from None
        self.hub._link_ready(True)
        if reset:
            rr = await self.submit("reset_scenario", "director", {}, origin="demo:hero_reset", internal=False)
            await self.wait_final(rr, self.s.ack_timeout_s + 0.5)
            if rr.status != "acked":
                raise ApiError(409, "reset_failed", f"reset_scenario: {rr.status}" + (f":{rr.reason}" if rr.reason else ""))
            want = (rr.ack or {}).get("rev")
            if _is_int(want):
                deadline = time.monotonic() + 2.0
                while (self.hub.rev is None or self.hub.rev < want) and time.monotonic() < deadline:
                    await asyncio.sleep(0.02)
        # fresh demo day: fixtures, bookings, inbox, Sound Key + restore bookkeeping
        self.hub.fixtures = default_fixtures()
        hero_booking = None
        hero_next_booking = None
        if realtime_start is not None:
            start_min = hhmm_to_min(realtime_start)
            assert start_min is not None
            hero_booking = {
                "id": 7,
                "start": realtime_start,
                "end": min_to_hhmm(start_min + 45),
                "lend_ok": True,
            }
            hero_next_booking = {
                "id": 8,
                "start": min_to_hhmm(start_min + 45),
                "end": min_to_hhmm(start_min + 60),
            }
        self.store.reset(hero_booking, hero_next_booking)
        self.mail.reset()
        self.served.clear()
        self.used.clear()
        self.last_key_window.clear()
        self.recorded_leases.clear()
        self.pending_revert = None
        self.snapshot = None
        self.hub.log.set_meta(self._snapshot_key, "")
        self._reset_booking_facts()
        params, ctx = self.sync_params(policy_time=pt, clock_scale=cs, at_hhmm=pt)
        self.publish_bookings()
        return await self.submit("sync_policy", "director", params, origin="demo:hero", internal=False, ctx=ctx)

    async def wait_final(self, req, timeout: float):
        deadline = time.monotonic() + timeout
        while req.status == "pending" and time.monotonic() < deadline:
            await asyncio.sleep(0.02)
        return req

    # ------------------------------------------------------------ periodic
    async def _periodic(self) -> None:
        intervals = [x for x in (self.s.time_sync_s, self.s.resync_s) if x > 0]
        tick = max(0.02, min(1.0, min(intervals) / 4))
        while True:
            await asyncio.sleep(tick)
            try:
                await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # never let the loop die
                log.exception("periodic tick failed")

    async def _tick(self) -> None:
        from .hub import ApiError
        hub = self.hub
        if not self.session_synced:
            await self._unsynced_fallback()
            return
        if hub.boot is None or hub.state is None or hub.ws is None:
            return
        if hub.bridge_status == "serial_lost":
            return
        now = time.monotonic()
        if self.s.time_sync_s > 0 and now - self.last_epoch_sent_mono >= self.s.time_sync_s:
            try:
                await self.submit("time_sync", "director", {}, origin="periodic:time_sync", internal=True)
            except ApiError as e:
                log.info("time_sync not sent: %s", e.code)
        if self.s.resync_s > 0 and now - self.last_resync_mono >= self.s.resync_s:
            self.last_resync_mono = now
            st = hub.state.get("state")
            if st in SYNC_BUSY_STATES:
                return  # the board would answer busy; the next tick checks again
            if self.pending_revert is not None:
                return  # a conflict revert owns the next sync
            params, ctx = self.resync_params()
            if not self.booking_differs(params):
                return  # the board already has the booking system's current + next booking
            try:
                await self.submit("sync_policy", "director", params, origin="periodic:sync", internal=True, ctx=ctx)
            except ApiError as e:
                log.info("periodic sync not sent: %s", e.code)

    def resync_params(self) -> tuple[dict, dict]:
        """A re-sync keeps the board's clock: policy_time = the board's current policy time (the
        estimate, to the second: v1.2 review, a minute floor rewound every board timer by up to
        59 s), clock_scale = the board's current scale."""
        st = self.board_state() or {}
        now = self.clock.now_hms() or self.board_policy_hhmm() or HERO_POLICY_TIME
        scale = st.get("clock_scale") if _is_int(st.get("clock_scale")) else self.clock.scale
        return self.sync_params(policy_time=now, clock_scale=scale, at_hhmm=self.board_policy_hhmm() or now)

    def policy_now(self, snap: dict | None = None) -> tuple[float | None, int]:
        """(policy seconds now, clock_scale): the live estimate, else (backend restarted) the last
        logged snapshot's estimate + the real time since it was logged x its scale."""
        s = self.clock.now_s()
        if s is not None:
            return s, self.clock.scale
        snap = snap if snap is not None else self.snapshot
        if isinstance(snap, dict):
            scale = snap.get("clock_scale") if _is_int(snap.get("clock_scale")) and snap["clock_scale"] >= 1 else 1
            base = snap.get("policy_s")
            if not isinstance(base, (int, float)):
                m = hhmm_to_min(snap.get("policy_time"))
                base = None if m is None else m * 60.0
            if base is not None and _is_int(snap.get("logged_ms")):
                return min(base + scale * max(0, now_ms() - snap["logged_ms"]) / 1000.0, 24 * 3600 - 1.0), scale
        return None, self.clock.scale

    async def _unsynced_fallback(self) -> None:
        """v1.2 review (R14): a freshly bound board that nothing synced (no snapshot, auto-restore off,
        the restore window passed, or the restore was refused) stays CHECKING grey forever. After the
        restore window (`unsynced_sync_s`, default 60 real s = R14's refresh period) the backend sends
        one plain sync_policy from the booking system (a new periodic intent, at most once per
        resync period; never after a deliberate reset_scenario) and tells staff."""
        from .hub import ApiError
        hub = self.hub
        delay = getattr(self.s, "unsynced_sync_s", RESTORE_WINDOW_S)
        if (delay is None or delay < 0 or self.session_synced or not self.bound_fresh or self.fallback_blocked
                or self.bound_mono is None):
            return
        st = hub.state
        if (hub.boot is None or hub.ws is None or hub.bridge_status == "serial_lost" or not isinstance(st, dict)
                or st.get("boot") != hub.boot or st.get("state") != "CHECKING"):
            return
        now = time.monotonic()
        if now - self.bound_mono < delay:
            return
        if (self.restore_info or {}).get("status") in ("sending", "pending", "checking"):
            return
        if any(r.boot == hub.boot and r.status in OPEN and r.action in ("sync_policy", "reset_scenario")
               for r in hub.requests.values()):
            return
        if self._fallback_last_mono and now - self._fallback_last_mono < max(self.s.resync_s or 0.0, 5.0):
            return
        pt, scale = self.policy_now()
        if pt is None:
            if self._fallback_noticed_boot != hub.boot:
                self._fallback_noticed_boot = hub.boot
                self.notice("board_unsynced", "The board is bound but not synced, and the backend has no policy clock "
                            "to resume from: it stays CHECKING until the director starts the scenario.",
                            "Die Tafel ist verbunden, aber nicht synchronisiert, und es gibt keine Uhrzeit zum "
                            "Fortsetzen: Sie bleibt auf PRÜFEN, bis die Regie das Szenario startet.", {"role": "staff"})
            return
        self._fallback_last_mono = now
        pt_hms = s_to_hms(pt)
        params, ctx = self.sync_params(policy_time=pt_hms, clock_scale=scale, at_hhmm=pt_hms[:5])
        ctx["fallback"] = True
        ctx["why"] = self._restore_skip_reason()
        ctx["logged_desk"] = (self.snapshot or {}).get("desk_status")
        try:
            await self.submit("sync_policy", "director", params, origin="auto:resync_after_reset", internal=True,
                              ctx=ctx)
        except ApiError as e:
            log.info("post-reset sync not sent: %s", e.code)

    def _restore_skip_reason(self) -> str:
        info = self.restore_info or {}
        if info.get("status") in ("refused", "failed", "not_sent"):
            return f"restore {info['status']}" + (f": {info.get('reason')}" if info.get("reason") else "")
        if self.snapshot is None:
            return "no logged state to restore"
        if not self.s.auto_restore:
            return "auto-restore is off and no restore was requested"
        return "the 60-s restore window passed"

    def _fallback_done(self, req, ctx: dict) -> None:
        if req.status != "acked":
            return  # the next resync period may try again (a new periodic intent, never a re-send)
        why = ctx.get("why") or "nothing to restore"
        at = local_hms(now_ms())
        self.notice("resynced_after_reset",
                    f"The board restarted; nothing was restored ({why}). Synced from the booking system at {at}: "
                    "loans, holds and check-ins from before the restart are not on the board.",
                    f"Die Tafel wurde neu gestartet; nichts wiederhergestellt ({why}). Um {at} aus dem Buchungssystem "
                    "synchronisiert: Ausleihen, Halte und Check-ins von vorher sind nicht auf der Tafel.",
                    {"role": "staff"}, request_id=req.request_id)
        self._baseline_notice(ctx.get("logged_desk"), req.request_id)

    def booking_differs(self, params: dict) -> bool:
        """Compare the store's booking/next_booking with what the board reports (or, for frames
        without those fields, with the last acked sync)."""
        st = self.board_state() or {}

        def norm(b, keys):
            return None if not isinstance(b, dict) else tuple(b.get(k) for k in keys)
        kb, kn = ("id", "start", "end", "lend_ok"), ("id", "start", "end")
        have_b = st.get("booking") if "booking" in st else self.synced_booking
        have_n = st.get("next_booking") if "next_booking" in st else self.synced_next
        return norm(params.get("booking"), kb) != norm(have_b, kb) or             norm(params.get("next_booking"), kn) != norm(have_n, kn)

    # ------------------------------------------------------------ ownership / scoping
    def check_user_action(self, action: str, role: str, params: dict) -> dict:
        """Backend-side checks that need the booking store / latest state. Returns the request ctx."""
        from .hub import ApiError
        ctx: dict = {}
        if role == "owner" and action in ("owner_arrived", "owner_on_way", "release", "resolve_handover"):
            bid = self.board_booking_id()
            if bid is not None:
                e = self.store.get(bid)
                if e is None or e.owner != self.s.owner_account:
                    raise ApiError(403, "not_owner", "this owner token does not own the room's current booking")
                ctx["booking_id"] = bid
        if role == "borrower" and action in ("checkout", "borrower_left"):
            st = self.board_state()
            lease = st.get("lease") if st else None
            if isinstance(lease, dict) and isinstance(lease.get("session"), str) \
                    and params.get("session") != lease["session"]:
                code = "not_holder" if action == "checkout" else "not_borrower"
                raise ApiError(403, code, "a borrower may only end their own active session")
        if action == "release":
            st = self.board_state()
            ctx.setdefault("booking_id", self.board_booking_id())
            ctx["cancel"] = not (st and st.get("claimed") is True)
        return ctx

    # ------------------------------------------------------------ write-back
    def _writeback_lease(self, f: dict) -> None:
        lease = f.get("lease")
        bid = _booking_id_of(f.get("booking"))
        if not isinstance(lease, dict) or bid is None or not isinstance(lease.get("id"), str):
            return
        key = (self.store.generation, bid, lease["id"])
        if key in self.recorded_leases:
            return
        self.recorded_leases.add(key)
        start = f.get("policy_time") if hhmm_to_min(f.get("policy_time")) is not None else (self.clock.now_hhmm() or "00:00")
        until = lease.get("until") if hhmm_to_min(lease.get("until")) is not None else start
        try:
            self.store.record_loan(bid, lease["id"], str(lease.get("session")), start, until,
                                   self.synced_versions.get(bid))
            self.publish_bookings()
        except WritebackConflict as e:
            self._conflict("loan", bid, e, {"role": "borrower", "session": lease.get("session"), "booking_id": bid})

    def _writeback_release(self, req, ctx: dict) -> None:
        bid = ctx.get("booking_id")
        if not _is_int(bid):
            return
        at = self.board_policy_hhmm() or self.clock.now_hhmm()
        try:
            self.store.release(bid, at, self.synced_versions.get(bid), cancel=bool(ctx.get("cancel")))
            self.publish_bookings()
        except WritebackConflict as e:
            self._conflict("cancel" if ctx.get("cancel") else "release", bid, e, {"role": "owner", "booking_id": bid})

    def _conflict(self, op: str, bid: int, exc: WritebackConflict, audience: dict) -> None:
        e = self.store.get(bid)
        revert = "release" if (e is None or e.status != ACTIVE) else "resync"
        if op in ("release", "cancel") and revert == "release":
            revert = None  # the board already released; the store agrees nothing is booked
        if revert == "release":
            text_en = (f"The booking system rejected this {op} ({exc.code}): booking {bid} is no longer active there. "
                       "The room follows the booking system and is handed back as soon as the current loan ends.")
            text_de = (f"Das Buchungssystem hat dies abgelehnt ({exc.code}): Buchung {bid} ist dort nicht mehr aktiv. "
                       "Der Raum folgt dem Buchungssystem, sobald die aktuelle Ausleihe endet.")
        elif revert == "resync":
            text_en = (f"The booking system rejected this {op} ({exc.code}): booking {bid} was changed there. "
                       "The room is updated to the booking system's version.")
            text_de = (f"Das Buchungssystem hat dies abgelehnt ({exc.code}): Buchung {bid} wurde dort geändert. "
                       "Der Raum übernimmt die Version des Buchungssystems.")
        else:
            text_en = f"The booking system already shows booking {bid} as not active ({exc.code}); nothing to undo."
            text_de = f"Buchung {bid} ist im Buchungssystem bereits nicht aktiv ({exc.code}); nichts rückgängig zu machen."
        self.notice("writeback_conflict", text_en, text_de, audience, op=op, booking_id=bid, conflict=exc.code,
                    detail=exc.detail, revert=revert)
        if revert is not None:
            self.pending_revert = {"kind": revert, "booking_id": bid, "op": op, "created_ms": now_ms(),
                                   "request_id": None, "status": "waiting"}
            self._try_revert()

    def _try_revert(self) -> None:
        pr = self.pending_revert
        if not pr or pr.get("request_id") is not None:
            return
        st = self.board_state()
        if st is None or self.hub.ws is None:
            return
        state = st.get("state")
        if pr["kind"] == "release":
            if self.board_booking_id() != pr["booking_id"]:
                pr["status"] = "resolved_by_board"
                self.pending_revert = None
                return
            if state not in RELEASE_STATES:
                return  # R10: the loan finishes first
            action, params, origin = "release", {}, f"writeback_revert:{pr['booking_id']}"
            role = "owner"
        else:
            if state in SYNC_BUSY_STATES:
                return
            params, _ctx = self.resync_params()
            action, origin, role = "sync_policy", f"writeback_revert:resync:{pr['booking_id']}", "director"
        pr["status"] = "sending"
        pr["request_id"] = -1  # reserved while the task runs

        async def go():
            from .hub import ApiError
            try:
                req = await self.submit(action, role, params, origin=origin, internal=True,
                                        ctx=_ctx_versions(self, params) if action == "sync_policy" else None)
                pr["request_id"] = req.request_id
                pr["status"] = "sent"
                if req.status in FINAL:
                    self._revert_done(req)
            except ApiError as e:
                pr["request_id"] = None
                pr["status"] = f"waiting ({e.code})"
        self._spawn(go())

    def _revert_done(self, req) -> None:
        pr = self.pending_revert
        if pr is None:
            return
        self.pending_revert = None
        if req.status == "acked":
            self.notice("writeback_reverted",
                        f"The room now matches the booking system again (booking {pr['booking_id']}).",
                        f"Der Raum entspricht wieder dem Buchungssystem (Buchung {pr['booking_id']}).",
                        {"role": "staff", "booking_id": pr["booking_id"]}, request_id=req.request_id)
        else:  # never re-sent automatically under a new id (v1.0.2)
            self.notice("writeback_revert_failed",
                        f"Reverting the room to the booking system failed ({req.status}:{req.reason}). Staff action needed.",
                        f"Rücksetzen auf das Buchungssystem fehlgeschlagen ({req.status}:{req.reason}). Bitte Personal.",
                        {"role": "staff", "booking_id": pr["booking_id"]}, request_id=req.request_id)

    # ------------------------------------------------------------ Sound Key
    def soundkey_key(self) -> tuple[bytes | None, bool]:
        if self.s.soundkey_key:
            return self.s.soundkey_key, False
        if self.s.soundkey_dev:
            return sk.DEV_ROOM_KEY, True
        return None, False

    def chime_payload(self, booking_id: int, epoch_s: int, record: bool = True) -> tuple[int, int]:
        key, _dev = self.soundkey_key()
        assert key is not None
        payload = sk.make_payload(key, self.room, booking_id, epoch_s)
        w = sk.window_of_epoch(epoch_s)
        if record:
            self.served[(booking_id, w)] = payload
            for k in [k for k in self.served if k[1] < w - 4]:
                del self.served[k]
        return payload, w

    def _on_key_evt(self, f: dict) -> None:
        t = f.get("type")
        bid = _booking_id_of(f.get("booking"))
        if bid is None:
            bid = self.board_booking_id()
        rec = {"type": t, "reason": f.get("reason"), "booking": bid, "at_ms": now_ms(), "seq": f.get("seq"),
               "source": f.get("source")}
        if t == "key_ok" and bid is not None:
            w = f.get("window") if _is_int(f.get("window")) else None
            if w is None and isinstance(f.get("code32"), str):
                try:
                    code = int(f["code32"], 16)
                    w = next((cw for (b, cw), p in self.served.items() if b == bid and p == code), None)
                except ValueError:
                    w = None
            if w is None:
                now_w = sk.window_of_epoch(time.time())
                cands = [cw for (b, cw) in self.served if b == bid and abs(cw - now_w) <= 1]
                w = max(cands) if cands else now_w
            self.used.add((bid, w))
            self.last_key_window[bid] = max(self.last_key_window.get(bid, w), w)
            rec["window"] = w
        self.key_last_evt = rec

    # ------------------------------------------------------------ email
    def _email_for(self, etype: str, bid: int | None) -> None:
        if bid is None:
            return
        e = self.store.get(bid)
        if e is None:
            self.notice("email_skipped", f"{etype} for booking {bid}, which the booking system does not know: no email.",
                        f"{etype} für unbekannte Buchung {bid}: keine E-Mail.", {"role": "staff"}, booking_id=bid)
            return
        if self.mail.already_sent(bid, etype):
            return  # R12: at most one email of each type per booking
        if etype == "early_leave_suspected" and e.keep_until_end:
            return  # R12: "Keep" -> no further early-leave emails
        if e.status != ACTIVE:
            return
        now = self.board_policy_hhmm() or self.clock.now_hhmm() or e.start
        if etype == "no_show_suspected":
            subject = f"Nobody has checked in to {e.room} ({e.start}-{e.end}) / Niemand eingecheckt"
            head = (f"Your booking of {e.room} ({e.start}-{e.end}) has started, but nobody has checked in and no one "
                    f"is detected in the monitored area.\nDeine Buchung von {e.room} ({e.start}-{e.end}) hat "
                    "begonnen, aber niemand hat eingecheckt.")
            tail = ("If you do nothing: after the grace time the room shows UNCLAIMED and may be lent until you "
                    "arrive. Your booking keeps priority.")
            links = [("owner_on_way", "I'm on my way (+10 min)", False), ("release", "Cancel booking", True)]
        else:
            el = int(self.policy.get("early_leave_s", 600))
            left_at = min_to_hhmm((hhmm_to_min(now) or 0) - el / 60.0)
            remaining = max(0, minutes_between(now, e.end) or 0)
            subject = f"Release the remaining {remaining} min of {e.room}? / Restzeit freigeben?"
            # §12.1: presence = the camera's monitored area, never "the whole room is empty"
            head = (f"No one has been detected in the monitored area of {e.room} since about {left_at}. Release "
                    f"the remaining {remaining} min ({now}-{e.end}) for others?\nIm überwachten Bereich von {e.room} "
                    f"wurde seit etwa {left_at} niemand erkannt. Die restlichen {remaining} Min. freigeben?")
            tail = "If you do nothing, the booking stays yours until its end."
            links = [("release", "Release", False), ("keep", "Keep", False)]
        em = self.mail.create(etype, bid, e.room, e.owner, e.owner_email, subject, head, links, tail,
                              expires_hhmm=e.end)
        self.suspect_ms[bid] = em.created_ms          # R11: a booker proof after this = "re-claimed"
        self.email_boot[em.id] = self.hub.boot
        if self.smtp.configured:
            em.smtp = "queued"
            self._spawn(self._smtp_send(em))
        self.hub.log.write("email", {**em.summary(), "to": mask_email(em.to)})
        self.hub.bus.publish("email", em.summary())

    async def _smtp_send(self, em) -> None:
        em.smtp = await asyncio.to_thread(self.smtp.send, em.to, em.subject, em.text)
        self.hub.bus.publish("email", em.summary())

    # ------------------------------------------------------------ magic links
    def _link_check(self, token: str) -> tuple[Any, Any, tuple[int, str] | None]:
        lk = self.mail.link(token)
        if lk is None:
            return None, None, (404, pages.result_page("This link is not valid", "Dieser Link ist ungültig",
                                                      "It may have been replaced by a newer email.", "err"))
        e = self.store.get(lk.booking_id)
        if lk.generation != self.mail.generation or e is None:
            return lk, e, (410, pages.result_page("This link has expired", "Dieser Link ist abgelaufen",
                                                  "The demo was reset, so this booking no longer exists.", "info"))
        if lk.owner != e.owner:
            return lk, e, (403, pages.result_page("Not your booking", "Nicht deine Buchung",
                                                  "This link belongs to another booking.", "err"))
        end = (lk.expires_hhmm or e.end)
        now = self.board_policy_hhmm() or self.clock.now_hhmm()
        too_old = (now_ms() - lk.created_ms) / 1000 > 6 * 3600
        if too_old or (now is not None and hhmm_to_min(now) >= hhmm_to_min(end)):
            return lk, e, (410, pages.result_page("This link has expired", "Dieser Link ist abgelaufen",
                                                  f"The booking ended at {end}. Links only work while the booking runs.",
                                                  "info"))
        return lk, e, None

    def magic_get(self, token: str) -> tuple[int, str]:
        lk, e, err = self._link_check(token)
        if err is not None:
            if lk is not None and lk.used_ms is not None and lk.outcome and err[0] != 404:
                return 200, self._outcome_page(lk)
            return err
        if lk.used_ms is not None:
            return 200, self._outcome_page(lk)
        return 200, pages.confirm_page(action=lk.action, cancel=lk.cancel, room=e.room, start=e.start,
                                       end=(lk.expires_hhmm or e.end), token=lk.token)

    async def magic_post(self, token: str) -> tuple[int, str]:
        from .hub import ApiError
        lk, e, err = self._link_check(token)
        if err is not None:
            return err
        if lk.used_ms is not None:
            return 409, self._outcome_page(lk, already=True)
        if lk.action == "keep":
            self.store.keep(e.id)
            lk.used_ms = now_ms()
            lk.outcome = {"status": "done", "kind": "keep"}
            self.publish_bookings()
            return 200, self._outcome_page(lk)
        if e.status != ACTIVE:
            if lk.action == "release":
                lk.used_ms = now_ms()
                lk.outcome = {"status": "done", "kind": "already_" + e.status}
                return 200, self._outcome_page(lk)
            return 410, pages.result_page("This booking is no longer active", "Diese Buchung ist nicht mehr aktiv",
                                          f"The booking system shows it as {e.status}.", "info")
        board_bid = self.board_booking_id()
        if board_bid is not None and board_bid != lk.booking_id:
            return 410, pages.result_page("This booking is no longer current", "Diese Buchung ist nicht mehr aktuell",
                                          "The room has moved on to another booking.", "info")
        if lk.action == "release" and self._reclaimed_across_reset(lk):
            # R11 "you're checked in": the booker proved presence after this email, but the board that saw
            # the email was reset since, so the restored board cannot know (v1.2 review). Nothing is sent.
            lk.used_ms = now_ms()
            lk.outcome = {"status": "refused", "reason": "busy", "request_id": None, "by": "backend"}
            return 200, self._outcome_page(lk)
        # single-use under concurrency: claim the link BEFORE the await (a double tap or a mail scanner
        # racing the user would otherwise send two commands); roll back if nothing reached the room
        lk.used_ms = now_ms()
        lk.outcome = {"status": "pending", "request_id": None}
        try:
            req = await self.submit(lk.action, "owner", {}, origin=f"magic:{lk.email_id}:{lk.action}",
                                    internal=False, ctx={"booking_id": lk.booking_id, "cancel": lk.cancel})
        except ApiError as ex:
            lk.used_ms = None   # not consumed: nothing reached the room
            lk.outcome = None
            return 503, pages.result_page("The room cannot be reached right now", "Der Raum ist gerade nicht erreichbar",
                                          f"Nothing was changed ({ex.code}). This link stays valid; please try again "
                                          "in a moment.", "err")
        lk.request_id = req.request_id
        lk.outcome = {"status": req.status, "reason": req.reason, "request_id": req.request_id}
        await self.wait_final(req, self.s.magic_wait_s)
        lk.outcome = {"status": req.status, "reason": req.reason, "request_id": req.request_id}
        return (200 if req.status in ("acked", "refused", "pending", "checking") else 502), self._outcome_page(lk)

    def _reclaimed_across_reset(self, lk) -> bool:
        """R11 across a reset: a booker proof (key_ok / claimed by sound_key|owner_tap / acked owner_arrived)
        logged after the last suspect email of this booking, where that email was created in an earlier
        board session than the current one (in the same session the board itself answers busy)."""
        eboot = self.email_boot.get(lk.email_id)
        if eboot is None or eboot == self.hub.boot:
            return False
        claim = self.strong_claim_ms.get(lk.booking_id)
        last_email = self.suspect_ms.get(lk.booking_id)
        return claim is not None and last_email is not None and claim > last_email

    def _outcome_page(self, lk, already: bool = False) -> str:
        o = dict(lk.outcome or {})
        if o.get("request_id") is not None and o.get("status") in ("pending", "checking"):
            req = self.hub.requests.get(o["request_id"])
            if req is not None:
                o.update(status=req.status, reason=req.reason)
                lk.outcome = {**lk.outcome, "status": req.status, "reason": req.reason}
        st, reason = o.get("status"), o.get("reason")
        e = self.store.get(lk.booking_id)
        end = (lk.expires_hhmm or (e.end if e else "?"))
        pre = "This link was already used. " if already else ""
        if o.get("kind") == "keep":
            return pages.result_page("Kept", "Behalten", pre + f"The room stays yours until {end}. "
                                     "You will get no more reminders for this booking.")
        if o.get("kind", "").startswith("already_"):
            return pages.result_page("Already released", "Bereits freigegeben",
                                     pre + "The booking system already shows this booking as not active.", "info")
        if st in ("pending", "checking"):
            return pages.pending_page(lk.token, o.get("request_id"))
        if st == "acked":
            if lk.action == "owner_on_way":
                return pages.result_page("See you soon: 10 more minutes", "Bis gleich: 10 Minuten mehr",
                                         pre + "The room keeps your booking 10 minutes longer (once).")
            if lk.cancel:
                return pages.result_page("Booking cancelled", "Buchung storniert",
                                         pre + "The room shows FREE once it is empty and the desk check is clear.")
            return pages.result_page("Released", "Freigegeben",
                                     pre + "Thanks! The rest of your booking is free for others once the room is "
                                     "empty and the desk check is clear.")
        if st == "refused":
            if lk.action == "owner_on_way" and reason == "already_lent":
                return pages.result_page("Your room is lent right now", "Dein Raum ist gerade verliehen",
                                         pre + "It is still your booking. When you arrive, check in at the door "
                                         "(Sound Key or 'I'm here'): the borrower then gets up to 5 minutes to "
                                         "wrap up.", "info")
            if lk.action == "release" and reason == "busy":
                return pages.result_page("You're checked in", "Du bist eingecheckt",
                                         pre + "You checked in at the door, so there is nothing to release.", "info")
            if lk.action == "release" and reason == "already_lent":
                return pages.result_page("The room is lent right now", "Der Raum ist gerade verliehen",
                                         pre + "Releasing is possible after the current loan ends.", "info")
            return pages.result_page("The room did not accept this", "Der Raum hat abgelehnt",
                                     pre + f"Reason: {reason}.", "info")
        return pages.result_page("Not delivered", "Nicht zugestellt",
                                 pre + f"The request ended as {st}:{reason}. Nothing changed; please use the app.",
                                 "err")

    # ------------------------------------------------------------ restore (§12.4)
    def _restore_fields(self, f: dict) -> dict:
        """The static part of restore{} (§12.4 + POLICY_SPEC 4b/I29) from one logged board frame.
        `notice_until` here is the log-time estimate (for the views); _restore_block() recomputes the
        notice and caps the loan against the policy_time actually sent."""
        lease = f.get("lease")
        lease_p = None
        if isinstance(lease, dict) and isinstance(lease.get("id"), str) and isinstance(lease.get("session"), str) \
                and hhmm_to_min(lease.get("until")) is not None:
            lease_p = {"id": lease["id"], "session": lease["session"], "until": lease["until"]}
        notice_until = None
        rem = f.get("notice_remaining_s")
        if f.get("state") == "RETURN_NOTICE" and _is_int(rem) and rem > 0:
            base = self.clock.now_s()
            if base is None:
                base = (hhmm_to_min(f.get("policy_time")) or 0) * 60.0
            notice_until = s_to_hms(base + max(0, rem - 1))
        bid = _booking_id_of(f.get("booking"))
        claimed = f.get("claimed") is True
        local_hold = f.get("local_hold") is True
        r = {
            "claimed": claimed,
            "lease": lease_p,
            "local_hold": local_hold,
            "notice_until": notice_until,
            "last_key_window": self.last_key_window.get(bid) if bid is not None else None,
        }
        # v1.2 review (I29): facts a reset loses that the backend can tell from the board's own evts/acks
        if claimed and bid is not None and self.claim_kind.get(bid) in CLAIM_KINDS:
            r["claimed_by"] = self.claim_kind[bid]           # a weak presence claim stays weak
        if local_hold and lease_p is not None:
            r["hold_session"] = lease_p["session"]           # a borrow is refused under a hold: pressed during it
        if bid is not None and bid in self.on_way_used:
            r["on_way_used"] = True                          # the email's "+10 min" survives the reset
        return r

    def _update_snapshot(self, f: dict) -> None:
        bid = _booking_id_of(f.get("booking"))
        lease = f.get("lease") if isinstance(f.get("lease"), dict) else {}
        desk = f.get("desk") if isinstance(f.get("desk"), dict) else {}
        est = self.clock.now_s()
        snap = {
            "room": self.room, "boot": f.get("boot"), "seq": f.get("seq"), "rev": f.get("rev"),
            "state": f.get("state"), "booking_id": bid, "restore": self._restore_fields(f),
            "policy_time": f.get("policy_time"), "clock_scale": f.get("clock_scale"),
            # relative timers as the board reported them + the policy-clock estimate when logged: the
            # restore re-bases them on the policy_time it sends (R5: never longer)
            "policy_s": None if est is None else round(est, 2),
            "notice_remaining_s": f.get("notice_remaining_s") if _is_int(f.get("notice_remaining_s")) else None,
            "lease_remaining_s": lease.get("remaining_s") if _is_int(lease.get("remaining_s")) else None,
            "desk_status": desk.get("status") if isinstance(desk.get("status"), str) else None,
            "policy": dict(self.policy), "logged_ms": now_ms(),
        }
        snap["logged_at"] = local_hms(snap["logged_ms"])
        self.snapshot = snap
        self._persist_snapshot()

    _VOLATILE = ("logged_ms", "logged_at", "seq", "policy_s", "notice_remaining_s", "lease_remaining_s")

    def _persist_snapshot(self, force: bool = False) -> None:
        if self.snapshot is None:
            return
        core = {k: v for k, v in self.snapshot.items() if k not in self._VOLATILE}
        mono = time.monotonic()
        changed = json.dumps(core, sort_keys=True) != (json.dumps(
            {k: v for k, v in json.loads(self._snapshot_saved).items() if k not in self._VOLATILE},
            sort_keys=True) if self._snapshot_saved else None)
        if force or changed or mono - self._snapshot_saved_mono >= SNAPSHOT_PERSIST_EVERY_S:
            raw = json.dumps(self.snapshot, separators=(",", ":"))
            self.hub.log.set_meta(self._snapshot_key, raw)
            self._snapshot_saved = raw
            self._snapshot_saved_mono = mono

    def _maybe_auto_restore(self, f: dict) -> None:
        boot = f.get("boot")
        snap = self.snapshot
        if (not self.s.auto_restore or self.session_synced or snap is None or snap.get("boot") == boot
                or self._restore_attempted_boot == boot or not self.bound_fresh or f.get("state") != "CHECKING"):
            return
        if self.bound_mono is None or time.monotonic() - self.bound_mono > RESTORE_WINDOW_S:
            return
        self._restore_attempted_boot = boot
        self._spawn(self._send_restore("auto:restore"))

    async def send_restore(self, origin: str = "demo:restore"):
        return await self._send_restore(origin, raise_errors=True)

    def _restore_block(self, snap: dict, pt_s: int, scale: int) -> dict:
        """restore{} for a sync_policy whose policy_time is `pt_s` (v1.2 review, R5 across a reset):
        the notice = what the board reported left, minus the policy time elapsed since it was logged,
        never more than notice_s; the loan keeps its logged HH:MM end unless that would end later
        than the board's own remaining_s allows in the clock we send."""
        r = dict(snap.get("restore") or {})
        logged = snap.get("logged_ms")
        elapsed_p = scale * max(0, now_ms() - logged) / 1000.0 if _is_int(logged) else 0.0
        rem = snap.get("notice_remaining_s")
        if snap.get("state") == "RETURN_NOTICE" and _is_int(rem) and rem > 0:
            notice_s = self.policy.get("notice_s", 300)
            notice_s = notice_s if _is_int(notice_s) and notice_s > 0 else 300
            # rem is the board's ceil: -1 s, so the restored notice is never longer than the logged one
            left = max(0.0, min(float(notice_s), rem - 1 - elapsed_p))
            r["notice_until"] = s_to_hms(pt_s + left)
        lr = snap.get("lease_remaining_s")
        lease = r.get("lease")
        if isinstance(lease, dict) and _is_int(lr):
            cap = pt_s + max(0.0, lr - elapsed_p)
            um = hhmm_to_min(lease.get("until"))
            if um is not None and um * 60 > cap + 1:          # +1 s: remaining_s is a ceil (rounding only)
                r["lease"] = {**lease, "until": min_to_hhmm(cap / 60.0)}
        return r

    async def _send_restore(self, origin: str, raise_errors: bool = False):
        from .hub import ApiError
        snap = self.snapshot
        if snap is None:
            if raise_errors:
                raise ApiError(409, "nothing_to_restore", "no logged board state to restore from")
            return None
        if isinstance(snap.get("policy"), dict):
            self.policy = dict(snap["policy"])
        est, est_scale = self.policy_now(snap)
        scale = snap.get("clock_scale") if _is_int(snap.get("clock_scale")) and snap["clock_scale"] >= 1 else est_scale
        if est is None:
            est = (hhmm_to_min(snap.get("policy_time")) or hhmm_to_min(HERO_POLICY_TIME)) * 60.0
        # to the second (v1.2 review): an HH:MM floor rewound the new board by up to 59 policy s, which
        # the restored notice and loan then got on top (R5)
        pt_hms = s_to_hms(est)
        pt_s = hms_to_s(pt_hms)
        at = pt_hms[:5]
        cur, _nxt = self.store.current_and_next(self.room, at)
        restore = (self._restore_block(snap, pt_s, scale)
                   if (cur is not None and cur.id == snap.get("booking_id")) else None)
        params, ctx = self.sync_params(policy_time=pt_hms, clock_scale=scale, restore=restore, at_hhmm=at)
        ctx["restore_from"] = {"logged_at": snap.get("logged_at"), "logged_ms": snap.get("logged_ms"),
                               "boot": snap.get("boot"), "desk_status": snap.get("desk_status")}
        self.restore_info = {"status": "sending", "origin": origin, "restore": restore,
                             "from_log_at": snap.get("logged_at"), "logged_ms": snap.get("logged_ms"),
                             "request_id": None, "restored_from_log_at": None, "reason": None}
        try:
            req = await self.submit("sync_policy", "director", params, origin=origin,
                                    internal=origin.startswith("auto:"), ctx=ctx)
        except ApiError as e:
            self.restore_info.update(status="not_sent", reason=e.code)
            if raise_errors:
                raise
            return None
        if self.restore_info.get("request_id") is None:
            self.restore_info["request_id"] = req.request_id
            if req.status == "pending":
                self.restore_info["status"] = "pending"
        return req

    def _restore_done(self, req, ctx: dict) -> None:
        info = self.restore_info
        if info is None:
            return
        info["request_id"] = req.request_id
        info["status"] = req.status
        info["reason"] = req.reason
        if req.status == "acked":
            src = ctx.get("restore_from") or {}
            info["restored_from_log_at"] = src.get("logged_at") if info.get("restore") is not None else None
            if info.get("restore") is not None:
                self.notice("restored", f"Restored from log at {src.get('logged_at')}.",
                            f"Wiederhergestellt aus dem Protokoll von {src.get('logged_at')}.",
                            {"role": "staff"}, request_id=req.request_id, restore=info.get("restore"))
            self._baseline_notice(src.get("desk_status"), req.request_id)
        else:  # no automatic re-send (v1.0.2); staff/director can POST /api/demo/restore
            self.notice("restore_failed", f"Restore not applied ({req.status}:{req.reason}). Use 'Restore' in the "
                                          "staff view or run the scenario again.",
                        f"Wiederherstellung nicht übernommen ({req.status}:{req.reason}).", {"role": "staff"},
                        request_id=req.request_id)

    def _baseline_notice(self, logged_desk: Any, request_id: int | None = None) -> None:
        """§12.4/§12.7 (v1.2 review): the board keeps the desk baseline in RAM only, so a reset loses it
        and the desk check is off (no call-back, generic line only) until staff capture a new one."""
        if logged_desk not in BASELINE_STATUSES:
            return
        self.baseline_lost = True
        self.notice("desk_baseline_lost",
                    "Desk baseline not restored after the restart: the desk check is off (no call-back, only the "
                    "generic 'please take your belongings' line) until staff capture a new baseline on an empty, "
                    "clean desk. Until then a release or a last-out can show FREE without a desk check.",
                    "Tisch-Referenz nach dem Neustart nicht wiederhergestellt: Die Tischprüfung ist aus (kein "
                    "Hinweis, nur die allgemeine Ansage), bis das Personal auf einem leeren, sauberen Tisch eine "
                    "neue Referenz aufnimmt.",
                    {"role": "staff"}, request_id=request_id)

    # ------------------------------------------------------------ views
    def sync_view(self) -> dict:
        now = time.monotonic()
        age = None if self.last_sync_ok_mono is None else round(now - self.last_sync_ok_mono, 1)
        # R14 freshness = the last acked sync_policy OR time_sync (the board's rule, POLICY_SPEC I4):
        # sync_policy is busy during loans/desk checks/OWNER_READY and only sent when the booking differs
        last = max((m for m in (self.last_sync_ok_mono, self.last_time_sync_ok_mono) if m is not None), default=None)
        fresh_age = None if last is None else round(now - last, 1)
        st = self.board_state() or {}
        return {
            "synced_in_session": self.session_synced,
            "last_sync_ok_ms": self.last_sync_ok_ms,
            "last_sync_age_s": age,
            "last_any_sync_age_s": fresh_age,
            "sync_stale": self.session_synced and fresh_age is not None and fresh_age > SYNC_STALE_S,
            "board_sync_stale": st.get("sync_stale") if isinstance(st.get("sync_stale"), bool) else None,
            "last_time_sync_ok_ms": self.last_time_sync_ok_ms,
            "booking": self.synced_booking,
            "next_booking": self.synced_next,
            "resync_s": self.s.resync_s,
            "time_sync_s": self.s.time_sync_s,
        }

    def room_extras(self) -> dict:
        st = self.board_state() or (self.hub.state if isinstance(self.hub.state, dict) else None)
        cur = self.current_entry()
        now = self.board_policy_hhmm() or self.clock.now_hhmm()
        _c, nxt = self.store.current_and_next(self.room, now) if now else (None, None)
        color, color_source = None, None
        if isinstance(st, dict):
            if st.get("color") in ("green", "yellow", "red", "purple", "grey", "amber", "coral"):
                color, color_source = st["color"], "board"
            else:
                color, color_source = derive_color(st, self.store.next_param(nxt), now,
                                                   int(self.policy.get("soon_s", 900))), "backend_derived"
        info = self.restore_info or {}
        return {
            "color": color,
            "color_source": color_source,
            "claimed": st.get("claimed") if isinstance(st, dict) else None,
            "key": st.get("key") if isinstance(st, dict) else None,
            "store_booking": cur.public() if cur else None,
            "next_booking": self.store.next_param(nxt),
            "restored_from_log_at": info.get("restored_from_log_at"),
            "restore": self.restore_info,
            "sync": self.sync_view(),
            "policy_clock": self.clock.view(),
            "pending_revert": self.pending_revert,
            "booking_status": self.booking_status(st, cur, nxt, now),
        }

    def booking_status(self, st: dict | None = None, cur=None, nxt=None, now: str | None = None) -> str:
        """User-facing calendar status without changing the board's wire-level states."""
        st = st or self.board_state() or {}
        if st.get("state") == "CHECKING" or st.get("sensor_age_ms") is None:
            return "CHECKING"
        if cur is None:
            return "BOOKED" if nxt is not None else "FREE"
        now_min = hhmm_to_min(now)
        start_min = hhmm_to_min(cur.start)
        if now_min is not None and start_min is not None and now_min < start_min:
            return "BOOKED"
        if st.get("claimed") is True or st.get("state") in ("IN_USE", "RETURN_NOTICE", "HANDOVER_CHECK"):
            return "OCCUPIED"
        return "UNCLAIMED"

    def diagnostics(self) -> dict:
        st = self.board_state() or (self.hub.state if isinstance(self.hub.state, dict) else {}) or {}
        key_dev = self.soundkey_key()[1] if self.soundkey_key()[0] is not None else None
        return {
            "room": self.room, "fixture": False, "computed_from": "board_frames",
            "boot": st.get("boot"), "seq": st.get("seq"), "rev": st.get("rev"), "state": st.get("state"),
            "presence": st.get("presence"), "color": st.get("color"), "claimed": st.get("claimed"),
            "source": st.get("source"), "scene": st.get("scene"),
            "infer_ms": st.get("infer_ms"), "mask_pct": st.get("mask_pct"), "sensor_age_ms": st.get("sensor_age_ms"),
            "frame_id": st.get("frame_id"), "local_hold": st.get("local_hold"), "desk": st.get("desk"),
            "policy_time": st.get("policy_time"), "clock_scale": st.get("clock_scale"),
            "board_sync_stale": st.get("sync_stale"),
            "desk_baseline_lost_on_reset": self.baseline_lost,
            "key": st.get("key"), "key_last_evt": self.key_last_evt,
            "soundkey": {"configured": self.soundkey_key()[0] is not None, "dev_key": key_dev,
                         "codec": sk.CODEC_SOURCE},
            "link": self.hub.link_view(),
            "sync": self.sync_view(),
            "restore": self.restore_info,
            "restored_from_log_at": (self.restore_info or {}).get("restored_from_log_at"),
            "last_logged": None if self.snapshot is None else {"logged_at": self.snapshot.get("logged_at"),
                                                                "state": self.snapshot.get("state"),
                                                                "boot": self.snapshot.get("boot")},
            "metrics": self.hub.metrics.snapshot(),
        }


def _ctx_versions(campus: Campus, params: dict) -> dict:
    vers = {}
    for k in ("booking", "next_booking"):
        bid = _booking_id_of(params.get(k))
        e = campus.store.get(bid) if bid is not None else None
        if e is not None:
            vers[e.id] = e.version
    return {"versions": vers}


def derive_color(st: dict, next_booking: dict | None, now_hhmm: str | None, soon_s: int) -> str | None:
    """§11.2 colour, used only when the board's frame has no "color" (older firmware)."""
    s = st.get("state")
    desk = st.get("desk") if isinstance(st.get("desk"), dict) else {}
    if s == "DESK_CHECK" or desk.get("status") == "changed":
        return "coral"
    if s == "CHECKING":
        return "grey"
    if s == "HANDOVER_CHECK":
        return "amber"
    if s == "OFFERED":
        return "purple"
    if s in ("IN_USE", "LENT", "RETURN_NOTICE"):
        return "red"
    if s in ("BOOKED_HELD", "OWNER_READY"):   # as sim/policy.py color(): yellow when unclaimed and empty
        unclaimed_empty = st.get("claimed") is not True and st.get("presence") != "person" and not st.get("local_hold")
        return "yellow" if unclaimed_empty else "red"
    if s in ("FREE", "ECO"):
        if next_booking and now_hhmm:
            gap = (hhmm_to_min(next_booking.get("start")) or 0) - (hhmm_to_min(now_hhmm) or 0)
            if 0 <= gap * 60 <= soon_s:
                return "yellow"
        return "green"
    return None


__all__ = ["Campus", "PolicyClock", "derive_color", "code32_hex", "LOAN_STATES"]
