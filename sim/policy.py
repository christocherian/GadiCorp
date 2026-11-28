"""
HANDOVER board policy: a pure, deterministic reference implementation of the board side of
01_plan/CONTRACTS.md **v1.2** (sections 1-10 = v1.0.2, section 11 = v1.1 additions, section 12 =
v1.2 normative rules; where they conflict, section 12 wins).

* No I/O. Time comes from an injected `Clock` (real monotonic ms + scaled policy clock).
* Inputs: `handle_line` / `handle_cmd` (host NDJSON), `on_observation` (camera inference),
  `press_btn1` / `press_btn2` / `set_pot` (local hardware), `key_event` (a decoded Sound Key
  payload), `tick` (policy timers + heartbeat). `run_tick(...)` processes one policy tick's
  inputs in the section 12.5 precedence: sensor -> buttons -> Sound Key -> host cmds (id order)
  -> policy timers.
* Every method returns a list of outputs: dict = protocol frame (state/ack/evt, already stamped
  with seq/rev), str = '#' diagnostic line.

The state x event table for the C port is sim/POLICY_SPEC.md (v1.2). Every "[I..]" marks an
interpretation where the contract is silent; they are listed in POLICY_SPEC.md section 10.
"""
from __future__ import annotations

import json
import math
import re
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import Any, Callable, Deque, Dict, Iterable, List, Optional, Sequence, Tuple, Union

try:                                     # the shared Sound Key codec (soundkey/py/codec.py)
    from soundkey.py import codec as _default_codec
except Exception:                        # pragma: no cover - the sim still runs without it
    _default_codec = None

Out = Union[Dict[str, Any], str]

# --------------------------------------------------------------------------- enums (CONTRACTS §2)
CHECKING = "CHECKING"
FREE = "FREE"
BOOKED_HELD = "BOOKED_HELD"
OFFERED = "OFFERED"
LENT = "LENT"
RETURN_NOTICE = "RETURN_NOTICE"
HANDOVER_CHECK = "HANDOVER_CHECK"
DESK_CHECK = "DESK_CHECK"
OWNER_READY = "OWNER_READY"
IN_USE = "IN_USE"
ECO = "ECO"
STATES = (CHECKING, FREE, BOOKED_HELD, OFFERED, LENT, RETURN_NOTICE, HANDOVER_CHECK,
          DESK_CHECK, OWNER_READY, IN_USE, ECO)

PRESENCE = ("none", "person", "unknown")
SOURCES = ("camera_live_optical", "recorded_input_on_board", "injected_observation", "simulator")
SCENES = ("live_webcam", "recorded_scene", "na")
DESK_ZONES = ("none", "window", "center", "door")
CHECKED_ZONES = ("window", "center", "door")      # priority order when several zones changed
DESK_STATUSES = ("no_baseline", "clear", "changed", "resolved")
COLORS = ("green", "yellow", "red", "purple", "grey", "amber", "coral")          # §11.2
REASONS = ("accepted", "duplicate", "stale_id", "wrong_boot", "unbound", "already_bound",
           "rev_mismatch", "not_offered", "already_lent", "local_hold", "sensor_unknown",
           "not_fresh", "not_owner", "not_borrower", "not_holder", "bad_params", "demo_only", "busy")
ROLES = ("borrower", "owner", "staff", "director")
KEY_RESULTS = ("ok", "expired", "invalid", "replay", "crc", "clock_stale", "cooldown")  # §11.2 + §12.2
CLAIM_BY = ("presence", "sound_key", "owner_tap", "restore")
STRONG_CLAIMS = ("sound_key", "owner_tap", "restore")   # booker proof (presence is a weak claim) [I5]
EVT_TYPES = ("boot", "bound", "offer_open", "offer_closed", "lent", "refused", "return_notice",
             "handover_check", "desk_changed", "desk_resolved", "owner_ready", "free", "eco_on",
             "eco_off", "btn1", "btn2", "dial", "audio", "sensor_unknown", "manual_resolution",
             # v1.1 (§11.3)
             "key_ok", "key_bad", "claimed", "no_show_suspected", "early_leave_suspected", "restored",
             # v1.0.2 reset_scenario + v1.2 additions [I24]
             "scenario_reset", "hold_cleared", "grace_extended", "baseline_lost")
CLIPS = ("lent", "refused", "return_notice", "check_desk_window", "check_desk_center", "desk_clear",
         "owner_ready", "status_free", "status_in_use", "status_lent", "chime",   # CONTRACTS §9
         "key_welcome", "key_handback", "key_rejected",                          # §11.3
         "take_belongings")                                                       # §12.7 generic line [I23]

# --------------------------------------------------------------------------- constants
ROOM = "Z.2.11b"
UNBOUND = "unbound"
PROTOCOL_V = 1
MAX_LINE_BYTES = 768            # §1 framing limit (both directions)
ID_CACHE_SIZE = 32              # §4b step 2
HEARTBEAT_MS = 1000             # §1 state heartbeat, real time
INJECT_PERIOD_MS = 200          # synthetic inference period while an injected observation is live
DESK_DEBOUNCE_FRAMES = 2        # §5 desk diff: 2-frame debounce
DIAL_MIN, DIAL_MAX, DIAL_STEP = 10, 30, 10
CLOCK_SCALE_MAX = 100           # aligned with the firmware (integer 1..100)
INJECT_TTL_MAX_MS = 600_000
BIND_ID = 1                     # v1.0.1: id 1 is reserved for bind_session
RESTORE_WINDOW_MS = 60_000      # §11.1/§12.3: restore only within 60 real s of bound
SYNC_STALE_MS = 300_000         # §12.5 R14: no sync for > 5 real min -> sync stale
HOLD_ABSENCE_CLEAR_MS = 3_600_000   # §12.6 (c): 60 real min of continuous fresh absence
KEY_WINDOW_S = 30               # §11.4: 30-real-s code windows
PERIOD_UNKNOWN = "?"            # a hold pressed before the first sync adopts the first synced period [I25]

DEFAULT_POLICY: Dict[str, Any] = {
    # CONTRACTS §5 / §11.1 / §12.5 (policy seconds unless *_ms)
    "grace_s": 600, "max_loan_s": 1800, "notice_s": 300, "eco_after_s": 300,
    "soon_s": 900, "on_way_s": 600, "early_leave_s": 600, "vacancy_s": 120,
    # sensing (§5 + §12.7): REAL time, never scaled
    "obs_window_s": 3, "sensor_ttl_ms": 5000, "obs_frames": 5,
    "p_on": 1.5, "p_off": 0.5, "on_k": 3, "on_n": 5,
}
# §5 floors are enforced by rejecting (bad_params), never by silently clamping. [I21]
INT_LIMITS: Dict[str, Tuple[int, int]] = {
    "grace_s": (0, 86400), "max_loan_s": (1, 86400), "notice_s": (1, 86400), "eco_after_s": (0, 86400),
    "soon_s": (0, 86400), "on_way_s": (0, 86400), "early_leave_s": (1, 86400), "vacancy_s": (0, 86400),
    "obs_window_s": (3, 600), "sensor_ttl_ms": (5000, 600_000), "obs_frames": (5, 64),
    "on_k": (1, 16), "on_n": (1, 16),
}
FLOAT_LIMITS: Dict[str, Tuple[float, float]] = {"p_on": (0.0, 100.0), "p_off": (0.0, 100.0)}  # (lo, hi]

LOAN_STATES = (LENT, RETURN_NOTICE, HANDOVER_CHECK)
# v1.0.2: sync_policy -> busy in these states (OWNER_READY: the owner's protection wins)
SYNC_BUSY_STATES = (LENT, RETURN_NOTICE, HANDOVER_CHECK, DESK_CHECK, OWNER_READY)
BASELINE_BUSY_STATES = (LENT, RETURN_NOTICE, HANDOVER_CHECK, DESK_CHECK)
RELEASE_STATES = (BOOKED_HELD, OFFERED, OWNER_READY)        # §12.5 R10

# §4b step 4: everything that changes policy-relevant state needs expect_rev == rev.
# Exempt: bind_session (unbound), say / query_state (non-mutating), time_sync [I3].
NON_MUTATING = frozenset({"say", "query_state", "time_sync"})

# action -> (allowed roles, reason when the role is not allowed)
# A director-only action from another role -> bad_params (there is no "not_director"). [I1]
DEMO_ONLY = frozenset({"set_source_mode", "inject_observation", "set_clock", "reset_scenario",
                       "inject_key"})
ACTION_ROLES: Dict[str, Tuple[frozenset, str]] = {
    "sync_policy": (frozenset({"director"}), "bad_params"),
    "time_sync": (frozenset({"director"}), "bad_params"),
    "borrow": (frozenset({"borrower"}), "not_borrower"),
    "still_here": (frozenset(ROLES), "bad_params"),
    "checkout": (frozenset({"borrower", "staff", "director"}), "not_holder"),
    "owner_arrived": (frozenset({"owner"}), "not_owner"),
    "owner_on_way": (frozenset({"owner"}), "not_owner"),
    "borrower_left": (frozenset({"borrower"}), "not_borrower"),
    "release": (frozenset({"owner"}), "not_owner"),
    "capture_baseline": (frozenset({"director", "staff"}), "bad_params"),   # §12.7 director/staff
    "resolve_desk": (frozenset(ROLES), "bad_params"),
    "resolve_handover": (frozenset({"owner", "director"}), "not_owner"),
    "set_source_mode": (frozenset({"director"}), "bad_params"),
    "reset_scenario": (frozenset({"director"}), "bad_params"),
    "inject_observation": (frozenset({"director"}), "bad_params"),
    "inject_key": (frozenset({"director"}), "bad_params"),
    "set_clock": (frozenset({"director"}), "bad_params"),
    "say": (frozenset({"director"}), "bad_params"),
    "query_state": (frozenset(ROLES), "bad_params"),
}
ACTIONS = frozenset(ACTION_ROLES) | {"bind_session"}

