"""
HANDOVER hero demo (PLAN.md section 2) driven through the simulator's TCP ports, acting as the
host (what bridge/ + backend/ do) and as the room (webcam scene, BTN1, pot) via the control port.

    board port   127.0.0.1:7001  NDJSON exactly as on COM4 (bind_session, cmd -> ack/evt/state)
    control port 127.0.0.1:7002  {"obs":..} {"desk":..} {"hw":..} {"reset":true}

Run (PowerShell, from C:\\Users\\chris\\Desktop\\hackathon):
    .venv\\Scripts\\python -m sim.server --no-console        # terminal 1
    .venv\\Scripts\\python -m sim.scenarios.hero              # terminal 2
    .venv\\Scripts\\python -m sim.scenarios.hero --spawn      # or: everything in one process

Policy clock x20 (booking/grace/loan/notice/vacancy); sensor windows, TTL and Sound Key windows
stay REAL time. Every success printed below is the board's own ack/evt/state, never assumed by
the host. CONTRACTS v1.2: the booker arrives with the Sound Key when the host can make the chime
(--spawn: in-process simulator, key known in memory only), else with the phone tap fallback
(owner_arrived, "no presence proof").
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional

if __package__ in (None, ""):                      # allow `python sim\scenarios\hero.py`
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from sim.host import Frame, HostLink

HERO_BOOKING = {"id": 7, "start": "14:00", "end": "15:00", "lend_ok": True}
HERO_POLICY = {"grace_s": 600, "max_loan_s": 1800, "notice_s": 300, "obs_window_s": 3,
               "sensor_ttl_ms": 5000, "eco_after_s": 300}
HERO_TIME, HERO_SCALE = "14:13", 20


class Transcript:
    """Readable, thread-safe transcript: narration beats + what the board actually sent."""

    def __init__(self, out: Callable[[str], None] = print):
        self.out = out
        self.t0 = time.monotonic()
        self.lock = threading.Lock()
        self._last_state_key: Any = None

    def _ts(self) -> str:
        return f"[{time.monotonic() - self.t0:6.1f}s]"

    def beat(self, demo_time: str, text: str) -> None:
        with self.lock:
            self.out("")
            self.out(f"{self._ts()} == {demo_time}  {text}")

    def note(self, text: str) -> None:
        with self.lock:
            self.out(f"{self._ts()}    {text}")

    def board(self, f: Frame) -> None:
        k = f.get("kind")
        if k == "state":
            key = (f.get("state"), f.get("presence"), f.get("local_hold"), f.get("boot"),
                   f.get("dial_min"), (f.get("desk") or {}).get("status"))
            if key == self._last_state_key:
                return                                  # heartbeat with nothing new
            self._last_state_key = key
            lease = f.get("lease")
            extra = f" lease {lease['id']} {lease['session']} until {lease['until']}" if lease else ""
            notice = f" notice {f['notice_remaining_s']}s" if f.get("notice_remaining_s") else ""
            desk = f.get("desk") or {}
            line = (f"board> STATE {f.get('state'):<14} presence={f.get('presence'):<7} "
                    f"hold={str(f.get('local_hold')).lower():<5} desk={desk.get('zone')}/{desk.get('status')} "
                    f"dial={f.get('dial_min')} {f.get('policy_time')} x{f.get('clock_scale')} "
                    f"rev={f.get('rev')}{extra}{notice}")
        elif k == "ack":
            lease = f" lease_id={f['lease_id']}" if "lease_id" in f else ""
            line = (f"board> ack  id={f.get('id')} ok={str(f.get('ok')).lower()} "
                    f"reason={f.get('reason')} rev={f.get('rev')}{lease}")
        elif k == "evt":
            extra = " ".join(f"{a}={b}" for a, b in f.items()
                             if a not in ("v", "kind", "boot", "seq", "type", "rev", "_rx", "_i"))
            if f.get("type") == "audio":
                line = f"board> evt  audio  >>> SPEAKER plays clip '{f.get('clip')}'"
            else:
                line = f"board> evt  {f.get('type')} {extra}".rstrip()
        else:
            return
        with self.lock:
            self.out(f"{self._ts()}    {line}")


def _require(cond: bool, what: str) -> None:
    if not cond:
        raise AssertionError(f"hero step failed: {what}")


def run_hero(link: HostLink, tr: Optional[Transcript] = None, pace: float = 1.0,
             reset: bool = True, chime: Optional[Callable[[], int]] = None) -> Dict[str, Any]:
    """Drive the hero flow; returns a summary (raises AssertionError if the board disagrees)."""
    tr = tr or Transcript()
    link.on_frame = tr.board
    m0 = link.mark()

    def pause(k: float = 1.0) -> None:
        time.sleep(max(0.0, pace * k))

    def cmd(action: str, role: str, **params: Any) -> Frame:
        ack = link.cmd_retry(action, role, **params)
        return ack

    # ---------------------------------------------------------------- setup (before the 3:00)
    tr.beat("setup", "Board power-on: unbound -> the host binds a fresh 128-bit session nonce")
    if reset:
        m = link.mark()
        _require(link.control({"reset": True})["ok"], "control reset")
        link.wait(lambda f: f.get("kind") == "evt" and f.get("type") == "boot", 5, m)
        nonce = link.bind()
    else:
        nonce = link.attach()
    tr.note(f"host: bound boot={nonce[:8]}... (ordinary command ids start at 2)")

    tr.beat("setup", "Director: empty, clean desk in front of the webcam -> capture the desk baseline")
    link.control({"obs": "none"})
    link.control({"desk": "clear"})
    deadline = time.monotonic() + 12
    while True:                                     # needs a complete REAL-time absence window
        ack = cmd("capture_baseline", "director", confirmed_clean=True)
        if ack.get("ok"):
            break
        _require(ack.get("reason") in ("not_fresh", "sensor_unknown") and time.monotonic() < deadline,
                 f"capture_baseline: {ack}")
        time.sleep(0.5)

    tr.beat("setup", f"Director: sync_policy booking 14:00-15:00 lend_ok, policy time {HERO_TIME}, x{HERO_SCALE}")
    m = link.mark()
    ack = cmd("sync_policy", "director", booking=HERO_BOOKING, policy=HERO_POLICY,
              policy_time=HERO_TIME, clock_scale=HERO_SCALE, epoch_s=int(time.time()))
    _require(ack.get("ok") is True, f"sync_policy {ack}")

    # ---------------------------------------------------------------- 0:00 - 0:35
    tr.beat("0:00", "Z.2.11b is booked 14:00-15:00. It's 14:13. It's empty. A student in the corridor needs 20 min.")
    offered = link.wait_state("OFFERED", 15, since=m)
    pause()
    tr.beat("0:15", "Cam 2 turns PURPLE: 'NICHT ABGEHOLT - UNCLAIMED - can be borrowed' + QR")
    tr.note(f"(board decided: presence={offered['presence']} over the real-time window, grace + "
            f"vacancy elapsed, lend_ok; color={offered.get('color')})")
    pause()

    # ---------------------------------------------------------------- 0:35 human veto
    tr.beat("0:35", "Human veto: the presenter presses the REAL BTN1 -> 'IN USE - someone is still here'")
    m = link.mark()
    link.control({"hw": "btn1"})
    link.wait_state("BOOKED_HELD", 5, since=m, extra=lambda f: f.get("local_hold") is True)
    pause()
    tr.note("the camera and timers can never clear that hold; the director clears it explicitly:")
    m = link.mark()
    ack = cmd("checkout", "director")
    _require(ack.get("ok") is True, f"director checkout {ack}")
    link.wait_state("OFFERED", 15, since=m, extra=lambda f: f.get("local_hold") is False)
    pause()

    # ---------------------------------------------------------------- 0:45 pot + borrow
    tr.beat("0:45", "The presenter turns the REAL potentiometer -> the duration ring follows 10/20/30")
    m = link.mark()
    for minutes in (30, 10, 20):
        link.control({"hw": "pot", "min": minutes})
        pause(0.4)
    link.wait_state("OFFERED", 3, since=m, extra=lambda f: f.get("dial_min") == 20)
    tr.note("borrower phone: terms 'interruptible - 5-min return notice' -> [Borrow 20 min] -> 'Requesting...'")
    m = link.mark()
    ack = cmd("borrow", "borrower", session="s-mira")          # duration omitted -> dial_min
    _require(ack.get("ok") is True and ack.get("lease_id"), f"borrow {ack}")
    lent = link.wait_state("LENT", 5, since=m)
    tr.note(f"phone shows success only now (board ack). Cam 2 BLUE: 'LENT - until {lent['lease']['until']} "
            f"- returns to booking holder'")
    pause(0.5)
    tr.note("a second phone tab tries to borrow too:")
    ack2 = cmd("borrow", "borrower", session="s-jonas")
    _require(ack2.get("ok") is False and ack2.get("reason") == "already_lent", f"2nd borrow {ack2}")
    pause()

    # ---------------------------------------------------------------- 1:10 sit down
    tr.beat("1:10", "The teammate sits down at the window desk with a bright umbrella -> 'IN USE (lent)'")
    m = link.mark()
    link.control({"obs": "person"})
    link.wait_state("LENT", 5, since=m, extra=lambda f: f.get("presence") == "person")
    pause(0.5)
    link.control({"desk": "changed", "zone": "window"})     # the umbrella lands on the window desk
    pause()

    # ---------------------------------------------------------------- 1:25 owner arrives
    m = link.mark()
    if chime is not None:
        tr.beat("1:25", "Leon taps 'I'm here' -> his phone plays the Sound Key chime at the door")
        payload = chime()
        _require(link.control({"key_payload": f"0x{payload:08x}"})["ok"], "key_payload")
        ok = link.wait_evt("key_ok", 5, since=m)
        tr.note(f"board verified the one-time code on-board (booking {ok.get('booking')}, window {ok.get('window')})")
    else:
        tr.beat("1:25", "Leon taps 'I'm here' (phone fallback, no presence proof)")
        ack = cmd("owner_arrived", "owner")
        _require(ack.get("ok") is True, f"owner_arrived {ack}")
    rn = link.wait_state("RETURN_NOTICE", 5, since=m)
    tr.note(f"speaker: 'The booking holder for 14:00 has arrived. Please wrap up within 5 minutes.' "
            f"notice_remaining_s={rn['notice_remaining_s']} (presence={rn['presence']})")
    pause()

    # ---------------------------------------------------------------- 1:45 climax
    tr.beat("1:45", "CLIMAX: the teammate taps 'I've left' and walks out of frame, LEAVING THE UMBRELLA")
    m_climax = link.mark()
    ack = cmd("borrower_left", "borrower", session="s-mira")
    _require(ack.get("ok") is True, f"borrower_left {ack}")
    link.control({"obs": "none"})
    link.wait_state("DESK_CHECK", 10, since=m_climax)
    clip = link.wait_evt("audio", 3, since=m_climax,
                         extra=lambda f: str(f.get("clip", "")).startswith("check_desk_"))
    tr.note(f"speaker: 'Moment! Bitte Fensterplatz pruefen - Please check the window desk!' (clip {clip['clip']})")
    pause()
    tr.beat("2:10", "They come back for the umbrella, take it, and leave again")
    link.control({"obs": "person"})
    pause(1.0)
    link.control({"desk": "clear"})
    pause(0.5)
    m = link.mark()
    link.control({"obs": "none"})
    ready = link.wait_state("OWNER_READY", 10, since=m)
    link.wait_evt("desk_resolved", 3, since=m_climax)
    tr.note("Cam 2: 'No change detected in checked zones - thanks'")

    # ---------------------------------------------------------------- 2:25 owner ready
    tr.beat("2:25", f"'OWNER READY - booking protected until {ready['booking']['end']}'")
    evts = link.events(since=m0)
    lease_min = round(lent["lease"]["remaining_s"] / 60)      # minutes lent instead of wasted
    resolved = [e for e in evts if e.get("type") == "desk_resolved"]
    conflicts = [e for e in evts if e.get("type") == "handover_check"]
    clips = [e.get("clip") for e in evts if e.get("type") == "audio"]
    tr.note(f"staff strip: {lease_min} min reclaimed - {len(resolved)} desk check resolved - "
            f"{len(conflicts)} conflicts (computed from board events)")
    last = link.last_state or ready
    tr.note(f"judge drawer: infer_ms={last.get('infer_ms')} mask_pct={last.get('mask_pct')} "
            f"sensor_age_ms={last.get('sensor_age_ms')} frame_id={last.get('frame_id')} "
            f"boot={str(last.get('boot'))[:8]}... seq={last.get('seq')} rev={last.get('rev')} "
            f"source={last.get('source')} scene={last.get('scene')}")
    tr.beat("2:40", "Close: every decision above was made by the board policy (here: the simulator, "
                    "source=simulator).")
    return {"boot": nonce, "final_state": ready["state"], "clips": clips,
            "refused": [e.get("reason") for e in evts if e.get("type") == "refused"],
            "reclaimed_min": lease_min, "desk_checks_resolved": len(resolved),
            "conflicts": len(conflicts), "lease_until": lent["lease"]["until"],
            "key_ok": len([e for e in evts if e.get("type") == "key_ok"])}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="HANDOVER hero demo against the board simulator")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7001)
    ap.add_argument("--ctl-port", type=int, default=7002)
    ap.add_argument("--spawn", action="store_true", help="start an in-process simulator on free ports")
    ap.add_argument("--pace", type=float, default=1.0, help="seconds between narration beats")
    ap.add_argument("--no-reset", action="store_true", help="adopt the running board instead of resetting it")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass
    srv = None
    chime = None
    host, port, ctl = args.host, args.port, args.ctl_port
    if args.spawn:
        from sim.server import ServerThread
        srv = ServerThread(frame_period_ms=200).start()
        host, port, ctl = "127.0.0.1", srv.port, srv.ctl_port
        print(f"# spawned simulator on {host}:{port} (control {ctl}); sound key: {srv.server.key_label}")
        key = srv.server.room_key
        if key is not None:
            from soundkey.py import codec
            chime = lambda: codec.make_payload(key, "Z.2.11b", HERO_BOOKING["id"], time.time())  # noqa: E731
    try:
        link = HostLink(host, port, ctl)
    except OSError as exc:
        print(f"# cannot connect to the simulator on {host}:{port}/{ctl}: {exc}\n"
              f"# start it first:  .venv\\Scripts\\python -m sim.server --no-console   (or use --spawn)")
        return 2
    tr = Transcript(lambda s: print(s, flush=True))
    try:
        summary = run_hero(link, tr, pace=args.pace, reset=not args.no_reset, chime=chime)
    except (AssertionError, TimeoutError) as exc:
        print(f"\n# HERO FAILED: {exc}", flush=True)
        return 1
    finally:
        link.close()
        if srv is not None:
            srv.stop()
    print(f"\n# HERO OK: {summary}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
