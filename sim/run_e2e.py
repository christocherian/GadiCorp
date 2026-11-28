"""
HANDOVER end-to-end check: the REAL host stack against the board simulator (CONTRACTS v1.2).

    sim.server  (127.0.0.1:7001 board NDJSON = COM4 stand-in, 127.0.0.1:7002 room/hardware control)
      <-TCP->  bridge/serial_bridge.py --tcp  (owns bind_session, CONTRACTS 4a/6)
      <-WS-->  backend (uvicorn backend.app:app on 127.0.0.1:8000, CONTRACTS 6/7/11/12; serves web/ at "/")
      <-HTTP+SSE->  this script (acting as web/ phones + the director + the demo inbox, and as the room via 7002)

It starts the three processes, drives the v1.2 demo through the backend API (never talking to the
board port itself) and checks every result against what the board actually sent (acks/evts/states
over SSE + the backend's request records):
  the v1.0 hero (offer, BTN1 hold, borrow, refusals), the Sound Key check-in (the owner's chime.wav
  played into the sim's mic -> key_ok -> RETURN_NOTICE + key_handback; the same chime -> replay;
  the director's expired.wav -> expired; 5 bad -> cooldown), the umbrella desk check, the no-show
  and left-early emails with their magic links (GET = confirm page only, POST = act), the R10 green
  guard, the colour field per phase, a board reset mid-loan with the v1.2 auto-restore (lease, hold,
  claimed, notice, last_key_window -> the old chime is a replay), a bridge-only restart, a backend
  restart, a notice end -> HANDOVER_CHECK, R14 sync stale (no new offers), the web app at "/" and
  the judge diagnostics endpoint.

Run (PowerShell, from C:\\Users\\chris\\Desktop\\hackathon; deps: backend\\requirements.txt and
bridge\\requirements.txt installed in .venv):
    .venv\\Scripts\\python -m sim.run_e2e
    .venv\\Scripts\\python sim\\run_e2e.py --sim-port 7101 --ctl-port 7102 --api-port 8765 --trace py.json
    .venv\\Scripts\\python -m sim.run_e2e --compare py.json c.json      (C core <-> Python parity of two traces)
Exit code 0 = every step PASS. Logs (sim/backend/bridge stdout, bridge logs, SSE capture, event DB,
the chime WAVs) go to %TEMP%\\handover_e2e\\<timestamp> unless --log-dir is given.

Honesty: everything here is source=simulator. It proves the host stack + protocol, not the board.
The Sound Key room key is a fresh random key per run, given to the sim and the backend via env
(SOUNDKEY_ROOM_KEY_HEX); it is never printed or written to a file.

CONTRACTS v1.2 / v1.0.2: every intent is sent exactly once. A refusal (including rev_mismatch) is
reported and fails the check; nothing is ever re-sent automatically under a new id.
Test-only sim control used here: {"advance_real_ms":N} (the board's monotonic clock skips N ms) for
the R14 "> 5 real min without sync" step, so the run does not wait 5 minutes.
"""
from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parent.parent
ROOM = "Z.2.11b"
HEX32 = re.compile(r"^[0-9a-f]{32}$")
HERO_BOOKING = {"id": 7, "start": "14:00", "end": "15:00", "lend_ok": True}
NOTICE_S = 300            # CONTRACTS 5 / backend hero policy
SOON_S = 900              # §11.1 soon_s (hero policy)
OPEN = ("pending", "checking")
TIME_SYNC_S = 30          # backend env TIME_SYNC_S for this run (default 60): the periodic time_sync is exercised
COLOURS = ("green", "yellow", "red", "purple", "grey", "amber", "coral")


def same_booking(b: Any) -> bool:
    """The hero booking (v1.2: booking id 7 is part of it)."""
    return isinstance(b, dict) and all(b.get(k) == v for k, v in HERO_BOOKING.items())


def hhmm_min(t: Any) -> Optional[int]:
    if not isinstance(t, str) or not re.match(r"^\d{2}:\d{2}", t):
        return None
    return int(t[:2]) * 60 + int(t[3:5])


def min_hhmm(m: int) -> str:
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def expected_colour(f: Dict[str, Any], soon_s: int = SOON_S) -> Optional[str]:
    """Independent §11.2 derivation from the frame's own fields (POLICY_SPEC §9). None = not judged
    (a FREE/ECO frame within a minute of the soon_s boundary: policy_time has minute resolution)."""
    s = f.get("state")
    if s == "DESK_CHECK":
        return "coral"
    if s == "CHECKING":
        return "grey"
    if s == "HANDOVER_CHECK":
        return "amber"
    if s == "OFFERED":
        return "purple"
    if s in ("IN_USE", "LENT", "RETURN_NOTICE"):
        return "red"
    if s in ("BOOKED_HELD", "OWNER_READY"):
        occupied = f.get("claimed") is True or f.get("presence") == "person" or f.get("local_hold") is True
        return "red" if occupied else "yellow"
    if s in ("FREE", "ECO"):
        now = hhmm_min(f.get("policy_time"))
        for b in (f.get("booking"), f.get("next_booking")):
            st = hhmm_min(b.get("start")) if isinstance(b, dict) else None
            if st is None or now is None:
                continue
            gap = (st - now) * 60
            if abs(gap - soon_s) < 60 or -60 < gap < 60:
                return None
            if 0 <= gap <= soon_s:
                return "yellow"
        return "green"
    return None


class StepFailed(AssertionError):
    pass


def port_in_use(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


# =============================================================================== processes
class Procs:
    def __init__(self, logdir: Path):
        self.logdir = logdir
        self.procs: Dict[str, subprocess.Popen] = {}
        self.files: Dict[str, Any] = {}

    def start(self, name: str, args: List[str], env: Optional[Dict[str, str]] = None,
              log_name: Optional[str] = None) -> subprocess.Popen:
        out = open(self.logdir / f"{log_name or name}.out.txt", "ab")
        full_env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}
        p = subprocess.Popen(args, cwd=str(REPO), stdout=out, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, env=full_env)
        self.procs[name], self.files[name] = p, out
        return p

    def stop(self, name: str) -> Optional[int]:
        p = self.procs.pop(name, None)
        f = self.files.pop(name, None)
        code = None
        if p is not None:
            if p.poll() is None:
                if os.name == "nt":   # the venv python.exe is a launcher: kill the whole tree
                    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    p.terminate()
            try:
                code = p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
                code = p.wait(5)
        if f is not None:
            f.close()
        return code

    def stop_all(self) -> None:
        for name in ("bridge", "backend", "sim"):
            self.stop(name)
        for name in list(self.procs):
            self.stop(name)

    def alive(self, name: str) -> bool:
        p = self.procs.get(name)
        return p is not None and p.poll() is None


# =============================================================================== HTTP + SSE
class Api:
    def __init__(self, port: int):
        self.base = f"http://127.0.0.1:{port}"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never proxy loopback

    def raw(self, method: str, path: str, body: Any = None, timeout: float = 8.0,
            headers: Optional[Dict[str, str]] = None) -> Tuple[int, Dict[str, str], bytes]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        hdrs = dict(headers or {})
        if data is not None:
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=hdrs)
        try:
            with self.opener.open(req, timeout=timeout) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
        except urllib.error.HTTPError as e:
            return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()

    def call(self, method: str, path: str, body: Any = None, timeout: float = 8.0,
             headers: Optional[Dict[str, str]] = None) -> Tuple[int, Any]:
        status, _h, raw = self.raw(method, path, body, timeout, headers)
        if not raw:
            return status, None
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw.decode("utf-8", "replace")

    def get(self, path: str, headers: Optional[Dict[str, str]] = None) -> Any:
        status, data = self.call("GET", path, headers=headers)
        if status != 200:
            raise StepFailed(f"GET {path} -> HTTP {status} {data}")
        return data


class Sse(threading.Thread):
    """Listens to GET /api/events like the PWA's EventSource; reconnects after a backend restart."""

    def __init__(self, port: int, capture: Path):
        super().__init__(name="sse", daemon=True)
        self.port = port
        self.events: List[Dict[str, Any]] = []
        self.lock = threading.Lock()
        self.halt = threading.Event()
        self.connects = 0
        self._conn: Optional[http.client.HTTPConnection] = None
        self._capture = open(capture, "a", encoding="utf-8")

    def run(self) -> None:
        while not self.halt.is_set():
            try:
                self._conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=40)
                self._conn.request("GET", "/api/events", headers={"Accept": "text/event-stream"})
                resp = self._conn.getresponse()
                if resp.status != 200:
                    raise ConnectionError(f"SSE HTTP {resp.status}")
                self.connects += 1
                ev: Dict[str, Any] = {"event": "message", "id": None, "data": []}
                while not self.halt.is_set():
                    raw = resp.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", "replace").rstrip("\r\n")
                    if line == "":
                        if ev["data"]:
                            self._add(ev)
                        ev = {"event": "message", "id": None, "data": []}
                        continue
                    if line.startswith(":"):
                        continue
                    field, _, value = line.partition(":")
                    value = value[1:] if value.startswith(" ") else value
                    if field == "event":
                        ev["event"] = value
                    elif field == "data":
                        ev["data"].append(value)
                    elif field == "id":
                        ev["id"] = value
            except Exception:
                pass
            finally:
                try:
                    if self._conn is not None:
                        self._conn.close()
                except Exception:
                    pass
            if not self.halt.is_set():
                time.sleep(0.3)

    def _add(self, ev: Dict[str, Any]) -> None:
        try:
            data = json.loads("\n".join(ev["data"]))
        except ValueError:
            data = {"_raw": "\n".join(ev["data"])}
        item = {"i": None, "t": time.monotonic(), "event": ev["event"], "id": ev["id"], "data": data}
        with self.lock:
            item["i"] = len(self.events)
            self.events.append(item)
        self._capture.write(json.dumps({"event": item["event"], "id": item["id"], "data": data}) + "\n")
        self._capture.flush()

    def mark(self) -> int:
        with self.lock:
            return len(self.events)

    def find(self, pred: Callable[[Dict[str, Any]], bool], since: int = 0) -> List[Dict[str, Any]]:
        with self.lock:
            items = self.events[since:]
        out = []
        for e in items:
            try:
                if pred(e):
                    out.append(e)
            except (KeyError, TypeError, AttributeError):
                pass
        return out

    def wait(self, pred: Callable[[Dict[str, Any]], bool], timeout: float, since: int = 0,
             what: str = "SSE event") -> Dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            hits = self.find(pred, since)
            if hits:
                return hits[0]
            time.sleep(0.05)
        raise StepFailed(f"timeout ({timeout:.0f} s) waiting for {what}")

    def stop(self) -> None:
        self.halt.set()
        try:
            if self._conn is not None and self._conn.sock is not None:
                self._conn.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.join(3)
        self._capture.close()


def is_evt(etype: str, **match: Any) -> Callable[[Dict[str, Any]], bool]:
    return lambda e: (e["event"] == "evt" and e["data"].get("type") == etype
                      and all(e["data"].get(k) == v for k, v in match.items()))


def is_state(state: str, boot: Optional[str] = None) -> Callable[[Dict[str, Any]], bool]:
    return lambda e: (e["event"] == "state" and e["data"].get("state") == state
                      and (boot is None or e["data"].get("boot") == boot))


def evt_sig(d: Dict[str, Any]) -> str:
    """A run-independent signature of a board evt (for the C <-> Python parity trace)."""
    t = d.get("type")
    extra = [f"{k}={d[k]}" for k in ("reason", "by", "zone", "clip", "notice_for", "cause", "evidence",
                                     "outcome", "lease_id", "claimed", "hold", "booking")
             if k in d and not isinstance(d[k], (dict, list))]
    return t + ("{" + ",".join(extra) + "}" if extra else "")