STATE_KEYS = ("v", "kind", "room", "boot", "seq", "rev", "state", "color", "presence", "source",
              "scene", "sensor_age_ms", "frame_id", "mask_pct", "local_hold", "claimed", "booking",
              "next_booking", "lease", "notice_remaining_s", "desk", "key", "dial_min", "policy_time",
              "clock_scale", "eco", "sync_stale", "infer_ms")

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$")
_SESSION_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,32}$")
_LEASE_ID_RE = re.compile(r"^L(\d{1,6})$")
_NONCE_RE = re.compile(r"^[0-9a-f]{32}$")
_CODE32_RE = re.compile(r"^0[xX][0-9a-fA-F]{1,8}$")


# --------------------------------------------------------------------------- time
class Clock:
    """Real monotonic ms (sensor TTL, windows, heartbeats, Sound Key; never scaled) plus the policy
    clock (booking/grace/loan/notice/eco/vacancy; scaled by clock_scale). Policy time is derived
    from an anchor, so it is exact and deterministic for any injected monotonic source."""

    def __init__(self, monotonic_ms: Callable[[], float]):
        self._mono = monotonic_ms
        self._p0 = 0.0
        self._r0 = float(monotonic_ms())
        self._scale: float = 1

    def real_ms(self) -> int:
        return int(self._mono())

    def policy_s(self) -> float:
        return self._p0 + (float(self._mono()) - self._r0) * self._scale / 1000.0

    @property
    def scale(self) -> float:
        return self._scale

    def set_policy(self, policy_s: float, scale: float) -> None:
        self._p0 = float(policy_s)
        self._r0 = float(self._mono())
        self._scale = scale

    def anchor(self) -> Tuple[float, float, float]:
        return (self._p0, self._r0, self._scale)


class ManualClock(Clock):
    """Deterministic clock for tests: real time only moves when advance() is called."""

    def __init__(self, start_ms: int = 0):
        self.now_ms = int(start_ms)
        super().__init__(lambda: self.now_ms)

    def advance(self, ms: int) -> None:
        if ms < 0:
            raise ValueError("monotonic time cannot go backwards")
        self.now_ms += int(ms)


def parse_hhmm(value: Any) -> Optional[int]:
    """'HH:MM' or 'HH:MM:SS' -> seconds since midnight; None if invalid."""
    if not isinstance(value, str):
        return None
    m = _HHMM_RE.match(value)
    if not m:
        return None
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3) or 0)


def fmt_hhmm(seconds: float) -> str:
    t = int(math.floor(seconds)) % 86400
    return f"{t // 3600:02d}:{(t % 3600) // 60:02d}"


def snap_dial(minutes: float) -> int:
    """Pot -> dial_min: snap to 10-min steps, clamp to 10..30 (half rounds up)."""
    snapped = int(math.floor(float(minutes) / DIAL_STEP + 0.5)) * DIAL_STEP
    return max(DIAL_MIN, min(DIAL_MAX, snapped))


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _ceil_s(x: float) -> int:
    return max(0, int(math.ceil(x - 1e-9)))


def _scale_out(scale: float) -> Union[int, float]:
    return int(scale) if float(scale).is_integer() else float(scale)


def parse_code32(value: Any) -> Optional[int]:
    """'0x1a2b3c4d' (or an int) -> 32-bit payload; None if invalid."""
    if _is_int(value) and 0 <= value <= 0xFFFFFFFF:
        return int(value)
    if isinstance(value, str) and _CODE32_RE.match(value):
        return int(value, 16)
    return None


# --------------------------------------------------------------------------- data
@dataclass(frozen=True)
class Observation:
    """One completed camera inference (what the presence adapter hands the policy task).

    presence None = no valid inference this frame. mask_pct = the person-mask area in % of the
    frame: the §12.7 thresholds (p_on/p_off) decide on it. A label-only observation (mask_pct
    None, e.g. injected) counts as 100 % (person) / 0 % (none)."""
    frame_id: int
    t_ms: int                       # real monotonic completion time
    presence: Optional[str]         # "person" | "none" | None (no valid inference this frame)
    mask_pct: Optional[float] = None
    infer_ms: int = 0
    desk: Optional[Dict[str, int]] = None   # zone -> signature; None = desk diff unavailable
    global_change: bool = False             # luma/structure change > g_max (light, camera moved)


@dataclass(frozen=True)
class Booking:
    id: int
    start: str
    end: str
    start_s: int
    end_s: int
    lend_ok: bool


@dataclass
class Lease:
    id: str
    session: str
    until_s: float
    granted_s: float
    booking_id: Optional[int]


def _fail(reason: str) -> Tuple[bool, str, Optional[str]]:
    return (False, reason, None)


_OK: Tuple[bool, str, Optional[str]] = (True, "accepted", None)


