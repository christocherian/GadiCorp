"""Deterministic test rig: ManualClock + ScriptedCamera + BoardPolicy, acting as the host.

The room key is the codec's PUBLIC test key (soundkey/py/codec.py TEST_KEY_HEX), never a real one.
The rig keeps a fake wall clock (`epoch()`) that advances with the real monotonic clock, as the
backend's time_sync would tell the board.
"""
from __future__ import annotations

import secrets
from typing import Any, Dict, List, Optional

from soundkey.py import codec
from sim.observations import ScriptedCamera
from sim.policy import STATE_KEYS as _STATE_KEYS, BoardPolicy, ManualClock, encode

ROOM = "Z.2.11b"
STATE_KEYS = list(_STATE_KEYS)
TEST_KEY = codec.key_from_hex(codec.TEST_KEY_HEX)
EPOCH0 = 1_800_000_000            # fake Unix seconds at rig start (only differences matter)
HERO_ID = 7
HERO_POLICY = {"grace_s": 600, "max_loan_s": 1800, "notice_s": 300, "obs_window_s": 3,
               "sensor_ttl_ms": 5000}


class Rig:
    def __init__(self, frame_ms: int = 200, step_ms: int = 50, seed: int = 1, room_key: Any = TEST_KEY,
                 **board_kw: Any):
        self.clock = ManualClock(1_000_000)
        self._t0 = self.clock.real_ms()
        self.cam = ScriptedCamera(frame_period_ms=frame_ms, seed=seed)
        self.step_ms = step_ms
        self.room_key = room_key
        self.board_kw = board_kw
        self.b = BoardPolicy(self.clock, room_key=room_key, **board_kw)
        self.out: List[Any] = list(self.b.drain())
        self.boot: Optional[str] = None
        self.next_id = 2
        self.booking_id = HERO_ID

    # ------------------------------------------------------------ plumbing
    def _take(self, outs: List[Any]) -> List[Any]:
        for o in outs:
            if isinstance(o, dict):
                assert len(encode(o)) <= 768, encode(o)
        self.out.extend(outs)
        return outs

    def mark(self) -> int:
        return len(self.out)

    def epoch(self) -> float:
        return EPOCH0 + (self.clock.real_ms() - self._t0) / 1000.0

    def run(self, ms: int, step_ms: Optional[int] = None) -> List[Any]:
        """Advance real time by ms in small steps: camera frames + policy ticks."""
        got: List[Any] = []
        left = ms
        step = step_ms or self.step_ms
        while left > 0:
            d = min(step, left)
            self.clock.advance(d)
            left -= d
            for obs in self.cam.poll(self.clock.real_ms()):
                got += self._take(self.b.on_observation(obs))
            got += self._take(self.b.tick())
        return got

    def run_until(self, pred, max_ms: int = 30000, step_ms: Optional[int] = None) -> int:
        """Run until pred() holds; returns the real ms it took (fails the test if never)."""
        waited = 0
        while not pred():
            assert waited < max_ms, f"condition not met within {max_ms} ms: {self.snap()}"
            self.run(step_ms or self.step_ms)
            waited += step_ms or self.step_ms
        return waited

    def frames(self, since: int = 0, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        return [f for f in self.out[since:] if isinstance(f, dict) and (kind is None or f["kind"] == kind)]

    def evts(self, etype: Optional[str] = None, since: int = 0) -> List[Dict[str, Any]]:
        return [f for f in self.frames(since, "evt") if etype is None or f["type"] == etype]

    def clips(self, since: int = 0) -> List[str]:
        return [f["clip"] for f in self.evts("audio", since)]

    def states(self, since: int = 0) -> List[Dict[str, Any]]:
        return self.frames(since, "state")

    @property
    def state(self) -> str:
        return self.b.state

    def snap(self) -> Dict[str, Any]:
        return self.b.snapshot()

    # ------------------------------------------------------------ local hardware / reset
    def btn1(self) -> List[Any]:
        return self._take(self.b.press_btn1())

    def btn2(self) -> List[Any]:
        return self._take(self.b.press_btn2())

    def pot(self, minutes: float) -> List[Any]:
        return self._take(self.b.set_pot(minutes))

    def key(self, payload: Optional[int], pad: int = 0) -> List[Any]:
        """A decoded chime heard by the board's mic (local hardware event)."""
        return self._take(self.b.key_event(payload, pad))

    def chime(self, windows: int = 0, booking_id: Optional[int] = None, key: Optional[bytes] = None) -> int:
        """The payload the booker's phone would play now (+ windows * 30 s)."""
        return codec.make_payload(key or self.room_key, ROOM, self.booking_id if booking_id is None else booking_id,
                                  self.epoch() + windows * codec.WINDOW_S)

    def reset(self) -> None:
        """Board reset: a new power-on (unbound, seq/rev from 0), the room stays as it is."""
        self.cam.reboot()
        self.b = BoardPolicy(self.clock, room_key=self.room_key, **self.board_kw)
        self._take(self.b.drain())
        self.boot = None
        self.next_id = 2

    # ------------------------------------------------------------ host side
    def send(self, frame: Dict[str, Any]) -> List[Any]:
        return self._take(self.b.handle_cmd(frame))

    def ack_of(self, outs: List[Any], cid: Any) -> Dict[str, Any]:
        acks = [f for f in outs if isinstance(f, dict) and f["kind"] == "ack" and f["id"] == cid]
        assert len(acks) == 1, f"expected exactly one ack for id {cid}: {outs}"
        return acks[0]

    def bind(self) -> str:
        nonce = secrets.token_hex(16)
        outs = self.send({"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound",
                          "nonce": nonce, "id": 1})
        ack = self.ack_of(outs, 1)
        assert ack["ok"] and ack["reason"] == "accepted", ack
        self.boot = nonce
        return nonce

    def build(self, action: str, role: str = "director", expect_rev: Any = "current",
              id: Optional[int] = None, boot: Any = "current", **params: Any) -> Dict[str, Any]:
        if id is None:
            id = self.next_id
            self.next_id += 1
        f: Dict[str, Any] = {"v": 1, "kind": "cmd", "room": ROOM,
                             "boot": self.boot if boot == "current" else boot, "id": id,
                             "action": action, "role": role}
        if expect_rev == "current":
            f["expect_rev"] = self.b.rev
        elif expect_rev is not None:
            f["expect_rev"] = expect_rev
        f.update(params)
        return f

    def cmd(self, action: str, role: str = "director", **kw: Any) -> Dict[str, Any]:
        frame = self.build(action, role, **kw)
        return self.ack_of(self.send(frame), frame["id"])

    def sync(self, start: str = "14:00", end: str = "15:00", lend_ok: bool = True,
             policy_time: str = "14:13", clock_scale: int = 20, booking: Any = "default",
             next_booking: Any = None, epoch: Any = "now", restore: Any = None,
             **policy: Any) -> Dict[str, Any]:
        pol = dict(HERO_POLICY)
        pol.update(policy)
        if booking == "default":
            booking = {"id": self.booking_id, "start": start, "end": end, "lend_ok": lend_ok}
        kw: Dict[str, Any] = {"booking": booking, "policy": pol, "policy_time": policy_time,
                              "clock_scale": clock_scale}
        if next_booking is not None:
            kw["next_booking"] = next_booking
        if epoch == "now":
            kw["epoch_s"] = int(self.epoch())
        elif epoch is not None:
            kw["epoch_s"] = epoch
        if restore is not None:
            kw["restore"] = restore
        return self.cmd("sync_policy", "director", **kw)

    def time_sync(self) -> Dict[str, Any]:
        return self.cmd("time_sync", "director", expect_rev=None, epoch_s=int(self.epoch()))

    # ------------------------------------------------------------ scenes
    def empty_room(self, ms: int = 3600) -> None:
        self.cam.set_presence("none")
        self.run(ms)

    def to_offered(self, **sync_kw: Any) -> None:
        """Bound + baseline on a clean desk + synced hero booking -> OFFERED (after vacancy_s)."""
        self.bind()
        self.cam.desk_clear()
        self.empty_room()
        assert self.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]
        assert self.sync(**sync_kw)["ok"]
        self.run_until(lambda: self.state == "OFFERED", 10000)

    def to_lent(self, session: str = "s-mira", **kw: Any) -> Dict[str, Any]:
        self.to_offered()
        ack = self.cmd("borrow", "borrower", session=session, **kw)
        assert ack["ok"], ack
        assert self.state == "LENT"
        return ack

    def person(self, ms: int = 1000) -> None:
        self.cam.set_presence("person")
        self.run(ms)
        assert self.b.presence() == "person", self.snap()

    def to_desk_check(self, zone: str = "window", session: str = "s-mira") -> None:
        """Hero climax: borrower works, leaves an item in `zone`, owner arrives, borrower leaves."""
        self.to_lent(session)
        self.person()
        self.cam.desk_change(zone)
        self.run(600)
        assert self.cmd("owner_arrived", "owner")["ok"]
        assert self.cmd("borrower_left", "borrower", session=session)["ok"]
        self.cam.set_presence("none")
        self.run(3600)
        assert self.state == "DESK_CHECK", self.snap()

    def to_claimed(self, policy_time: str = "14:05", **sync_kw: Any) -> None:
        """Bound + baseline + hero booking in its grace period + a valid Sound Key in an empty
        room -> BOOKED_HELD, claimed by the Sound Key (red)."""
        self.bind()
        self.cam.desk_clear()
        self.empty_room()
        assert self.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]
        assert self.sync(policy_time=policy_time, **sync_kw)["ok"]
        self.run(200)
        self.key(self.chime())
        assert self.b.claimed_by == "sound_key", self.snap()
        assert self.state == "BOOKED_HELD"
