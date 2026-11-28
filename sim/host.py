"""
Minimal host for the simulated board (what bridge/ + backend/ do, reduced to the protocol):
TCP NDJSON client on the board port + JSON-lines client on the control port.

* binds a fresh session (secrets.token_hex(16)) when it sees the board unbound,
* assigns monotonic ids per bound session (starting at 2, see README "Contract questions"),
* fills expect_rev from the newest frame it has seen,
* waits for the ack with the matching id (the board's ack is the only success).

CONTRACTS v1.0.2: a refused intent is never re-sent automatically. `cmd_retry` exists only for
test scripts that deliberately model "the user taps again"; every such re-tap is counted in
`retaps` so a test can assert how many happened.
"""
from __future__ import annotations

import json
import secrets
import socket
import threading
import time
from typing import Any, Callable, Dict, List, Optional

ROOM = "Z.2.11b"
Frame = Dict[str, Any]


class HostLink:
    def __init__(self, host: str = "127.0.0.1", port: int = 7001, ctl_port: int = 7002,
                 on_frame: Optional[Callable[[Frame], None]] = None, connect_timeout: float = 5.0):
        self.sock = socket.create_connection((host, port), timeout=connect_timeout)
        self.sock.settimeout(None)
        self.ctl = socket.create_connection((host, ctl_port), timeout=connect_timeout)
        self._ctl_file = self.ctl.makefile("rwb")
        self.on_frame = on_frame
        self.frames: List[Frame] = []
        self.diags: List[str] = []
        self.cv = threading.Condition()
        self.boot: Optional[str] = None       # the session we bound (or adopted)
        self.rev: Optional[int] = None        # newest rev seen (for the boot in _rev_boot)
        self._rev_boot: Optional[str] = None
        self.last_state: Optional[Frame] = None
        self.next_id = 2
        self.retaps: List[str] = []           # explicit "user taps again" re-requests (cmd_retry)
        self._closed = False
        self._reader = threading.Thread(target=self._read_loop, name="host-reader", daemon=True)
        self._reader.start()

    # ---------------------------------------------------------------- receive
    def _read_loop(self) -> None:
        f = self.sock.makefile("rb")
        try:
            for raw in f:
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                if line.startswith("#"):
                    with self.cv:
                        self.diags.append(line)
                    continue
                if not line.startswith("{"):
                    continue
                try:
                    frame = json.loads(line)
                except ValueError:
                    continue
                with self.cv:
                    frame["_rx"] = time.monotonic()
                    frame["_i"] = len(self.frames)
                    self.frames.append(frame)
                    fboot, frev = frame.get("boot"), frame.get("rev")
                    if isinstance(frev, int):
                        # rev is monotonic within one boot; a replayed (cached) ack carries the
                        # rev of the original, so never let it move our view backwards.
                        if fboot != self._rev_boot:
                            self._rev_boot, self.rev = fboot, frev
                        elif self.rev is None or frev > self.rev:
                            self.rev = frev
                    if frame.get("kind") == "state":
                        self.last_state = frame
                    self.cv.notify_all()
                if self.on_frame:
                    self.on_frame(frame)
        except (OSError, ValueError):
            pass
        finally:
            with self.cv:
                self._closed = True
                self.cv.notify_all()

    def mark(self) -> int:
        with self.cv:
            return len(self.frames)

    def wait(self, pred: Callable[[Frame], bool], timeout: float = 10.0, since: int = 0) -> Frame:
        deadline = time.monotonic() + timeout
        with self.cv:
            i = since
            while True:
                while i < len(self.frames):
                    if pred(self.frames[i]):
                        return self.frames[i]
                    i += 1
                left = deadline - time.monotonic()
                if left <= 0 or self._closed:
                    raise TimeoutError("condition not met within %.1fs" % timeout)
                self.cv.wait(left)

    def wait_state(self, state: str, timeout: float = 10.0, since: Optional[int] = None,
                   extra: Optional[Callable[[Frame], bool]] = None) -> Frame:
        start = self.mark() - 1 if since is None else since
        return self.wait(lambda f: f.get("kind") == "state" and f.get("state") == state
                         and (extra is None or extra(f)), timeout, max(0, start))

    def wait_evt(self, etype: str, timeout: float = 10.0, since: int = 0,
                 extra: Optional[Callable[[Frame], bool]] = None) -> Frame:
        return self.wait(lambda f: f.get("kind") == "evt" and f.get("type") == etype
                         and (extra is None or extra(f)), timeout, since)

    def events(self, etype: Optional[str] = None, since: int = 0) -> List[Frame]:
        with self.cv:
            return [f for f in self.frames[since:] if f.get("kind") == "evt"
                    and (etype is None or f.get("type") == etype)]

    # ---------------------------------------------------------------- send
    def send_raw(self, obj: Any) -> None:
        data = obj if isinstance(obj, (bytes, str)) else json.dumps(obj, separators=(",", ":"))
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.sock.sendall(data.rstrip(b"\n") + b"\n")

    def bind(self, timeout: float = 5.0) -> str:
        """Bridge behaviour (§4a): on an unbound board, send bind_session ONCE with a fresh nonce."""
        self.wait(lambda f: f.get("boot") == "unbound", timeout,
                  since=max(0, self.mark() - 1))
        nonce = secrets.token_hex(16)
        m = self.mark()
        self.send_raw({"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound",
                       "nonce": nonce, "id": 1})
        ack = self.wait(lambda f: f.get("kind") == "ack" and f.get("id") == 1, timeout, m)
        if not ack.get("ok"):
            raise RuntimeError(f"bind refused: {ack}")
        self.boot = nonce
        self.next_id = 2
        self.wait(lambda f: f.get("kind") == "state" and f.get("boot") == nonce, timeout, m)
        return nonce

    def attach(self, timeout: float = 5.0) -> str:
        """Bridge behaviour on connect: an unbound board gets bound; an already-bound board's
        boot is adopted from its heartbeat (never rebound, CONTRACTS 4a)."""
        f = self.wait(lambda f: f.get("kind") in ("state", "evt") and "boot" in f, timeout, 0)
        if f.get("boot") == "unbound":
            return self.bind(timeout)
        self.boot = f["boot"]
        # we do not know the ids an earlier host used in this session: start well above them
        self.next_id = max(self.next_id, int(time.time()) % 1_000_000_000)
        return self.boot

    def build_cmd(self, action: str, role: str, expect_rev: Optional[int] = None,
                  id: Optional[int] = None, boot: Optional[str] = None, **params: Any) -> Frame:
        if id is None:
            id = self.next_id
            self.next_id += 1
        frame: Frame = {"v": 1, "kind": "cmd", "room": ROOM, "boot": boot or self.boot, "id": id,
                        "expect_rev": self.rev if expect_rev is None else expect_rev,
                        "action": action, "role": role}
        frame.update(params)
        return frame

    def cmd(self, action: str, role: str, timeout: float = 5.0, **kw: Any) -> Frame:
        frame = self.build_cmd(action, role, **kw)
        return self.send_cmd(frame, timeout)

    def send_cmd(self, frame: Frame, timeout: float = 5.0) -> Frame:
        m = self.mark()
        self.send_raw(frame)
        return self.wait(lambda f: f.get("kind") == "ack" and f.get("id") == frame["id"], timeout, m)

    def cmd_retry(self, action: str, role: str, attempts: int = 3, **kw: Any) -> Frame:
        """TEST SCRIPTS ONLY: model a user who taps again (a NEW request, new id, fresh rev) after a
        definitive rev_mismatch caused by the board moving on (e.g. an automatic state change).
        Never used by production code (v1.0.2: no automatic re-send). Each re-tap is recorded."""
        ack: Frame = {}
        for _ in range(attempts):
            ack = self.cmd(action, role, **kw)
            if ack.get("reason") != "rev_mismatch":
                return ack
            self.retaps.append(action)
            time.sleep(0.15)
        return ack

    # ---------------------------------------------------------------- control port
    def control(self, obj: Dict[str, Any]) -> Dict[str, Any]:
        self._ctl_file.write((json.dumps(obj) + "\n").encode("utf-8"))
        self._ctl_file.flush()
        line = self._ctl_file.readline()
        if not line:
            raise ConnectionError("control port closed")
        return json.loads(line)

    def close(self) -> None:
        for s in (self.sock, self.ctl):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass
