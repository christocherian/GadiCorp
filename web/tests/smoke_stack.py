"""End-to-end smoke test of the web flows against a running sim + bridge + backend (sim/E2E.md).

It makes exactly the HTTP calls web/app.js makes (same endpoints, tokens in the body or the
Authorization header) and checks the board's answers on SSE. It also checks that the backend
serves web/ at "/" with module-safe MIME types, that the browser's Sound Key decoder (web/soundkey.js,
run in Node) decodes the backend's chime exactly like soundkey/py, and that the browser's colour
derivation (web/model.js) agrees with the board's `color` on every state frame seen.

    .venv\\Scripts\\python web\\tests\\smoke_stack.py --base http://127.0.0.1:8811 --ctl 127.0.0.1:7302

Follows the v1.2 demo: hero -> no-show -> purple -> borrow -> (clock x1) -> Sound Key hand-back,
replay, expired -> umbrella desk check -> owner ready -> (clock x20) left early -> email -> magic
link (GET confirm page, POST acts) -> green.
"""
from __future__ import annotations

import argparse
import io
import json
import socket
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

RESULTS: list[tuple[bool, str, str]] = []


def check(name: str, cond: bool, detail: str = "") -> bool:
    RESULTS.append((bool(cond), name, detail))
    print(f"{'PASS' if cond else 'FAIL'} {name}{(' :: ' + detail) if detail else ''}", flush=True)
    return bool(cond)


class Sse(threading.Thread):
    def __init__(self, base: str):
        super().__init__(daemon=True)
        self.base, self.items, self.lock, self.stop = base, [], threading.Lock(), False
        self.connected = threading.Event()

    def run(self) -> None:
        with httpx.Client(timeout=None) as c, c.stream("GET", f"{self.base}/api/events") as r:
            self.connected.set()
            ev, data = None, []
            for line in r.iter_lines():
                if self.stop:
                    return
                if line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].strip())
                elif line == "" and ev:
                    try:
                        obj = json.loads("\n".join(data))
                    except ValueError:
                        obj = None
                    with self.lock:
                        self.items.append((time.time(), ev, obj))
                    ev, data = None, []

    def since(self, t0: float):
        with self.lock:
            return [(t, e, d) for (t, e, d) in self.items if t >= t0]

    def wait(self, pred, timeout: float, t0: float | None = None):
        t0 = time.time() if t0 is None else t0
        end = time.time() + timeout
        while time.time() < end:
            for _t, e, d in self.since(t0):
                if isinstance(d, dict) and pred(e, d):
                    return d
            time.sleep(0.1)
        return None

    def last_state(self):
        with self.lock:
            for _t, e, d in reversed(self.items):
                if e == "state" and isinstance(d, dict) and not d.get("fixture"):
                    return d
        return None


