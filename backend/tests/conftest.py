"""Shared test helpers: an app per test, a fake bridge on the TestClient WebSocket,
board-frame builders and a live uvicorn server for real-socket SSE tests."""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
from pathlib import Path

import anyio
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from starlette.testclient import TestClient  # noqa: E402

from backend.app import create_app  # noqa: E402
from backend.config import Settings  # noqa: E402

ROOM = "Z.2.11b"
BOOT_A = "9f2c" + "0" * 27 + "a"
BOOT_B = "b" * 32
TOK = Settings.for_tests().role_tokens  # role -> token
BRIDGE_TOKEN = Settings.for_tests().bridge_token


def state_frame(boot: str, seq: int, rev: int, state: str = "OFFERED", **kw) -> dict:
    f = {
        "v": 1, "kind": "state", "room": ROOM, "boot": boot, "seq": seq, "rev": rev,
        "state": state, "presence": "none", "source": "injected_observation", "scene": "na",
        "sensor_age_ms": 120, "frame_id": 1000 + seq, "mask_pct": 0.0, "local_hold": False,
        "booking": {"start": "14:00", "end": "15:00", "lend_ok": True},
        "lease": None, "notice_remaining_s": 0, "desk": {"zone": "none", "status": "clear"},
        "dial_min": 20, "policy_time": "14:13", "clock_scale": 20, "eco": False, "infer_ms": 68,
    }
    f.update(kw)
    return f


def ack_frame(boot: str, cmd_id: int, seq: int, rev: int, ok: bool = True, reason: str = "accepted", **kw) -> dict:
    f = {"v": 1, "kind": "ack", "boot": boot, "id": cmd_id, "ok": ok, "reason": reason, "seq": seq, "rev": rev}
    f.update(kw)
    return f


def evt_frame(boot: str, seq: int, type_: str, rev: int = 0, **kw) -> dict:
    f = {"v": 1, "kind": "evt", "boot": boot, "seq": seq, "type": type_, "rev": rev}
    f.update(kw)
    return f


def wait_for(pred, timeout: float = 3.0, interval: float = 0.02):
    deadline = time.monotonic() + timeout
    while True:
        v = pred()
        if v:
            return v
        if time.monotonic() > deadline:
            raise AssertionError("condition not reached in time")
        time.sleep(interval)


class FakeBridge:
    """Plays bridge/ on the TestClient WebSocket: sends up messages, reads down frames."""

    def __init__(self, ws):
        self.ws = ws
        self.seq = 0

    def up(self, msg: dict) -> None:
        self.ws.send_text(json.dumps(msg))

    def status(self, status: str, boot: str | None = None) -> None:
        m = {"dir": "up", "bridge": status}
        if boot is not None:
            m["boot"] = boot
        self.up(m)

    def frame(self, f: dict) -> None:
        self.up({"dir": "up", "rx_ts": int(time.time() * 1000), "frame": f})

    def down(self, timeout: float = 2.0) -> dict:
        async def _recv():
            with anyio.fail_after(timeout):
                return await self.ws._send_rx.receive()
        msg = self.ws.portal.call(_recv)
        assert msg["type"] == "websocket.send", msg
        data = json.loads(msg["text"])
        assert data["dir"] == "down"
        return data["frame"]

    def no_down(self, timeout: float = 0.3) -> bool:
        try:
            f = self.down(timeout)
        except TimeoutError:
            return True
        raise AssertionError(f"unexpected down frame {f}")


@pytest.fixture
def settings():
    return Settings.for_tests()


@pytest.fixture
def client(settings):
    app = create_app(settings)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def bridge(client):
    with client.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
        yield FakeBridge(ws)


def bind(client, bridge: FakeBridge, boot: str = BOOT_A, rev: int = 18, seq: int = 80, state: str = "OFFERED",
         ack_probe: bool = True) -> dict:
    """What bridge/ sends for a fresh board startup (README: connected, board_unbound, bound
    before the frame carrying the nonce), then the board's first bound state frame.
    The backend answers "bound" with its own query_state probe (id 2 of the fresh session);
    by default the fake board acks it. Returns the probe frame."""
    bridge.status("connected")
    bridge.status("board_unbound", boot="unbound")
    bridge.status("bound", boot=boot)
    bridge.frame(state_frame(boot, seq, rev, state))
    probe = bridge.down()
    assert probe["action"] == "query_state" and probe["boot"] == boot and probe["id"] == 2, probe
    if ack_probe:
        bridge.frame(ack_frame(boot, probe["id"], seq, rev))  # ack seq is not used by the backend

    def ready():
        link = client.get(f"/api/rooms/{ROOM}").json()["link"]
        if link["rev"] != rev or link["boot"] != boot:
            return False
        if not ack_probe:
            return True
        reqs = client.get("/api/requests?limit=500").json()
        return any(r["boot"] == boot and r["cmd_id"] == probe["id"] and r["status"] == "acked" for r in reqs)
    wait_for(ready)
    return probe