# =============================================================================== the run
class E2E:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.sim_port, self.ctl_port, self.api_port = args.sim_port, args.ctl_port, args.api_port
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.logdir = Path(args.log_dir) if args.log_dir else Path(tempfile.gettempdir()) / "handover_e2e" / stamp
        self.logdir.mkdir(parents=True, exist_ok=True)
        self.py = sys.executable
        self.procs = Procs(self.logdir)
        self.api = Api(self.api_port)
        self.sse: Optional[Sse] = None
        self.bridge_token = "e2e-bridge-" + secrets.token_hex(12)
        self.role_tokens = {r: f"e2e-{r}-" + secrets.token_hex(10) for r in ("borrower", "owner", "staff", "director")}
        self.room_key_hex = secrets.token_hex(32)          # this run only; never printed or written
        self.tokens: Dict[str, str] = {}
        self.bridge_runs = 0
        self.boot: Optional[str] = None
        self.my_requests: List[int] = []
        self.failed_ok: set = set()                        # requests expected to end failed:board_reset
        self.rev_mismatches = 0
        self.results: List[Tuple[str, str, int, float, str]] = []   # (name, PASS/FAIL/SKIP, checks, secs, err)
        self._checks = 0
        self.aborted = False
        self.ports_were_free = False
        self.t0 = time.monotonic()
        self.cur_step = ""
        self.trace: Dict[str, Any] = {"core": "python", "requests": [], "steps": []}
        self.colour_phases: List[Tuple[str, str, str]] = []      # (step, state, colour) asserted per phase
        self.chimes: Dict[str, Tuple[Path, Dict[str, str]]] = {}

    # ------------------------------------------------------------------ reporting
    def out(self, text: str) -> None:
        print(text, flush=True)

    def check(self, cond: Any, label: str) -> None:
        self._checks += 1
        self.out(f"    {'ok  ' if cond else 'FAIL'} {label}")
        if not cond:
            raise StepFailed(label)

    def note(self, text: str) -> None:
        self.out(f"    ..   {text}")

    def step(self, name: str, fn: Callable[[], None], always: bool = False) -> None:
        if self.aborted and not always:
            self.results.append((name, "SKIP", 0, 0.0, "an earlier step failed"))
            self.out(f"\n-- {name}: SKIP (an earlier step failed)")
            return
        self.out(f"\n== {name}")
        self._checks = 0
        self.cur_step = name.split(" ", 1)[0]
        mark = self.sse.mark() if self.sse is not None else 0
        t = time.monotonic()
        err = ""
        try:
            fn()
            verdict = "PASS"
        except StepFailed as e:
            verdict, err = "FAIL", str(e)
        except Exception as e:                       # a crash in a step is a FAIL, never a PASS
            verdict, err = "FAIL", f"{type(e).__name__}: {e}"
        dt = time.monotonic() - t
        self.results.append((name, verdict, self._checks, dt, err))
        self.out(f"{verdict} {name}  ({self._checks} checks, {dt:.1f} s){'  -> ' + err if err else ''}")
        self._trace_step(name, verdict, mark)
        if verdict == "FAIL":
            self.aborted = True

    def _trace_step(self, name: str, verdict: str, mark: int) -> None:
        snap: Optional[Dict[str, Any]] = None
        if self.procs.alive("backend") and self.boot:
            try:
                s = self.state()
                snap = {"state": s.get("state"), "color": s.get("color"), "claimed": s.get("claimed"),
                        "presence": s.get("presence"), "local_hold": s.get("local_hold"),
                        "lease": (s["lease"]["id"], s["lease"]["session"]) if s.get("lease") else None,
                        "booking_id": (s.get("booking") or {}).get("id"),
                        "desk": s.get("desk"), "key_last": (s.get("key") or {}).get("last"),
                        "sync_stale": s.get("sync_stale")}
            except Exception:
                snap = None
        evts: List[str] = []
        if self.sse is not None:
            for e in self.sse.find(lambda e: e["event"] == "evt", mark):
                sig = evt_sig(e["data"])
                if sig not in evts:
                    evts.append(sig)
        self.trace["steps"].append({"step": self.cur_step, "name": name, "verdict": verdict,
                                    "end": snap, "evts": evts})

    def _trace_req(self, r: Dict[str, Any], label: str = "") -> None:
        self.trace["requests"].append({"step": self.cur_step, "action": r.get("action"), "label": label,
                                       "status": r.get("status"), "reason": r.get("reason")})

    # ------------------------------------------------------------------ helpers
    def wait(self, pred: Callable[[], Any], timeout: float, what: str, poll: float = 0.1) -> Any:
        deadline = time.monotonic() + timeout
        last: Any = None
        while time.monotonic() < deadline:
            try:
                v = pred()
                if v:
                    return v
            except StepFailed:
                raise
            except Exception as e:                 # a server still starting up
                last = e
            time.sleep(poll)
        raise StepFailed(f"timeout ({timeout:.0f} s) waiting for {what}" + (f" (last error {last!r})" if last else ""))

    def ctl(self, obj: Dict[str, Any]) -> Dict[str, Any]:
        with socket.create_connection(("127.0.0.1", self.ctl_port), timeout=5) as s:
            s.sendall((json.dumps(obj) + "\n").encode("utf-8"))
            s.settimeout(10)
            line = s.makefile("rb").readline()
        reply = json.loads(line or b"null")
        if not isinstance(reply, dict) or not reply.get("ok"):
            raise StepFailed(f"control {obj} -> {reply}")
        return reply

    def auth(self, role: str) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens[role]}"}

    def link(self) -> Dict[str, Any]:
        return self.api.get("/api/health")["link"]

    def room(self) -> Dict[str, Any]:
        return self.api.get(f"/api/rooms/{ROOM}")

    def state(self) -> Dict[str, Any]:
        return self.room()["state"] or {}

    def diag(self) -> Dict[str, Any]:
        return self.api.get(f"/api/rooms/{ROOM}/diagnostics")

    def req(self, rid: int) -> Dict[str, Any]:
        return self.api.get(f"/api/requests/{rid}")

    def all_requests(self) -> List[Dict[str, Any]]:
        return self.api.get("/api/requests?limit=500")

    def wait_state(self, name: str, timeout: float, extra: Optional[Callable[[Dict[str, Any]], bool]] = None,
                   what: str = "") -> Dict[str, Any]:
        def ok() -> Any:
            s = self.state()
            if s.get("state") == name and s.get("boot") == self.boot and (extra is None or extra(s)):
                return s
            return None
        return self.wait(ok, timeout, f"backend room state {name} {what}".strip())

    def colour(self, s: Dict[str, Any], want: str, why: str = "") -> None:
        self.colour_phases.append((self.cur_step, s.get("state"), s.get("color")))
        self.check(s.get("color") == want,
                   f"colour {s.get('state')} -> {s.get('color')} (expected {want}{', ' + why if why else ''})")

    def settle(self, rid: int, timeout: float = 8.0) -> Dict[str, Any]:
        return self.wait(lambda: (r := self.req(rid))["status"] != "pending" and r, timeout,
                         f"request {rid} to leave pending")

    def post_action(self, action: str, params: Optional[Dict[str, Any]], role: str) -> Tuple[int, Any]:
        return self.api.call("POST", f"/api/rooms/{ROOM}/actions",
                             {"action": action, "params": params or {}, "token": self.tokens[role]})

    def _settled_with_rev_retry(self, send: Callable[[], Tuple[int, Any]], what: str) -> Dict[str, Any]:
        """Send ONE request and wait for the board's verdict. v1.0.2: a refused intent (also
        rev_mismatch) is never re-sent automatically; it is reported and the caller's check fails."""
        status, body = send()
        if status != 202:
            raise StepFailed(f"{what}: HTTP {status} {body}")
        self.my_requests.append(body["request_id"])
        r = self.settle(body["request_id"])
        self._trace_req(r, what)
        if r["status"] == "refused" and r["reason"] == "rev_mismatch":
            self.rev_mismatches += 1
            self.note(f"{what}: rev_mismatch (the board moved on) -> NOT re-sent (v1.0.2)")
        return r

    def act(self, action: str, params: Optional[Dict[str, Any]], role: str,
            expect: str = "acked", reason: Optional[str] = None, label: str = "") -> Dict[str, Any]:
        r = self._settled_with_rev_retry(lambda: self.post_action(action, params, role), f"{action} as {role}")
        lease = f", lease {r['ack']['lease_id']}" if r.get("ack") and r["ack"].get("lease_id") else ""
        self.check(r["status"] == expect and (reason is None or r["reason"] == reason),
                   f"{label or action} as {role} -> board {r['status']}:{r['reason']} "
                   f"(cmd_id {r['cmd_id']}, expect_rev {r['expect_rev']}{lease})")
        return r

    def demo(self, path: str, body: Dict[str, Any], label: str) -> Dict[str, Any]:
        r = self._settled_with_rev_retry(
            lambda: self.api.call("POST", path, {**body, "token": self.tokens["director"]}), label)
        self.check(r["status"] == "acked", f"{label} -> board {r['status']}:{r['reason']} "
                                           f"(cmd_id {r['cmd_id']}, expect_rev {r['expect_rev']})")
        return r

    def set_clock(self, policy_time: str, scale: int, label: str = "") -> Dict[str, Any]:
        return self.demo("/api/demo/clock", {"policy_time": policy_time, "clock_scale": scale},
                         label or f"POST /api/demo/clock {policy_time} x{scale}")

    def hero(self, policy_time: str = "14:00", scale: int = 20, reset: bool = False) -> Dict[str, Any]:
        body: Dict[str, Any] = {"name": "hero", "policy_time": policy_time, "clock_scale": scale}
        if reset:
            body["reset"] = True
        return self.demo("/api/demo/scenario", body,
                         f"POST /api/demo/scenario hero {policy_time} x{scale}" + (" reset" if reset else ""))

    def inject_key(self, variant: str) -> Dict[str, Any]:
        """Director inject_key: exactly a decoded chime (the result is the evt, the ack is 'accepted')."""
        def send() -> Tuple[int, Any]:
            return self.api.call("POST", "/api/demo/inject_key", {"variant": variant, "token": self.tokens["director"]})
        r = self._settled_with_rev_retry(send, f"inject_key {variant}")
        self.check(r["status"] == "acked", f"inject_key {variant} ({r['params'].get('code32')}) -> board "
                                           f"{r['status']}:{r['reason']}")
        return r

    def bind_tx(self, subdir: Optional[str] = None) -> int:
        """bind_session lines the bridge(s) actually wrote to the board (TX in the bridge logs)."""
        n = 0
        dirs = [self.logdir / subdir] if subdir else sorted(self.logdir.glob("bridge-logs-*"))
        for d in dirs:
            for f in d.glob("*.log"):
                for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                    if " TX " in line and '"action":"bind_session"' in line:
                        n += 1
        return n

    def probe_for(self, boot: str, above: int = 0) -> Optional[Dict[str, Any]]:
        for r in reversed(self.all_requests()):            # oldest first
            if (r["origin"] == "bridge:bound" and r["boot"] == boot and r["cmd_id"] > above
                    and r["status"] != "pending"):
                return r
        return None

    def ids_contiguous(self, boot: str) -> Tuple[bool, List[int]]:
        ids = sorted(r["cmd_id"] for r in self.all_requests() if r["boot"] == boot and r["cmd_id"] is not None)
        return ids == list(range(2, 2 + len(ids))), ids

    # --- Sound Key / audio
    def fetch_wav(self, path: str, role: str, name: str) -> Tuple[Path, Dict[str, str]]:
        st, hdrs, data = self.api.raw("GET", path, headers=self.auth(role))
        if st != 200:
            raise StepFailed(f"GET {path} as {role} -> HTTP {st} {data[:200]!r}")
        f = self.logdir / name
        f.write_bytes(data)
        self.chimes[name] = (f, hdrs)
        return f, hdrs

    def wait_unmuted(self) -> None:
        """The board's decoder is muted while its own clip plays + 300 ms (§11.4): wait 1.6 s after
        the last audio evt before the next chime, as a person at the door would."""
        last = self.sse.find(lambda e: e["event"] == "evt" and e["data"].get("type") == "audio")
        if last:
            dt = time.monotonic() - last[-1]["t"]
            if dt < 1.6:
                time.sleep(1.6 - dt)

    def play(self, wav: Path, label: str) -> Dict[str, Any]:
        self.wait_unmuted()
        rep = self.ctl({"audio_wav": str(wav)})
        self.check(rep.get("muted") is False and len(rep.get("decoded") or []) == 1,
                   f"{label}: the sim's mic 1 decoded {rep.get('decoded')} from the 2.44 s playback "
                   f"(muted={rep.get('muted')}, garbled={rep.get('garbled')})")
        return rep

    # --- email / magic links
    def inbox(self) -> List[Dict[str, Any]]:
        return self.api.get("/api/demo/inbox", headers=self.auth("owner"))["emails"]

    def email(self, etype: str, booking: int = 7) -> Dict[str, Any]:
        mails = [m for m in self.inbox() if m["type"] == etype and m["booking_id"] == booking]
        if not mails:
            raise StepFailed(f"no {etype} email for booking {booking} in the demo inbox")
        return mails[0]

    def link_of(self, mail: Dict[str, Any], action: str) -> Dict[str, Any]:
        for lk in mail["links"]:
            if lk["action"] == action:
                return lk
        raise StepFailed(f"email {mail['id']} has no {action} link: {[l['action'] for l in mail['links']]}")

    def magic_get(self, lk: Dict[str, Any]) -> Tuple[int, str]:
        st, _h, body = self.api.raw("GET", lk["path"])
        return st, body.decode("utf-8", "replace")

    def req_hi(self) -> int:
        return max((r["request_id"] for r in self.all_requests()), default=0)

    def magic_post(self, lk: Dict[str, Any], mail: Dict[str, Any]) -> Tuple[int, str, Optional[Dict[str, Any]]]:
        hi = self.req_hi()
        st, _h, body = self.api.raw("POST", lk["path"], timeout=10)
        rq = [r for r in self.all_requests() if r["request_id"] > hi
              and str(r["origin"]).startswith(f"magic:{mail['id']}:{lk['action']}")]
        r = None
        if rq:
            r = self.wait(lambda: (x := self.req(rq[0]["request_id"]))["status"] not in OPEN and x, 8,
                          "magic-link request verdict")
            self._trace_req(r, f"magic {mail['type']} {lk['action']}")
        return st, body.decode("utf-8", "replace"), r

    def check_get_is_inert(self, lk: Dict[str, Any], mail: Dict[str, Any]) -> None:
        before = self.state()
        hi = self.req_hi()
        st, html = self.magic_get(lk)
        time.sleep(0.6)
        after = self.state()
        newer = [r for r in self.all_requests() if r["request_id"] > hi and not str(r["origin"]).startswith("periodic:")]
        magic_reqs = [r for r in newer if str(r["origin"]).startswith("magic:")]
        self.check(st == 200 and "<form" in html.lower() and 'method="post"' in html.lower(),
                   f"GET {lk['action']} magic link -> HTTP {st}, a confirmation page with a POST form")
        self.check(not magic_reqs and not newer and after["rev"] == before["rev"]
                   and after["state"] == before["state"],
                   f"GET changed nothing: no request sent, board rev {before['rev']} -> {after['rev']}, "
                   f"state {after['state']} (link previews/scanners cannot act, §12.3)")

    # --- processes
    def sim_env(self) -> Dict[str, str]:
        return {"SOUNDKEY_ROOM_KEY_HEX": self.room_key_hex}

    def start_sim(self) -> None:
        self.procs.start("sim", [self.py, "-m", "sim.server", "--port", str(self.sim_port),
                                 "--ctl-port", str(self.ctl_port), "--no-console", "--echo", "events"],
                         env=self.sim_env())
        self.wait(lambda: self.ctl({"query": "uart"}), 15, "sim control port")

    def start_backend(self) -> None:
        env = {"BRIDGE_TOKEN": self.bridge_token, "EVENT_LOG_PATH": str(self.logdir / "events.db"),
               "SOUNDKEY_ROOM_KEY_HEX": self.room_key_hex, "SOUNDKEY_DEV": "0",
               "TIME_SYNC_S": str(TIME_SYNC_S), "AUTO_RESTORE": "1",
               "SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASS": "", "SMTP_FROM": "",   # demo inbox only
               **{f"{r.upper()}_TOKEN": t for r, t in self.role_tokens.items()}}
        self.procs.start("backend", [self.py, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1",
                                     "--port", str(self.api_port), "--timeout-graceful-shutdown", "2",
                                     "--log-level", "warning", "--no-access-log"], env,
                         log_name=f"backend-{int(time.time())}")
        self.wait(lambda: self.api.call("GET", "/api/health", timeout=2)[0] == 200, 30, "backend /api/health")

    def start_bridge(self) -> str:
        self.bridge_runs += 1
        sub = f"bridge-logs-{self.bridge_runs}"
        (self.logdir / sub).mkdir(exist_ok=True)
        url = f"ws://127.0.0.1:{self.api_port}/ws/bridge?token={self.bridge_token}"
        self.procs.start("bridge", [self.py, "bridge/serial_bridge.py", "--tcp", f"127.0.0.1:{self.sim_port}",
                                    "--backend", url, "--log-dir", str(self.logdir / sub), "--quiet"],
                         log_name=f"bridge-{self.bridge_runs}")
        return sub

    # ================================================================== steps
    def s_ports(self) -> None:
        for p in (self.sim_port, self.ctl_port, self.api_port):
            busy = port_in_use(p)
            self.check(not busy, f"127.0.0.1:{p} " + ("is BUSY (another process listens; not touched)" if busy
                                                       else "is free (nothing else listening)"))
        self.ports_were_free = True

    def s_start(self) -> None:
        self.start_sim()
        self.check(self.procs.alive("sim"), f"sim.server up: board :{self.sim_port}, control :{self.ctl_port} "
                                            f"(Sound Key room key: random per run via env, not printed)")
        self.start_backend()
        self.check(self.procs.alive("backend"), f"backend up on :{self.api_port} (BRIDGE_TOKEN + fixed role tokens "
                                                f"via env, TIME_SYNC_S={TIME_SYNC_S}, SMTP off, --no-access-log)")
        self.sse = Sse(self.api_port, self.logdir / "sse.jsonl")
        self.sse.start()
        self.wait(lambda: self.sse.connects >= 1, 10, "SSE stream connected")
        self.check(True, "SSE client connected to /api/events before the bridge starts")
        self.start_bridge()
        self.check(self.procs.alive("bridge"), "bridge started: --tcp sim -> --backend ws://.../ws/bridge?token=***")

    def s_bind_once(self) -> None:
        sse = self.sse
        lk = self.wait(lambda: (l := self.link())["bound"] and l["seq"] is not None and l, 20, "board bound + first state")
        self.boot = lk["boot"]
        self.check(bool(HEX32.match(self.boot)), f"board bound to a fresh 128-bit nonce boot={self.boot[:8]}... (32 hex)")
        self.check(lk["id_origin"] == "fresh", f"backend saw the session start: id_origin={lk['id_origin']}")
        probe = self.wait(lambda: self.probe_for(self.boot), 10, "backend bound probe")
        self.check(probe["action"] == "query_state" and probe["cmd_id"] == 2 and probe["status"] == "acked",
                   f"backend answered 'bound' with query_state id={probe['cmd_id']} -> {probe['status']} "
                   f"(ordinary ids start at 2)")
        time.sleep(2.5)                       # dwell: heartbeats must never trigger another bind
        self.check(self.bind_tx(f"bridge-logs-{self.bridge_runs}") == 1,
                   f"bridge log: bind_session written to the board exactly once ({self.bind_tx()} TX line)")
        acks1 = sse.find(lambda e: e["event"] == "ack" and e["data"].get("id") == 1)
        self.check(len(acks1) == 1 and acks1[0]["data"]["ok"] is True and acks1[0]["data"]["boot"] == self.boot,
                   f"board acked id 1 (bind_session) exactly once: {len(acks1)} ack(s), reason "
                   f"{acks1[0]['data'].get('reason') if acks1 else None}")
        bound = sse.find(is_evt("bound"))
        self.check(len(bound) == 1 and bound[0]["data"]["boot"] == self.boot, f"board evt 'bound' x{len(bound)}")
        br = [e["data"] for e in sse.find(lambda e: e["event"] == "bridge")]
        self.check(any(b.get("bridge") == "board_unbound" for b in br)
                   and any(b.get("bridge") == "bound" and b.get("boot") == self.boot and not b.get("adopted") for b in br),
                   "SSE bridge: board_unbound -> bound (not adopted)")

    def s_rooms(self) -> None:
        rooms = self.api.get("/api/rooms")
        r0 = rooms[0]
        self.check(r0["room"] == ROOM and r0["fixture"] is False, f"/api/rooms[0] is {r0['room']} (instrumented, fixture=false)")
        lk = r0["link"]
        self.check(lk["bound"] is True and lk["boot"] == self.boot and lk["stale"] is False and lk["bridge_ws"] is True,
                   f"link: bound, boot={str(lk['boot'])[:8]}..., stale={lk['stale']}, state_age_ms={lk['state_age_ms']}")
        st = r0["state"]
        self.check(st["boot"] == self.boot and st["state"] == "CHECKING" and st["source"] == "simulator",
                   f"live state: {st['state']} (not synced yet), source={st['source']}, seq={st['seq']}, rev={st['rev']}")
        self.colour(st, "grey", "CHECKING is never green")
        fx = rooms[1:]
        self.check(len(fx) == 5 and all(f["fixture"] is True for f in fx),
                   f"{len(fx)} fixture rooms, all fixture=true: {', '.join(f['room'] for f in fx)}")
        seq1 = st["seq"]
        time.sleep(1.3)
        seq2 = self.state()["seq"]
        self.check(seq2 > seq1, f"1 Hz heartbeat reaches the backend: seq {seq1} -> {seq2} in 1.3 s")

    def s_web_diag(self) -> None:
        st, h, body = self.api.raw("GET", "/")
        html = body.decode("utf-8", "replace")
        self.check(st == 200 and h.get("content-type", "").startswith("text/html") and "HANDOVER" in html
                   and "app.js" in html, f"GET / -> HTTP {st} {h.get('content-type')}: the web app (index.html, "
                                         f"{len(body)} bytes)")
        self.check(h.get("cache-control") == "no-cache",
                   f"GET / Cache-Control: {h.get('cache-control')} (phones revalidate, never a stale app)")
        srcs = re.findall(r'(?:src|href)="\./([^"]+\.(?:js|css)(?:\?[^"]*)?)"', html)
        self.check(srcs, f"index.html references {srcs}")
        for src in srcs:
            st2, h2, b2 = self.api.raw("GET", "/" + src)
            ctype = h2.get("content-type", "")
            want = "javascript" if src.split("?")[0].endswith(".js") else "css"
            self.check(st2 == 200 and want in ctype and len(b2) > 100, f"GET /{src} -> HTTP {st2} {ctype}")
        st3, body3 = self.api.call("GET", "/api/no_such_endpoint")
        self.check(st3 == 404 and isinstance(body3, dict) and body3.get("error") == "not_found",
                   f"unknown /api path -> HTTP {st3} JSON {body3.get('error') if isinstance(body3, dict) else body3!r} "
                   f"(the static mount never shadows the API)")
        d = self.diag()
        s = self.state()
        want = ("infer_ms", "mask_pct", "sensor_age_ms", "frame_id", "boot", "seq", "rev", "source", "scene",
                "key", "link", "sync", "restore", "metrics")
        self.check(all(k in d for k in want) and d["computed_from"] == "board_frames" and d["fixture"] is False,
                   f"GET /api/rooms/{ROOM}/diagnostics: {', '.join(want)} present, computed_from={d['computed_from']}")
        self.check(d["boot"] == self.boot and d["source"] == "simulator" and isinstance(d["frame_id"], int)
                   and isinstance(d["infer_ms"], int) and abs(d["seq"] - s["seq"]) <= 3,
                   f"diagnostics = the board's own numbers: frame_id {d['frame_id']}, infer_ms {d['infer_ms']}, "
                   f"mask_pct {d['mask_pct']}, sensor_age_ms {d['sensor_age_ms']}, seq {d['seq']}, rev {d['rev']}")
        self.check(d["soundkey"]["configured"] is True and d["soundkey"]["dev_key"] is False,
                   f"Sound Key configured with a room key from env (dev_key={d['soundkey']['dev_key']}, "
                   f"codec {d['soundkey']['codec']})")
        fxd = self.api.get("/api/rooms/Z.3.04a/diagnostics")
        self.check(fxd.get("fixture") is True and fxd.get("computed_from") == "fixture",
                   "a fixture room's diagnostics say fixture (nothing is claimed for it)")

    def s_hero_offer(self) -> None:
        self.tokens = self.api.get("/api/demo/tokens")["tokens"]
        self.check(self.tokens == self.role_tokens, "GET /api/demo/tokens (localhost) returns the 4 fixed role tokens")
        self.ctl({"obs": "none"})
        self.ctl({"desk": "clear"})
        self.note("room: empty, clean desk in front of the webcam (control :7002 obs none, desk clear)")
        m = self.sse.mark()
        self.hero("14:00", 20)
        s = self.wait_state("BOOKED_HELD", 5, lambda s: same_booking(s["booking"]) and s["clock_scale"] == 20)
        self.check(s["policy_time"].startswith("14:0") and s["next_booking"] == {"id": 8, "start": "15:00", "end": "16:00"},
                   f"board: BOOKED_HELD (grace running) booking {s['booking']} next {s['next_booking']} "
                   f"at {s['policy_time']} x{s['clock_scale']}")
        self.colour(s, "yellow", "booked, not claimed, nobody inside")
        self.check(same_booking(self.room()["policy"]["booking"]), "room.policy shows the acked sync_policy (booking id 7)")
        ns = self.sse.wait(is_evt("no_show_suspected"), 8, m, "evt no_show_suspected")["data"]
        self.check(ns.get("booking") in (7, {"id": 7}) or (isinstance(ns.get("booking"), dict) and ns["booking"].get("id") == 7),
                   f"board evt no_show_suspected booking={ns.get('booking')} (unclaimed, no hold, fresh absence in grace)")
        em = self.sse.wait(lambda e: e["event"] == "email" and e["data"].get("type") == "no_show_suspected", 5, m,
                           "SSE email (no_show_suspected)")["data"]
        self.check("links" not in em and "token" not in json.dumps(em).lower(),
                   f"SSE 'email' is a summary only (no link tokens on the unauthenticated stream): {em.get('subject')!r}")
        mail = self.email("no_show_suspected")
        acts = sorted(l["action"] for l in mail["links"])
        self.check(acts == ["owner_on_way", "release"] and mail["delivery"]["smtp"] == "not_configured",
                   f"demo inbox: no-show email #{mail['id']} with links {acts}, smtp={mail['delivery']['smtp']} "
                   f"(no real email sent)")
        st, body = self.api.call("GET", "/api/demo/inbox", headers=self.auth("borrower"))
        self.check(st == 403, f"the demo inbox with a borrower token -> HTTP {st} (owner/director only)")
        self.noshow_mail = mail
        # director confirms the desk is clean -> baseline (needs a complete REAL-time absence window)
        deadline = time.monotonic() + 12
        while True:
            r = self._settled_with_rev_retry(
                lambda: self.post_action("capture_baseline", {"confirmed_clean": True}, "director"), "capture_baseline")
            if r["status"] == "acked" or time.monotonic() > deadline or r["reason"] not in ("not_fresh", "sensor_unknown"):
                break
            self.note(f"capture_baseline -> {r['reason']} (absence window not complete yet); a new explicit request")
            time.sleep(0.5)
        self.check(r["status"] == "acked", f"capture_baseline confirmed_clean as director -> {r['status']}:{r['reason']}")
        self.wait_state("BOOKED_HELD", 3, lambda s: s["desk"]["status"] == "clear")
        m = self.sse.mark()
        self.set_clock("14:13", 20, "POST /api/demo/clock 14:13 x20 (grace over)")
        s = self.wait_state("OFFERED", 15)                 # v1.2 R3: + vacancy_s 120 policy s after grace
        self.check(s["presence"] == "none" and s["local_hold"] is False and s["booking"]["lend_ok"] is True,
                   f"empty -> OFFERED at {s['policy_time']}: presence={s['presence']}, hold={s['local_hold']}, lend_ok")
        self.colour(s, "purple", "unclaimed, lendable")
        self.sse.wait(is_evt("offer_open"), 3, m, "evt offer_open")
        self.check(True, "SSE evt offer_open")

    def s_btn1(self) -> None:
        m = self.sse.mark()
        self.ctl({"hw": "btn1"})
        s = self.wait_state("BOOKED_HELD", 5, lambda s: s["local_hold"] is True)
        self.check(True, f"real BTN1 (control hw btn1) -> {s['state']} local_hold={s['local_hold']} (offer withdrawn)")
        self.colour(s, "red", "someone pressed 'still here'")
        self.sse.wait(is_evt("btn1"), 3, m, "evt btn1")
        self.sse.wait(is_evt("offer_closed"), 3, m, "evt offer_closed")
        self.check(True, "SSE evt btn1 + offer_closed")
        time.sleep(1.5)
        s = self.state()
        self.check(s["state"] == "BOOKED_HELD" and s["local_hold"] is True,
                   "hold persists with presence=none (camera/timers never clear it)")

    def s_checkout(self) -> None:
        self.act("checkout", {}, "director", label="director checkout (clears the unleased button hold)")
        s = self.wait_state("OFFERED", 15, lambda s: s["local_hold"] is False)
        self.check(True, f"-> {s['state']} local_hold={s['local_hold']} (offer restored)")
        self.colour(s, "purple")

    def s_borrow(self) -> None:
        for minutes in (30, 10, 20):
            rep = self.ctl({"hw": "pot", "min": minutes})
            self.check(rep["dial_min"] == minutes, f"real pot (control hw pot) -> dial_min {rep['dial_min']}")
        self.wait_state("OFFERED", 3, lambda s: s["dial_min"] == 20)
        m = self.sse.mark()
        r = self.act("borrow", {"session": "s-mira"}, "borrower", label="borrow s-mira (no duration -> dial 20)")
        self.check(r["ack"].get("lease_id") == "L1", f"board ack carries lease_id {r['ack'].get('lease_id')}")
        lent = self.sse.wait(is_state("LENT", self.boot), 3, m, "first LENT state frame")["data"]
        self.check(lent["lease"]["session"] == "s-mira" and round(lent["lease"]["remaining_s"] / 60) == 20,
                   f"LENT: lease {lent['lease']['id']} {lent['lease']['session']} until {lent['lease']['until']}, "
                   f"remaining_s={lent['lease']['remaining_s']} (20 min, R4: never past the booking end 15:00)")
        self.colour(lent, "red", "lent")
        acks = self.sse.find(lambda e: e["event"] == "ack" and e["data"].get("boot") == self.boot
                             and e["data"].get("id") == r["cmd_id"], m)
        self.check(len(acks) == 1 and acks[0]["data"]["ok"] is True, f"SSE ack id={r['cmd_id']} (boot+id match) x{len(acks)}")
        rq = [e["data"]["status"] for e in self.sse.find(
            lambda e: e["event"] == "request" and e["data"].get("request_id") == r["request_id"], m)]
        self.check(rq[:1] == ["pending"] and rq[-1:] == ["acked"], f"SSE request {r['request_id']}: {' -> '.join(rq)}")
        self.sse.wait(is_evt("lent"), 2, m, "evt lent")
        self.sse.wait(is_evt("audio", clip="lent"), 2, m, "audio lent")
        self.check(True, "SSE evt lent + audio clip 'lent' (speaker)")

    def s_second_borrow(self) -> None:
        m = self.sse.mark()
        self.act("borrow", {"session": "s-jonas"}, "borrower", expect="refused", reason="already_lent",
                 label="second phone: borrow s-jonas")
        self.sse.wait(is_evt("refused", reason="already_lent"), 2, m, "evt refused")
        s = self.state()
        self.check(s["state"] == "LENT" and s["lease"]["id"] == "L1" and s["lease"]["session"] == "s-mira",
                   "still LENT to s-mira under L1 (no second lease); SSE evt refused")
        pol = self.room()["policy"]
        self.act("sync_policy", pol, "director", expect="refused", reason="busy", label="T14 sync_policy during LENT")
        self.act("release", {}, "owner", expect="refused", reason="already_lent", label="R10 release during a loan")

    def s_soundkey_checkin(self) -> None:
        s = self.state()
        self.set_clock(s["policy_time"], 1, f"POST /api/demo/clock {s['policy_time']} x1 (beats 1-2 run in real time)")
        self.ctl({"obs": "person"})
        s = self.wait_state("LENT", 6, lambda s: s["presence"] == "person")
        self.check(True, f"teammate sits down: LENT presence={s['presence']}")
        self.ctl({"desk": "changed", "zone": "window"})
        self.note("umbrella lands on the window desk (control desk changed window)")
        path = f"/api/soundkey/{ROOM}/chime.wav"
        st, _h, _b = self.api.raw("GET", path, headers=self.auth("borrower"))
        self.check(st == 403, f"chime.wav with a borrower token -> HTTP {st} (only the booker's account)")
        st, _h, _b = self.api.raw("GET", path)
        self.check(st == 401, f"chime.wav without a token -> HTTP {st}")
        wav, hdrs = self.fetch_wav(path, "owner", "chime_beat1.wav")
        size = wav.stat().st_size
        secs = (size - 44) / 2 / 16000
        self.check(hdrs.get("content-type") == "audio/wav" and hdrs.get("x-soundkey-booking") == "7"
                   and hdrs.get("x-soundkey-dev-key") == "0" and abs(secs - 2.44) < 0.02,
                   f"owner GET chime.wav -> audio/wav {secs:.2f} s (2 copies + 0.2 s gap), booking "
                   f"{hdrs.get('x-soundkey-booking')}, window {hdrs.get('x-soundkey-window')}, "
                   f"valid until epoch {hdrs.get('x-soundkey-valid-until')}")
        cur = self.api.get(f"/api/soundkey/{ROOM}/current", headers=self.auth("owner"))
        self.check(cur["window"] == int(hdrs["x-soundkey-window"]) and cur["already_used"] is False
                   and cur["ui_hint"] == "valid ~1 min, single use",
                   f"/current: payload {cur['payload_hex']}, valid_for_s {cur['valid_for_s']}, already_used "
                   f"{cur['already_used']}, '{cur['ui_hint']}'")
        m = self.sse.mark()
        rep = self.play(wav, "the booker's phone plays the chime at the door")
        self.check(rep["decoded"][0] == cur["payload_hex"], f"decoded payload {rep['decoded'][0]} == the served code")
        ok = self.sse.wait(is_evt("key_ok"), 4, m, "evt key_ok")["data"]
        self.check(ok.get("source") == "simulator" and ok.get("window") == int(hdrs["x-soundkey-window"]),
                   f"board evt key_ok booking={ok.get('booking')} window={ok.get('window')} source={ok.get('source')} "
                   f"(decode + HMAC verify on the board)")
        cl = self.sse.wait(is_evt("claimed"), 3, m, "evt claimed")["data"]
        self.check(cl.get("by") == "sound_key", f"evt claimed by={cl.get('by')} (booker proof)")
        rnev = self.sse.wait(is_evt("return_notice"), 3, m, "evt return_notice")["data"]
        self.check(rnev.get("notice_for") == "loan" and rnev.get("by") == "sound_key",
                   f"evt return_notice notice_for={rnev.get('notice_for')} by={rnev.get('by')} until={rnev.get('until')}")
        self.sse.wait(is_evt("audio", clip="key_handback"), 3, m, "audio key_handback")
        self.check(True, "SSE audio clip 'key_handback' (the room announces the hand-back, not the booker)")
        rn = self.sse.wait(is_state("RETURN_NOTICE", self.boot), 3, m, "first RETURN_NOTICE frame")["data"]
        self.check(NOTICE_S - 2 <= rn["notice_remaining_s"] <= NOTICE_S and rn["presence"] == "person"
                   and rn["claimed"] is True and rn["key"]["last"] == "ok",
                   f"RETURN_NOTICE with the FULL notice: notice_remaining_s={rn['notice_remaining_s']} while "
                   f"presence={rn['presence']}, claimed={rn['claimed']}, key.last={rn['key']['last']}")
        self.colour(rn, "red", "hand-back running")
        time.sleep(1.2)
        again = self.sse.find(lambda e: e["event"] == "evt" and e["data"].get("type") in ("key_ok", "key_bad"), m)
        self.check(len(again) == 1, f"the identical 2nd copy in the same playback was ignored ({len(again)} key evt)")
        cur = self.api.get(f"/api/soundkey/{ROOM}/current", headers=self.auth("owner"))
        self.check(cur["already_used"] is True or cur["window"] != ok.get("window"),
                   f"/current now says already_used={cur['already_used']} (window {cur['window']})")
        d = self.diag()
        self.check(d["key"]["last"] == "ok" and (d["key_last_evt"] or {}).get("type") == "key_ok",
                   f"diagnostics: key.last={d['key']['last']}, key_last_evt={(d['key_last_evt'] or {}).get('type')} "
                   f"window {(d['key_last_evt'] or {}).get('window')}")

    def s_key_replay_expired(self) -> None:
        wav, hdrs = self.chimes["chime_beat1.wav"]
        rev0 = self.state()["rev"]
        m = self.sse.mark()
        self.play(wav, "the SAME chime played again (a recording)")
        bad = self.sse.wait(is_evt("key_bad"), 4, m, "evt key_bad (replay)")["data"]
        self.check(bad.get("reason") == "replay", f"board evt key_bad reason={bad.get('reason')} (\"already used\")")
        self.sse.wait(is_evt("audio", clip="key_rejected"), 3, m, "audio key_rejected")
        s = self.wait_state("RETURN_NOTICE", 3, lambda s: s["key"]["last"] == "replay")
        self.check(s["lease"]["id"] == "L1" and s["rev"] == rev0 + 1,
                   f"no state change: still RETURN_NOTICE L1, key.last=replay, rev {rev0} -> {s['rev']} (one key result)")
        st, _h, _b = self.api.raw("GET", f"/api/soundkey/{ROOM}/expired.wav", headers=self.auth("owner"))
        self.check(st == 403, f"expired.wav with an owner token -> HTTP {st} (director demo only)")
        ewav, eh = self.fetch_wav(f"/api/soundkey/{ROOM}/expired.wav", "director", "chime_expired.wav")
        self.check(eh.get("x-soundkey-demo") == "expired" and int(eh["x-soundkey-window"]) <= int(hdrs["x-soundkey-window"]) - 2,
                   f"director GET expired.wav: a correctly signed code of window {eh['x-soundkey-window']} "
                   f"(now - 75 s)")
        m = self.sse.mark()
        self.play(ewav, "the director plays a chime from 75 s ago")
        bad = self.sse.wait(is_evt("key_bad"), 4, m, "evt key_bad (expired)")["data"]
        self.check(bad.get("reason") == "expired", f"board evt key_bad reason={bad.get('reason')} (\"code expired\")")
        s = self.wait_state("RETURN_NOTICE", 3, lambda s: s["key"]["last"] == "expired")
        self.check(s["claimed"] is True and s["lease"]["id"] == "L1", "no state change (still the booker's hand-back)")

    def s_desk_check(self) -> None:
        m = self.sse.mark()
        self.act("borrower_left", {"session": "s-mira"}, "borrower", label="borrower taps \"I've left\": borrower_left")
        time.sleep(0.5)
        s = self.state()
        self.check(s["state"] == "RETURN_NOTICE", f"still {s['state']} while presence={s['presence']} (completion needs absence)")
        self.ctl({"obs": "none"})
        self.note("teammate walks out of frame, LEAVING THE UMBRELLA (obs none, desk still changed)")
        dc = self.sse.wait(is_state("DESK_CHECK", self.boot), 12, m, "DESK_CHECK frame")["data"]
        self.check(dc["desk"] == {"zone": "window", "status": "changed"} and dc["lease"] is None,
                   f"absence window + desk diff -> DESK_CHECK desk={dc['desk']} (lease closed)")
        self.colour(dc, "coral", "desk alert overlay")
        self.sse.wait(is_evt("desk_changed", zone="window"), 2, m, "evt desk_changed")
        clip = self.sse.wait(is_evt("audio", clip="check_desk_window"), 2, m, "audio check_desk_window")["data"]
        self.check(True, f"SSE evt desk_changed zone=window + audio '{clip['clip']}' (\"Please check the window desk\")")
        time.sleep(1.0)
        self.check(self.state()["state"] == "DESK_CHECK", "DESK_CHECK holds while the zone still differs")

    def s_umbrella_resolved(self) -> None:
        m = self.sse.mark()
        self.ctl({"desk": "clear"})
        self.note("the teammate comes back and takes the umbrella (desk clear)")
        ev = self.sse.wait(is_evt("desk_resolved"), 8, m, "evt desk_resolved")["data"]
        self.check(ev.get("by") == "diff", f"evt desk_resolved by={ev.get('by')} zone={ev.get('zone')} (auto, v1.0.2)")
        self.sse.wait(is_evt("audio", clip="desk_clear"), 2, m, "audio desk_clear")
        self.check(True, "audio 'desk_clear' (\"No change detected in checked zones\")")
        s = self.wait_state("OWNER_READY", 5)
        self.check(same_booking(s["booking"]) and s["lease"] is None and s["claimed"] is True,
                   f"OWNER_READY, booking protected until {s['booking']['end']}, claimed={s['claimed']}")
        self.colour(s, "red", "claimed by the booker")
        self.sse.wait(is_evt("owner_ready"), 2, m, "evt owner_ready")
        self.check(True, "SSE evt owner_ready")
        mt = self.api.get("/api/metrics")
        self.check(mt["computed_from"] == "board_frames" and mt["reclaimed_min"] == 20
                   and mt["desk_checks_resolved"] == 1 and mt["conflicts"] == 0 and mt["loans_completed"] == 1,
                   f"staff strip from board frames: {mt['reclaimed_min']} min reclaimed, "
                   f"{mt['desk_checks_resolved']} desk check resolved, {mt['conflicts']} conflicts")
        self.check(mt["keys_ok"] == 1 and mt["keys_bad"] == {"replay": 1, "expired": 1}
                   and mt["claims"] == {"sound_key": 1} and mt["no_show_suspected"] == 1,
                   f"metrics from board evts: keys_ok {mt['keys_ok']}, keys_bad {mt['keys_bad']}, "
                   f"claims {mt['claims']}, no_show_suspected {mt['no_show_suspected']}")

    def s_r11_late_cancel(self) -> None:
        mail = self.noshow_mail
        lk = self.link_of(mail, "release")
        self.check_get_is_inert(lk, mail)
        st, html, r = self.magic_post(lk, mail)
        self.check(st == 200 and r is not None and r["status"] == "refused" and r["reason"] == "busy",
                   f"POST the no-show [Cancel booking] after the key check-in -> board "
                   f"{r and r['status']}:{r and r['reason']} (R11: the booker re-claimed)")
        self.check("checked in" in html, "the page says \"You're checked in\" (nothing to release)")
        s = self.state()
        self.check(s["state"] == "OWNER_READY" and same_booking(s["booking"]), "the booking stays the owner's")
        st2, html2, _r = self.magic_post(lk, mail)
        self.check(st2 == 409 and "already used" in html2, f"the link is single-use: a second POST -> HTTP {st2}")

    def s_sse(self) -> None:
        sse = self.sse
        counts = {k: len(sse.find(lambda e, k=k: e["event"] == k)) for k in ("state", "ack", "evt", "request", "bridge", "email")}
        self.check(all(counts.values()), f"SSE delivered every event type: {counts}")
        mine = [self.req(rid) for rid in self.my_requests]
        bad = []
        for r in mine:
            st = [e["data"]["status"] for e in sse.find(
                lambda e, rid=r["request_id"]: e["event"] == "request" and e["data"].get("request_id") == rid)]
            if not st or st[0] != "pending" or st[-1] != r["status"]:
                bad.append((r["request_id"], st, r["status"]))
            if r["status"] in ("acked", "refused") and not sse.find(
                    lambda e, r=r: e["event"] == "ack" and e["data"].get("boot") == r["boot"]
                    and e["data"].get("id") == r["cmd_id"]):
                bad.append((r["request_id"], "no matching SSE ack"))
        self.check(not bad, f"all {len(mine)} API requests: SSE 'request' pending -> final status, each verdict "
                            f"backed by the board's own ack (boot+id){'' if not bad else ' BAD ' + str(bad)}")
        self.check(all(r["status"] in ("acked", "refused") for r in mine),
                   f"no request left open / timed out ({sum(r['status'] == 'acked' for r in mine)} acked, "
                   f"{sum(r['status'] == 'refused' for r in mine)} refused)")
        seqs = [e["data"]["seq"] for e in sse.find(lambda e: e["event"] == "state" and e["data"].get("boot") == self.boot
                                                   and e["id"] is not None)]
        self.check(seqs == sorted(seqs) and len(seqs) == len(set(seqs)),
                   f"{len(seqs)} live state frames of this session in strictly increasing seq")
        ts = [r for r in self.all_requests() if r["origin"] == "periodic:time_sync"]
        self.note(f"periodic time_sync so far: {len(ts)} ({', '.join(r['status'] for r in ts[-3:])})")

    def s_left_early(self) -> None:
        s = self.state()
        self.set_clock(s["policy_time"], 20, f"POST /api/demo/clock {s['policy_time']} x20 (beat 3)")
        m = self.sse.mark()
        self.ctl({"obs": "person"})
        self.wait_state("OWNER_READY", 6, lambda s: s["presence"] == "person")
        self.ctl({"desk": "changed", "zone": "window"})
        self.note("the booker works in the room, his bag on the window desk")
        self.ctl({"obs": "none"})
        self.note("the booker leaves early (obs none), the bag still on the desk")
        dc = self.sse.wait(is_state("DESK_CHECK", self.boot), 12, m, "DESK_CHECK at the last-out")["data"]
        self.check(dc["desk"]["zone"] == "window", f"last-out -> the desk check runs first: DESK_CHECK desk={dc['desk']}")
        self.colour(dc, "coral")
        self.sse.wait(is_evt("audio", clip="check_desk_window"), 2, m, "audio check_desk_window")
        m2 = self.sse.mark()
        self.ctl({"hw": "btn2"})
        ev = self.sse.wait(is_evt("desk_resolved"), 5, m2, "evt desk_resolved (BTN2)")["data"]
        self.check(ev.get("by") == "manual", f"BTN2 in DESK_CHECK = \"checked, all fine\": desk_resolved by={ev.get('by')}")
        s = self.wait_state("OWNER_READY", 5)
        self.colour(s, "red", "still claimed")
        self.ctl({"desk": "clear"})
        self.note("he came back for the bag at the door (desk clear); the room stays empty")
        early = self.sse.wait(is_evt("early_leave_suspected"), 60, m, "evt early_leave_suspected")["data"]
        dc_i = self.sse.find(is_state("DESK_CHECK", self.boot), m)[0]["i"]
        el_i = self.sse.find(is_evt("early_leave_suspected"), m)[0]["i"]
        self.check(dc_i < el_i, f"evt early_leave_suspected booking={early.get('booking')} desk={early.get('desk')} "
                                f"AFTER the desk check (R13) at {self.state()['policy_time']}")
        self.sse.wait(lambda e: e["event"] == "email" and e["data"].get("type") == "early_leave_suspected", 5, m,
                      "SSE email (early_leave_suspected)")
        mail = self.email("early_leave_suspected")
        acts = sorted(l["action"] for l in mail["links"])
        self.check(acts == ["keep", "release"] and "Release the remaining" in mail["subject"],
                   f"demo inbox: early-leave email #{mail['id']} {mail['subject']!r} links {acts}")
        lk = self.link_of(mail, "release")
        self.check_get_is_inert(lk, mail)
        m3 = self.sse.mark()
        st, html, r = self.magic_post(lk, mail)
        self.check(st == 200 and r is not None and r["status"] == "acked" and "Released" in html,
                   f"POST [Release] -> board {r and r['status']}:{r and r['reason']}, page 'Released'")
        s = self.wait_state("FREE", 10)
        self.check(s["booking"] is None and s["presence"] == "none" and s["desk"]["status"] in ("clear", "none", "resolved"),
                   f"R10: fresh absence + clear desk -> FREE (booking released), desk={s['desk']}")
        self.colour(s, "green", f"free; next booking {s['next_booking']['start'] if s.get('next_booking') else None} "
                                f"is > soon_s away at {s['policy_time']}")
        self.sse.wait(is_evt("free"), 3, m3, "evt free")
        bk = self.api.get(f"/api/rooms/{ROOM}/bookings")
        b7 = next(b for b in bk["bookings"] if b["id"] == 7)
        self.check(b7["status"] == "released", f"booking system write-back: booking 7 {b7['status']} "
                                               f"{b7.get('start')}-{b7.get('end')}")
        self.check(len([x for x in self.inbox() if x["booking_id"] == 7]) == 2,
                   "R12: exactly one no-show + one early-leave email for booking 7")

    def s_noshow_cancel(self) -> None:
        old = self.noshow_mail
        self.ctl({"obs": "none"})
        self.ctl({"desk": "clear"})
        m = self.sse.mark()
        self.hero("14:00", 20, reset=True)
        s = self.wait_state("BOOKED_HELD", 6, lambda s: same_booking(s["booking"]))
        self.check(s["claimed"] is False and s["lease"] is None, "a fresh demo day: BOOKED_HELD, not claimed, no lease")
        self.colour(s, "yellow")
        st, html = self.magic_get(self.link_of(old, "release"))
        self.check(st in (404, 410) and ("not valid" in html or "expired" in html),
                   f"a magic link from before the demo reset -> HTTP {st} (refused page; it can never act)")
        self.sse.wait(is_evt("no_show_suspected"), 8, m, "evt no_show_suspected")
        self.sse.wait(lambda e: e["event"] == "email" and e["data"].get("type") == "no_show_suspected", 5, m, "SSE email")
        mail = self.email("no_show_suspected")
        lk = self.link_of(mail, "release")
        self.check(lk["path"] != self.link_of(old, "release")["path"] and len(self.inbox()) == 1,
                   f"a new no-show email #{mail['id']} (new single-use link) is the only email of the new demo day")
        self.check_get_is_inert(lk, mail)
        self.ctl({"desk": "changed", "zone": "window"})
        self.ctl({"obs": "invalid"})
        self.note("a jacket was left on the window desk, and the camera view is blocked (no valid frames)")
        s = self.wait_state("BOOKED_HELD", 9, lambda s: s["presence"] == "unknown")
        self.colour(s, "yellow", "presence unknown is never 'none'")
        m2 = self.sse.mark()
        st, html, r = self.magic_post(lk, mail)
        self.check(st == 200 and r is not None and r["status"] == "acked" and "cancelled" in html.lower(),
                   f"POST [Cancel booking] -> board {r and r['status']}:{r and r['reason']}, page 'Booking cancelled'")
        s = self.wait_state("CHECKING", 5)
        self.check(s["booking"] is None, "R10: released, but presence unknown -> CHECKING (never green)")
        self.colour(s, "grey")
        self.ctl({"obs": "valid"})
        self.note("the camera sees the room again: empty")
        dc = self.sse.wait(is_state("DESK_CHECK", self.boot), 12, m2, "DESK_CHECK before FREE")["data"]
        self.check(dc["desk"] == {"zone": "window", "status": "changed"},
                   f"fresh absence -> the desk check runs before FREE: DESK_CHECK desk={dc['desk']}")
        self.colour(dc, "coral")
        frees = self.sse.find(lambda e: e["event"] == "state" and e["data"].get("state") == "FREE"
                              and e["data"].get("boot") == self.boot, m2)
        self.check(not frees, "no FREE frame while the desk differed or presence was unknown")
        m3 = self.sse.mark()
        self.ctl({"desk": "clear"})
        self.sse.wait(is_evt("desk_resolved", by="diff"), 8, m3, "evt desk_resolved by diff")
        s = self.wait_state("FREE", 5)
        self.colour(s, "green", "fresh absence + clear desk")
        bk = self.api.get(f"/api/rooms/{ROOM}/bookings")
        b7 = next(b for b in bk["bookings"] if b["id"] == 7)
        self.check(b7["status"] == "cancelled", f"booking system write-back: booking 7 {b7['status']}")

    def s_reset(self) -> None:
        sse = self.sse
        self.ctl({"obs": "none"})
        self.ctl({"desk": "clear"})
        self.hero("14:13", 20, reset=True)
        self.wait_state("OFFERED", 15)
        r = self.act("borrow", {"session": "s-lea"}, "borrower", label="borrow s-lea")
        s = self.wait_state("LENT", 3)
        self.check(r["ack"].get("lease_id") == "L2", f"mid-loan: LENT under lease {r['ack'].get('lease_id')}")
        self.set_clock(s["policy_time"], 1, f"POST /api/demo/clock {s['policy_time']} x1")
        self.ctl({"obs": "person"})
        self.wait_state("LENT", 6, lambda s: s["presence"] == "person")
        wav, hdrs = self.fetch_wav(f"/api/soundkey/{ROOM}/chime.wav", "owner", "chime_reset.wav")
        w = int(hdrs["x-soundkey-window"])
        m = sse.mark()
        self.play(wav, "the booker's chime")
        sse.wait(is_evt("key_ok"), 4, m, "evt key_ok")
        s = self.wait_state("RETURN_NOTICE", 4, lambda s: s["claimed"] is True)
        self.check(s["lease"]["id"] == "L2", f"key_ok -> RETURN_NOTICE claimed, lease {s['lease']['id']} until "
                                             f"{s['lease']['until']}, notice {s['notice_remaining_s']} s")
        self.ctl({"hw": "btn1"})
        s = self.wait_state("RETURN_NOTICE", 5, lambda s: s["local_hold"] is True)
        self.check(s["lease"]["id"] == "L2" and s["notice_remaining_s"] > 0,
                   "BTN1 during the hand-back: local_hold=true, the notice and the lease are kept")
        self.wait(lambda: (self.diag().get("last_logged") or {}).get("state") == "RETURN_NOTICE", 5,
                  "the backend logged the board's RETURN_NOTICE state")
        old_boot = self.boot
        pre = self.state()
        t_pre = time.monotonic()
        self.ctl({"uart": "stall"})
        st, body = self.post_action("checkout", {}, "director")
        self.check(st == 202 and body["status"] == "pending", f"director checkout -> 202 pending, cmd_id {body.get('cmd_id')}")
        rid, cid = body["request_id"], body["cmd_id"]
        self.my_requests.append(rid)
        self.failed_ok.add(rid)
        time.sleep(0.6)
        held = self.ctl({"query": "uart"})["uart"]["held"]
        q = self.req(rid)
        self.check(q["status"] == "pending" and held >= 1,
                   f"the command is queued in the board RX (sim uart stall, held={held}); request {q['status']}")
        m = sse.mark()
        self.ctl({"reset": True})
        self.note("BOARD RESET mid-loan (control reset = pull the plug)")
        sse.wait(lambda e: e["event"] == "bridge" and e["data"].get("bridge") == "board_unbound", 5, m,
                 "bridge board_unbound")
        self.check(True, "SSE bridge board_unbound")
        f = self.wait(lambda: (x := self.req(rid))["status"] not in OPEN and x, 5, "queued request to fail")
        self.check(f["status"] == "failed" and f["reason"] == "board_reset",
                   f"queued request {rid} -> {f['status']}:{f['reason']} (never resent)")
        self._trace_req(f, "queued checkout across the reset")
        lk = self.wait(lambda: (l := self.link())["bound"] and l["boot"] != old_boot and l["seq"] is not None and l,
                       20, "rebind after reset")
        self.boot = lk["boot"]
        self.check(bool(HEX32.match(self.boot)) and self.boot != old_boot,
                   f"rebound with a NEW nonce: {old_boot[:8]}... -> {self.boot[:8]}...")
        self.check(self.bind_tx() == 2, f"bridge wrote bind_session once for this startup ({self.bind_tx()} in total)")
        first = sse.wait(lambda e: e["event"] == "state" and e["data"].get("boot") == self.boot, 3, m,
                         "first state of the new session")["data"]
        self.check(first["state"] == "CHECKING" and first["lease"] is None and first["booking"] is None,
                   f"new session starts {first['state']}, no lease, no booking (the board keeps no persistent state)")
        self.colour(first, "grey")
        probe = self.wait(lambda: self.probe_for(self.boot), 10, "probe of the new session")
        self.check(probe["cmd_id"] == 2 and probe["status"] == "acked" and lk["id_origin"] == "fresh",
                   f"backend probe of the new session: query_state id {probe['cmd_id']} {probe['status']} "
                   f"(id_origin {lk['id_origin']})")
        self.check(self.ctl({"query": "uart"})["uart"]["dropped_on_reset"] >= 1,
                   "sim: the queued line(s) were discarded by the reset (RX cleared at startup)")
        st, body = self.api.call("POST", f"/api/requests/{rid}/retry", {"token": self.tokens["director"]})
        self.check(st == 409, f"retry of the failed request -> HTTP {st} {body.get('error')}: {body.get('detail')}")
        # v1.2 (CONTRACTS 11.1 + 12.4): the backend restores the last board-acked state it logged
        ev = sse.wait(lambda e: e["event"] == "evt" and e["data"].get("type") == "restored"
                      and e["data"].get("boot") == self.boot, 10, m, "evt restored")["data"]
        rq = [r for r in self.all_requests() if r["origin"] == "auto:restore" and r["boot"] == self.boot]
        self.check(len(rq) == 1 and rq[0]["status"] == "acked", f"exactly one auto:restore sync_policy, "
                                                                f"{rq[0]['status'] if rq else None}")
        self._trace_req(rq[0], "auto:restore")
        rp = rq[0]["params"]["restore"]
        bound_t = next(e["t"] for e in sse.find(lambda e: e["event"] == "bridge" and e["data"].get("bridge") == "bound"
                                                and e["data"].get("boot") == self.boot, m))
        restored_t = sse.find(lambda e: e["event"] == "evt" and e["data"].get("type") == "restored"
                              and e["data"].get("boot") == self.boot, m)[0]["t"]
        self.check(rp["claimed"] is True and rp["lease"]["id"] == "L2" and rp["lease"]["session"] == "s-lea"
                   and rp["local_hold"] is True and rp["notice_until"] and rp["last_key_window"] == w,
                   f"restore = the last logged state: claimed={rp['claimed']}, lease={rp['lease']}, "
                   f"local_hold={rp['local_hold']}, notice_until={rp['notice_until']}, last_key_window="
                   f"{rp['last_key_window']} (= the chime's window {w})")
        self.check(0 <= restored_t - bound_t < 60, f"restored {restored_t - bound_t:.1f} s after bound (limit 60 real s)")
        self.check(ev.get("lease_id") == "L2" and ev.get("claimed") is True and ev.get("hold") is True,
                   f"board evt restored lease_id={ev.get('lease_id')} claimed={ev.get('claimed')} hold={ev.get('hold')} "
                   f"notice={ev.get('notice')}")
        s = self.wait_state("RETURN_NOTICE", 10, lambda s: bool(s["lease"]) and s["lease"]["id"] == "L2"
                            and same_booking(s["booking"]))
        self.check(s["lease"]["session"] == "s-lea" and s["local_hold"] is True and s["claimed"] is True
                   and s["notice_remaining_s"] > 0,
                   f"recovered to the last confirmed state: {s['state']} lease {s['lease']['id']} {s['lease']['session']} "
                   f"until {s['lease']['until']}, hold {s['local_hold']}, claimed {s['claimed']}, notice "
                   f"{s['notice_remaining_s']} s (the queued checkout never ran)")
        self.colour(s, "red")
        due = pre["notice_remaining_s"] - (time.monotonic() - t_pre)          # x1: policy s = real s
        # v1.2 review: policy_time + notice_until go to the board to the second, re-based on the policy
        # time actually sent; 1 s is for the board's ceil rounding only
        self.check(s["notice_remaining_s"] <= due + 1,
                   f"R5 across the restore: notice {s['notice_remaining_s']} s <= the logged hand-back's "
                   f"{due:.1f} s left (+1 s rounding; policy_time and notice_until are sent to the second)")
        self.check(bool(re.match(r"^\d\d:\d\d:\d\d$", rq[0]["params"]["policy_time"]))
                   and rp.get("hold_session") == "s-lea",
                   f"restore policy_time {rq[0]['params']['policy_time']} (to the second) and hold_session "
                   f"{rp.get('hold_session')} (BTN1 was pressed during L2)")
        d = self.diag()
        self.check(bool(d["restored_from_log_at"]), f"staff/judge view: restored_from_log_at {d['restored_from_log_at']}")
        m2 = sse.mark()
        self.play(wav, "the OLD chime (accepted before the power cut) played again")
        bad = sse.wait(is_evt("key_bad"), 4, m2, "evt key_bad after restore")["data"]
        self.check(bad.get("reason") == "replay",
                   f"after the restore the old code -> key_bad {bad.get('reason')} (replay floor = last_key_window)")
        mt = self.api.get("/api/metrics")
        self.check(mt["loans_interrupted"] == 1 and mt["restored"] == 1,
                   f"metrics: loans_interrupted={mt['loans_interrupted']} (reset cut L2), restored={mt['restored']}")
        late = sse.find(lambda e: e["event"] == "ack" and e["data"].get("boot") == old_boot and e["data"].get("id") == cid)
        self.check(self.req(rid)["status"] == "failed" and not late,
                   "the queued checkout can never succeed after rebinding: still failed:board_reset, no ack ever")

    def s_bridge_restart(self) -> None:
        sse = self.sse
        boot = self.boot
        prev_max = max(r["cmd_id"] for r in self.all_requests() if r["boot"] == boot)
        binds0 = self.bind_tx()
        acks1 = len(sse.find(lambda e: e["event"] == "ack" and e["data"].get("id") == 1))
        bound0 = len(sse.find(is_evt("bound")))
        boots0 = len(sse.find(is_evt("boot")))
        st0 = self.state()["state"]
        code = self.procs.stop("bridge")
        self.note(f"bridge process stopped (exit {code}); board stays bound in {st0}")
        self.wait(lambda: (l := self.link())["bridge"] == "disconnected" and not l["bridge_ws"], 10, "backend sees no bridge")
        st, body = self.post_action("query_state", {}, "staff")
        self.check(st == 503 and body.get("error") == "bridge_not_connected",
                   f"while the bridge is down the API says HTTP {st} {body.get('error')} (nothing invented)")
        m = sse.mark()
        sub = self.start_bridge()
        b = sse.wait(lambda e: e["event"] == "bridge" and e["data"].get("bridge") == "bound", 20, m, "bridge bound report")["data"]
        self.check(b.get("boot") == boot and b.get("adopted") is True,
                   f"restarted bridge reports bound boot={str(b.get('boot'))[:8]}... adopted={b.get('adopted')}")
        probe = self.wait(lambda: self.probe_for(boot, above=prev_max), 10, "adopt probe")
        self.check(probe["action"] == "query_state" and probe["cmd_id"] > prev_max and probe["status"] == "acked",
                   f"backend sent query_state id {probe['cmd_id']} (previous max {prev_max}) -> {probe['status']}")
        time.sleep(1.5)
        self.check(self.bind_tx(sub) == 0 and self.bind_tx() == binds0,
                   f"no rebind: the new bridge wrote 0 bind_session lines (total stays {binds0})")
        self.check(len(sse.find(lambda e: e["event"] == "ack" and e["data"].get("id") == 1)) == acks1
                   and len(sse.find(is_evt("bound"))) == bound0 and len(sse.find(is_evt("boot"))) == boots0,
                   "board saw no new bind/boot (ack id 1, evt bound, evt boot counts unchanged)")
        s = self.state()
        lk = self.link()
        self.check(lk["boot"] == boot and s["boot"] == boot and s["state"] == st0,
                   f"same session kept: boot {boot[:8]}..., state {s['state']}")
        r = self.act("query_state", {}, "staff", label="query_state after adopt")
        okc, ids = self.ids_contiguous(boot)
        self.check(r["cmd_id"] > probe["cmd_id"] and okc,
                   f"ids continue: {r['cmd_id']}; this session's ids are contiguous 2..{ids[-1]} (no reuse, no gap)")

    def s_backend_restart(self) -> None:
        self.archived = {rid: self.req(rid) for rid in self.my_requests}   # the old run's records (audit S25)
        boot = self.boot
        prev_max = max(r["cmd_id"] for r in self.all_requests() if r["boot"] == boot)
        conns = self.sse.connects
        self.procs.stop("backend")
        self.wait(lambda: not port_in_use(self.api_port), 10, "backend port closed")
        self.note("backend stopped (board + bridge keep running; the bridge buffers board frames)")
        self.start_backend()
        lk = self.wait(lambda: (l := self.link())["bound"] and l["boot"] == boot and l["seq"] is not None and l,
                       40, "bridge reconnect + board state after backend restart")
        self.check(lk["id_origin"] == "stored", f"backend restarted: same boot adopted, id_origin={lk['id_origin']} "
                                                f"(per-boot counter from the event log)")
        probe = self.wait(lambda: self.probe_for(boot, above=prev_max), 15, "probe after backend restart")
        self.check(probe["status"] == "acked", f"probe query_state id {probe['cmd_id']} -> {probe['status']} "
                                               f"(no stale_id; previous max {prev_max})")
        st, body = self.api.call("POST", "/api/whoami", {"token": self.tokens["director"]})
        self.check(st == 200 and body["role"] == "director", "fixed role tokens survive the restart (whoami director)")
        self.wait(lambda: self.sse.connects > conns, 10, "SSE reconnect")
        self.check(True, "SSE client reconnected to the new backend")
        r = self.act("query_state", {}, "staff", label="query_state after backend restart")
        self.check(r["cmd_id"] > probe["cmd_id"], f"next id {r['cmd_id']}")
        s = self.state()
        self.check(s["state"] == "RETURN_NOTICE" and s["lease"]["id"] == "L2", f"the board kept {s['state']} L2")

    def s_handover_check(self) -> None:
        s = self.state()
        now = hhmm_min(s["policy_time"])
        target = min_hhmm(now + math.ceil(s["notice_remaining_s"] / 60) + 1)
        m = self.sse.mark()
        self.set_clock(target, 1, f"POST /api/demo/clock {target} x1 (past the notice end)")
        hc = self.sse.wait(is_state("HANDOVER_CHECK", self.boot), 6, m, "HANDOVER_CHECK frame")["data"]
        ev = self.sse.wait(is_evt("handover_check"), 3, m, "evt handover_check")["data"]
        self.check(ev.get("cause") == "notice_expired" and ev.get("evidence") in ("person", "hold"),
                   f"R6: the notice ended with someone inside/held -> evt handover_check cause={ev.get('cause')} "
                   f"evidence={ev.get('evidence')} (a timer never frees the room)")
        self.colour(hc, "amber", "a human decides")
        self.act("resolve_handover", {"outcome": "owner_takes_over"}, "owner", label="resolve_handover owner_takes_over")
        self.sse.wait(is_evt("manual_resolution"), 3, m, "evt manual_resolution")
        s = self.wait_state("OWNER_READY", 5)
        self.check(s["lease"] is None and same_booking(s["booking"]),
                   "-> OWNER_READY, lease closed (logged as a human resolution, not detected emptiness)")
        self.colour(s, "red")

    def s_sync_stale(self) -> None:
        self.ctl({"obs": "none"})
        self.ctl({"desk": "clear"})
        self.hero("14:00", 1, reset=True)
        t_sync = time.monotonic()
        hi = self.req_hi()                    # the hero sync re-armed the backend's time_sync timer
        s = self.wait_state("BOOKED_HELD", 6, lambda s: same_booking(s["booking"]) and s["local_hold"] is False)
        self.check(s["sync_stale"] is False and s["key"]["clock_stale"] is False,
                   f"after the hero sync: sync_stale={s['sync_stale']}, key.clock_stale={s['key']['clock_stale']}")
        m = self.sse.mark()
        rep = self.ctl({"advance_real_ms": 301_000})
        self.note(f"TEST: the board's monotonic clock skips {rep['advanced_ms']} ms (5 min 1 s with no sync reaching it)")
        s = self.wait_state("BOOKED_HELD", 5, lambda s: s["sync_stale"] is True)
        self.check(s["key"]["clock_stale"] is True,
                   f"R14: no sync for > 5 real min -> frame sync_stale={s['sync_stale']}, Sound Key "
                   f"clock_stale={s['key']['clock_stale']} (policy time {s['policy_time']}, x1)")
        self.colour(s, "yellow", "colours are still shown while stale")
        d = self.diag()
        self.check(d["board_sync_stale"] is True, f"diagnostics: board_sync_stale={d['board_sync_stale']}")
        self.set_clock("14:13", 20, "POST /api/demo/clock 14:13 x20 (grace + vacancy over)")
        time.sleep(6.0)
        offers = self.sse.find(is_state("OFFERED", self.boot), m)
        s = self.state()
        self.check(not offers and s["state"] == "BOOKED_HELD" and s["sync_stale"] is True,
                   f"no new offer while stale: still {s['state']} at {s['policy_time']} (grace over, room empty, "
                   f"{len(offers)} OFFERED frames)")
        self.act("borrow", {"session": "s-kim"}, "borrower", expect="refused", reason="not_offered",
                 label="borrow while sync stale")
        m2 = self.sse.mark()
        self.inject_key("current")
        bad = self.sse.wait(is_evt("key_bad"), 4, m2, "evt key_bad (clock_stale)")["data"]
        self.check(bad.get("reason") == "clock_stale", f"a valid code while the clock is stale -> key_bad "
                                                       f"{bad.get('reason')} (the door says 'use the app')")
        left = TIME_SYNC_S + 10 - (time.monotonic() - t_sync)
        ts = self.wait(lambda: next((r for r in self.all_requests() if r["origin"] == "periodic:time_sync"
                                     and r["boot"] == self.boot and r["status"] != "pending"
                                     and r["request_id"] > hi), None),
                       max(5.0, left), "the backend's periodic time_sync")
        self._trace_req({"action": "time_sync", "status": ts["status"], "reason": ts["reason"]}, "periodic time_sync")
        self.check(ts["status"] == "acked", f"periodic time_sync (every {TIME_SYNC_S} s here, 60 s default) -> "
                                            f"{ts['status']}:{ts['reason']}")
        s = self.wait_state("OFFERED", 10, lambda s: s["sync_stale"] is False)
        self.check(s["key"]["clock_stale"] is False, f"sync fresh again -> OFFERED at {s['policy_time']}, "
                                                     f"key.clock_stale={s['key']['clock_stale']}")
        self.colour(s, "purple")

    def s_cooldown(self) -> None:
        counted = self.sse.find(lambda e: e["event"] == "evt" and e["data"].get("type") == "key_bad"
                                and e["data"].get("reason") in ("crc", "invalid", "replay", "expired"))
        if counted:
            idle = time.monotonic() - counted[-1]["t"]
            if idle < 61:
                self.note(f"waiting {61 - idle:.0f} s so no earlier non-ok key result is inside the 60-s window")
                time.sleep(61 - idle)
        m = self.sse.mark()
        want = [("garbled", "crc"), ("wrong_booking", "invalid"), ("garbled", "crc"), ("wrong_booking", "invalid"),
                ("expired", "expired")]
        floor_w = int(self.chimes["chime_reset.wav"][1]["x-soundkey-window"])
        for variant, reason in want:
            if variant == "expired":
                # booking id 7 is re-used by every demo-day reset and the board keeps its replay ring and
                # the restore floor (S19: every window <= floor_w of booking 7 = replay). The expired
                # code (now - 75 s) must come from a window above that floor to read 'expired'.
                need = (floor_w + 1) * 30 + 76 - time.time()
                if need > 0:
                    self.note(f"waiting {need:.0f} s until now-75 s is past the restore floor window {floor_w}")
                    time.sleep(need)
            mk = self.sse.mark()
            self.inject_key(variant)
            bad = self.sse.wait(is_evt("key_bad"), 4, mk, f"evt key_bad ({variant})")["data"]
            self.check(bad.get("reason") == reason and bad.get("source") == "injected_observation",
                       f"inject {variant} -> key_bad {bad.get('reason')} (source {bad.get('source')})")
        mk = self.sse.mark()
        self.inject_key("current")
        bad = self.sse.wait(is_evt("key_bad"), 4, mk, "evt key_bad (cooldown)")["data"]
        self.check(bad.get("reason") == "cooldown",
                   f"after 5 non-ok results within 60 real s even a VALID code -> key_bad {bad.get('reason')}")
        s = self.wait_state("OFFERED", 3, lambda s: s["key"]["last"] == "cooldown")
        self.check(s["key"]["cooldown_s"] > 0 and s["claimed"] is False,
                   f"frame key.cooldown_s={s['key']['cooldown_s']} (60 real s), no claim, still {s['state']}")
        oks = self.sse.find(is_evt("key_ok"), m)
        self.check(not oks, "no key_ok during the cooldown")

    def s_audit(self) -> None:
        sse = self.sse
        frames = [e["data"] for e in sse.find(lambda e: e["event"] == "state" and e["data"].get("boot") not in (None, "unbound"))]
        bad, judged, seen = [], 0, set()
        for f in frames:
            want = expected_colour(f)
            if f.get("color") not in COLOURS:
                bad.append((f.get("seq"), f.get("state"), f.get("color"), "not an enum value"))
                continue
            seen.add(f["color"])
            if want is None:
                continue
            judged += 1
            if f["color"] != want:
                bad.append((f.get("seq"), f.get("state"), f.get("color"), want))
        self.check(not bad, f"colour field on {len(frames)} state frames: {judged} judged against an independent "
                            f"§11.2 derivation, {len(bad)} mismatches{'' if not bad else ' ' + str(bad[:5])}")
        self.check(seen == set(COLOURS), f"every §11.2 colour appeared on the board: {sorted(seen)}")
        self.out("    ..   colour per phase: " + " | ".join(f"{st}:{c}" for _s, st, c in self.colour_phases))
        archived = getattr(self, "archived", {})
        known = {r["request_id"] for r in self.all_requests()}
        mine = [self.req(rid) if rid in known else archived[rid] for rid in self.my_requests]
        open_ = [r["request_id"] for r in mine if r["status"] in OPEN]
        failed = [r["request_id"] for r in mine if r["status"] == "failed"]
        self.check(not open_ and set(failed) == self.failed_ok,
                   f"all {len(mine)} requests settled: {sum(r['status'] == 'acked' for r in mine)} acked, "
                   f"{sum(r['status'] == 'refused' for r in mine)} refused (expected), failed only the queued "
                   f"one across the reset {sorted(failed)}")
        acked_or_refused = [r for r in mine if r["status"] in ("acked", "refused")]
        noack = [r["request_id"] for r in acked_or_refused if not sse.find(
            lambda e, r=r: e["event"] == "ack" and e["data"].get("boot") == r["boot"] and e["data"].get("id") == r["cmd_id"])]
        self.check(not noack, f"every verdict is the board's own ack (boot+id) on SSE ({len(acked_or_refused)} checked)")
        allr = self.all_requests()
        ts = [r for r in allr if r["origin"] == "periodic:time_sync"]
        self.check(ts and all(r["status"] in ("acked", "failed") for r in ts) and any(r["status"] == "acked" for r in ts),
                   f"periodic time_sync: {len(ts)} sent, {sum(r['status'] == 'acked' for r in ts)} acked "
                   f"({sum(r['status'] == 'failed' for r in ts)} failed across the reset)")
        resent = [r["request_id"] for r in allr if (r.get("attempts") or 1) > 1]
        self.check(self.rev_mismatches == 0, f"0 rev_mismatch refusals (never re-sent); {len(resent)} same-id retries")

    def s_stop(self) -> None:
        if self.sse is not None:
            self.sse.stop()
        names = list(self.procs.procs)
        self.procs.stop_all()
        self.check(not self.procs.procs, f"stopped {', '.join(names) or 'nothing (none running)'}")
        if not self.ports_were_free:
            self.note("ports were busy before the run (someone else's processes): not checked, not touched")
            return
        time.sleep(0.5)
        for p in (self.sim_port, self.ctl_port, self.api_port):
            self.check(not port_in_use(p), f"no listener left on 127.0.0.1:{p}")

    # ------------------------------------------------------------------ main
    STEPS = [
        ("S01 ports free", "s_ports"),
        ("S02 start sim + backend + bridge", "s_start"),
        ("S03 binding happens exactly once (+ backend probe id 2)", "s_bind_once"),
        ("S04 /api/rooms: Z.2.11b bound + live state, fixtures labelled", "s_rooms"),
        ("S05 web app at / + judge diagnostics endpoint", "s_web_diag"),
        ("S06 hero + baseline: yellow -> no-show email -> empty room OFFERED purple", "s_hero_offer"),
        ("S07 BTN1 hold withdraws the offer (red)", "s_btn1"),
        ("S08 director checkout restores the offer", "s_checkout"),
        ("S09 pot -> dial 20 -> borrow acked -> LENT red", "s_borrow"),
        ("S10 second borrow refused already_lent (+T14 busy, R10 already_lent)", "s_second_borrow"),
        ("S11 Sound Key: chime.wav -> mic -> key_ok -> RETURN_NOTICE + key_handback (person present)", "s_soundkey_checkin"),
        ("S12 same chime -> replay; director expired.wav -> expired", "s_key_replay_expired"),
        ("S13 borrower_left + absence + umbrella -> DESK_CHECK coral", "s_desk_check"),
        ("S14 umbrella collected -> auto-resolve by diff -> OWNER_READY red + metrics", "s_umbrella_resolved"),
        ("S15 R11: no-show [Cancel] after the key check-in -> busy 'you're checked in'", "s_r11_late_cancel"),
        ("S16 SSE delivered state/ack/evt/request/bridge/email", "s_sse"),
        ("S17 left early: desk check -> BTN2 -> early-leave email -> GET inert -> POST release -> FREE green", "s_left_early"),
        ("S18 no-show: email -> GET inert -> POST cancel -> grey (unknown) -> DESK_CHECK -> FREE green", "s_noshow_cancel"),
        ("S19 reset mid-loan -> failed:board_reset -> new nonce -> auto-restore (lease, hold, claimed, key window)", "s_reset"),
        ("S20 bridge-only restart -> adopt, no rebind, backend query_state", "s_bridge_restart"),
        ("S21 backend restart -> stored id counter, probe accepted", "s_backend_restart"),
        ("S22 notice ends with a hold -> HANDOVER_CHECK amber -> resolve_handover", "s_handover_check"),
        ("S23 R14 sync stale -> no new offers, key clock_stale -> periodic time_sync -> OFFERED", "s_sync_stale"),
        ("S24 5 bad keys within 60 s -> cooldown (even a valid code)", "s_cooldown"),
        ("S25 audit: colour field per §11.2 on every frame, every request settled", "s_audit"),
    ]

    def run(self) -> int:
        self.out(f"# HANDOVER e2e: sim :{self.sim_port}/:{self.ctl_port} + backend :{self.api_port} + bridge --tcp")
        self.out(f"# python {self.py}")
        self.out(f"# logs   {self.logdir}")
        self.out("# every board frame here is source=simulator; no E84 hardware is involved")
        try:
            for name, fn in self.STEPS:
                self.step(name, getattr(self, fn))
                if name.startswith("S01") and self.aborted:
                    self.out("# ports busy: stop the other stack first, or pass --sim-port/--ctl-port/--api-port")
        except KeyboardInterrupt:
            self.out("\n# interrupted")
            self.aborted = True
        finally:
            self.step("S26 stop every process, no listener left", self.s_stop, always=True)
        total = time.monotonic() - self.t0
        npass = sum(1 for r in self.results if r[1] == "PASS")
        nchecks = sum(r[2] for r in self.results)
        self.out("\n==== E2E SUMMARY (sim + real bridge + real backend; source=simulator)")
        for name, verdict, checks, secs, err in self.results:
            self.out(f"{verdict:<4}  {name}" + (f"   <- {err}" if verdict == "FAIL" else ""))
        self.out(f"RESULT: {npass}/{len(self.results)} steps PASS, {nchecks} checks, "
                 f"{self.rev_mismatches} rev_mismatch refusals (never re-sent), {total:.1f} s")
        self.out(f"logs: {self.logdir}")
        if self.args.trace:
            self.trace["result"] = {"pass": npass, "steps": len(self.results), "checks": nchecks}
            Path(self.args.trace).write_text(json.dumps(self.trace, indent=1), encoding="utf-8")
            self.out(f"trace: {self.args.trace}")
        return 0 if npass == len(self.results) else 1


# =============================================================================== parity
def compare_traces(a_path: str, b_path: str) -> int:
    """C <-> Python parity: the same scenario list -> identical request verdicts (status:reason) and
    identical end states per step. The board evt sets per step are compared too (timing-dependent
    repeats such as heartbeats are not part of a signature)."""
    a = json.loads(Path(a_path).read_text(encoding="utf-8"))
    b = json.loads(Path(b_path).read_text(encoding="utf-8"))
    print(f"# parity: A={a.get('core')} {a_path}\n#         B={b.get('core')} {b_path}")
    diffs = 0
    ra, rb = a["requests"], b["requests"]
    print(f"requests: A {len(ra)}, B {len(rb)}")
    for i in range(max(len(ra), len(rb))):
        x = ra[i] if i < len(ra) else None
        y = rb[i] if i < len(rb) else None
        kx = None if x is None else (x["step"], x["action"], x["status"], x["reason"])
        ky = None if y is None else (y["step"], y["action"], y["status"], y["reason"])
        if kx != ky:
            diffs += 1
            print(f"  DIFF request #{i}: A {kx}  B {ky}")
    sa = {s["step"]: s for s in a["steps"]}
    sb = {s["step"]: s for s in b["steps"]}
    same_end = same_evt = 0
    for k in sorted(set(sa) | set(sb)):
        x, y = sa.get(k), sb.get(k)
        if x is None or y is None:
            diffs += 1
            print(f"  DIFF step {k}: only in {'A' if y is None else 'B'}")
            continue
        if x["verdict"] != y["verdict"]:
            diffs += 1
            print(f"  DIFF step {k} verdict: A {x['verdict']}  B {y['verdict']}")
        if x["end"] != y["end"]:
            diffs += 1
            print(f"  DIFF step {k} end state:\n      A {x['end']}\n      B {y['end']}")
        else:
            same_end += 1
        if set(x["evts"]) != set(y["evts"]):
            diffs += 1
            print(f"  DIFF step {k} evts: only A {sorted(set(x['evts']) - set(y['evts']))}  "
                  f"only B {sorted(set(y['evts']) - set(x['evts']))}")
        else:
            same_evt += 1
    n = len(set(sa) | set(sb))
    print(f"steps: {n}; identical end states {same_end}/{n}; identical evt sets {same_evt}/{n}; "
          f"request verdicts identical {len(ra) == len(rb) and all((p['step'], p['action'], p['status'], p['reason']) == (q['step'], q['action'], q['status'], q['reason']) for p, q in zip(ra, rb))} "
          f"({len(ra)} requests)")
    print("PARITY: IDENTICAL" if diffs == 0 else f"PARITY: {diffs} difference(s)")
    return 0 if diffs == 0 else 1


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="HANDOVER end-to-end: sim + bridge + backend (+ web at /)")
    ap.add_argument("--sim-port", type=int, default=7001)
    ap.add_argument("--ctl-port", type=int, default=7002)
    ap.add_argument("--api-port", type=int, default=8000)
    ap.add_argument("--log-dir", default=None, help="default: %%TEMP%%\\handover_e2e\\<timestamp>")
    ap.add_argument("--trace", default=None, help="write a parity trace (request verdicts, end states, evts) as JSON")
    ap.add_argument("--core", default="python", help=argparse.SUPPRESS)
    ap.add_argument("--compare", nargs=2, metavar=("A.json", "B.json"), help="compare two traces and exit")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass
    if args.compare:
        return compare_traces(*args.compare)
    e = E2E(args)
    e.trace["core"] = args.core
    return e.run()


if __name__ == "__main__":
    sys.exit(main())