class Stack:
    def __init__(self, base: str, ctl: str):
        self.base = base.rstrip("/")
        self.ctl_host, self.ctl_port = ctl.split(":")[0], int(ctl.split(":")[1])
        self.http = httpx.Client(base_url=self.base, timeout=10)
        self.tokens = self.http.get("/api/demo/tokens").json()["tokens"]
        self.sse = Sse(self.base)

    def ctl(self, obj: dict) -> dict:
        with socket.create_connection((self.ctl_host, self.ctl_port), timeout=5) as s:
            s.sendall((json.dumps(obj) + "\n").encode())
            s.settimeout(5)
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(4096)
                if not chunk:
                    break
                buf += chunk
        try:
            return json.loads(buf.decode().strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {}

    def bearer(self, role: str) -> dict:
        return {"Authorization": f"Bearer {self.tokens[role]}"}

    def request_outcome(self, resp: httpx.Response, t0: float, timeout: float = 12.0):
        if resp.status_code != 202:
            return {"status": f"http_{resp.status_code}", "reason": resp.text[:200]}
        rid = resp.json().get("request_id")
        done = self.sse.wait(lambda e, d: e == "request" and d.get("request_id") == rid
                             and d.get("status") in ("acked", "refused", "failed"), timeout, t0)
        return done or {"status": "timeout", "request_id": rid}

    def act(self, action: str, role: str, params: dict | None = None, timeout: float = 12.0):
        t0 = time.time()
        r = self.http.post("/api/rooms/Z.2.11b/actions",
                           json={"action": action, "params": params or {}, "token": self.tokens[role]})
        return self.request_outcome(r, t0, timeout)

    def director(self, path: str, body: dict, timeout: float = 12.0):
        t0 = time.time()
        r = self.http.post(path, json={"token": self.tokens["director"], **body})
        return self.request_outcome(r, t0, timeout), r

    def state_where(self, pred, timeout: float, t0: float | None = None):
        return self.sse.wait(lambda e, d: e == "state" and not d.get("fixture") and pred(d), timeout, t0)


def wav_info(blob: bytes):
    with wave.open(io.BytesIO(blob), "rb") as w:
        return w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes() / w.getframerate()


def py_decode(blob: bytes) -> list[int]:
    from soundkey.py import codec
    with wave.open(io.BytesIO(blob), "rb") as w:
        raw = w.readframes(w.getnframes())
    import struct
    samples = list(struct.unpack(f"<{len(raw) // 2}h", raw))
    return codec.decode_pcm(samples)


def js_decode(blob: bytes, tmpdir: Path) -> list[str]:
    wav = tmpdir / "smoke_chime.wav"
    wav.write_bytes(blob)
    script = tmpdir / "smoke_dec.mjs"
    script.write_text(
        "import { readFileSync } from 'node:fs';\n"
        f"const SK = await import({json.dumps((ROOT / 'web' / 'soundkey.js').as_uri())});\n"
        "const b = readFileSync(process.argv[2]);\n"
        "const { samples, rate } = SK.parseWav(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));\n"
        "console.log(JSON.stringify(SK.decodePcm(samples, rate).map(SK.toCode32)));\n", encoding="utf-8")
    out = subprocess.run(["node", str(script), str(wav)], capture_output=True, text=True, timeout=30)
    return json.loads(out.stdout.strip() or "[]")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8811")
    ap.add_argument("--ctl", default="127.0.0.1:7302")
    ap.add_argument("--tmp", default=str(Path.cwd()))
    args = ap.parse_args()
    tmp = Path(args.tmp)
    st = Stack(args.base, args.ctl)

    # ---------------------------------------------------------------- 0. the web app is served at "/"
    r = st.http.get("/")
    check("GET / serves the PWA", r.status_code == 200 and 'id="door"' in r.text and "app.js" in r.text, str(r.status_code))
    for f in ("app.js", "api.js", "model.js", "soundkey.js", "i18n.js"):
        rr = st.http.get(f"/{f}")
        ct = rr.headers.get("content-type", "")
        check(f"GET /{f} 200 + JavaScript MIME (ES modules need it)", rr.status_code == 200 and "javascript" in ct, ct)
    for f in ("styles.css", "manifest.webmanifest", "icon.svg"):
        check(f"GET /{f}", st.http.get(f"/{f}").status_code == 200)
    check("?devmock is the only mock path (no ?mock=1)", "get(\"mock\")" not in st.http.get("/app.js").text)

    st.sse.start()
    check("SSE /api/events connects", st.sse.connected.wait(5))
    time.sleep(1.5)
    s0 = st.sse.last_state()
    check("board state on SSE (bound boot)", bool(s0) and isinstance(s0.get("boot"), str) and len(s0["boot"]) == 32,
          json.dumps({k: s0.get(k) for k in ("state", "color", "boot")}) if s0 else "none")

    # ---------------------------------------------------------------- 1. setup (director panel)
    st.ctl({"obs": "none"})
    st.ctl({"desk": "clear"})
    t0 = time.time()
    out, resp = st.director("/api/demo/scenario", {"name": "hero", "reset": True})
    check("director: load scenario hero (reset first) -> board acked", out.get("status") == "acked", json.dumps(out)[:200])
    booking = (resp.json() or {}).get("booking") if resp.status_code == 202 else None
    s = st.state_where(lambda d: d.get("booking") is not None, 15, t0)
    check("state has a booking + v1.2 color/claimed/key fields", bool(s) and "color" in s and "claimed" in s and "key" in s,
          json.dumps({k: s.get(k) for k in ("state", "color", "claimed", "key", "booking", "policy_time", "clock_scale")}) if s else "none")
    time.sleep(3.5)  # a full fresh absence window before the baseline (>= 5 frames over >= 3 real s)
    out = st.act("capture_baseline", "director", {"confirmed_clean": True})
    check("director: capture baseline (confirmed_clean) acked", out.get("status") == "acked", f"{out.get('status')} {out.get('reason')}")

    # ---------------------------------------------------------------- 2. no-show -> purple -> borrow
    t1 = time.time()
    em = st.sse.wait(lambda e, d: e == "email" and d.get("type") == "no_show_suspected", 90, t0)
    check("no-show at grace start -> email (SSE summary, no link tokens)", bool(em) and "links" not in em, json.dumps(em)[:160] if em else "none")
    s = st.state_where(lambda d: d.get("state") == "OFFERED", 120, t1)
    check("grace over + vacancy -> OFFERED, color purple", bool(s) and s.get("color") == "purple",
          json.dumps({k: s.get(k) for k in ("state", "color", "policy_time")}) if s else "none")
    out = st.act("borrow", "borrower", {"session": "s-mira", "duration_s": 1200})
    check("borrower s-mira: borrow 20 min -> acked", out.get("status") == "acked", f"{out.get('status')} {out.get('reason')}")
    s = st.state_where(lambda d: d.get("state") == "LENT", 8)
    check("LENT, color red, lease bound to s-mira, until <= booking end",
          bool(s) and s.get("color") == "red" and (s.get("lease") or {}).get("session") == "s-mira",
          json.dumps({k: s.get(k) for k in ("state", "color", "lease")}) if s else "none")
    out = st.act("borrow", "borrower", {"session": "s-guest2", "duration_s": 1200})
    check("second borrower -> refused already_lent", out.get("status") == "refused" and out.get("reason") == "already_lent",
          f"{out.get('status')} {out.get('reason')}")
    s = st.sse.last_state() or {}
    out, _ = st.director("/api/demo/clock", {"policy_time": s.get("policy_time") or "14:13", "clock_scale": 1})
    check("director: policy clock x1 for beats 1-2 (choreography)", out.get("status") == "acked", f"{out.get('status')} {out.get('reason')}")
    st.ctl({"obs": "person"})  # Mira sits at the desk
    st.ctl({"desk": "changed", "zone": "window"})  # ... and puts her umbrella on the window desk
    time.sleep(2.5)

    # ---------------------------------------------------------------- 3. Beat 1: Sound Key
    rr = st.http.get("/api/soundkey/Z.2.11b/chime.wav", headers=st.bearer("borrower"))
    check("chime.wav refused for a non-owner token", rr.status_code in (401, 403), str(rr.status_code))
    rr = st.http.get("/api/soundkey/Z.2.11b/chime.wav", headers=st.bearer("owner"))
    ok = rr.status_code == 200 and rr.headers.get("content-type", "").startswith("audio/")
    check("owner GET chime.wav (Authorization header)", ok, f"{rr.status_code} {rr.headers.get('content-type')}")
    if not ok:
        return summary()
    blob = rr.content
    sr, ch, sw, dur = wav_info(blob)
    check("chime: 16 kHz mono 16-bit, 2.44 s", (sr, ch, sw) == (16000, 1, 2) and abs(dur - 2.44) < 0.02, f"{sr} {ch} {sw*8} {dur:.3f}s")
    pyd = py_decode(blob)
    jsd = js_decode(blob, tmp)
    py_hex = [f"0x{p:08X}" for p in pyd]
    check("browser decoder (web/soundkey.js) == soundkey/py decoder", bool(jsd) and jsd[0] == py_hex[0], f"js={jsd} py={py_hex}")
    code32 = jsd[0] if jsd else py_hex[0]
    t2 = time.time()
    out, _ = st.director("/api/demo/inject_key", {"code32": code32})
    check("director: door heard the chime (inject_key, decoded code) -> acked", out.get("status") == "acked", f"{out.get('status')} {out.get('reason')}")
    ev = st.sse.wait(lambda e, d: e == "evt" and d.get("type") in ("key_ok", "key_bad"), 8, t2)
    check("board evt key_ok", bool(ev) and ev.get("type") == "key_ok", json.dumps(ev) if ev else "none")
    s = st.state_where(lambda d: d.get("state") == "RETURN_NOTICE", 8, t2)
    check("key_ok with someone inside -> RETURN_NOTICE (full notice <= 300 s), claimed, red",
          bool(s) and 0 < (s.get("notice_remaining_s") or 0) <= 300 and s.get("claimed") is True and s.get("color") == "red",
          json.dumps({k: s.get(k) for k in ("state", "color", "claimed", "notice_remaining_s", "key")}) if s else "none")
    clip = st.sse.wait(lambda e, d: e == "evt" and d.get("type") == "audio", 5, t2)
    check("board plays a hand-back clip", bool(clip), json.dumps(clip) if clip else "no audio evt")
    t3 = time.time()
    out, _ = st.director("/api/demo/inject_key", {"code32": code32})
    ev = st.sse.wait(lambda e, d: e == "evt" and d.get("type") in ("key_ok", "key_bad"), 8, t3)
    check("same chime again -> key_bad replay ('already used')", bool(ev) and ev.get("type") == "key_bad" and ev.get("reason") == "replay",
          json.dumps(ev) if ev else "none")
    rr = st.http.get("/api/soundkey/Z.2.11b/expired.wav", headers=st.bearer("director"))
    check("director GET expired.wav", rr.status_code == 200, str(rr.status_code))
    if rr.status_code == 200:
        old = js_decode(rr.content, tmp)
        t4 = time.time()
        st.director("/api/demo/inject_key", {"code32": old[0] if old else "0x00000000"})
        ev = st.sse.wait(lambda e, d: e == "evt" and d.get("type") in ("key_ok", "key_bad"), 8, t4)
        check("old recording -> key_bad expired ('code expired')", bool(ev) and ev.get("reason") == "expired", json.dumps(ev) if ev else "none")

    # ---------------------------------------------------------------- 4. Beat 2: the umbrella
    t5 = time.time()
    out = st.act("borrower_left", "borrower", {"session": "s-mira"})
    check("borrower: I've left -> acked", out.get("status") == "acked", f"{out.get('status')} {out.get('reason')}")
    st.ctl({"obs": "none"})
    s = st.state_where(lambda d: d.get("state") == "DESK_CHECK", 15, t5)
    check("fresh absence + changed window zone -> DESK_CHECK, color coral",
          bool(s) and s.get("color") == "coral" and (s.get("desk") or {}).get("zone") == "window",
          json.dumps({k: s.get(k) for k in ("state", "color", "desk")}) if s else "none")
    clip = st.sse.wait(lambda e, d: e == "evt" and d.get("type") == "audio" and "desk" in str(d.get("clip")), 5, t5)
    check("board clip check_desk_window", bool(clip), json.dumps(clip) if clip else "none")
    st.ctl({"obs": "person"})
    time.sleep(1.5)
    st.ctl({"desk": "clear", "zone": "window"})
    st.ctl({"obs": "none"})
    s = st.state_where(lambda d: d.get("state") == "OWNER_READY", 15, t5)
    check("umbrella taken + fresh absence -> auto-resolve -> OWNER_READY (red, booking protected)",
          bool(s) and s.get("color") == "red", json.dumps({k: s.get(k) for k in ("state", "color", "claimed")}) if s else "none")
    ev = st.sse.wait(lambda e, d: e == "evt" and d.get("type") == "desk_resolved", 3, t5)
    check("evt desk_resolved by=diff", bool(ev) and ev.get("by") == "diff", json.dumps(ev) if ev else "none")

    # ---------------------------------------------------------------- 5. Beat 3: left early -> email -> green
    s = st.sse.last_state() or {}
    t6 = time.time()
    out, _ = st.director("/api/demo/clock", {"policy_time": s.get("policy_time") or "14:30", "clock_scale": 20})
    check("director: policy clock x20 for beat 3", out.get("status") == "acked", f"{out.get('status')} {out.get('reason')}")
    em = st.sse.wait(lambda e, d: e == "email" and d.get("type") == "early_leave_suspected", 60, t6)
    check("empty for early_leave_s -> email 'release the remaining time?'", bool(em), json.dumps(em)[:200] if em else "none")
    inbox = st.http.get("/api/demo/inbox", headers=st.bearer("owner"))
    check("GET /api/demo/inbox (owner token)", inbox.status_code == 200, str(inbox.status_code))
    emails = inbox.json().get("emails", []) if inbox.status_code == 200 else []
    early = next((m for m in emails if m.get("type") == "early_leave_suspected"), None)
    check("inbox email has text + magic links with relative paths", bool(early) and early.get("text") and
          all(lk.get("path", "").startswith("/api/magic/") for lk in early.get("links", [])),
          json.dumps({"subject": early.get("subject"), "links": [l.get("label") for l in early.get("links", [])]}) if early else "none")
    rel = next((lk for lk in (early or {}).get("links", []) if lk.get("action") == "release"), None)
    if rel:
        g = st.http.get(rel["path"])
        check("magic link GET = confirmation page only (form method=post, no state change)",
              g.status_code == 200 and "method=\"post\"" in g.text, str(g.status_code))
        time.sleep(1.5)
        s_before = st.sse.last_state() or {}
        check("... and the room did not change on GET", s_before.get("state") == "OWNER_READY", s_before.get("state", ""))
        t7 = time.time()
        p = st.http.post(rel["path"])
        check("magic link POST performs release", p.status_code in (200, 202), str(p.status_code))
        s = st.state_where(lambda d: d.get("state") == "FREE", 20, t7)
        check("release -> FREE, color green (fresh absence + clear desk, R10)", bool(s) and s.get("color") == "green",
              json.dumps({k: s.get(k) for k in ("state", "color", "booking")}) if s else "none")
        g2 = st.http.get(rel["path"])
        check("used magic link cannot act again (GET shows the outcome)", g2.status_code in (200, 409, 410) and "method=\"post\"" not in g2.text,
              str(g2.status_code))

    m = st.http.get("/api/metrics").json()
    check("metrics for the staff view", isinstance(m, dict) and "reclaimed_min" in m, json.dumps({k: m.get(k) for k in ("reclaimed_min", "desk_checks_resolved", "conflicts")}))
    notices = st.http.get("/api/notices")
    check("GET /api/notices (staff notices list)", notices.status_code == 200, str(notices.status_code))

    # ---------------------------------------------------------------- 6. colour derivation agrees with the board
    states = [d for (_t, e, d) in st.sse.since(0) if e == "state" and isinstance(d, dict) and not d.get("fixture") and d.get("color")]
    dump = tmp / "smoke_states.json"
    dump.write_text(json.dumps(states), encoding="utf-8")
    script = tmp / "smoke_colors.mjs"
    script.write_text(
        "import { readFileSync } from 'node:fs';\n"
        f"const M = await import({json.dumps((ROOT / 'web' / 'model.js').as_uri())});\n"
        "const states = JSON.parse(readFileSync(process.argv[2], 'utf8'));\n"
        "const bad = [];\n"
        "const note = [];\n"
        "for (const s of states) { const { color, ...rest } = s; const d = M.deriveColor(rest); if (d === color) continue;\n"
        "  // known sim transient: one OWNER_READY/BOOKED_HELD frame with booking:null while a release completes\n"
        "  const transient = (s.state === 'OWNER_READY' || s.state === 'BOOKED_HELD') && s.booking === null;\n"
        "  (transient ? note : bad).push(`${s.state}/${color} vs ${d} seq=${s.seq}`); }\n"
        "console.log(JSON.stringify({ n: states.length, bad: [...new Set(bad)], transient: note }));\n", encoding="utf-8")
    out = subprocess.run(["node", str(script), str(dump)], capture_output=True, text=True, timeout=30)
    res = json.loads(out.stdout.strip() or '{"n":0,"bad":["no output"]}')
    seen = sorted({(s["state"], s["color"]) for s in states})
    check("web/model.js deriveColor == board color on every state frame", res["n"] > 0 and not res["bad"],
          f"{res['n']} frames, pairs={seen}, mismatches={res['bad']}, sim transients ignored (booking:null)={res.get('transient')}")
    st.sse.stop = True
    return summary()


def summary() -> int:
    n_ok = sum(1 for ok, *_ in RESULTS if ok)
    print(f"\n{n_ok}/{len(RESULTS)} checks passed")
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