def probe_request(client, boot: str, cmd_id: int) -> dict:
    reqs = client.get("/api/requests?limit=500").json()
    return next(r for r in reqs if r["boot"] == boot and r["cmd_id"] == cmd_id)


def act(client, action: str, role: str, params: dict | None = None, room: str = ROOM):
    return client.post(f"/api/rooms/{room}/actions",
                       json={"action": action, "params": params or {}, "token": TOK[role]})


def get_req(client, rid: int) -> dict:
    return client.get(f"/api/requests/{rid}").json()


# ---------------------------------------------------------------- live server
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live_server():
    import uvicorn

    settings = Settings.for_tests()
    app = create_app(settings)
    port = free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning",
                            timeout_graceful_shutdown=1, lifespan="on")
    server = uvicorn.Server(config)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    wait_for(lambda: server.started, timeout=10)
    try:
        yield {"base": f"http://127.0.0.1:{port}", "ws": f"ws://127.0.0.1:{port}", "app": app}
    finally:
        server.should_exit = True
        th.join(timeout=10)


def parse_sse_lines(lines):
    """Yield dicts {id, event, data} from an iterator of SSE text lines."""
    ev: dict = {}
    for line in lines:
        if line == "":
            if "event" in ev or "data" in ev:
                if "data" in ev:
                    ev["data"] = json.loads(ev["data"])
                yield ev
            ev = {}
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field in ("event", "id", "retry"):
            ev[field] = value
        elif field == "data":
            ev["data"] = ev.get("data", "") + value


# ---------------------------------------------------------------- v1.2 helpers
BOOKING7 = {"id": 7, "start": "14:00", "end": "15:00", "lend_ok": True}
BOOKING8 = {"id": 8, "start": "15:00", "end": "16:00", "lend_ok": True}


def state12(boot: str, seq: int, rev: int, state: str = "BOOKED_HELD", **kw) -> dict:
    """A v1.1/v1.2 state frame: booking with id, claimed, color, key."""
    f = state_frame(boot, seq, rev, state, booking=dict(BOOKING7), policy_time="14:05", claimed=False,
                    color="yellow", key={"last": "none", "at_ms": 0})
    f.update(kw)
    return f


def hub_of(client):
    return client.app.state.hub


def make_client(**overrides):
    """An app + TestClient with Settings.for_tests(**overrides); use as a context manager."""
    return TestClient(create_app(Settings.for_tests(**overrides)))


def hero_synced(client, bridge: FakeBridge, boot: str = BOOT_A, seq: int = 100, rev: int = 20,
                state: str = "BOOKED_HELD", policy_time: str = "14:00", **frame_kw) -> dict:
    """POST the hero scenario, ack the sync_policy, send a v1.2 state frame. Returns the sync frame."""
    r = client.post("/api/demo/scenario", json={"name": "hero", "policy_time": "14:00", "token": TOK["director"]})
    assert r.status_code == 202, r.text
    f = bridge.down()
    assert f["action"] == "sync_policy", f
    bridge.frame(ack_frame(boot, f["id"], seq, rev))
    bridge.frame(state12(boot, seq + 1, rev, state, policy_time=policy_time, **frame_kw))
    hub = hub_of(client)
    wait_for(lambda: hub.campus.session_synced and hub.state_seq == seq + 1)
    return f


def downs(bridge: FakeBridge, timeout: float = 0.6) -> list[dict]:
    """Every down frame that arrives within the next `timeout` seconds (a fixed window)."""
    out = []
    deadline = time.monotonic() + timeout
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return out
        try:
            out.append(bridge.down(left))
        except TimeoutError:
            return out


def down_action(bridge: FakeBridge, action: str, timeout: float = 3.0) -> dict:
    """The next down frame with this action (skips others, e.g. periodic time_sync)."""
    deadline = time.monotonic() + timeout
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            raise AssertionError(f"no down frame {action!r} in time")
        f = bridge.down(left)
        if f["action"] == action:
            return f
