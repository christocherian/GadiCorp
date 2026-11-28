"""Staff-view metrics derived ONLY from frames the board sent (state + evt), never
from backend requests or fixtures.

Definitions (also in README):
- reclaimed_min: sum of the lease durations the board granted, for loans that
  ended with a return (the room left LENT/RETURN_NOTICE/HANDOVER_CHECK into a
  non-loan state other than CHECKING). Granted duration = round(lease.remaining_s
  / 60) from the first state frame that showed that lease (fallback:
  lease.until - policy_time). A loan cut by a board reset is NOT counted.
- used_min: policy minutes between the first frame showing the lease and the
  first frame after its return (informational).
- desk_checks_resolved: DESK_CHECK episodes that ended with evt desk_resolved or
  a transition DESK_CHECK -> OWNER_READY/FREE/ECO.
- conflicts: HANDOVER_CHECK episodes (state entered, or evt handover_check).
"""
from __future__ import annotations

import time

from .protocol import LOAN_STATES, hhmm_to_min

_LOAN_DONE_STATES = frozenset({"DESK_CHECK", "OWNER_READY", "FREE", "ECO", "IN_USE", "BOOKED_HELD", "OFFERED"})
_DESK_RESOLVED_STATES = frozenset({"OWNER_READY", "FREE", "ECO"})


