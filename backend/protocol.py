"""CONTRACTS constants, the role-per-action table (§4b + §11.3 + §12) and command building (§4).

v1.2: booking{id,...}, next_booking, epoch_s, the §11.1 policy fields, restore (§12.4),
time_sync (§12.2), owner_on_way / inject_key / reset_scenario.

The backend only checks the *shape* of a command and the caller's role (plus the
booking-ownership check in campus.py). Every policy precondition (OFFERED, presence,
holds, rev ...) is decided by the board, whose ack is the only success signal.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

PROTOCOL_V = 1
MAX_LINE_BYTES = 768  # CONTRACTS §1, including the trailing "\n"
BIND_SESSION_ID = 1  # CONTRACTS §4a (v1.0.1): id 1 is reserved for the bridge's bind_session

STATES = (
    "CHECKING", "FREE", "BOOKED_HELD", "OFFERED", "LENT", "RETURN_NOTICE",
    "HANDOVER_CHECK", "DESK_CHECK", "OWNER_READY", "IN_USE", "ECO",
)
LOAN_STATES = frozenset({"LENT", "RETURN_NOTICE", "HANDOVER_CHECK"})
# sync_policy -> busy in these states (§4b + v1.0.2 OWNER_READY rule)
SYNC_BUSY_STATES = frozenset({"LENT", "RETURN_NOTICE", "HANDOVER_CHECK", "DESK_CHECK", "OWNER_READY"})
# R10: release / cancel accepted in these states
RELEASE_STATES = frozenset({"BOOKED_HELD", "OFFERED", "OWNER_READY"})
FRAME_KINDS = frozenset({"state", "ack", "evt"})
BRIDGE_STATUSES = frozenset({"connected", "serial_lost", "board_unbound", "bound"})
UNBOUND = "unbound"
COLORS = frozenset({"green", "yellow", "red", "purple", "grey", "amber", "coral"})

ALL_ROLES = frozenset({"borrower", "owner", "staff", "director"})

AUDIO_CLIPS = frozenset({
    "lent", "refused", "return_notice", "check_desk_window", "check_desk_center",
    "desk_clear", "owner_ready", "status_free", "status_in_use", "status_lent", "chime",
    # v1.1 §11.3 Sound Key clips
    "key_welcome", "key_handback", "key_rejected",
})

SOURCES = frozenset({"camera_live_optical", "recorded_input_on_board", "injected_observation", "simulator"})

# §5 / §11.1 policy constants (demo defaults) used by the hero scenario.
HERO_BOOKING_ID = 7
HERO_NEXT_BOOKING_ID = 8
HERO_BOOKING = {"id": HERO_BOOKING_ID, "start": "14:00", "end": "15:00", "lend_ok": True}
HERO_NEXT_BOOKING = {"id": HERO_NEXT_BOOKING_ID, "start": "15:00", "end": "16:00"}
HERO_POLICY = {
    "grace_s": 600,
    "max_loan_s": 1800,
    "notice_s": 300,
    "obs_window_s": 3,      # ">= 5 valid inferences spanning >= 3 real seconds": seconds part only
    "sensor_ttl_ms": 5000,  # default before the Slot-1 measurement
    "soon_s": 900,          # §11.1
    "on_way_s": 600,        # §11.1 / R2
    "early_leave_s": 600,   # §11.1 / R13
}
HERO_POLICY_TIME = "14:00"
HERO_CLOCK_SCALE = 20

RESERVED_KEYS = frozenset({"v", "kind", "room", "boot", "id", "expect_rev", "action", "role", "nonce"})

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_HHMM_SS = re.compile(r"^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$")   # policy_time / restore.notice_until (POLICY_SPEC 4b)
_SESSION = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_CODE32 = re.compile(r"^0x[0-9a-fA-F]{8}$")
_LEASE_ID = re.compile(r"^[A-Za-z0-9_-]{1,16}$")

EPOCH_MIN = 1_600_000_000  # 2020-09
EPOCH_MAX = 4_200_000_000  # fits uint32


class ParamError(ValueError):
    pass


# ---------------------------------------------------------------- validators
def _int(lo: int, hi: int) -> Callable[[Any], None]:
    def check(v: Any) -> None:
        if isinstance(v, bool) or not isinstance(v, int) or not (lo <= v <= hi):
            raise ParamError(f"must be an integer in [{lo}, {hi}]")
    return check


def _enum(values) -> Callable[[Any], None]:
    values = frozenset(values)

    def check(v: Any) -> None:
        if v not in values:
            raise ParamError(f"must be one of {sorted(values)}")
    return check


def _hhmm(v: Any) -> None:
    if not isinstance(v, str) or not _HHMM.match(v):
        raise ParamError("must be a time string HH:MM")


def _hhmm_or_none(v: Any) -> None:
    if v is not None:
        _hhmm(v)


def _hhmm_ss(v: Any) -> None:
    if not isinstance(v, str) or not _HHMM_SS.match(v):
        raise ParamError("must be a time string HH:MM or HH:MM:SS")


def _hhmm_ss_or_none(v: Any) -> None:
    if v is not None:
        _hhmm_ss(v)


def _session(v: Any) -> None:
    if not isinstance(v, str) or not _SESSION.match(v):
        raise ParamError("must be 1-32 chars of [A-Za-z0-9_-]")


def _true(v: Any) -> None:
    if v is not True:
        raise ParamError("must be exactly true (a human confirmed the desk is clean)")


def _bool(v: Any) -> None:
    if not isinstance(v, bool):
        raise ParamError("must be a boolean")


_booking_id = _int(1, 65535)


def _booking(v: Any) -> None:
    """§11.1: booking{id,start,end,lend_ok} (id required since v1.1), or null = no booking."""
    if v is None:
        return
    if not isinstance(v, dict) or set(v) != {"id", "start", "end", "lend_ok"}:
        raise ParamError("must be null or {id, start, end, lend_ok}")
    try:
        _booking_id(v["id"])
    except ParamError as e:
        raise ParamError(f"id {e}") from None
    _hhmm(v["start"])
    _hhmm(v["end"])
    if not isinstance(v["lend_ok"], bool):
        raise ParamError("lend_ok must be a boolean")
    if v["start"] >= v["end"]:
        raise ParamError("start must be before end")


def _next_booking(v: Any) -> None:
    if v is None:
        return
    if not isinstance(v, dict) or set(v) != {"id", "start", "end"}:
        raise ParamError("must be null or {id, start, end}")
    try:
        _booking_id(v["id"])
    except ParamError as e:
        raise ParamError(f"id {e}") from None
    _hhmm(v["start"])
    _hhmm(v["end"])
    if v["start"] >= v["end"]:
        raise ParamError("start must be before end")


# Lower bounds from CONTRACTS §5 (obs window >= 3 real s, sensor TTL >= 5000 ms); upper
# bounds are the intersection of what firmware/ (ho_core.c) and sim/ (policy.py) accept,
# so the backend answers 400 instead of letting the board refuse with bad_params.
_POLICY_REQUIRED = {
    "grace_s": _int(0, 86400),
    "max_loan_s": _int(60, 86400),
    "notice_s": _int(1, 86400),
    "obs_window_s": _int(3, 120),
    "sensor_ttl_ms": _int(5000, 120000),
}
# §11.1 additions (+ R3's vacancy_s, which the contract defines as a 120 s constant)
_POLICY_OPTIONAL = {
    "soon_s": _int(0, 86400),
    "on_way_s": _int(0, 86400),
    "early_leave_s": _int(60, 86400),
    "vacancy_s": _int(0, 86400),
}


def _policy(v: Any) -> None:
    if not isinstance(v, dict):
        raise ParamError("must be an object")
    missing = set(_POLICY_REQUIRED) - set(v)
    unknown = set(v) - set(_POLICY_REQUIRED) - set(_POLICY_OPTIONAL)
    if missing or unknown:
        raise ParamError(f"must contain {sorted(_POLICY_REQUIRED)} (+ optional {sorted(_POLICY_OPTIONAL)}); "
                         f"missing {sorted(missing)}, unknown {sorted(unknown)}")
    for k, val in v.items():
        check = _POLICY_REQUIRED.get(k) or _POLICY_OPTIONAL[k]
        try:
            check(val)
        except ParamError as e:
            raise ParamError(f"{k} {e}") from None


def _lease(v: Any) -> None:
    if v is None:
        return
    if not isinstance(v, dict) or set(v) != {"id", "session", "until"}:
        raise ParamError("lease must be null or {id, session, until}")
    if not isinstance(v["id"], str) or not _LEASE_ID.match(v["id"]):
        raise ParamError("lease.id must be 1-16 chars of [A-Za-z0-9_-]")
    _session(v["session"])
    _hhmm(v["until"])


_RESTORE_FIELDS = {
    "claimed": _bool,
    "lease": _lease,
    "local_hold": _bool,
    "notice_until": _hhmm_ss_or_none,
    "last_key_window": lambda w: None if w is None else _int(0, 2**32 - 1)(w),
}
# v1.2 review (POLICY_SPEC 4b / I29): accepted by sim/ and firmware/ ho_core.c; sent only when known
_RESTORE_OPTIONAL = {
    "claimed_by": _enum({"presence", "sound_key", "owner_tap"}),
    "hold_session": _session,
    "on_way_used": _bool,
}


def _restore(v: Any) -> None:
    """§12.4 restore{claimed, lease, local_hold, notice_until, last_key_window} + the optional
    claimed_by / hold_session / on_way_used (POLICY_SPEC 4b, I29)."""
    if (not isinstance(v, dict) or not set(_RESTORE_FIELDS) <= set(v)
            or set(v) - set(_RESTORE_FIELDS) - set(_RESTORE_OPTIONAL)):
        raise ParamError(f"must contain exactly {sorted(_RESTORE_FIELDS)} (+ optional {sorted(_RESTORE_OPTIONAL)})")
    for k, val in v.items():
        check = _RESTORE_FIELDS.get(k) or _RESTORE_OPTIONAL[k]
        try:
            check(val)
        except ParamError as e:
            raise ParamError(f"{k} {e}") from None


def _code32(v: Any) -> None:
    if not isinstance(v, str) or not _CODE32.match(v):
        raise ParamError('must be a 32-bit hex string "0x" + 8 hex digits')


_V = {
    "session": _session,
    "duration_s": _int(1, 86400),
    "booking": _booking,
    "next_booking": _next_booking,
    "policy": _policy,
    "policy_time": _hhmm_ss,   # v1.2 review: to the second, so a restore/refresh never rewinds the board
    "clock_scale": _int(1, 100),
    "epoch_s": _int(EPOCH_MIN, EPOCH_MAX),
    "restore": _restore,
    "confirmed_clean": _true,
    "fresh": _bool,
    "outcome": _enum({"owner_takes_over", "borrower_extends"}),
    "source": _enum(SOURCES),  # v1.0.2: the board refuses non-native paths with bad_params
    "scene": _enum({"live_webcam", "recorded_scene", "na"}),
    "presence": _enum({"none", "person", "unknown"}),
    "ttl_ms": _int(1, 120000),  # firmware accepts 1..120000
    "clip": _enum(AUDIO_CLIPS),
    "code32": _code32,
}


def _spec(roles, required=(), optional=(), mutating=True, demo_only=False):
    return {
        "roles": frozenset(roles),
        "required": frozenset(required),
        "optional": frozenset(optional),
        "mutating": mutating,
        "demo_only": demo_only,
    }


# CONTRACTS §4b "allowed role" column + §11.3 + §12.2 (time_sync) + v1.0.2 (reset_scenario).
ACTIONS: dict[str, dict] = {
    # epoch_s is filled in by the backend at send time (§11.1).
    "sync_policy": _spec({"director"}, required={"booking", "policy", "policy_time", "clock_scale"},
                         optional={"next_booking", "epoch_s", "restore"}),
    # §12.2: real-time reference only; like say/query_state it is exempt from the rev check (sim I3)
    "time_sync": _spec({"director"}, optional={"epoch_s"}, mutating=False),
    "borrow": _spec({"borrower"}, required={"session"}, optional={"duration_s"}),
    "still_here": _spec(ALL_ROLES),
    "checkout": _spec({"borrower", "staff", "director"}, optional={"session"}),
    "owner_arrived": _spec({"owner"}),
    "owner_on_way": _spec({"owner"}),
    "borrower_left": _spec({"borrower"}, required={"session"}),
    "release": _spec({"owner"}, optional={"fresh"}),  # fresh: sent by the booker's app now, not an old email link
    "capture_baseline": _spec({"director", "staff"}, required={"confirmed_clean"}),  # §12.7 director/staff
    "resolve_desk": _spec(ALL_ROLES),  # = BTN2 "desk checked" in DESK_CHECK / the phone's "desk checked"
    "resolve_handover": _spec({"owner", "director"}, required={"outcome"}),
    "set_source_mode": _spec({"director"}, required={"source", "scene"}, demo_only=True),
    "reset_scenario": _spec({"director"}, demo_only=True),
    "inject_observation": _spec({"director"}, required={"presence", "ttl_ms"}, demo_only=True),
    "inject_key": _spec({"director"}, required={"code32"}, demo_only=True),
    "set_clock": _spec({"director"}, required={"policy_time", "clock_scale"}, demo_only=True),
    "say": _spec({"director"}, required={"clip"}, mutating=False),
    "query_state": _spec(ALL_ROLES, mutating=False),
}
BRIDGE_ONLY_ACTIONS = frozenset({"bind_session"})
EPOCH_ACTIONS = frozenset({"sync_policy", "time_sync"})  # the backend adds epoch_s at send time


def role_allowed(action: str, role: str) -> bool:
    spec = ACTIONS.get(action)
    return bool(spec) and role in spec["roles"]


def validate_params(action: str, role: str, params: dict) -> None:
    """Raise ParamError if the params do not have the shape CONTRACTS §4b/§11 lists."""
    spec = ACTIONS[action]
    if not isinstance(params, dict):
        raise ParamError("params must be an object")
    keys = set(params)
    bad = keys & RESERVED_KEYS
    if bad:
        raise ParamError(f"params may not set reserved fields {sorted(bad)}")
    unknown = keys - spec["required"] - spec["optional"]
    if unknown:
        raise ParamError(f"unexpected params for {action}: {sorted(unknown)}")
    missing = spec["required"] - keys
    if action == "checkout" and role == "borrower" and "session" not in keys:
        missing = missing | {"session"}  # a borrower may only end their own session
    if missing:
        raise ParamError(f"missing params for {action}: {sorted(missing)}")
    for k, v in params.items():
        try:
            _V[k](v)
        except ParamError as e:
            raise ParamError(f"{k} {e}") from None


def build_cmd(*, room: str, boot: str, cmd_id: int, expect_rev: int, action: str,
              role: str, params: dict) -> dict:
    cmd = {
        "v": PROTOCOL_V, "kind": "cmd", "room": room, "boot": boot, "id": cmd_id,
        "expect_rev": expect_rev, "action": action, "role": role,
    }
    cmd.update(params)  # §4 example: params are flat top-level fields
    return cmd


def encode_line(frame: dict) -> str:
    """Compact, ASCII-only JSON exactly as it should appear on the UART (without \\n)."""
    return json.dumps(frame, separators=(",", ":"), ensure_ascii=True)


def line_fits(frame: dict) -> bool:
    return len(encode_line(frame).encode("utf-8")) + 1 <= MAX_LINE_BYTES


def hhmm_to_min(s: Any) -> int | None:
    if isinstance(s, str) and _HHMM.match(s):
        h, m = s.split(":")
        return int(h) * 60 + int(m)
    return None


def min_to_hhmm(m: float) -> str:
    m = int(max(0, min(23 * 60 + 59, m)))
    return f"{m // 60:02d}:{m % 60:02d}"


def hms_to_s(s: Any) -> int | None:
    """'HH:MM' or 'HH:MM:SS' -> seconds since midnight (None if invalid)."""
    if isinstance(s, str) and _HHMM_SS.match(s):
        parts = [int(x) for x in s.split(":")]
        return parts[0] * 3600 + parts[1] * 60 + (parts[2] if len(parts) == 3 else 0)
    return None


def s_to_hms(sec: float) -> str:
    """Seconds since midnight -> 'HH:MM:SS' (floored, clamped to the day)."""
    t = int(max(0, min(24 * 3600 - 1, sec)))
    return f"{t // 3600:02d}:{(t % 3600) // 60:02d}:{t % 60:02d}"


def code32_hex(payload: int) -> str:
    return f"0x{payload & 0xFFFFFFFF:08x}"
