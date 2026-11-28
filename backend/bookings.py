"""An MRBS-like booking store (CONTRACTS §12.5 R14): the campus booking system the backend
syncs to the board, plus the write-back of what the board decided (loans, releases,
cancellations).

It stands in for MRBS in the demo: in memory, seeded from fixtures, with an optimistic
version per entry. A write-back that finds the entry changed since the board was synced
(or gone, or overlapped by a foreign entry) raises WritebackConflict; campus.py then keeps
the store's truth, reverts the board and tells the user.

Times are "HH:MM" on the (demo-scalable) policy clock of one demo day.
"""
from __future__ import annotations

import copy
import itertools
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from .protocol import (
    HERO_BOOKING, HERO_NEXT_BOOKING, hhmm_to_min, min_to_hhmm,
)

ACTIVE = "booked"


class WritebackConflict(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


@dataclass
class Entry:
    id: int
    room: str
    start: str
    end: str
    owner: str              # account id (never shown on the door)
    owner_email: str
    lend_ok: bool = True
    kind: str = "booking"   # booking | loan
    status: str = ACTIVE    # booked | released | cancelled
    parent_id: int | None = None   # loan -> its booking
    lease_id: str | None = None
    session: str | None = None
    version: int = 1
    keep_until_end: bool = False   # R12 "Keep"
    history: list = field(default_factory=list)

    def public(self) -> dict:
        """No owner identity: what corridor/room views may show."""
        return {
            "id": self.id, "room": self.room, "start": self.start, "end": self.end,
            "lend_ok": self.lend_ok, "kind": self.kind, "status": self.status,
            "parent_id": self.parent_id, "lease_id": self.lease_id, "version": self.version,
        }

    def full(self) -> dict:
        d = asdict(self)
        return d


def default_entries(instrumented_room: str, owner_account: str, owner_email: str,
                    hero_booking: dict | None = None,
                    hero_next_booking: dict | None = None) -> list[Entry]:
    """The demo day. Booking 7 = the hero booking (the owner token's account); booking 8 = the
    next booking in the same room by another booker (no demo token: ownership check demo)."""
    hb, nb = hero_booking or HERO_BOOKING, hero_next_booking or HERO_NEXT_BOOKING
    return [
        Entry(hb["id"], instrumented_room, hb["start"], hb["end"], owner_account, owner_email, hb["lend_ok"]),
        Entry(nb["id"], instrumented_room, nb["start"], nb["end"], "booker-b", "booker-b@demo.invalid", True),
        # fixture rooms (read-only context; their ids match fixtures.py)
        Entry(3, "Z.3.04a", "13:00", "15:00", "booker-c", "booker-c@demo.invalid", False),
        Entry(5, "Smart Box 2", "14:00", "15:00", "booker-d", "booker-d@demo.invalid", False),
        Entry(6, "Smart Box 4", "16:00", "17:00", "booker-e", "booker-e@demo.invalid", True),
    ]


class BookingStore:
    def __init__(self, instrumented_room: str, owner_account: str, owner_email: str):
        self.room = instrumented_room
        self.owner_account = owner_account
        self.owner_email = owner_email
        self.generation = 0
        self.reset()

    def reset(self, hero_booking: dict | None = None,
              hero_next_booking: dict | None = None) -> None:
        self.generation += 1
        self.entries: dict[int, Entry] = {e.id: e for e in default_entries(self.room, self.owner_account,
                                                                            self.owner_email,
                                                                            hero_booking,
                                                                            hero_next_booking)}
        self._ids = itertools.count(1000)  # loan / walk-in ids
        self.writebacks: list[dict] = []    # audit trail of write-backs and conflicts

    # ---------------------------------------------------------------- queries
    def get(self, booking_id: Any) -> Entry | None:
        return self.entries.get(booking_id) if isinstance(booking_id, int) else None

    def bookings(self, room: str) -> list[Entry]:
        return sorted((e for e in self.entries.values() if e.room == room and e.kind == "booking"),
                      key=lambda e: (e.start, e.id))

    def active_bookings(self, room: str) -> list[Entry]:
        return [e for e in self.bookings(room) if e.status == ACTIVE]

    def current_and_next(self, room: str, now_hhmm: str | None) -> tuple[Entry | None, Entry | None]:
        """current = the active booking with start <= now < end (or None);
        next = the earliest active booking starting at/after the current one's end (or after now)."""
        now = hhmm_to_min(now_hhmm)
        act = self.active_bookings(room)
        if now is None:
            return (act[0] if act else None), (act[1] if len(act) > 1 else None)
        cur = next((e for e in act if hhmm_to_min(e.start) <= now < hhmm_to_min(e.end)), None)
        after = hhmm_to_min(cur.end) if cur else now
        nxt = next((e for e in act if e is not cur and hhmm_to_min(e.start) >= after), None)
        if nxt is None and cur is None:
            nxt = next((e for e in act if hhmm_to_min(e.start) > now), None)
        return cur, nxt

    @staticmethod
    def booking_param(e: Entry | None) -> dict | None:
        return None if e is None else {"id": e.id, "start": e.start, "end": e.end, "lend_ok": e.lend_ok}

    @staticmethod
    def next_param(e: Entry | None) -> dict | None:
        return None if e is None else {"id": e.id, "start": e.start, "end": e.end}

    # ---------------------------------------------------------------- write-back
    def _audit(self, op: str, ok: bool, booking_id: Any, **kw) -> dict:
        rec = {"op": op, "ok": ok, "booking_id": booking_id, "ts_ms": int(time.time() * 1000), **kw}
        self.writebacks.append(rec)
        del self.writebacks[:-200]
        return rec

    def _check(self, op: str, booking_id: int, expected_version: int | None) -> Entry:
        e = self.get(booking_id)
        if e is None or e.kind != "booking":
            self._audit(op, False, booking_id, conflict="not_found")
            raise WritebackConflict("not_found", f"booking {booking_id} does not exist in the booking system")
        if e.status != ACTIVE:
            self._audit(op, False, booking_id, conflict=f"already_{e.status}")
            raise WritebackConflict(f"already_{e.status}", f"booking {booking_id} is {e.status} in the booking system")
        if expected_version is not None and e.version != expected_version:
            self._audit(op, False, booking_id, conflict="changed", expected=expected_version, actual=e.version)
            raise WritebackConflict("changed", f"booking {booking_id} changed in the booking system "
                                               f"(version {e.version}, the board had {expected_version})")
        return e

    def record_loan(self, booking_id: int, lease_id: str, session: str, start: str, until: str,
                    expected_version: int | None) -> Entry:
        for e in self.entries.values():  # idempotent per (booking, lease)
            if e.kind == "loan" and e.parent_id == booking_id and e.lease_id == lease_id:
                return e
        parent = self._check("loan", booking_id, expected_version)
        s, u = hhmm_to_min(start), hhmm_to_min(until)
        if s is not None and u is not None:
            for e in self.entries.values():  # a foreign entry overlapping the loan in the same room
                if (e.room == parent.room and e.status == ACTIVE and e.id != parent.id and e.kind == "booking"
                        and hhmm_to_min(e.start) < u and s < hhmm_to_min(e.end)):
                    self._audit("loan", False, booking_id, conflict="overlap", other=e.id)
                    raise WritebackConflict("overlap", f"booking {e.id} overlaps the loan {start}-{until}")
        loan = Entry(next(self._ids), parent.room, start, until, "walk-in", "", False, kind="loan",
                     parent_id=parent.id, lease_id=lease_id, session=session)
        self.entries[loan.id] = loan
        self._audit("loan", True, booking_id, lease_id=lease_id, loan_id=loan.id, start=start, until=until)
        return loan

    def release(self, booking_id: int, at: str | None, expected_version: int | None, cancel: bool) -> Entry:
        """cancel=True: an unclaimed booking cancelled (no-show); else released early (end -> at)."""
        e = self._check("cancel" if cancel else "release", booking_id, expected_version)
        e.status = "cancelled" if cancel else "released"
        if not cancel and at is not None and hhmm_to_min(e.start) <= hhmm_to_min(at) < hhmm_to_min(e.end):
            e.history.append({"end_was": e.end})
            e.end = at
        e.version += 1
        self._audit(e.status, True, booking_id, at=at)
        return e

    def keep(self, booking_id: int) -> Entry | None:
        e = self.get(booking_id)
        if e is not None:
            e.keep_until_end = True
            self._audit("keep", True, booking_id)
        return e

    # ---------------------------------------------------------------- external edits (demo)
    def external_edit(self, booking_id: int, op: str, start: str | None = None, end: str | None = None) -> Entry:
        """Simulates someone changing the booking directly in MRBS (no board involved)."""
        e = self.get(booking_id)
        if e is None:
            raise KeyError(booking_id)
        if op == "cancel":
            e.status = "cancelled"
        elif op == "move":
            if start is not None:
                e.start = start
            if end is not None:
                e.end = end
        elif op == "restore":
            e.status = ACTIVE
        else:
            raise ValueError(op)
        e.version += 1
        self._audit("external_" + op, True, booking_id, start=e.start, end=e.end)
        return e

    def add_external(self, room: str, start: str, end: str, owner: str = "booker-x") -> Entry:
        e = Entry(next(self._ids), room, start, end, owner, f"{owner}@demo.invalid", False)
        self.entries[e.id] = e
        self._audit("external_add", True, e.id, start=start, end=end)
        return e

    def create_booking(self, room: str, start: str, end: str, owner: str, owner_email: str,
                       lend_ok: bool = True) -> Entry:
        """Create a user booking after checking the room's active schedule for overlap."""
        s, e = hhmm_to_min(start), hhmm_to_min(end)
        if s is None or e is None or s >= e:
            raise ValueError("start must be before end and both must be HH:MM")
        for existing in self.active_bookings(room):
            es, ee = hhmm_to_min(existing.start), hhmm_to_min(existing.end)
            if es is not None and ee is not None and es < e and s < ee:
                raise WritebackConflict("overlap", f"booking {existing.id} overlaps {start}-{end}")
        booking_id = next(self._ids)
        entry = Entry(booking_id, room, start, end, owner, owner_email, lend_ok)
        self.entries[booking_id] = entry
        self._audit("create", True, booking_id, start=start, end=end, owner=owner)
        return entry

    def snapshot(self) -> list[dict]:
        return [copy.deepcopy(e.public()) for e in sorted(self.entries.values(), key=lambda x: (x.room, x.start, x.id))]


def minutes_between(a: str, b: str) -> int | None:
    ma, mb = hhmm_to_min(a), hhmm_to_min(b)
    return None if ma is None or mb is None else mb - ma


__all__ = ["BookingStore", "Entry", "WritebackConflict", "minutes_between", "min_to_hhmm"]