# --------------------------------------------------------------------------- the board
class BoardPolicy:
    """The board's policy task + protocol endpoint. One instance = one power-on (boot)."""

    def __init__(self, clock: Clock, room: str = ROOM, source: str = "simulator",
                 scene: str = "na", dial_min: int = 20, demo: bool = True,
                 room_key: Optional[bytes] = None, codec: Any = "default"):
        if source not in SOURCES or scene not in SCENES:
            raise ValueError("bad source/scene label")
        self.clock = clock
        self.room = room
        self.demo = demo                      # False -> demo-only actions: demo_only
        self.native_source = source           # the input path this image really has
        self.codec = _default_codec if codec == "default" else codec
        self.room_key = room_key
        clock.set_policy(0.0, 1)              # policy clock starts 00:00 x1 until sync/set_clock
        # protocol
        self.boot = UNBOUND
        self.seq = 0
        self.rev = 0
        self._cache: "OrderedDict[int, Dict[str, Any]]" = OrderedDict()
        self._hw = 0
        self.bound_ms: Optional[int] = None
        # policy
        self.state = CHECKING
        self.synced = False
        self.policy: Dict[str, Any] = dict(DEFAULT_POLICY)
        self.booking: Optional[Booking] = None
        self.next_booking: Optional[Booking] = None
        self.lease: Optional[Lease] = None
        self._lease_counter = 0
        self.local_hold = False
        self.hold_session: Optional[str] = None   # lease session at press time; None = unleased
        self.hold_booking: Optional[int] = None   # booking id active at press time (§12.6 b)
        self.return_pending = False               # borrower_left received for the active lease
        self.owner_arrived = False
        self.notice_until_s: Optional[float] = None
        self.handover_cause: Optional[str] = None
        self._reset_booking_flags()
        # desk
        self.desk_zone = "none"
        self.desk_status = "no_baseline"
        self.baseline: Optional[Dict[str, int]] = None
        self.baseline_ver = 0
        self.desk_check_pending = False           # release: FREE only after the desk check
        self.desk_ctx: Optional[str] = None       # why DESK_CHECK was entered (return/free/last_out/early_leave)
        self._desk_prev: Optional[str] = None
        self._desk_sigs: Deque[Optional[Dict[str, int]]] = deque(maxlen=DESK_DEBOUNCE_FRAMES)
        self._global_sigs: Deque[bool] = deque(maxlen=DESK_DEBOUNCE_FRAMES)
        self.source = source
        self.scene = scene
        self.dial_min = snap_dial(dial_min)
        self._free_since_s: Optional[float] = None
        # sensing (all REAL ms), §12.7
        self.frame_id: Optional[int] = None
        self.mask_pct: Optional[float] = None
        self.infer_ms: Optional[int] = None
        self._last_valid_t: Optional[int] = None
        self._recent: Deque[str] = deque(maxlen=int(self.policy["on_n"]))
        self._deb: Optional[str] = None           # debounced presence (person/none) or None
        self._run_count = 0
        self._run_start_t = 0
        self._run_last_t = 0
        self._last_pres = "unknown"
        self._had_person = False                  # a person was seen since the last desk check
        self._absent_since_ms: Optional[int] = None   # continuous fresh absence (REAL)
        self._vacant_since_p: Optional[float] = None  # continuous fresh absence (POLICY)
        self._vacancy_checked = False             # a desk check ran during the current vacancy
        self._inj_presence: Optional[str] = None
        self._inj_until = 0
        self._inj_due = 0
        # Sound Key (§11.4 / §12.2), all REAL time
        self.key_last = "none"
        self.key_at_ms: Optional[int] = None
        self._epoch: Optional[Tuple[float, int]] = None    # (epoch_s, real_ms) of the last time sync
        self._replay = self.codec.ReplayRing() if self.codec is not None else None
        self._guard = self.codec.Guard() if self.codec is not None else None
        self._last_sync_ms: Optional[int] = None           # R14: sync_policy / time_sync
        # output
        self._defer = False                       # inside run_tick: timers run once at the end
        self._out: List[Out] = []
        self._evts: List[Tuple[str, Dict[str, Any]]] = []
        self._key0: Any = None
        self._last_state_ms: Optional[int] = None
        self._last_change_key: Any = None
        # startup: RX is clear (fresh object); announce unbound
        self._begin()
        self._evt("boot")
        self._finish(force_state=True)

    def _reset_booking_flags(self) -> None:
        """Everything that belongs to one booking (cleared when the booking identity changes)."""
        self.claimed_by: Optional[str] = None
        self.claimed_at_p: Optional[float] = None
        self.released = False
        self.on_way_used = False
        self.no_show_sent = False
        self.early_leave_sent = False
        self.early_leave_pending = False
        self.reclaimed_after_suspect = False
        self._empty_seen = False

    # ================================================================ public inputs
    def drain(self) -> List[Out]:
        """Outputs queued outside a call (the startup frames)."""
        return self._take()

    def run_tick(self, observations: Iterable[Observation] = (), hw: Iterable[Tuple[Any, ...]] = (),
                 keys: Iterable[Dict[str, Any]] = (), lines: Iterable[Union[str, bytes]] = ()) -> List[Out]:
        """One policy-task tick with the §12.5 event precedence: 1 sensor freshness, 2 hardware
        buttons, 3 Sound Key results, 4 host commands (in id order), 5 policy timers. Automatic
        transitions/timers are deferred to step 5, so an input of the same tick always wins."""
        out: List[Out] = []
        self._defer = True
        try:
            for obs in observations:
                out += self.on_observation(obs)
            for item in hw:
                name = item[0]
                if name == "btn1":
                    out += self.press_btn1()
                elif name == "btn2":
                    out += self.press_btn2()
                elif name == "pot":
                    out += self.set_pot(item[1])
            for k in keys:
                out += self.key_event(**k)
            for line in sort_by_id(lines):
                out += self.handle_line(line)
        finally:
            self._defer = False
        out += self.tick()
        return out

    def handle_line(self, line: Union[str, bytes]) -> List[Out]:
        if isinstance(line, bytes):
            if len(line.rstrip(b"\r\n")) > MAX_LINE_BYTES:
                return self._diag("# rx dropped: line > 768 bytes")
            try:
                line = line.decode("utf-8")
            except UnicodeDecodeError:
                return self._diag("# rx dropped: not UTF-8")
        text = line.strip("\r\n")
        if len(text.encode("utf-8")) > MAX_LINE_BYTES:
            return self._diag("# rx dropped: line > 768 bytes")
        text = text.strip()
        if not text or text.startswith("#"):
            return self._take()
        if not text.startswith("{"):
            return self._diag("# rx ignored: not a frame")
        try:
            obj = json.loads(text)
        except ValueError:
            return self._diag("# rx ignored: bad JSON")
        return self.handle_cmd(obj)

    def handle_cmd(self, cmd: Any) -> List[Out]:
        if not isinstance(cmd, dict) or cmd.get("kind") != "cmd":
            return self._diag("# rx ignored: not a cmd frame")
        action = cmd.get("action")
        cid = cmd.get("id")
        if action == "bind_session":
            self._bind(cmd)
            return self._take()
        if self.boot == UNBOUND:
            self._reject(cid, "unbound")
            return self._take()
        # 1. boot
        if cmd.get("boot") != self.boot:
            self._reject(cid, "wrong_boot")
            return self._take()
        if cmd.get("v") != PROTOCOL_V or not _is_int(cid) or cid <= 0 or not isinstance(action, str):
            self._reject(cid, "bad_params")
            return self._take()
        # 2. result cache (last 32): v1.0.2 -> the cached ack, even if the body differs
        cached = self._cache.get(cid)
        if cached is not None:
            self._begin()
            self._finish(ack={"id": cid, "ok": cached["ok"], "reason": cached["reason"],
                              "lease_id": cached["lease_id"], "rev": cached["rev"]})
            return self._take()
        # 3. high-water mark
        if cid <= self._hw:
            self._reject(cid, "stale_id")
            return self._take()
        self._hw = cid
        # 4. expect_rev for every mutating action (no side effects on mismatch)
        self._begin()
        er = cmd.get("expect_rev")
        if action in ACTION_ROLES and action not in NON_MUTATING and not (_is_int(er) and er == self.rev):
            ok, reason, lease_id = _fail("rev_mismatch")
        else:
            # 5. preconditions -> effects, then this input's timer phase
            ok, reason, lease_id = self._dispatch(action, cmd)
            self._evaluate()
        self._finish(ack={"id": cid, "ok": ok, "reason": reason, "lease_id": lease_id},
                     force_state=(action == "query_state"))
        self._cache[cid] = {"ok": ok, "reason": reason, "lease_id": lease_id, "rev": self.rev}
        while len(self._cache) > ID_CACHE_SIZE:
            self._cache.popitem(last=False)
        return self._take()

    def on_observation(self, obs: Observation) -> List[Out]:
        """A completed camera frame. Presence counts only if this is a valid inference and the
        source mode is not injected_observation (then injected observations replace it)."""
        self._begin()
        self.frame_id = int(obs.frame_id)
        self.mask_pct = None if obs.mask_pct is None else round(float(obs.mask_pct), 1)
        self.infer_ms = int(obs.infer_ms)
        self._desk_sigs.append(dict(obs.desk) if obs.desk is not None else None)
        self._global_sigs.append(bool(obs.global_change))
        if (self.baseline is not None and len(self._global_sigs) == DESK_DEBOUNCE_FRAMES
                and all(self._global_sigs)):
            self._lose_baseline()
        if self.source != "injected_observation" and obs.presence in ("person", "none"):
            area = obs.mask_pct
            if area is None:
                area = 100.0 if obs.presence == "person" else 0.0
            self._record_valid(min(int(obs.t_ms), self.clock.real_ms()), float(area))
        self._synthesize()
        self._evaluate()
        self._finish()
        return self._take()

    def press_btn1(self) -> List[Out]:
        """BTN1 = "still here" in EVERY state (§12.6): sets local_hold, never resolves DESK_CHECK,
        never creates or extends a loan. Local: no role, no revision."""
        self._begin()
        self._evt("btn1")
        self._apply_hold()
        self._evaluate()
        self._finish()
        return self._take()

    def press_btn2(self) -> List[Out]:
        """BTN2 = "desk checked, all fine" in DESK_CHECK (resolve_desk by=manual), else spoken
        status (non-mutating)."""
        self._begin()
        self._evt("btn2")
        if self.state == DESK_CHECK:
            self._resolve_desk(by="manual")
        else:
            self._audio(self._status_clip())
        self._evaluate()
        self._finish()
        return self._take()

    def set_pot(self, minutes: float) -> List[Out]:
        """Potentiometer -> dial_min (10/20/30). Only the default borrow duration; no revision."""
        self._begin()
        snapped = snap_dial(minutes)
        if snapped != self.dial_min:
            self.dial_min = snapped
            self._evt("dial", dial_min=snapped)
        self._finish()
        return self._take()

    def key_event(self, payload: Optional[int], pad: int = 0, source: Optional[str] = None) -> List[Out]:
        """A decoded Sound Key frame (local hardware event: no role, no expect_rev, rev+1).
        payload None or pad != 0 = a garbled frame (-> crc)."""
        self._begin()
        self._key(payload, pad, source or self.native_source)
        self._evaluate()
        self._finish()
        return self._take()

    def tick(self) -> List[Out]:
        """Policy task tick: injected observations, timers, automatic transitions, heartbeat."""
        self._begin()
        self._synthesize()
        self._evaluate()
        self._finish()
        if self._last_state_ms is None or self.clock.real_ms() - self._last_state_ms >= HEARTBEAT_MS:
            self._emit_state()
        return self._take()

    # ================================================================ read-only views
    def presence(self) -> str:
        if self._last_valid_t is None:
            return "unknown"
        if self.clock.real_ms() - self._last_valid_t > self.policy["sensor_ttl_ms"]:
            return "unknown"
        return self._deb or "unknown"

    def absence_window_complete(self) -> bool:
        """WIN: >= obs_frames consecutive valid frames with area < p_off spanning >= obs_window_s
        REAL seconds, the newest still fresh. 'unknown' never counts."""
        if self.presence() != "none":
            return False
        return (self._run_count >= self.policy["obs_frames"]
                and self._run_last_t - self._run_start_t >= self.policy["obs_window_s"] * 1000)

    def booking_active(self) -> bool:
        b = self.booking
        if b is None or self.released:
            return False
        now = self.clock.policy_s()
        return b.start_s <= now < b.end_s

    def sync_stale(self) -> bool:
        return (self.synced and self._last_sync_ms is not None
                and self.clock.real_ms() - self._last_sync_ms > SYNC_STALE_MS)

    def board_epoch(self) -> Optional[float]:
        if self._epoch is None:
            return None
        e, at = self._epoch
        return e + (self.clock.real_ms() - at) / 1000.0

    def color(self) -> str:
        """§11.2 colour, derived on the board (overlays first)."""
        s = self.state
        if s == DESK_CHECK:
            return "coral"
        if s == CHECKING:
            return "grey"
        if s == HANDOVER_CHECK:
            return "amber"
        if s == OFFERED:
            return "purple"
        if s in (IN_USE, LENT, RETURN_NOTICE):
            return "red"
        if s in (BOOKED_HELD, OWNER_READY):
            # "claimed" = the frame's claimed field (booker proof for the VISIBLE booking, §11.2), so
            # the colour is a function of the frame's own fields: a released/ended booking is not
            # claimed, even in the one frame between the release ack and the evaluate step
            claimed = self.claimed_by is not None and self._visible_booking() is not None
            occupied = claimed or self.presence() == "person" or self.local_hold
            return "red" if occupied else "yellow"
        return "yellow" if self._starts_soon() else "green"     # FREE / ECO

    def snapshot(self) -> Dict[str, Any]:
        """The current state frame body without consuming a seq number (for tooling/tests)."""
        body = self._state_body()
        body["seq"] = self.seq
        return body

    def grace_end_s(self) -> Optional[float]:
        b = self.booking
        if b is None:
            return None
        return b.start_s + self.policy["grace_s"] + (self.policy["on_way_s"] if self.on_way_used else 0)

    # ================================================================ step machinery
    def _rev_key(self) -> Tuple:
        lease = self.lease
        return (self.state, self.synced, self.booking, self.next_booking, self.released,
                tuple(sorted(self.policy.items())),
                (lease.id, lease.session, lease.until_s) if lease else None,
                self.local_hold, self.hold_session, self.hold_booking, self.return_pending,
                self.owner_arrived, self.notice_until_s, self.handover_cause,
                self.claimed_by, self.on_way_used, self.no_show_sent, self.early_leave_sent,
                self.early_leave_pending, self.reclaimed_after_suspect,
                self.baseline_ver, self.desk_zone, self.desk_status, self.desk_check_pending,
                self.desk_ctx, self.source, self.scene, self.clock.anchor(),
                self.key_last, self.key_at_ms)

    def _change_key(self) -> Tuple:
        return (self.boot, self.rev, self.state, self.presence(), self.local_hold, self.color(),
                self.dial_min, self.source, self.scene, self.sync_stale(), self._key_view()["cooldown_s"] > 0,
                self._key_view()["clock_stale"])

    def _begin(self) -> None:
        self._key0 = self._rev_key()
        self._evts = []

    def _finish(self, ack: Optional[Dict[str, Any]] = None, force_state: bool = False) -> None:
        if self._rev_key() != self._key0:
            self.rev += 1
        if ack is not None:
            self._emit(self._ack_frame(**ack))
        for etype, extra in self._evts:
            self._emit(self._evt_frame(etype, extra))
        self._evts = []
        if force_state or self._change_key() != self._last_change_key:
            self._emit_state()

    def _take(self) -> List[Out]:
        out, self._out = self._out, []
        return out

    def _diag(self, text: str) -> List[Out]:
        self._out.append(text)
        return self._take()

    def _emit(self, frame: Dict[str, Any]) -> None:
        self._out.append(frame)

    def _next_seq(self) -> int:
        self.seq += 1
        return self.seq

    def _evt(self, etype: str, **extra: Any) -> None:
        assert etype in EVT_TYPES, etype
        assert not set(extra) & {"v", "kind", "boot", "seq", "type", "rev"}, extra
        self._evts.append((etype, extra))

    def _audio(self, clip: str) -> None:
        assert clip in CLIPS, clip
        self._evt("audio", clip=clip)

    # ================================================================ frames (CONTRACTS §3 + §11.2)
    def _visible_booking(self) -> Optional[Booking]:
        b = self.booking
        if b is None or self.released or self.clock.policy_s() >= b.end_s:
            return None
        return b

    def _key_view(self) -> Dict[str, Any]:
        now = self.clock.real_ms()
        cooldown = 0
        g = self._guard
        if g is not None and g.cooldown_until is not None and now < g.cooldown_until:
            cooldown = _ceil_s((g.cooldown_until - now) / 1000.0)
        stale = (self._epoch is None or g is None or g.last_sync_ms is None
                 or now - g.last_sync_ms > self.codec.CLOCK_STALE_MS)
        return {"last": self.key_last, "at_ms": self.key_at_ms, "cooldown_s": cooldown, "clock_stale": stale}

    def _state_body(self) -> Dict[str, Any]:
        now_r = self.clock.real_ms()
        now_p = self.clock.policy_s()
        b = self._visible_booking()
        booking = None if b is None else {"id": b.id, "start": b.start, "end": b.end, "lend_ok": b.lend_ok}
        nb = self.next_booking
        next_booking = None if nb is None else {"id": nb.id, "start": nb.start, "end": nb.end}
        lease = None
        if self.lease is not None:
            lease = {"id": self.lease.id, "session": self.lease.session,
                     "until": fmt_hhmm(self.lease.until_s),
                     "remaining_s": _ceil_s(self.lease.until_s - now_p)}
        notice = 0
        if self.state == RETURN_NOTICE and self.notice_until_s is not None:
            notice = _ceil_s(self.notice_until_s - now_p)
        body = {
            "v": PROTOCOL_V, "kind": "state", "room": self.room, "boot": self.boot,
            "seq": None, "rev": self.rev, "state": self.state, "color": self.color(),
            "presence": self.presence(), "source": self.source, "scene": self.scene,
            "sensor_age_ms": None if self._last_valid_t is None else max(0, now_r - self._last_valid_t),
            "frame_id": self.frame_id, "mask_pct": self.mask_pct, "local_hold": self.local_hold,
            "claimed": self.claimed_by is not None and b is not None,
            "booking": booking, "next_booking": next_booking, "lease": lease,
            "notice_remaining_s": notice,
            "desk": {"zone": self.desk_zone, "status": self.desk_status},
            "key": self._key_view(),
            "dial_min": self.dial_min, "policy_time": fmt_hhmm(now_p),
            "clock_scale": _scale_out(self.clock.scale), "eco": self.state == ECO,
            "sync_stale": self.sync_stale(), "infer_ms": self.infer_ms,
        }
        return body

    def _emit_state(self) -> None:
        body = self._state_body()
        body["seq"] = self._next_seq()
        self._emit(body)
        self._last_state_ms = self.clock.real_ms()
        self._last_change_key = self._change_key()

    def _ack_frame(self, id: Any, ok: bool, reason: str, lease_id: Optional[str] = None,
                   rev: Optional[int] = None) -> Dict[str, Any]:
        f: Dict[str, Any] = {"v": PROTOCOL_V, "kind": "ack", "boot": self.boot, "id": id, "ok": ok,
                             "reason": reason, "seq": self._next_seq(),
                             "rev": self.rev if rev is None else rev}
        if lease_id is not None:
            f["lease_id"] = lease_id
        return f

    def _evt_frame(self, etype: str, extra: Dict[str, Any]) -> Dict[str, Any]:
        f: Dict[str, Any] = {"v": PROTOCOL_V, "kind": "evt", "boot": self.boot,
                             "seq": self._next_seq(), "type": etype}
        f.update(extra)
        f["rev"] = self.rev
        return f

    def _reject(self, cid: Any, reason: str) -> None:
        """Protocol-level rejection (steps 0-3): no caching, no high-water update, no effects."""
        self._begin()
        self._finish(ack={"id": cid, "ok": False, "reason": reason})

    # ================================================================ session binding (§4a)
    def _bind(self, cmd: Dict[str, Any]) -> None:
        cid = cmd.get("id")
        nonce = cmd.get("nonce")
        self._begin()
        if self.boot != UNBOUND:
            self._finish(ack={"id": cid, "ok": False, "reason": "already_bound"})
            return
        if cmd.get("boot") != UNBOUND:
            self._finish(ack={"id": cid, "ok": False, "reason": "wrong_boot"})
            return
        if (cmd.get("v") != PROTOCOL_V or cid != BIND_ID or not _is_int(cid)
                or not isinstance(nonce, str) or not _NONCE_RE.match(nonce)):
            self._finish(ack={"id": cid, "ok": False, "reason": "bad_params"})   # [I2]
            return
        self.boot = nonce
        self.bound_ms = self.clock.real_ms()
        # id 1 is reserved for bind_session and handled outside the ordinary cache; the bound
        # session's cache starts empty and the high-water mark at 1 (ordinary ids start at 2).
        self._cache.clear()
        self._hw = BIND_ID
        self._evt("bound")
        self._finish(ack={"id": cid, "ok": True, "reason": "accepted"}, force_state=True)

    # ================================================================ sensing (§12.7)
    def _record_valid(self, t: int, area: float) -> None:
        pol = self.policy
        if self._last_valid_t is not None and t - self._last_valid_t > pol["sensor_ttl_ms"]:
            self._recent.clear()               # evidence older than the TTL never carries over
            self._run_count = 0
            self._deb = None
        if area >= pol["p_on"]:
            cls = "on"
        elif area < pol["p_off"]:
            cls = "off"
        else:
            cls = "mid"                         # between p_off and p_on: hysteresis band
        self._recent.append(cls)
        if cls == "off":
            if self._run_count > 0:
                self._run_count += 1
                self._run_last_t = t
            else:
                self._run_count, self._run_start_t, self._run_last_t = 1, t, t
        else:
            self._run_count = 0
        self._last_valid_t = t
        if sum(1 for c in self._recent if c == "on") >= pol["on_k"]:
            self._deb = "person"
        elif (self._run_count >= pol["obs_frames"]
              and self._run_last_t - self._run_start_t >= pol["obs_window_s"] * 1000):
            self._deb = "none"
        # otherwise the previous value is held

    def _reset_sensor(self) -> None:
        self._last_valid_t = None
        self._deb = None
        self._recent.clear()
        self._run_count = 0
        self._inj_presence = None

    def _synthesize(self) -> None:
        """While an injected observation is live, produce one labelled valid inference every
        INJECT_PERIOD_MS (independent of camera frames, so injection works with no camera)."""
        if self.source != "injected_observation" or self._inj_presence is None:
            return
        now = self.clock.real_ms()
        area = 100.0 if self._inj_presence == "person" else 0.0
        while self._inj_due <= now and self._inj_due < self._inj_until:
            self._record_valid(self._inj_due, area)
            self._inj_due += INJECT_PERIOD_MS
        if now >= self._inj_until:
            self._inj_presence = None

    def _desk_result(self) -> Tuple[str, Optional[str]]:
        """('na', None) not checkable | ('clear', None) | ('changed', zone). Debounced."""
        if self.baseline is None:
            return ("na", None)
        sigs = list(self._desk_sigs)
        if len(sigs) < DESK_DEBOUNCE_FRAMES or any(s is None for s in sigs):
            return ("na", None)
        for z in CHECKED_ZONES:
            if all(s.get(z) != self.baseline.get(z) for s in sigs):   # type: ignore[union-attr]
                return ("changed", z)
        return ("clear", None)

    def _desk_all_clear(self) -> bool:
        if self.baseline is None:
            return False
        sigs = list(self._desk_sigs)
        if len(sigs) < DESK_DEBOUNCE_FRAMES or any(s is None for s in sigs):
            return False
        return all(s.get(z) == self.baseline.get(z) for s in sigs for z in CHECKED_ZONES)  # type: ignore[union-attr]

    def _lose_baseline(self) -> None:
        """§12.7: a global luma/structure change above g_max invalidates the baseline."""
        self.baseline = None
        self.baseline_ver += 1
        self.desk_status = "no_baseline"
        if self.state != DESK_CHECK:
            self.desk_zone = "none"
        self._evt("baseline_lost")

    # ================================================================ state helpers
    def _set_state(self, new: str, quiet: bool = False) -> None:
        old = self.state
        if new == old:
            return
        now_p = self.clock.policy_s()
        if old == OFFERED and new != LENT:
            self._evt("offer_closed")
        if old == ECO:
            self._evt("eco_off")
        self.state = new
        if new == OFFERED:
            self._evt("offer_open")
        elif new == FREE:
            self._free_since_s = now_p
            self._evt("free")
        elif new == ECO:
            self._evt("eco_on")
        elif new == OWNER_READY and not quiet:
            self._evt("owner_ready")
            self._audio("owner_ready")
        elif new == HANDOVER_CHECK:
            self._audio("chime")
        if new != FREE and new != ECO:
            self._free_since_s = None

    def _reanchor(self, policy_s: float, scale: float) -> None:
        """Re-anchor the policy clock. Duration timers (vacancy, eco, early leave) keep their
        elapsed policy time: a clock jump is not elapsed time. [I15]"""
        old = self.clock.policy_s()
        self.clock.set_policy(policy_s, scale)
        d = self.clock.policy_s() - old
        if self._free_since_s is not None:
            self._free_since_s += d
        if self._vacant_since_p is not None:
            self._vacant_since_p += d
        if self.claimed_at_p is not None:
            self.claimed_at_p += d

    def _starts_soon(self) -> bool:
        now = self.clock.policy_s()
        starts = []
        b = self.booking
        if b is not None and not self.released and b.start_s > now:
            starts.append(b.start_s)
        nb = self.next_booking
        if nb is not None and nb.start_s > now:
            starts.append(nb.start_s)
        return bool(starts) and min(starts) - now <= self.policy["soon_s"]

    def _claim(self, by: str) -> None:
        """claimed{booking,by}. A weak presence claim may be upgraded by a booker proof, never
        downgraded. A proof after a no-show/early-leave email marks the booking re-claimed (R11:
        a release from that older email -> busy) until a newer email is sent. [I6]"""
        b = self.booking
        if b is None:
            return
        # Checked before the no-op test: a second booker proof (e.g. key_ok again) after a newer
        # early-leave email must still mark the booking re-claimed, even though claimed_by is
        # already strong; otherwise a release from that email would be accepted while the booker
        # is back (R11). [I6]
        if by in STRONG_CLAIMS and (self.no_show_sent or self.early_leave_sent):
            self.reclaimed_after_suspect = True
        if self.claimed_by in STRONG_CLAIMS or self.claimed_by == by:
            return
        self.claimed_by = by
        self.claimed_at_p = self.clock.policy_s()
        self._evt("claimed", booking=b.id, by=by)

    def _clear_hold(self, by: str) -> None:
        if not self.local_hold:
            return
        self.local_hold = False
        self.hold_session = None
        self.hold_booking = None
        self._evt("hold_cleared", by=by)

    def _apply_hold(self) -> None:
        if self.local_hold:
            return
        self.local_hold = True
        self.hold_session = self.lease.session if self.lease is not None else None
        b = self.booking
        if not self.synced:
            self.hold_booking = PERIOD_UNKNOWN    # the board doesn't know the period yet
        else:
            self.hold_booking = b.id if (b is not None and self.booking_active()) else None

    def _hold_is_leased(self) -> bool:
        return (self.local_hold and self.hold_session is not None and self.lease is not None
                and self.lease.session == self.hold_session)

    def _status_clip(self) -> str:
        s = self.state
        if s in (FREE, ECO):
            return "status_free"
        if s in (LENT, RETURN_NOTICE):
            return "status_lent"
        if s == OWNER_READY:
            return "owner_ready"
        return "status_in_use"

    # ================================================================ automatic transitions
    def _evaluate(self) -> None:
        if self._defer:
            return
        for _ in range(8):                    # settle chained transitions in one step
            before = self.state
            self._evaluate_once()
            if self.state == before:
                return

    def _evaluate_once(self) -> None:
        now_r = self.clock.real_ms()
        now_p = self.clock.policy_s()
        pres = self.presence()
        win = self.absence_window_complete()
        if pres != self._last_pres:
            if pres == "unknown":
                self._evt("sensor_unknown")
            self._last_pres = pres
        if pres == "none":
            if self._absent_since_ms is None:
                self._absent_since_ms = now_r
            if self._vacant_since_p is None:
                self._vacant_since_p = now_p
        else:
            self._absent_since_ms = None
            self._vacant_since_p = None
            self._vacancy_checked = False
        if pres == "person":
            self._had_person = True
        if self.boot == UNBOUND or not self.synced:
            return                                            # CHECKING until bound + synced
        self._advance_booking(now_p)
        ba = self.booking_active()
        self._hold_rules(ba, pres, now_r)
        s = self.state
        if ba and pres == "none":
            self._empty_seen = True
        # weak claim: someone walked in during grace after the room had been seen empty [I5]
        if (ba and self.claimed_by is None and s == BOOKED_HELD and pres == "person"
                and self._empty_seen and now_p < (self.grace_end_s() or 0)):
            self._claim("presence")

        if s in LOAN_STATES:
            self._eval_loan(s, pres, win, now_p)
            return
        if s == DESK_CHECK:
            # v1.0.2 auto-resolve: every zone clear after debounce + no hold + fresh absence
            if not self.local_hold and win and self._desk_all_clear():
                self._resolve_desk(by="diff")
            return
        if ba:
            self._eval_booked(s, pres, win, now_p)
            return
        self._settle_unbooked(pres, win)

    def _advance_booking(self, now_p: float) -> None:
        """The board caches the current + next booking (R14). At the current booking's end the
        next one is promoted (lend_ok false until the next sync) [I16]."""
        b = self.booking
        if b is None or now_p < b.end_s:
            return
        nb = self.next_booking
        self.booking = None
        self.next_booking = None
        if nb is not None and nb.end_s > now_p:
            self.booking = Booking(nb.id, nb.start, nb.end, nb.start_s, nb.end_s, False)
        self._reset_booking_flags()

    def _hold_rules(self, ba: bool, pres: str, now_r: int) -> None:
        """§12.6: an unleased hold is cleared by (b) the end of the booking period it was set in
        (a hold set outside a booking ends when the next booking starts) or (c) 60 real min of
        continuous fresh absence with no booking active. Staff/director clearing = checkout."""
        if not self.local_hold or self._hold_is_leased():
            return
        b = self.booking
        period = b.id if (ba and b is not None) else None
        if self.hold_booking == PERIOD_UNKNOWN:
            self.hold_booking = period            # pressed before the first sync
            return
        if period != self.hold_booking:
            self._clear_hold("period_end")
            return
        if (not ba and pres == "none" and self._absent_since_ms is not None
                and now_r - self._absent_since_ms >= HOLD_ABSENCE_CLEAR_MS):
            self._clear_hold("absence_60min")

    def _eval_loan(self, s: str, pres: str, win: bool, now_p: float) -> None:
        lease = self.lease
        occupants = lease is None                # a booker's notice to occupants (no loan) [I8]
        clean_exit = not self.local_hold and win
        if s == HANDOVER_CHECK:
            if clean_exit and (occupants or self.return_pending):
                self._complete_return()
            return
        if clean_exit and (self.return_pending or occupants and s == RETURN_NOTICE):
            self._complete_return()
            return
        if s == LENT and lease is not None and now_p >= lease.until_s:
            self._end_of_period("loan_expired", pres, clean_exit)
        elif s == RETURN_NOTICE and self.notice_until_s is not None and now_p >= self.notice_until_s:
            self._end_of_period("notice_expired", pres, clean_exit)
        # R7: unknown during a hand-back -> the timers simply continue [I22]

    def _end_of_period(self, cause: str, pres: str, clean_exit: bool) -> None:
        """R6: the notice or loan ends. Fresh absence + no hold -> the return completes (desk
        check first, even without borrower_left [I20]); a person, a hold or unknown -> HANDOVER_CHECK."""
        if clean_exit:
            self._complete_return()
            return
        evidence = "hold" if self.local_hold else pres
        self.handover_cause = cause
        self._evt("handover_check", cause=cause, evidence=evidence)
        self._set_state(HANDOVER_CHECK)

    def _complete_return(self) -> None:
        self.lease = None
        self.return_pending = False
        self.owner_arrived = False
        self.notice_until_s = None
        self.handover_cause = None
        if self.local_hold and self.hold_session is not None:
            self.hold_session = None              # a hold outlives the lease as an unleased hold
        if not self._desk_check("return", self.state):
            self._desk_exit("return")

    def _eval_booked(self, s: str, pres: str, win: bool, now_p: float) -> None:
        b = self.booking
        assert b is not None
        hold = self.local_hold
        grace_end = self.grace_end_s() or b.start_s
        # last-out (a sustained person -> none) -> desk check first
        if s in (BOOKED_HELD, OWNER_READY) and self._had_person and win and not hold:
            if self._desk_check("last_out", s):
                return
        # no-show suspicion: started, unclaimed, nobody (fresh), during grace; once per booking [I18]
        if (s == BOOKED_HELD and not self.no_show_sent and self.claimed_by is None and not hold
                and win and now_p < grace_end):
            self.no_show_sent = True
            self._evt("no_show_suspected", booking=b.id)
        # R13 early leave: claimed, empty for early_leave_s -> desk check first -> evt; once
        if (self.claimed_by is not None and s in (BOOKED_HELD, OWNER_READY) and not self.early_leave_sent
                and not hold and win and self._vacant_since_p is not None):
            since = max(self._vacant_since_p, self.claimed_at_p or self._vacant_since_p)
            if now_p - since >= self.policy["early_leave_s"]:
                self.early_leave_pending = True
                if not self._vacancy_checked and self._desk_check("early_leave", s):
                    return                        # DESK_CHECK first; the evt follows its exit
                self._emit_early_leave()
        if s == OWNER_READY:
            return                                # protected until the booking end
        if self._offer_ok(pres, win, now_p, grace_end):
            self._set_state(OFFERED)
        else:
            self._set_state(BOOKED_HELD)

    def _offer_ok(self, pres: str, win: bool, now_p: float, grace_end: float) -> bool:
        """R3: grace over + not claimed + no hold + fresh absence for vacancy_s after grace +
        lend_ok; R14: never while sync is stale."""
        b = self.booking
        if (b is None or not b.lend_ok or self.claimed_by is not None or self.local_hold
                or pres != "none" or not win or now_p < grace_end or self.sync_stale()
                or self._vacant_since_p is None):
            return False
        return now_p - max(self._vacant_since_p, grace_end) >= self.policy["vacancy_s"]

    def _emit_early_leave(self) -> None:
        b = self.booking
        self.early_leave_pending = False
        if b is None or self.early_leave_sent:
            return
        self.early_leave_sent = True
        self.reclaimed_after_suspect = False      # this email is newer than the last claim (R11)
        self._evt("early_leave_suspected", booking=b.id, desk=self.desk_status)

    def _settle_unbooked(self, pres: str, win: bool) -> None:
        s = self.state
        if self.local_hold or pres == "person":
            self._set_state(IN_USE)
            return
        if pres == "none" and win:
            if s == ECO:
                return
            if s == FREE:
                if (self._free_since_s is not None
                        and self.clock.policy_s() - self._free_since_s >= self.policy["eco_after_s"]):
                    self._set_state(ECO)
                return
            self._enter_free()                    # R10 green guard: the desk check first
            return
        if s in (FREE, ECO, IN_USE) and pres == "none":
            return                                # absence held, the window is re-forming
        # no evidence (unknown / incomplete window) outside a booking is never green [I12]
        self._set_state(CHECKING)

    def _enter_free(self) -> None:
        if not self._desk_check("free", self.state):
            self._set_state(FREE)

    def _desk_check(self, ctx: str, prev: str) -> bool:
        """The desk check (§12.7) [I14]: runs only after absence is established. Changed -> DESK_CHECK
        (+ call-back clip) and True. Clear -> desk clear. No baseline -> no claim, only the
        generic belongings line after someone was here. Returns False if no DESK_CHECK."""
        self.desk_check_pending = False
        self._vacancy_checked = True
        had = self._had_person or ctx == "return"
        self._had_person = False
        result, zone = self._desk_result()
        if result == "changed" and zone is not None:
            self.desk_zone, self.desk_status = zone, "changed"
            self.desk_ctx, self._desk_prev = ctx, prev
            self._evt("desk_changed", zone=zone)
            self._audio(f"check_desk_{zone}" if f"check_desk_{zone}" in CLIPS else "chime")
            self._set_state(DESK_CHECK)
            return True
        if result == "clear":
            self.desk_zone, self.desk_status = "none", "clear"
        elif had:
            self._audio("take_belongings")
        return False

    def _resolve_desk(self, by: str) -> None:
        zone = self.desk_zone
        self.desk_status = "resolved" if self.baseline is not None else "no_baseline"
        self._evt("desk_resolved", zone=zone, by=by)
        # honesty: only a clear diff may say "No change detected in checked zones"
        self._audio("desk_clear" if by == "diff" else "chime")
        ctx = self.desk_ctx or "return"
        self.desk_ctx = None
        self._had_person = False
        self._vacancy_checked = True
        self._desk_exit(ctx)

    def _desk_exit(self, ctx: str) -> None:
        """DESK_CHECK (or a clear desk check) -> the next state (§2 + R10)."""
        prev, self._desk_prev = self._desk_prev, None
        if self.booking_active():
            if ctx == "return":
                self._set_state(OWNER_READY)
            elif ctx in ("last_out", "early_leave") and prev == OWNER_READY:
                self._set_state(OWNER_READY, quiet=True)
            else:
                self._set_state(BOOKED_HELD)
            if self.early_leave_pending:
                self._emit_early_leave()
            return
        self.early_leave_pending = False
        pres = self.presence()
        if self.local_hold or pres == "person":
            self._set_state(IN_USE)
        elif pres == "none" and self.absence_window_complete():
            self._set_state(FREE)
        else:
            self._set_state(CHECKING)

    def _start_notice(self, by: str) -> None:
        """R5: the booker arrives -> RETURN_NOTICE. With a loan, notice = min(notice_s, until-now)
        and the loan is shortened to it (never longer). Without a loan (occupants, R1/R8) the
        occupants get the full notice_s."""
        now = self.clock.policy_s()
        until = now + self.policy["notice_s"]
        kind = "occupants"
        if self.lease is not None:
            until = min(until, self.lease.until_s)
            self.lease.until_s = until
            kind = "loan"
        self.notice_until_s = until
        self.owner_arrived = True
        self._set_state(RETURN_NOTICE)
        self._evt("return_notice", until=fmt_hhmm(until), notice_for=kind, by=by)
        self._audio("key_handback" if by == "sound_key" else "return_notice")

    def _arrival(self, by: str) -> str:
        """The booker's arrival: key_ok (by=sound_key) or the phone tap owner_arrived (by=owner_tap,
        the "no presence proof" fallback, same table [I7]). §11.3 effects table + R5. With unknown
        presence nobody is told to leave [I9]. Returns the ack reason."""
        s = self.state
        if s == LENT and self.lease is not None:
            self._claim(by)
            self._start_notice(by)
            return "accepted"
        if not self.booking_active():
            return "busy"
        strong = self.claimed_by in STRONG_CLAIMS
        someone = self.presence() == "person" or self.local_hold
        if s in (BOOKED_HELD, OFFERED):
            if strong:
                self._claim(by)                   # no claim change; marks re-claimed after a newer email (R11)
                self._audio("key_welcome")
            elif s == BOOKED_HELD and someone and self.claimed_by is None:
                self._claim(by)
                self._start_notice(by)            # occupants (from before the start, R1) get the notice
            else:
                # unclaimed + nobody, or a weak presence claim (the frame already says claimed:true):
                # §11.3 "already claimed -> key_welcome, no change"; the proof upgrades the claim [I5]
                self._claim(by)
                self._audio("key_welcome")
                if s == OFFERED:
                    self._set_state(BOOKED_HELD)
            return "accepted"
        if s == OWNER_READY:
            self._claim(by)
            self._audio("key_welcome")
            return "accepted"
        if s in (RETURN_NOTICE, HANDOVER_CHECK, DESK_CHECK) and by == "sound_key":
            self._claim(by)
            self._audio("key_welcome")
            return "accepted"
        return "busy"

    # ================================================================ Sound Key (§11.3/§11.4/§12.2)
    def _key(self, payload: Optional[int], pad: int, source: str) -> None:
        now = self.clock.real_ms()
        window = None
        c = self.codec
        if c is None or self.room_key is None or self._guard is None:
            result = "invalid"
            self._out.append("# soundkey: no codec/room key on this image -> invalid")
        else:
            pre = self._guard.check(now)          # clock_stale / cooldown (not counted) [I10]
            b = self.booking
            if pre is not None:
                result = pre
            elif payload is None or pad != 0 or not c.crc_ok(int(payload) & 0xFFFFFFFF):
                result = "crc"                    # garbled, or the 33rd (pad) bit isn't 0
            elif b is None or not self.booking_active():
                result = "invalid"                # no current booking -> the tag can't match [I11]
            else:
                result, window = c.verify_ex(self.room_key, self.room, b.id, int(payload),
                                             self.board_epoch(), self._replay)
            self._guard.record(result, now)
        self.key_last, self.key_at_ms = result, now
        if result == "ok":
            b = self.booking
            self._evt("key_ok", booking=b.id if b else None, source=source, window=window)
            self._arrival("sound_key")
        else:
            self._evt("key_bad", reason=result, source=source)
            self._audio("key_rejected")

    def _time_synced(self, epoch_s: Union[int, float]) -> None:
        now = self.clock.real_ms()
        self._epoch = (float(epoch_s), now)
        if self._guard is not None:
            self._guard.time_synced(now)

    # ================================================================ commands (§4b + §11 + §12)
    def _dispatch(self, action: str, c: Dict[str, Any]) -> Tuple[bool, str, Optional[str]]:
        spec = ACTION_ROLES.get(action)
        if spec is None:
            return _fail("bad_params")
        if "room" in c and c["room"] != self.room:
            return _fail("bad_params")
        role = c.get("role")
        if role not in ROLES:
            return _fail("bad_params")
        allowed, deny = spec
        if role not in allowed:
            return _fail(deny)
        if action in DEMO_ONLY and not self.demo:
            return _fail("demo_only")
        return getattr(self, "_a_" + action)(c, role)

    @staticmethod
    def _parse_booking(b: Any, need_lend: bool = True) -> Tuple[bool, Optional[Booking]]:
        if b is None:
            return True, None
        if not isinstance(b, dict):
            return False, None
        bid = b.get("id")
        start, end = parse_hhmm(b.get("start")), parse_hhmm(b.get("end"))
        lend_ok = b.get("lend_ok", False if not need_lend else None)
        if (not _is_int(bid) or not 0 <= bid <= 0x7FFFFFFF or start is None or end is None
                or start >= end or not isinstance(lend_ok, bool)):
            return False, None
        return True, Booking(bid, fmt_hhmm(start), fmt_hhmm(end), start, end, lend_ok)

    @staticmethod
    def _valid_scale(v: Any) -> bool:
        return _is_int(v) and 1 <= v <= CLOCK_SCALE_MAX

    @staticmethod
    def _valid_session(v: Any) -> bool:
        return isinstance(v, str) and bool(_SESSION_RE.match(v))

    def _merge_policy(self, pol: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(pol, dict):
            return None
        new = dict(self.policy)
        for k, v in pol.items():
            if k in INT_LIMITS:
                lo, hi = INT_LIMITS[k]
                if not _is_int(v) or not lo <= v <= hi:
                    return None
            elif k in FLOAT_LIMITS:
                lo, hi = FLOAT_LIMITS[k]
                if not _is_num(v) or not lo < v <= hi:
                    return None
                v = float(v)
            else:
                return None
            new[k] = v
        if new["on_k"] > new["on_n"] or new["p_off"] > new["p_on"]:
            return None
        return new

    def _parse_restore(self, r: Any) -> Optional[Dict[str, Any]]:
        """restore{claimed, claimed_by?, lease{id,session,until}|null, local_hold, hold_session?,
        notice_until|null, last_key_window|null, on_way_used?} (§11.1 + §12.4) [I29]."""
        if not isinstance(r, dict):
            return None
        known = {"claimed", "claimed_by", "lease", "local_hold", "hold_session", "notice_until",
                 "last_key_window", "on_way_used"}
        if set(r) - known:
            return None
        out: Dict[str, Any] = {}
        claimed = r.get("claimed", False)
        if not isinstance(claimed, bool):
            return None
        by = r.get("claimed_by")
        if by is not None and by not in ("presence", "sound_key", "owner_tap"):
            return None
        out["claimed_by"] = (by or "restore") if claimed else None
        lease = r.get("lease")
        if lease is not None:
            if not isinstance(lease, dict):
                return None
            lid, sess, until = lease.get("id"), lease.get("session"), parse_hhmm(lease.get("until"))
            if not isinstance(lid, str) or not _LEASE_ID_RE.match(lid) or not self._valid_session(sess) \
                    or until is None:
                return None
            out["lease"] = (lid, sess, until)
        else:
            out["lease"] = None
        hold = r.get("local_hold", False)
        hs = r.get("hold_session")
        if not isinstance(hold, bool) or (hs is not None and not self._valid_session(hs)):
            return None
        out["local_hold"], out["hold_session"] = hold, hs
        nu = r.get("notice_until")
        if nu is not None and parse_hhmm(nu) is None:
            return None
        out["notice_until"] = None if nu is None else parse_hhmm(nu)
        lkw = r.get("last_key_window")
        if lkw is not None and not _is_int(lkw):
            return None
        out["last_key_window"] = lkw
        ow = r.get("on_way_used", False)
        if not isinstance(ow, bool):
            return None
        out["on_way_used"] = ow
        return out

    def _a_sync_policy(self, c: Dict[str, Any], role: str):
        if self.state in SYNC_BUSY_STATES:
            return _fail("busy")
        if "booking" not in c:
            return _fail("bad_params")
        ok, booking = self._parse_booking(c["booking"])
        ok2, nxt = self._parse_booking(c.get("next_booking"), need_lend=False)
        if not ok or not ok2:
            return _fail("bad_params")
        new_policy = self._merge_policy(c.get("policy", {}))
        pt = parse_hhmm(c.get("policy_time"))
        cs = c.get("clock_scale")
        epoch = c.get("epoch_s")
        if (new_policy is None or pt is None or not self._valid_scale(cs)
                or (epoch is not None and not (_is_num(epoch) and epoch >= 0))):
            return _fail("bad_params")
        restore = None
        if "restore" in c:
            restore = self._parse_restore(c["restore"])
            if restore is None:
                return _fail("bad_params")
            # §12.3: only in CHECKING within 60 real s of bound
            if (self.state != CHECKING or self.bound_ms is None
                    or self.clock.real_ms() - self.bound_ms > RESTORE_WINDOW_MS):
                return _fail("busy")
        # effects
        old = self.booking
        if booking is None or old is None or booking.id != old.id:
            self._reset_booking_flags()           # a new booking identity starts fresh [I17]
        self.booking = booking
        self.next_booking = nxt
        if new_policy["on_n"] != self._recent.maxlen:
            self._recent = deque(self._recent, maxlen=int(new_policy["on_n"]))
        self.policy = new_policy
        self._reanchor(pt, cs)
        if epoch is not None:
            self._time_synced(epoch)
        self.synced = True
        self._last_sync_ms = self.clock.real_ms()
        if restore is not None:
            self._apply_restore(restore)
        return _OK

    def _apply_restore(self, r: Dict[str, Any]) -> None:
        b = self.booking
        now = self.clock.policy_s()
        if r["claimed_by"] is not None and b is not None:
            self.claimed_by = r["claimed_by"]
            self.claimed_at_p = now
        if r["on_way_used"] and b is not None:
            self.on_way_used = True               # the "+10 min" the email promised survives a reset [I29]
        if r["lease"] is not None:
            lid, sess, until = r["lease"]
            self.lease = Lease(lid, sess, float(until), now, b.id if b else None)
            self._lease_counter = max(self._lease_counter, int(_LEASE_ID_RE.match(lid).group(1)))
            self.state = LENT
        if r["notice_until"] is not None and (self.lease is not None or self.booking_active()):
            self.notice_until_s = float(r["notice_until"])
            if self.lease is not None:
                self.lease.until_s = min(self.lease.until_s, self.notice_until_s)
            self.owner_arrived = True
            self.state = RETURN_NOTICE
        if r["local_hold"]:
            self.local_hold = True
            self.hold_session = r["hold_session"]
            self.hold_booking = b.id if (b is not None and self.booking_active()) else None
        if r["last_key_window"] is not None and b is not None and self._replay is not None:
            self._replay.set_floor(b.id, r["last_key_window"])
        self._evt("restored", claimed=self.claimed_by is not None,
                  lease_id=self.lease.id if self.lease else None,
                  notice=self.notice_until_s is not None, hold=self.local_hold)

    def _a_time_sync(self, c: Dict[str, Any], role: str):
        epoch = c.get("epoch_s")
        if not (_is_num(epoch) and epoch >= 0):
            return _fail("bad_params")
        self._time_synced(epoch)
        self._last_sync_ms = self.clock.real_ms()   # R14 freshness: the booking backend is alive [I4]
        return _OK

    def _a_borrow(self, c: Dict[str, Any], role: str):
        session = c.get("session")
        if not self._valid_session(session):
            return _fail("bad_params")
        dur = c.get("duration_s")
        if dur is not None and not (_is_int(dur) and 1 <= dur <= self.policy["max_loan_s"]):
            return _fail("bad_params")
        reason = self._borrow_refusal()
        if reason is not None:
            self._evt("refused", reason=reason)
            self._audio("refused")
            return _fail(reason)
        b = self.booking
        assert b is not None
        now = self.clock.policy_s()
        if dur is None:
            dur = min(self.dial_min * 60, self.policy["max_loan_s"])
        until = min(now + dur, float(b.end_s))     # R4: a loan never crosses the booking end
        self._lease_counter += 1
        self.lease = Lease(id=f"L{self._lease_counter}", session=session, until_s=until,
                           granted_s=now, booking_id=b.id)
        self.return_pending = False
        self.owner_arrived = False
        self.notice_until_s = None
        self.handover_cause = None
        self._set_state(LENT)
        self._evt("lent", lease_id=self.lease.id, until=fmt_hhmm(until))
        self._audio("lent")
        return (True, "accepted", self.lease.id)

    def _borrow_refusal(self) -> Optional[str]:
        if self.lease is not None:
            return "already_lent"
        if self.local_hold:
            return "local_hold"
        pres = self.presence()
        if pres == "unknown":
            return "sensor_unknown"
        if pres == "person":
            return "not_offered"
        if not self.absence_window_complete():
            return "not_fresh"
        b = self.booking
        if (self.state != OFFERED or b is None or not b.lend_ok or not self.booking_active()
                or self.sync_stale() or self.claimed_by is not None):
            return "not_offered"
        return None

    def _a_still_here(self, c: Dict[str, Any], role: str):
        self._apply_hold()                    # accepted in every state, regardless of sensor
        return _OK

    def _a_checkout(self, c: Dict[str, Any], role: str):
        if role == "borrower":
            session = c.get("session")
            if not self._valid_session(session):
                return _fail("bad_params")
            if self.lease is None or self.lease.session != session:
                return _fail("not_holder")     # only their own ACTIVE session
            if self.local_hold and self.hold_session != session:
                return _fail("not_holder")     # an unleased button hold: staff/director only
            self._clear_hold("holder")
        else:
            self._clear_hold(role)             # (a) staff / director in the staff view
        return _OK

    def _a_owner_arrived(self, c: Dict[str, Any], role: str):
        reason = self._arrival("owner_tap")
        return _OK if reason == "accepted" else _fail(reason)

    def _a_owner_on_way(self, c: Dict[str, Any], role: str):
        if self.lease is not None or self.state in (LENT, RETURN_NOTICE):
            return _fail("already_lent")       # R11: the loan continues until the owner arrives [I26]
        if not self.booking_active() or self.state not in (BOOKED_HELD, OFFERED):
            return _fail("busy")
        if self.claimed_by is not None or self.on_way_used:
            return _fail("busy")               # already checked in / only once (R2)
        b = self.booking
        assert b is not None
        self.on_way_used = True
        self._evt("grace_extended", booking=b.id, until=fmt_hhmm(self.grace_end_s() or 0))
        return _OK

    def _a_borrower_left(self, c: Dict[str, Any], role: str):
        session = c.get("session")
        if not self._valid_session(session):
            return _fail("bad_params")
        if self.state not in LOAN_STATES or self.lease is None:
            return _fail("busy")
        if self.lease.session != session:
            return _fail("not_borrower")
        self.return_pending = True
        return _OK

    def _a_release(self, c: Dict[str, Any], role: str):
        if self.lease is not None or self.state in (LENT, RETURN_NOTICE):
            return _fail("already_lent")       # R10: the loan finishes first
        if not self.booking_active() or self.reclaimed_after_suspect:
            return _fail("busy")               # R11: "you're checked in" / nothing to release
        if self.state not in RELEASE_STATES:
            return _fail("busy")
        if self.local_hold:
            return _fail("local_hold")         # §12.6: a hold blocks releases
        self.released = True
        self.desk_check_pending = True         # R10: FREE only with fresh absence + a clear desk
        return _OK

    def _a_capture_baseline(self, c: Dict[str, Any], role: str):
        if c.get("confirmed_clean") is not True:
            return _fail("bad_params")
        if self.state in BASELINE_BUSY_STATES:  # never re-baseline mid-loan/check [I13]
            return _fail("busy")
        if self.local_hold:                     # a hold says someone is still here [I13]
            return _fail("local_hold")
        if self.presence() == "unknown":
            return _fail("sensor_unknown")
        if not self.absence_window_complete():
            return _fail("not_fresh")
        latest = self._desk_sigs[-1] if self._desk_sigs else None
        if latest is None:
            return _fail("sensor_unknown")      # no desk diff data on this image
        self.baseline = dict(latest)
        self.baseline_ver += 1
        self.desk_zone, self.desk_status = "none", "clear"
        return _OK

    def _a_resolve_desk(self, c: Dict[str, Any], role: str):
        if self.state != DESK_CHECK:
            return _fail("busy")
        self._resolve_desk(by="manual")
        return _OK

    def _a_resolve_handover(self, c: Dict[str, Any], role: str):
        outcome = c.get("outcome")
        if outcome not in ("owner_takes_over", "borrower_extends"):
            return _fail("bad_params")
        if self.state != HANDOVER_CHECK:
            return _fail("busy")
        if outcome == "owner_takes_over":
            self.lease = None
            self.return_pending = False
            self.owner_arrived = False
            self.notice_until_s = None
            self.handover_cause = None
            if self.local_hold and self.hold_session is not None:
                self.hold_session = None
            self._evt("manual_resolution", outcome=outcome, role=role)
            if self.booking_active():
                self._set_state(OWNER_READY)
            else:
                self._desk_exit("return")
            return _OK
        # borrower_extends (v1.0.2): + max_loan_s, capped at the booking end; the pot is unused
        lease = self.lease
        b = self.booking
        if lease is None or b is None or not self.booking_active() or lease.booking_id != b.id:
            return _fail("bad_params")
        now = self.clock.policy_s()
        lease.until_s = min(now + self.policy["max_loan_s"], float(b.end_s))
        self.return_pending = False
        self.owner_arrived = False
        self.notice_until_s = None
        self.handover_cause = None
        self._evt("manual_resolution", outcome=outcome, role=role)
        self._set_state(LENT)
        return (True, "accepted", lease.id)

    def _a_set_source_mode(self, c: Dict[str, Any], role: str):
        source = c.get("source", self.source)
        scene = c.get("scene", self.scene)
        # v1.0.2: only the image's native input path or injected_observation
        if source not in ("injected_observation", self.native_source) or scene not in SCENES:
            return _fail("bad_params")
        if source != self.source:
            self._reset_sensor()              # new input path: no evidence carried over
        self.source = source
        self.scene = scene
        return _OK

    def _a_reset_scenario(self, c: Dict[str, Any], role: str):
        """v1.0.2: clears booking, lease, hold, notice and desk alert -> CHECKING. Keeps the
        session, the baseline (calibration), the sensor evidence and the Sound Key replay ring."""
        self.booking = None
        self.next_booking = None
        self._reset_booking_flags()
        self.lease = None
        self.local_hold = False
        self.hold_session = None
        self.hold_booking = None
        self.return_pending = False
        self.owner_arrived = False
        self.notice_until_s = None
        self.handover_cause = None
        self.desk_check_pending = False
        self.desk_ctx = None
        self._desk_prev = None
        self.desk_zone = "none"
        self.desk_status = "clear" if self.baseline is not None else "no_baseline"
        self.synced = False
        self._last_sync_ms = None
        self._set_state(CHECKING)
        self._evt("scenario_reset")
        return _OK

    def _a_inject_observation(self, c: Dict[str, Any], role: str):
        if self.source != "injected_observation":
            return _fail("bad_params")        # precondition: source mode = injected_observation
        presence = c.get("presence")
        ttl = c.get("ttl_ms")
        if presence not in PRESENCE or not (_is_int(ttl) and 1 <= ttl <= INJECT_TTL_MAX_MS):
            return _fail("bad_params")
        if presence == "unknown":
            self._reset_sensor()              # [I19] = the sensor has no valid observation, now
            return _OK
        now = self.clock.real_ms()
        self._inj_presence = presence
        self._inj_until = now + ttl
        self._inj_due = now
        self._synthesize()
        return _OK

    def _a_inject_key(self, c: Dict[str, Any], role: str):
        payload = parse_code32(c.get("code32"))
        pad = c.get("pad", 0)
        if payload is None or pad not in (0, 1):
            return _fail("bad_params")
        self._key(payload, pad, "injected_observation")   # exactly like a decoded chime
        return _OK

    def _a_set_clock(self, c: Dict[str, Any], role: str):
        pt = parse_hhmm(c.get("policy_time"))
        cs = c.get("clock_scale")
        if pt is None or not self._valid_scale(cs):
            return _fail("bad_params")
        self._reanchor(pt, cs)
        return _OK

    def _a_say(self, c: Dict[str, Any], role: str):
        clip = c.get("clip")
        if clip not in CLIPS:
            return _fail("bad_params")
        self._audio(clip)
        return _OK

    def _a_query_state(self, c: Dict[str, Any], role: str):
        return _OK


def sort_by_id(lines: Iterable[Union[str, bytes]]) -> List[Union[str, bytes]]:
    """§12.5 precedence 4: host commands within one tick in id order (bind first); lines whose
    id can't be read keep their arrival order after them."""
    keyed = []
    for i, line in enumerate(lines):
        cid = None
        try:
            text = line.decode("utf-8") if isinstance(line, bytes) else line
            if text.lstrip().startswith("{"):
                obj = json.loads(text)
                if isinstance(obj, dict) and _is_int(obj.get("id")):
                    cid = obj["id"]
        except (ValueError, UnicodeDecodeError):
            cid = None
        keyed.append(((0, cid, i) if cid is not None else (1, 0, i), line))
    keyed.sort(key=lambda kv: kv[0])
    return [line for _, line in keyed]


def encode(frame: Out) -> str:
    """One NDJSON line (without the trailing newline)."""
    if isinstance(frame, str):
        return frame
    return json.dumps(frame, separators=(",", ":"), ensure_ascii=True)
