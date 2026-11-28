"""The backend's single in-memory state: bridge link, bound board session, latest
board state, the command pipeline (id / expect_rev / pending -> ack), fixtures,
metrics and the SSE bus. Everything runs on the one asyncio event loop.

Invariants (CONTRACTS §6):
- A request only becomes "acked" when the board's ack frame for that exact
  (boot, id) arrives. Nothing else (timeouts, state frames, retries) ever
  produces success.
- The backend assigns ids, monotonic per bound session (boot). id 1 belongs to
  the bridge's bind_session (§4a, v1.0.1), so a session the backend saw start
  (unbound -> bound) gets ordinary ids 2, 3, 4 ... A session the backend did
  not see start (adopted after a backend restart) continues from the per-boot
  counter in the event log; without one it starts at a clock-based floor that
  is above any id an earlier backend run could have used, because a re-used id
  would make the firmware answer with the cached ack of a different command.
- When the bridge reports {"bridge":"bound"} (fresh bind or "adopted"), the
  backend sends query_state with its own next id (the bridge never invents ids).
- expect_rev is the rev of the latest state frame of the current session.
- On board_unbound / a boot change every open request fails with board_reset
  and is never resent automatically.
- An ack timeout sets "checking" and sends query_state (a new backend id); only
  an explicit retry resends the SAME frame (same boot, id, expect_rev).
- v1.0.2: evt boot resets the per-session frame tracking unconditionally (a new startup's
  unbound frames are never dropped); a refused intent is never re-sent under a new id.
- v1.2 campus features (bookings, periodic time_sync/refresh, Sound Key, email, restore,
  diagnostics) live in campus.py and hook in through self.campus.
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any

from .bus import EventBus
from .campus import Campus
from .config import Settings
from .eventlog import EventLog
from .fixtures import default_fixtures
from .metrics import Metrics
from .protocol import (
    ACTIONS, BRIDGE_STATUSES, BIND_SESSION_ID, EPOCH_ACTIONS, FRAME_KINDS, PROTOCOL_V, UNBOUND,
    ParamError, build_cmd, line_fits, role_allowed, validate_params,
)

log = logging.getLogger("backend.hub")

_ID_EPOCH = datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp()
BOARD_ACK_CACHE = 32  # CONTRACTS §4b step 2
FIRST_CMD_ID = BIND_SESSION_ID + 1  # 2: ordinary ids of a fresh session (v1.0.1)
STALE_ID_JUMP = 1000  # minimum jump after a stale_id on a first attempt
# request_id is the backend's handle for an HTTP request; cmd_id is the per-session
# board id. Different number ranges so a client can never mistake one for the other.
REQUEST_ID_BASE = 100001
MAX_REQUESTS_KEPT = 1000
OPEN_STATUSES = ("pending", "checking")
PROBE_ROLE = "staff"  # role on the backend's own query_state probes (any role is allowed)
PROBE_ORIGIN_BOUND = "bridge:bound"


def now_ms() -> int:
    return int(time.time() * 1000)


def clock_floor_id() -> int:
    """Deciseconds since 2026-11-01 UTC (fits the firmware's uint32 id). Used only for a
    session this backend did not see start and has no stored counter for: it is above
    every id an earlier backend run could have issued in that session (a fresh session
    starts at 2; an earlier floor-based run would have needed > 10 cmds/s to catch up)."""
    return max(FIRST_CMD_ID, int((time.time() - _ID_EPOCH) * 10))


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str = ""):
        super().__init__(code)
        self.status = status
        self.code = code
        self.detail = detail


class Request:
    __slots__ = (
        "request_id", "cmd_id", "boot", "room", "action", "role", "params", "expect_rev",
        "frame", "status", "reason", "ok", "ack", "attempts", "internal", "origin",
        "created_ms", "updated_ms", "check_request_id", "note", "send_index",
        "outcome_unknown", "duplicate_acks",
    )

    def __init__(self, **kw: Any):
        self.check_request_id = None
        self.note = None
        self.ok = None
        self.ack = None
        self.reason = None
        self.outcome_unknown = False
        self.duplicate_acks = 0
        for k, v in kw.items():
            setattr(self, k, v)

    def public(self) -> dict:
        params = self.params
        if self.action == "inject_key" and isinstance(params, dict) and "code32" in params:
            # security review: /api/requests and SSE are public; a refused (cooldown / clock_stale)
            # current code would stay usable for up to 90 s by anyone watching them
            params = {**params, "code32": "redacted"}
        return {
            "request_id": self.request_id,
            "cmd_id": self.cmd_id,
            "boot": self.boot,
            "room": self.room,
            "action": self.action,
            "role": self.role,
            "params": params,
            "expect_rev": self.expect_rev,
            "status": self.status,
            "ok": self.ok,
            "reason": self.reason,
            "outcome_unknown": self.outcome_unknown,
            "attempts": self.attempts,
            "internal": self.internal,
            "origin": self.origin,
            "check_request_id": self.check_request_id,
            "note": self.note,
            "ack": self.ack,
            "created_ms": self.created_ms,
            "updated_ms": self.updated_ms,
        }


class Hub:
    def __init__(self, settings: Settings):
        self.s = settings
        self.room = settings.instrumented_room
        self.bus = EventBus()
        self.log = EventLog(settings.event_log_path)
        self.metrics = Metrics(self.room)
        self.fixtures = default_fixtures()

        # bridge link
        self.ws = None
        self.bridge_status = "disconnected"  # last {"bridge": ...} value, or "disconnected"
        self.bridge_msg: dict = {"bridge": "disconnected"}
        # The bridge's link mode (serial|tcp|tcp-listen|mqtt) from its last status that named one.
        # Sticky: "bound"/"board_unbound" carry no link, so bridge_msg alone loses it (§12.9 item 8).
        self.board_link: str | None = None

        # board session
        self.boot: str | None = None          # current bound boot (never "unbound")
        self.state: dict | None = None        # latest state frame of the current session
        self.state_seq = -1
        self.state_rx_mono: float | None = None
        self.rev: int | None = None
        self.last_policy: dict | None = None  # params of the last sync_policy the board acked ok

        # command ids (per bound session)
        self.next_cmd_id: int | None = None   # next id for self.boot (None while unbound)
        self.id_origin: str | None = None     # fresh | continued | stored | unknown_session | jumped
        self._ids: dict[str, int] = {}        # boot -> next id, for every session seen by this process
        self._saw_unbound = False             # the board was seen unbound since the last bound boot
        self._probe_scheduled: str | None = None  # boot a bound-probe task is queued for

        # requests
        self.requests: OrderedDict[int, Request] = OrderedDict()
        self.by_cmd: dict[tuple[str, int], int] = {}
        self.next_request_id = REQUEST_ID_BASE
        self.cmds_sent = 0
        self._timers: dict[int, asyncio.TimerHandle] = {}
        self._tasks: set[asyncio.Task] = set()
        self.send_lock: asyncio.Lock | None = None

        self._token_roles = dict(settings.role_tokens)  # role -> token
        self.campus = Campus(self, settings)

    # ------------------------------------------------------------ lifecycle
    def start(self) -> None:
        self.log.open()
        self.send_lock = asyncio.Lock()
        self.next_request_id = max(REQUEST_ID_BASE, self.log.get_last_request_id() + 1)
        self.log.write("backend", {"status": "started", "next_request_id": self.next_request_id})
        self.campus.start()

    def stop(self) -> None:
        for h in self._timers.values():
            h.cancel()
        self._timers.clear()
        for t in list(self._tasks):
            t.cancel()
        self.campus.stop()
        self.bus.close_all()
        self.log.write("backend", {"status": "stopped"})
        self.log.close()

    # ------------------------------------------------------------ tokens
    def role_for(self, token: Any) -> str | None:
        if not isinstance(token, str) or not token:
            return None
        found = None
        tb = token.encode()
        for role, t in self._token_roles.items():
            if secrets.compare_digest(tb, t.encode()):
                found = role
        return found

    def bridge_token_ok(self, token: Any) -> bool:
        return isinstance(token, str) and bool(token) and secrets.compare_digest(
            token.encode(), self.s.bridge_token.encode())

    # ------------------------------------------------------------ publish helpers
    def _publish_request(self, req: Request) -> None:
        req.updated_ms = now_ms()
        data = req.public()
        self.log.write("request", data)
        self.bus.publish("request", data)

    def _set_bridge(self, msg: dict) -> None:
        self.bridge_status = msg.get("bridge", "disconnected")
        self.bridge_msg = msg
        self.log.write("bridge", msg)
        self.bus.publish("bridge", msg)

    # ------------------------------------------------------------ bridge link
    async def attach_bridge(self, ws) -> None:
        old, self.ws = self.ws, ws
        if old is not None:
            log.warning("a new bridge connection replaces the previous one")
            try:
                await old.close(code=4000)
            except Exception:
                pass
        # Backend-originated status: the bridge process reached us; it has not yet
        # reported the UART/board ("connected" etc. come from the bridge itself).
        self.board_link = None  # the new bridge re-sends connected/serial_lost (with link) on (re)connect
        self._set_bridge({"bridge": "ws_open"})

    def detach_bridge(self, ws) -> None:
        if ws is not self.ws:
            return  # an old, replaced connection
        self.ws = None
        self.board_link = None
        self._set_bridge({"bridge": "disconnected"})
        # Open requests stay open: the frame may have reached the board. Their ack
        # timers move them to "checking"; nothing is marked as success or failure.

    def on_up_text(self, text: str) -> None:
        try:
            msg = json.loads(text)
        except (ValueError, TypeError):
            log.warning("bridge sent non-JSON: %.120s", text)
            return
        self.on_up(msg)

    def on_up(self, msg: Any) -> None:
        if not isinstance(msg, dict) or msg.get("dir") != "up":
            log.warning("ignored bridge message without dir=up")
            return
        if "frame" in msg:
            self.on_frame(msg.get("frame"), msg.get("rx_ts"))
        elif "bridge" in msg:
            self.on_bridge_status(msg)
        elif "diag" in msg:  # bridge --forward-diag: a '#' board diagnostic line, log only (§1)
            self.log.write("diag", {"diag": str(msg.get("diag"))[:800], "rx_ts": msg.get("rx_ts")})
        else:
            log.warning("ignored bridge message with neither frame nor bridge")

    def on_bridge_status(self, msg: dict) -> None:
        status = msg.get("bridge")
        if status not in BRIDGE_STATUSES:
            log.warning("ignored unknown bridge status %r", status)
            return
        if isinstance(msg.get("link"), str):
            self.board_link = msg["link"]
        data = {k: v for k, v in msg.items() if k != "dir"}
        boot = msg.get("boot")
        if status == "board_unbound" or (status in ("connected", "bound") and boot == UNBOUND):
            self._board_reset(f"bridge:{status}")
        elif status in ("connected", "bound") and _is_bound_boot(boot):
            # "adopted": the bridge re-attached to a board bound before; we did not see it start.
            self._adopt_boot(boot, fresh=self._saw_unbound and msg.get("adopted") is not True)
        self._set_bridge(data)
        if status == "bound" and _is_bound_boot(boot) and boot == self.boot:
            self._schedule_bound_probe()

    # ------------------------------------------------------------ board session
    def _adopt_boot(self, boot: str, fresh: bool) -> None:
        if boot == self.boot:
            return
        old = self.boot
        self._fail_open(lambda r: r.boot != boot, "board_reset")
        self.boot = boot
        self.state = None
        self.state_seq = -1
        self.state_rx_mono = None
        self.rev = None
        self.last_policy = None
        self._init_ids(boot, fresh)
        self._saw_unbound = False
        self.campus.on_session(boot, fresh)
        self.log.write("backend", {"status": "session", "old_boot": old, "boot": boot,
                                   "next_cmd_id": self.next_cmd_id, "id_origin": self.id_origin})

    def _init_ids(self, boot: str, fresh: bool) -> None:
        if boot in self._ids:
            nxt, origin = self._ids[boot], "continued"
        elif (stored := self.log.get_next_cmd_id(boot)) >= FIRST_CMD_ID:
            nxt, origin = stored, "stored"
        elif fresh:
            nxt, origin = FIRST_CMD_ID, "fresh"
        else:
            nxt, origin = clock_floor_id(), "unknown_session"
        self.next_cmd_id, self.id_origin = nxt, origin
        self._ids[boot] = nxt
        self.log.set_next_cmd_id(boot, nxt)

    def _board_reset(self, why: str) -> None:
        had = self.boot is not None
        self._fail_open(lambda r: True, "board_reset")
        self.boot = None
        self.rev = None
        self.last_policy = None
        self.next_cmd_id = None
        self.id_origin = None
        self._saw_unbound = True
        if had:
            self.state = None
            self.state_seq = -1
            self.state_rx_mono = None
            self.log.write("backend", {"status": "board_reset", "why": why})
        self.campus.on_board_reset()

    def _fail_open(self, pred, reason: str) -> None:
        for req in list(self.requests.values()):
            if not pred(req):
                continue
            if req.status in OPEN_STATUSES or (req.status == "failed" and req.reason == "bridge_send_failed"):
                req.status = "failed"
                req.reason = reason
                req.ok = None
                self._cancel_timer(req.request_id)
                self._publish_request(req)
                self.campus.on_request_final(req)

    # ------------------------------------------------------------ board frames
    def on_frame(self, frame: Any, rx_ts: Any = None) -> None:
        if not isinstance(frame, dict) or frame.get("v") != PROTOCOL_V or frame.get("kind") not in FRAME_KINDS:
            log.warning("ignored malformed board frame")
            return
        boot = frame.get("boot")
        if not isinstance(boot, str):
            log.warning("ignored board frame without boot")
            return
        self.log.write("up", frame)
        kind = frame["kind"]
        if kind == "state":
            self._on_state(frame, boot)
        elif kind == "evt":
            self._on_evt(frame, boot)
        else:
            self._on_ack(frame, boot)

    def _on_state(self, f: dict, boot: str) -> None:
        if f.get("room") != self.room:
            log.warning("ignored state for room %r (instrumented room is %r)", f.get("room"), self.room)
            return
        seq = f.get("seq")
        if not _is_int(seq):
            log.warning("ignored state frame without integer seq")
            return
        if boot == UNBOUND:
            if self.boot is not None or self._has_open():
                self._board_reset("state:unbound")
            self._saw_unbound = True
            if self.state is not None and self.state.get("boot") == UNBOUND and seq <= self.state_seq:
                return
        else:
            if not _is_bound_boot(boot):
                log.warning("ignored state frame with malformed boot")
                return
            if boot != self.boot:
                self._adopt_boot(boot, fresh=self._saw_unbound)
            if seq <= self.state_seq:
                return  # duplicate / out of order
        self.state = f
        self.state_seq = seq
        self.state_rx_mono = time.monotonic()
        if boot != UNBOUND:
            rev = f.get("rev")
            self.rev = rev if _is_int(rev) else None
        self.metrics.on_frame(f)
        self.bus.publish("state", f)
        if boot != UNBOUND:
            self.campus.on_state(f)

    def _on_evt(self, f: dict, boot: str) -> None:
        if f.get("type") == "boot" or boot == UNBOUND:
            self._board_reset("evt:boot")
            if f.get("type") == "boot":
                # v1.0.2: a new startup -> reset the per-session frame tracking UNCONDITIONALLY, so
                # this startup's unbound frames (seq from 0 again) are never dropped as duplicates.
                self.state = None
                self.state_seq = -1
                self.state_rx_mono = None
                self.metrics.forget_boot(UNBOUND)
        elif _is_bound_boot(boot) and boot != self.boot:
            self._adopt_boot(boot, fresh=self._saw_unbound)
        self.metrics.on_frame(f)
        self.bus.publish("evt", f)
        if boot != UNBOUND:
            self.campus.on_evt(f)

    def _on_ack(self, f: dict, boot: str) -> None:
        self.bus.publish("ack", f)
        cid = f.get("id")
        if not _is_int(cid):
            return
        rid = self.by_cmd.get((boot, cid))
        req = self.requests.get(rid) if rid is not None else None
        if req is None:
            log.info("ack for a command this backend did not track (boot=%s id=%s)", boot[:8], cid)
            return
        if f.get("reason") == "wrong_boot":
            # A command carrying this boot cannot be wrong_boot: the ack is for some
            # other frame with the same id. Never apply it to this request.
            log.warning("ignored wrong_boot ack that matches a current-boot request id=%s", cid)
            return
        if boot != self.boot:
            return  # late ack from a previous session (the request already failed: board_reset)
        if req.status in ("acked", "refused"):
            req.duplicate_acks += 1
            return
        ok = f.get("ok") is True
        req.ok = ok
        req.status = "acked" if ok else "refused"
        req.reason = f.get("reason") if isinstance(f.get("reason"), str) else None
        req.ack = f
        self._cancel_timer(req.request_id)
        if req.reason == "stale_id":
            if req.attempts == 1 and self.next_cmd_id is not None:
                # A NEW id was below the board's high-water mark: our counter is behind
                # (e.g. a lost per-boot counter). Jump ahead so the next NEW request can
                # succeed. This request stays refused; it is never resent with another id.
                self.next_cmd_id = max(self.next_cmd_id + STALE_ID_JUMP, clock_floor_id())
                self.id_origin = "jumped"
                self._ids[boot] = self.next_cmd_id
                self.log.set_next_cmd_id(boot, self.next_cmd_id)
            elif req.attempts > 1 and self.cmds_sent - req.send_index >= BOARD_ACK_CACHE:
                # A retry of an id that has left the board's 32-entry cache: the original
                # may have run, so "stale_id" no longer proves it did not.
                req.outcome_unknown = True
        if ok and req.action == "sync_policy":
            self.last_policy = dict(req.params)
            if req.origin == "demo:hero":
                self.metrics.reset("hero_scenario")
        self._publish_request(req)
        self.campus.on_request_final(req)

    def _has_open(self) -> bool:
        return any(r.status in OPEN_STATUSES for r in self.requests.values())

    # ------------------------------------------------------------ command pipeline
    def check_action(self, room: str, action: str, role: str, params: Any) -> None:
        """All backend-side checks that need no board state. Raises ApiError."""
        if room in self.fixtures:
            raise ApiError(409, "fixture_room", "fixture rooms are simulated and read-only")
        if room != self.room:
            raise ApiError(404, "unknown_room", room)
        if action not in ACTIONS:
            if action == "bind_session":
                raise ApiError(403, "bridge_only", "session binding is owned by the bridge (CONTRACTS §4a)")
            raise ApiError(400, "unknown_action", str(action))
        if not role_allowed(action, role):
            allowed = sorted(ACTIONS[action]["roles"])
            raise ApiError(403, "role_not_allowed", f"{action} requires one of {allowed}; token role is {role}")
        if ACTIONS[action]["demo_only"] and not getattr(self.s, "demo_mode", True):
            raise ApiError(403, "demo_only", f"{action} is a demo-only action and DEMO_MODE is off")
        try:
            validate_params(action, role, params)
        except ParamError as e:
            raise ApiError(400, "bad_params", str(e)) from None

    def _link_ready(self, need_rev: bool = True) -> None:
        if self.ws is None:
            raise ApiError(503, "bridge_not_connected", "no bridge is connected to /ws/bridge")
        if self.bridge_status == "serial_lost":
            raise ApiError(503, "serial_lost", "the bridge reports the UART link to the board is lost")
        if self.boot is None or self.next_cmd_id is None:
            raise ApiError(409, "board_not_bound", "the board has no bound session yet")
        if need_rev and (self.state is None or self.rev is None):
            raise ApiError(409, "no_board_state", "no state frame received for the current session yet")

    def _alloc_id(self) -> int:
        cid = self.next_cmd_id
        self.next_cmd_id = cid + 1
        self._ids[self.boot] = self.next_cmd_id
        self.log.set_next_cmd_id(self.boot, self.next_cmd_id)
        return cid

    async def submit(self, *, action: str, role: str, params: dict, origin: str = "api",
                     internal: bool = False, ctx: dict | None = None) -> Request:
        """Send one command. Mutating actions need the latest state's rev as expect_rev;
        the non-mutating say/query_state (exempt from the rev check, §4b step 4) carry the
        latest rev too, or 0 if no state of this session has arrived yet. sync_policy and
        time_sync get epoch_s (real Unix seconds at send time, §11.1/§12.2). `ctx` is campus
        bookkeeping for the request (write-back, restore), registered before the send."""
        assert self.send_lock is not None, "hub not started"
        need_rev = ACTIONS[action]["mutating"]
        self._link_ready(need_rev)
        async with self.send_lock:  # ids go out in increasing order
            self._link_ready(need_rev)  # the session may have changed while waiting
            if action in EPOCH_ACTIONS and "epoch_s" not in params:
                params = {**params, "epoch_s": int(time.time())}
            boot = self.boot
            rev = self.rev if self.rev is not None else 0
            frame = build_cmd(room=self.room, boot=boot, cmd_id=self.next_cmd_id, expect_rev=rev,
                              action=action, role=role, params=params)
            if not line_fits(frame):
                raise ApiError(413, "frame_too_large", "the command would exceed 768 bytes on the UART")
            cmd_id = self._alloc_id()  # only ids that really go out are consumed
            req = Request(
                request_id=self._new_request_id(), cmd_id=cmd_id, boot=boot, room=self.room,
                action=action, role=role, params=params, expect_rev=rev, frame=frame,
                status="pending", attempts=1, internal=internal, origin=origin,
                created_ms=now_ms(), updated_ms=now_ms(), send_index=self.cmds_sent,
            )
            self._register(req)
            if ctx:
                self.campus.req_ctx[req.request_id] = ctx
            self._publish_request(req)  # "pending" goes out before any ack can arrive
            sent = await self._send(frame)
            self.cmds_sent += 1
            if sent:
                self._arm_timer(req)
                self.campus.on_sent(req)
            else:
                req.status = "failed"
                req.reason = "bridge_send_failed"
                self._publish_request(req)
                self.campus.on_request_final(req)
        return req

    async def retry(self, request_id: int, role: str) -> Request:
        assert self.send_lock is not None, "hub not started"
        req = self.requests.get(request_id)
        if req is None:
            raise ApiError(404, "unknown_request", str(request_id))
        if req.internal:
            raise ApiError(409, "not_retryable", "internal requests are not retried")
        if role != req.role and role != "director":
            raise ApiError(403, "role_not_allowed", "only the original role or the director may retry")
        retryable = req.status == "checking" or (req.status == "failed" and req.reason == "bridge_send_failed")
        if not retryable:
            raise ApiError(409, "not_retryable", f"status is {req.status}" + (f":{req.reason}" if req.reason else ""))
        if req.boot != self.boot:
            raise ApiError(409, "board_reset", "the board session changed; this request can never succeed")
        if self.ws is None:
            raise ApiError(503, "bridge_not_connected", "no bridge is connected to /ws/bridge")
        if self.bridge_status == "serial_lost":
            raise ApiError(503, "serial_lost", "the bridge reports the UART link to the board is lost")
        async with self.send_lock:
            if req.boot != self.boot:
                raise ApiError(409, "board_reset", "the board session changed; this request can never succeed")
            req.attempts += 1
            req.status = "pending"
            req.reason = None
            req.note = None
            self._publish_request(req)
            sent = await self._send(req.frame)  # the SAME frame: same boot, id, expect_rev
            if sent:
                self._arm_timer(req)
            else:
                req.status = "failed"
                req.reason = "bridge_send_failed"
                self._publish_request(req)
        return req

    async def _send(self, frame: dict) -> bool:
        ws = self.ws
        if ws is None:
            return False
        try:
            await ws.send_text(json.dumps({"dir": "down", "frame": frame}, separators=(",", ":")))
        except Exception as e:  # connection died mid-send
            log.warning("bridge send failed: %s", e)
            return False
        self.log.write("down", frame)
        return True

    def _new_request_id(self) -> int:
        rid = self.next_request_id
        self.next_request_id += 1
        self.log.set_last_request_id(rid)
        return rid

    # ------------------------------------------------------------ bound probe
    def _schedule_bound_probe(self) -> None:
        """The bridge reported "bound" (fresh bind or adopted re-attach): ask the board
        for an immediate state frame with the backend's own next id. At most one probe
        is queued or pending per session (the bridge repeats "bound" in its snapshots)."""
        boot = self.boot
        if boot is None or self._probe_scheduled == boot:
            return
        if any(r.internal and r.origin == PROBE_ORIGIN_BOUND and r.boot == boot and r.status == "pending"
               for r in self.requests.values()):
            return
        self._probe_scheduled = boot
        try:
            t = asyncio.get_running_loop().create_task(self._send_bound_probe(boot))
        except RuntimeError:  # no running loop (unit use without the app)
            self._probe_scheduled = None
            return
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    async def _send_bound_probe(self, boot: str) -> None:
        try:
            if self.boot != boot:
                return
            await self.submit(action="query_state", role=PROBE_ROLE, params={},
                              origin=PROBE_ORIGIN_BOUND, internal=True)
        except ApiError as e:
            log.info("bound probe not sent: %s", e.code)
        finally:
            if self._probe_scheduled == boot:
                self._probe_scheduled = None

    def _register(self, req: Request) -> None:
        self.requests[req.request_id] = req
        self.by_cmd[(req.boot, req.cmd_id)] = req.request_id
        while len(self.requests) > MAX_REQUESTS_KEPT:
            oldest_id = next(iter(self.requests))
            oldest = self.requests[oldest_id]
            if oldest.status in OPEN_STATUSES:
                break
            del self.requests[oldest_id]
            self.by_cmd.pop((oldest.boot, oldest.cmd_id), None)

    def _arm_timer(self, req: Request) -> None:
        self._cancel_timer(req.request_id)
        loop = asyncio.get_running_loop()
        self._timers[req.request_id] = loop.call_later(
            self.s.ack_timeout_s, self._on_ack_timeout, req.request_id, req.attempts)

    def _cancel_timer(self, request_id: int) -> None:
        h = self._timers.pop(request_id, None)
        if h is not None:
            h.cancel()

    def _on_ack_timeout(self, request_id: int, attempt: int) -> None:
        self._timers.pop(request_id, None)
        req = self.requests.get(request_id)
        if req is None or req.status != "pending" or req.attempts != attempt:
            return
        req.status = "checking"
        req.reason = "ack_timeout"
        self._publish_request(req)
        if not req.internal:
            t = asyncio.get_running_loop().create_task(self._query_after_timeout(req))
            self._tasks.add(t)
            t.add_done_callback(self._tasks.discard)

    async def _query_after_timeout(self, req: Request) -> None:
        if req.boot != self.boot:
            return
        try:
            q = await self.submit(action="query_state", role=req.role, params={},
                                  origin=f"ack_timeout:{req.request_id}", internal=True)
        except ApiError as e:
            req.note = f"query_state not sent: {e.code}"
            self._publish_request(req)
            return
        req.check_request_id = q.request_id
        req.note = "ack timeout: query_state sent; the status stays 'checking' until an ack arrives or a retry"
        self._publish_request(req)

    # ------------------------------------------------------------ demo
    async def hero_scenario(self, policy_time: Any = None, clock_scale: Any = None, reset: bool = False) -> Request:
        """Resets the booking fixtures (store, inbox, Sound Key + restore bookkeeping) and sends the
        hero sync_policy (booking 7 14:00-15:00, next booking 8). reset=True first sends
        reset_scenario (needed when the owner is protected in OWNER_READY, v1.0.2)."""
        return await self.campus.hero_scenario(policy_time, clock_scale, reset)

    # ------------------------------------------------------------ views
    def link_view(self) -> dict:
        age = None if self.state_rx_mono is None else int((time.monotonic() - self.state_rx_mono) * 1000)
        return {
            "bridge_ws": self.ws is not None,
            "bridge": self.bridge_status,
            "bound": self.boot is not None,
            "boot": self.boot,
            "rev": self.rev,
            "seq": self.state_seq if self.state_seq >= 0 else None,
            "state_age_ms": age,
            "stale": age is None or age > self.s.stale_after_ms,
            "next_cmd_id": self.next_cmd_id,
            "id_origin": self.id_origin,
            # how the bridge reaches the board ("serial" | "tcp" | "tcp-listen" | "mqtt"), from its last
            # status message that named one (sticky across bound/board_unbound); the web uses it so the
            # Velxio target (mqtt, heuristic, no NPU) is not labelled "+U55"
            "board_link": self.board_link,
        }

    def instrumented_view(self) -> dict:
        st = self.state
        return {
            "room": self.room,
            "fixture": False,
            "label": f"Groupwork room {self.room}",
            "step_free": None,  # unknown: not asserted
            "seats": None,
            "state": st,
            "booking": st.get("booking") if isinstance(st, dict) else None,
            "policy": self.last_policy,
            "link": self.link_view(),
            **self.campus.room_extras(),
        }

    def rooms_view(self) -> list[dict]:
        return [self.instrumented_view(), *self.fixtures.values()]

    def room_view(self, room: str) -> dict:
        if room == self.room:
            return self.instrumented_view()
        if room in self.fixtures:
            return self.fixtures[room]
        raise ApiError(404, "unknown_room", room)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_bound_boot(boot: Any) -> bool:
    """A bound boot is the relay's 128-bit nonce: 32 hex chars (CONTRACTS §0)."""
    if not isinstance(boot, str) or len(boot) != 32:
        return False
    try:
        int(boot, 16)
    except ValueError:
        return False
    return True