class Metrics:
    def __init__(self, room: str):
        self.room = room
        self.reset("startup")

    def reset(self, reason: str) -> None:
        self.since_ms = int(time.time() * 1000)
        self.reset_reason = reason
        self.reclaimed_min = 0
        self.used_min = 0
        self.loans_completed = 0
        self.loans_interrupted = 0
        self.desk_checks_opened = 0
        self.desk_checks_resolved = 0
        self.conflicts = 0
        self.manual_resolutions = 0
        self.refusals = 0
        self._prev_state: str | None = None
        self._prev_boot: str | None = None
        self._loan: dict | None = None       # active loan being tracked
        self._desk_open = False
        self._conflict_open = False
        self._last_seq: dict[str, int] = {}  # boot -> last seq processed
        # v1.1/v1.2 board events (evt frames only)
        self.keys_ok = 0
        self.keys_bad: dict[str, int] = {}
        self.claims: dict[str, int] = {}
        self.no_show_suspected = 0
        self.early_leave_suspected = 0
        self.restored = 0

    def forget_boot(self, boot: str) -> None:
        """A new board startup re-uses the "unbound" boot string with seq from 0 (v1.0.2)."""
        self._last_seq.pop(boot, None)

    # ---------------------------------------------------------------- input
    def _fresh(self, frame: dict) -> bool:
        boot, seq = frame.get("boot"), frame.get("seq")
        if not isinstance(boot, str) or isinstance(seq, bool) or not isinstance(seq, int):
            return False
        if seq <= self._last_seq.get(boot, -1):
            return False  # duplicate / out of order
        self._last_seq[boot] = seq
        return True

    def on_frame(self, frame: dict) -> None:
        kind = frame.get("kind")
        if kind not in ("state", "evt") or not self._fresh(frame):
            return
        if kind == "evt":
            self._on_evt(frame)
        else:
            self._on_state(frame)

    def _on_evt(self, f: dict) -> None:
        t = f.get("type")
        if t == "desk_resolved" and self._desk_open:
            self._desk_open = False
            self.desk_checks_resolved += 1
        elif t == "handover_check" and not self._conflict_open:
            self._conflict_open = True
            self.conflicts += 1
        elif t == "manual_resolution":
            self.manual_resolutions += 1
        elif t == "refused":
            self.refusals += 1
        elif t == "key_ok":
            self.keys_ok += 1
        elif t == "key_bad":
            r = f.get("reason") if isinstance(f.get("reason"), str) else "unknown"
            self.keys_bad[r] = self.keys_bad.get(r, 0) + 1
        elif t == "claimed":
            by = f.get("by") if isinstance(f.get("by"), str) else "unknown"
            self.claims[by] = self.claims.get(by, 0) + 1
        elif t == "no_show_suspected":
            self.no_show_suspected += 1
        elif t == "early_leave_suspected":
            self.early_leave_suspected += 1
        elif t == "restored":
            self.restored += 1

    def _on_state(self, f: dict) -> None:
        boot = f.get("boot")
        cur = f.get("state")
        prev = self._prev_state if boot == self._prev_boot else None
        if boot != self._prev_boot and self._prev_boot is not None:
            # A new board session: whatever was open in the old one is no longer observable.
            if self._loan is not None:
                self.loans_interrupted += 1
            self._loan = None
            self._desk_open = False
            self._conflict_open = False
        lease = f.get("lease") if isinstance(f.get("lease"), dict) else None

        # --- loans
        if cur in LOAN_STATES and lease and lease.get("id"):
            if self._loan is None or self._loan["id"] != lease["id"]:
                self._loan = {
                    "id": lease["id"],
                    "granted_min": _granted_min(lease, f.get("policy_time")),
                    "start_min": hhmm_to_min(f.get("policy_time")),
                }
        elif self._loan is not None and cur not in LOAN_STATES:
            if cur in _LOAN_DONE_STATES:
                self.loans_completed += 1
                self.reclaimed_min += self._loan["granted_min"] or 0
                end = hhmm_to_min(f.get("policy_time"))
                if end is not None and self._loan["start_min"] is not None and end >= self._loan["start_min"]:
                    self.used_min += end - self._loan["start_min"]
            else:  # CHECKING / unknown: outcome not observed
                self.loans_interrupted += 1
            self._loan = None

        # --- desk checks
        if cur == "DESK_CHECK" and prev != "DESK_CHECK" and not self._desk_open:
            self._desk_open = True
            self.desk_checks_opened += 1
        elif self._desk_open and cur != "DESK_CHECK":
            if cur in _DESK_RESOLVED_STATES:
                self.desk_checks_resolved += 1
            self._desk_open = False

        # --- conflicts (unresolved handovers)
        if cur == "HANDOVER_CHECK" and not self._conflict_open:
            self._conflict_open = True
            self.conflicts += 1
        elif self._conflict_open and cur != "HANDOVER_CHECK" and (prev == "HANDOVER_CHECK" or cur not in LOAN_STATES):
            # left HANDOVER_CHECK (or, if only the evt was seen, reached a non-loan state)
            self._conflict_open = False

        self._prev_state = cur
        self._prev_boot = boot

    # ---------------------------------------------------------------- output
    def snapshot(self) -> dict:
        return {
            "room": self.room,
            "computed_from": "board_frames",
            "since_ms": self.since_ms,
            "reset_reason": self.reset_reason,
            "reclaimed_min": self.reclaimed_min,
            "used_min": self.used_min,
            "loans_completed": self.loans_completed,
            "loans_active": 1 if self._loan else 0,
            "loans_interrupted": self.loans_interrupted,
            "desk_checks_resolved": self.desk_checks_resolved,
            "desk_checks_open": 1 if self._desk_open else 0,
            "conflicts": self.conflicts,
            "conflicts_open": 1 if self._conflict_open else 0,
            "manual_resolutions": self.manual_resolutions,
            "refusals": self.refusals,
            "keys_ok": self.keys_ok,
            "keys_bad": dict(self.keys_bad),
            "claims": dict(self.claims),
            "no_show_suspected": self.no_show_suspected,
            "early_leave_suspected": self.early_leave_suspected,
            "restored": self.restored,
        }


def _granted_min(lease: dict, policy_time) -> int | None:
    rem = lease.get("remaining_s")
    if isinstance(rem, (int, float)) and not isinstance(rem, bool) and rem >= 0:
        return int(round(rem / 60.0))
    until, now = hhmm_to_min(lease.get("until")), hhmm_to_min(policy_time)
    if until is not None and now is not None and until >= now:
        return until - now
    return None
