"""Drive the host-built XIAO board role (tests/out/hx_host.exe) like the bridge would.

The harness runs the sketch's portable code (hx_app + hx_vision + hx_audio + hx_card + the copied
ho_core + soundkey/c) with a virtual clock; this wrapper speaks its stdin/stdout protocol.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
ESP = os.path.dirname(HERE)
ROOT = os.path.dirname(ESP)
EXE = os.path.join(HERE, "out", "hx_host.exe")
FRAMES = os.path.join(HERE, "frames")
ROOM = "Z.2.11b"
NONCE = "5ca1ab1e5ca1ab1e5ca1ab1e5ca1ab1e"

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def build() -> None:
    sh = os.path.join(HERE, "build_host.sh")
    r = subprocess.run(["bash", sh], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("host build failed:\n" + r.stdout + r.stderr)


def frame(name: str) -> str:
    return os.path.join(FRAMES, name + ".pgm").replace("\\", "/")


class Board:
    def __init__(self, key_hex: str | None = None):
        self.p = subprocess.Popen([EXE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines: list[str] = []
        self.frames: list[dict[str, Any]] = []
        self.marker = 0
        self.next_id = 2
        self.boot = "unbound"
        self.last_state: dict[str, Any] | None = None
        self.t_ms = 0  # virtual ms since @start
        self.send("@start" + (" " + key_hex if key_hex else ""))

    # ------------------------------------------------------------------ plumbing
    def send(self, *cmds: str) -> list[str]:
        self.marker += 1
        tag = f"@echo m{self.marker}"
        for c in cmds:
            if c.startswith("@run "):
                self.t_ms += int(c.split()[1])
            elif c.startswith("@btn "):
                parts = c.split()
                self.t_ms += int(parts[2]) if len(parts) > 2 else 100
            self.p.stdin.write(c + "\n")
        self.p.stdin.write(tag + "\n")
        self.p.stdin.flush()
        got = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("harness exited; last lines:\n" + "\n".join(self.lines[-20:]))
            line = line.rstrip("\n")
            if line == tag:
                break
            got.append(line)
            self.lines.append(line)
            if line.startswith("{"):
                f = json.loads(line)
                assert len(line.encode()) <= 768, f"frame over 768 bytes: {len(line)}"
                self.frames.append(f)
                if f.get("kind") == "state":
                    self.last_state = f
                    self.boot = f.get("boot", self.boot)
        return got

    def close(self) -> None:
        try:
            self.p.stdin.write("@quit\n")
            self.p.stdin.flush()
        except OSError:
            pass
        self.p.wait(timeout=10)

    # ------------------------------------------------------------------ helpers
    def run(self, ms: int) -> list[str]:
        return self.send(f"@run {ms}")

    def img(self, name: str | None) -> None:
        self.send("@noimg" if name is None else f"@img {frame(name)}")

    def state(self) -> dict[str, Any]:
        self.send('{"v":1,"kind":"cmd","room":"%s","boot":"%s","id":%d,"action":"query_state","role":"director"}'
                  % (ROOM, self.boot, self._id()))
        assert self.last_state is not None
        return self.last_state

    def view(self) -> dict[str, Any]:
        for line in self.send("@view"):
            if line.startswith("@view "):
                return json.loads(line[6:])
        raise AssertionError("no @view")

    def _id(self) -> int:
        i = self.next_id
        self.next_id += 1
        return i

    def bind(self) -> dict[str, Any]:
        out = self.send(json.dumps({"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound",
                                    "nonce": NONCE, "id": 1}))
        return self._ack(out, 1)

    def cmd(self, action: str, role: str, expect_rev: int | None = None, run_ms: int = 60, **params) -> dict[str, Any]:
        rev = self.last_state["rev"] if expect_rev is None and self.last_state else expect_rev
        cid = self._id()
        frame_ = {"v": 1, "kind": "cmd", "room": ROOM, "boot": self.boot, "id": cid, "expect_rev": rev,
                  "action": action, "role": role, **params}
        out = self.send(json.dumps(frame_, separators=(",", ":")), f"@run {run_ms}")
        return self._ack(out, cid)

    def _ack(self, out: list[str], cid: int) -> dict[str, Any]:
        for line in out:
            if line.startswith("{"):
                f = json.loads(line)
                if f.get("kind") == "ack" and f.get("id") == cid:
                    return f
        raise AssertionError(f"no ack for id {cid}: {out[-5:]}")

    def evts(self, type_: str | None = None) -> list[dict[str, Any]]:
        return [f for f in self.frames if f.get("kind") == "evt" and (type_ is None or f.get("type") == type_)]

    def run_until(self, pred, max_ms: int, step: int = 500) -> dict[str, Any]:
        waited = 0
        while waited <= max_ms:
            st = self.last_state or {}
            if pred(st):
                return st
            self.run(step)
            waited += step
        raise AssertionError(f"condition not reached in {max_ms} ms; last state: "
                             f"{(self.last_state or {}).get('state')} {(self.last_state or {}).get('presence')}")


def hero_sync(epoch_s: int, policy_time: str = "14:00", scale: int = 20) -> dict[str, Any]:
    """The backend's hero sync_policy (backend/protocol.py HERO_* values)."""
    return {
        "booking": {"id": 7, "start": "14:00", "end": "15:00", "lend_ok": True},
        "next_booking": {"id": 8, "start": "15:00", "end": "16:00"},
        "policy": {"grace_s": 600, "max_loan_s": 1800, "notice_s": 300, "obs_window_s": 3,
                   "sensor_ttl_ms": 5000, "soon_s": 900, "on_way_s": 600, "early_leave_s": 600},
        "policy_time": policy_time,
        "clock_scale": scale,
        "epoch_s": epoch_s,
    }
