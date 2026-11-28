"""End-to-end smoke: the XIAO board role (host build, real time) over MQTT -> the REAL bridge
(bridge/serial_bridge.py --mqtt) -> the REAL backend (uvicorn backend.app) -> HTTP/SSE as the web app.

    .venv\\Scripts\\python esp32_velxio/tests/stack_smoke_mqtt.py

What stands in for Velxio: tests/out/hx_host.exe runs the sketch's portable code (hx_app + vision +
Sound Key + the v1.2 core); a paho client plays the sketch's PubSubClient (client id hx-<P>,
subscribes <P>/down QoS 1 BEFORE the board emits evt boot, publishes every line to <P>/up, retain
false). The broker is bridge/tests/fake_mqtt.py on 127.0.0.1 (no internet needed). Camera = the
demo images, microphone = the backend's own chime.wav (owner token). Backend: SOUNDKEY_DEV=1 = the
public test key, the same as the sketch default.
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time

import httpx
import paho.mqtt.client as mqtt

HERE = os.path.dirname(os.path.abspath(__file__))
ESP = os.path.dirname(HERE)
ROOT = os.path.dirname(ESP)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bridge", "tests"))

import hostboard as hb  # noqa: E402
from fake_mqtt import FakeMqttBroker  # noqa: E402

PY = sys.executable
RESULTS: list[tuple[bool, str, str]] = []


def check(name: str, cond, detail: str = "") -> bool:
    RESULTS.append((bool(cond), name, detail))
    print(f"{'PASS' if cond else 'FAIL'} {name}{(' :: ' + detail) if detail else ''}", flush=True)
    return bool(cond)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Broker(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.loop = asyncio.new_event_loop()
        self.ready = threading.Event()
        self.broker = FakeMqttBroker()

    def run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self.broker.start(0))
        self.ready.set()
        self.loop.run_forever()


class VirtualBoard:
    """hx_host.exe in real time + a paho client standing in for PubSubClient."""

    def __init__(self, broker_port: int, prefix: str):
        self.prefix = prefix
        self.lock = threading.Lock()
        self.p = None
        self.up_count = 0
        self.decoded = 0
        self.cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"hx-{prefix}", clean_session=True)
        self.cli.on_message = self._down
        self.subscribed = threading.Event()
        self.cli.on_subscribe = lambda *a, **k: self.subscribed.set()
        self.cli.connect("127.0.0.1", broker_port, keepalive=30)
        self.cli.loop_start()
        self.cli.subscribe(f"{prefix}/down", qos=1)

    def start(self, *pre: str):
        assert self.subscribed.wait(5), "no SUBACK"
        self.p = subprocess.Popen([hb.EXE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        threading.Thread(target=self._reader, daemon=True).start()
        for c in pre:
            self.write(c)
        self.write("@start")  # emits evt boot: only now, after the <P>/down SUBACK (as the sketch)
        threading.Thread(target=self._pump, daemon=True).start()

    def write(self, line: str):
        with self.lock:
            try:
                self.p.stdin.write(line + "\n")
                self.p.stdin.flush()
            except (OSError, ValueError):
                pass  # the harness has exited (end of the run)

    def _down(self, client, userdata, msg):
        for line in msg.payload.decode("utf-8", "replace").splitlines():
            if line.strip():
                self.write(line.strip())

    def _reader(self):
        for line in self.p.stdout:
            line = line.rstrip("\n")
            if line.startswith("{") or line.startswith("#"):
                self.cli.publish(f"{self.prefix}/up", line, qos=0, retain=False)
                self.up_count += 1
            elif line.startswith("@decoded"):
                self.decoded += 1

    def _pump(self):
        last = time.monotonic()
        while self.p and self.p.poll() is None:
            time.sleep(0.05)
            now = time.monotonic()
            ms = int((now - last) * 1000)
            if ms >= 10:
                self.write(f"@run {ms - ms % 10}")
                last += (ms - ms % 10) / 1000.0

    def img(self, name: str | None):
        self.write("@noimg" if name is None else f"@img {hb.frame(name)}")

    def stop(self):
        try:
            if self.p:
                self.write("@quit")
        except OSError:
            pass
        self.cli.loop_stop()


class Sse(threading.Thread):
    def __init__(self, base: str):
        super().__init__(daemon=True)
        self.base, self.items, self.lk = base, [], threading.Lock()
        self.connected = threading.Event()

    def run(self):
        with httpx.Client(timeout=None) as c, c.stream("GET", f"{self.base}/api/events") as r:
            self.connected.set()
            ev, data = None, []
            for line in r.iter_lines():
                if line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].strip())
                elif line == "" and ev:
                    try:
                        obj = json.loads("\n".join(data))
                    except ValueError:
                        obj = None
                    with self.lk:
                        self.items.append((time.time(), ev, obj))
                    ev, data = None, []

    def wait(self, pred, timeout: float, t0: float):
        end = time.time() + timeout
        while time.time() < end:
            with self.lk:
                items = [(t, e, d) for (t, e, d) in self.items if t >= t0]
            for _t, e, d in items:
                if isinstance(d, dict) and pred(e, d):
                    return d
            time.sleep(0.1)
        return None

    def board(self, pred, timeout: float, t0: float):
        return self.wait(lambda e, d: e == "state" and not d.get("fixture") and d.get("room") == "Z.2.11b" and pred(d), timeout, t0)

    def evt(self, type_: str, timeout: float, t0: float):
        return self.wait(lambda e, d: e == "evt" and d.get("type") == type_, timeout, t0)


def main() -> int:
    hb.build()
    if not os.path.exists(hb.frame("empty")):
        subprocess.run([PY, os.path.join(ESP, "tools", "make_demo_images.py")], check=True)
    prefix = secrets.token_hex(8)
    token = "esp32-velxio-smoke-" + secrets.token_hex(8)
    bport = free_port()
    br = Broker()
    br.start()
    br.ready.wait(5)
    mport = br.broker.port
    env = dict(os.environ, BRIDGE_TOKEN=token, SOUNDKEY_DEV="1", PYTHONIOENCODING="utf-8")
    env.pop("SOUNDKEY_ROOM_KEY_HEX", None)
    logs = os.path.join(HERE, "out")
    os.makedirs(logs, exist_ok=True)
    be_log = open(os.path.join(logs, "stack_backend.log"), "w", encoding="utf-8")
    bridge_log = open(os.path.join(logs, "stack_bridge.log"), "w", encoding="utf-8")
    backend = subprocess.Popen([PY, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", str(bport),
                                "--no-access-log"], cwd=ROOT, env=env, stdout=be_log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{bport}"
    for _ in range(100):
        try:
            if httpx.get(base + "/api/rooms", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.2)
    bridge_logs = os.path.join(logs, "bridge_logs")  # keep the bridge's own log out of bridge/logs
    os.makedirs(bridge_logs, exist_ok=True)
    bridge = subprocess.Popen([PY, os.path.join(ROOT, "bridge", "serial_bridge.py"), "--mqtt", f"127.0.0.1:{mport}",
                               "--topic-prefix", prefix, "--backend", f"ws://127.0.0.1:{bport}/ws/bridge",
                               "--log-dir", bridge_logs],
                              cwd=ROOT, env=env, stdout=bridge_log, stderr=subprocess.STDOUT)
    vb = VirtualBoard(mport, prefix)
    try:
        time.sleep(2.0)  # the bridge subscribes <P>/up and connects the backend
        http = httpx.Client(base_url=base, timeout=10)
        tokens = http.get("/api/demo/tokens").json()["tokens"]
        sse = Sse(base)
        sse.start()
        sse.connected.wait(5)

        def act(action, role, params=None, timeout=12.0):
            t0 = time.time()
            r = http.post("/api/rooms/Z.2.11b/actions", json={"action": action, "params": params or {}, "token": tokens[role]})
            if r.status_code != 202:
                return {"status": f"http_{r.status_code}", "reason": r.text[:200]}
            rid = r.json().get("request_id")
            return sse.wait(lambda e, d: e == "request" and d.get("request_id") == rid
                            and d.get("status") in ("acked", "refused", "failed"), timeout, t0) or {"status": "timeout"}

        # ------------------------------------------------ boot -> bind over MQTT
        t0 = time.time()
        vb.start(f"@img {hb.frame('empty')}", "@noise 3")
        s = sse.board(lambda d: isinstance(d.get("boot"), str) and len(d["boot"]) == 32, 20, t0)
        check("board boots unbound, the bridge binds it over MQTT (boot = 32-hex nonce on SSE)", s,
              json.dumps({k: s.get(k) for k in ("state", "color", "boot", "source")}) if s else "none")
        check("source label = camera_live_optical (heuristic adapter, diagnostics say so)",
              s and s.get("source") == "camera_live_optical")

        # ------------------------------------------------ hero sync
        t1 = time.time()
        r = http.post("/api/demo/scenario", json={"name": "hero", "reset": True, "token": tokens["director"]})
        check("POST /api/demo/scenario hero -> 202", r.status_code == 202, f"{r.status_code} {r.text[:120]}")
        s = sse.board(lambda d: d.get("booking") is not None and d.get("state") == "BOOKED_HELD", 20, t1)
        check("sync_policy acked -> BOOKED_HELD yellow, booking 7 (v1.2 frame: color/claimed/key)",
              s and s.get("color") == "yellow" and (s.get("booking") or {}).get("id") == 7 and "key" in s,
              json.dumps({k: s.get(k) for k in ("state", "color", "presence", "booking", "clock_scale")}) if s else "none")
        sse.board(lambda d: d.get("presence") == "none", 10, t1)
        time.sleep(1.0)
        out = act("capture_baseline", "director", {"confirmed_clean": True})
        check("capture_baseline (confirmed clean) acked by the board", out.get("status") == "acked", json.dumps(out)[:160])

        # ------------------------------------------------ no-show -> purple -> borrow
        em = sse.wait(lambda e, d: e == "email" and d.get("type") == "no_show_suspected", 40, t1)
        check("no_show_suspected from the board -> backend demo email", em, json.dumps(em)[:120] if em else "none")
        s = sse.board(lambda d: d.get("state") == "OFFERED", 70, t1)
        check("grace + vacancy over (x20) -> OFFERED purple", s and s.get("color") == "purple")
        out = act("borrow", "borrower", {"session": "s-mira", "duration_s": 1200})
        check("borrow s-mira acked -> LENT", out.get("status") == "acked", json.dumps(out)[:160])
        t2 = time.time()
        vb.img("person")
        s = sse.board(lambda d: d.get("state") == "LENT" and d.get("presence") == "person", 10, t2)
        check("Mira inside: presence person while LENT (red)", s and s.get("color") == "red")
        out = http.post("/api/demo/clock", json={"token": tokens["director"], "policy_time": (s or {}).get("policy_time") or "14:13",
                                                  "clock_scale": 1})
        check("demo clock x1 for the hand-back beats", out.status_code == 202, str(out.status_code))
        time.sleep(1.0)

        # ------------------------------------------------ beat 1: Sound Key through the board's PDM path
        wav = http.get("/api/soundkey/Z.2.11b/chime.wav", headers={"Authorization": f"Bearer {tokens['owner']}"})
        check("GET chime.wav (owner token) -> 2.44 s WAV", wav.status_code == 200 and len(wav.content) > 70000, str(wav.status_code))
        path = os.path.join(logs, "stack_chime.wav")
        with open(path, "wb") as fh:
            fh.write(wav.content)
        t3 = time.time()
        vb.write("@pcm " + path.replace("\\", "/"))
        ok = sse.evt("key_ok", 10, t3)
        check("chime decoded + verified ON THE BOARD -> evt key_ok", ok, json.dumps(ok)[:160] if ok else f"decoded={vb.decoded}")
        s = sse.board(lambda d: d.get("state") == "RETURN_NOTICE", 6, t3)
        check("key_ok while lent + person -> RETURN_NOTICE, claimed", s and s.get("claimed") is True,
              json.dumps({k: s.get(k) for k in ("state", "color", "notice_remaining_s", "claimed")}) if s else "none")
        time.sleep(2.0)
        t4 = time.time()
        vb.write("@pcm " + path.replace("\\", "/"))
        bad = sse.evt("key_bad", 10, t4)
        check("the same chime replayed -> key_bad replay", bad and bad.get("reason") == "replay", json.dumps(bad)[:160] if bad else "none")

        # ------------------------------------------------ beat 2: umbrella
        out = act("borrower_left", "borrower", {"session": "s-mira"})
        check("borrower_left acked", out.get("status") == "acked", json.dumps(out)[:120])
        t5 = time.time()
        vb.img("umbrella")
        s = sse.board(lambda d: d.get("state") == "DESK_CHECK", 15, t5)
        check("last-out + umbrella on the window desk -> DESK_CHECK coral, zone window",
              s and s.get("color") == "coral" and (s.get("desk") or {}).get("zone") == "window",
              json.dumps({k: s.get(k) for k in ("state", "color", "desk")}) if s else "none")
        vb.img("person")
        time.sleep(1.5)
        t6 = time.time()
        vb.img("empty")
        res = sse.evt("desk_resolved", 15, t6)
        check("she takes it and leaves -> desk_resolved by diff", res and res.get("by") == "diff", json.dumps(res)[:120] if res else "none")
        s = sse.board(lambda d: d.get("state") == "OWNER_READY", 10, t6)
        check("-> OWNER_READY (red, claimed, booking protected)", s and s.get("color") == "red" and s.get("claimed") is True)
        diag = None
        newest = max((os.path.join(bridge_logs, f) for f in os.listdir(bridge_logs)), key=os.path.getmtime)
        for line in open(newest, encoding="utf-8", errors="replace"):
            if '"algorithm":"heuristic"' in line and prefix:
                diag = line.strip()
        check("bridge log carries the '# {\"diag\":\"vision\",\"algorithm\":\"heuristic\"...}' line", diag, (diag or "none")[:120])
    finally:
        try:
            vb.stop()
        except Exception as e:  # never leave the bridge/backend running
            print("cleanup:", e)
        bridge.terminate()
        backend.terminate()
        for p in (bridge, backend):
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        be_log.close()
        bridge_log.close()
    passed = sum(1 for ok, _, _ in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} PASS (prefix {prefix}, broker 127.0.0.1:{mport}, backend :{bport}); "
          f"MQTT up messages from the board: {vb.up_count}")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
