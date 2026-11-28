"""GET /api/events: SSE framing, event types state|ack|evt|bridge|request, replay,
CORS - once in-process (TestClient streaming) and once over real sockets
(uvicorn + a websockets fake bridge + an httpx stream, i.e. what a browser
EventSource and bridge/ actually see)."""
from __future__ import annotations

import json
import queue
import threading
import time

import httpx
import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect as ws_connect

from .conftest import (
    BOOT_A, BRIDGE_TOKEN, ROOM, TOK, ack_frame, act, bind, evt_frame, parse_sse_lines, state_frame,
    wait_for,
)


class SseReader:
    """Reads an SSE response on a thread into a queue of parsed events."""

    def __init__(self, line_iter):
        self.q: queue.Queue = queue.Queue()
        self.raw: list[str] = []
        self._lines = line_iter
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        def tap():
            for line in self._lines:
                self.raw.append(line)
                yield line
        try:
            for ev in parse_sse_lines(tap()):
                self.q.put(ev)
        except Exception as e:  # stream closed at teardown
            self.q.put({"event": "_closed", "error": repr(e)})

    def next(self, event: str | None = None, pred=None, timeout: float = 3.0) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise AssertionError(f"no SSE event {event!r} in time")
            ev = self.q.get(timeout=left)
            if (event is None or ev.get("event") == event) and (pred is None or pred(ev["data"])):
                return ev


# ---------------------------------------------------------------- in-process
def test_sse_emits_all_event_types_in_process(client, bridge):
    bind(client, bridge)
    with client.stream("GET", "/api/events") as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        sse = SseReader(r.iter_lines())
        # snapshot on connect
        assert sse.next("bridge")["data"]["bridge"] == "bound"
        snap = sse.next("state")
        assert snap["data"]["boot"] == BOOT_A and "id" not in snap

        bridge.frame(state_frame(BOOT_A, 81, 18, "OFFERED"))
        st = sse.next("state", lambda d: d["seq"] == 81)
        assert st["data"]["kind"] == "state" and int(st["id"]) > 0

        bridge.frame(evt_frame(BOOT_A, 82, "offer_open", rev=18))
        assert sse.next("evt")["data"]["type"] == "offer_open"

        rid = act(client, "borrow", "borrower", {"session": "s-tab1"}).json()["request_id"]
        pend = sse.next("request", lambda d: d["request_id"] == rid)
        assert pend["data"]["status"] == "pending" and pend["data"]["ok"] is None
        f = bridge.down()
        bridge.frame(ack_frame(BOOT_A, f["id"], 83, 19, lease_id="L1"))
        ack = sse.next("ack")
        assert ack["data"] == ack_frame(BOOT_A, f["id"], 83, 19, lease_id="L1")
        done = sse.next("request", lambda d: d["request_id"] == rid)
        assert done["data"]["status"] == "acked" and done["data"]["ok"] is True

        bridge.status("serial_lost", boot=BOOT_A)
        assert sse.next("bridge", lambda d: d["bridge"] == "serial_lost")["data"] == {"bridge": "serial_lost", "boot": BOOT_A}
        # ids strictly increase
        ids = [int(line[4:]) for line in sse.raw if line.startswith("id: ")]
        assert ids == sorted(ids) and len(ids) == len(set(ids))


def test_sse_board_reset_emits_failed_request(client, bridge):
    bind(client, bridge)
    with client.stream("GET", "/api/events") as r:
        sse = SseReader(r.iter_lines())
        rid = act(client, "still_here", "borrower").json()["request_id"]
        bridge.down()
        sse.next("request", lambda d: d["request_id"] == rid and d["status"] == "pending")
        bridge.status("board_unbound", boot="unbound")
        failed = sse.next("request", lambda d: d["request_id"] == rid and d["status"] != "pending")
        assert failed["data"]["status"] == "failed" and failed["data"]["reason"] == "board_reset"
        assert sse.next("bridge", lambda d: d["bridge"] == "board_unbound")


def test_sse_replays_after_last_event_id(client, bridge):
    bind(client, bridge)
    with client.stream("GET", "/api/events") as r:
        sse = SseReader(r.iter_lines())
        bridge.frame(evt_frame(BOOT_A, 81, "btn1", rev=18))
        first = sse.next("evt")
    # events that happen while the browser is disconnected
    bridge.frame(evt_frame(BOOT_A, 82, "dial", rev=18))
    bridge.frame(evt_frame(BOOT_A, 83, "btn2", rev=18))
    wait_for(lambda: client.app.state.hub.bus._next_id > int(first["id"]) + 2)
    with client.stream("GET", "/api/events", headers={"Last-Event-ID": first["id"]}) as r:
        sse = SseReader(r.iter_lines())
        got = [sse.next("evt")["data"]["type"], sse.next("evt")["data"]["type"]]
        assert got == ["dial", "btn2"]


# ---------------------------------------------------------------- real sockets
def test_live_server_bridge_sse_and_cors(live_server):
    base, wsbase = live_server["base"], live_server["ws"]

    # wrong bridge token is refused at the handshake
    with pytest.raises(InvalidStatus):
        ws_connect(f"{wsbase}/ws/bridge?token=wrong-token-wrong-token", open_timeout=5)

    with httpx.Client(base_url=base, timeout=5) as http, \
            ws_connect(f"{wsbase}/ws/bridge?token={BRIDGE_TOKEN}", open_timeout=5) as ws:
        # CORS preflight + simple request from the Vite dev port
        pre = http.options("/api/rooms", headers={"Origin": "http://localhost:5173",
                                                  "Access-Control-Request-Method": "POST",
                                                  "Access-Control-Request-Headers": "content-type"})
        assert pre.status_code == 200
        assert pre.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert "access-control-allow-origin" not in http.get(
            "/api/rooms", headers={"Origin": "http://evil.example"}).headers

        with http.stream("GET", "/api/events", headers={"Origin": "http://localhost:5173",
                                                       "Accept": "text/event-stream"}, timeout=None) as r:
            assert r.status_code == 200
            assert r.headers["content-type"].startswith("text/event-stream")
            assert r.headers["cache-control"] == "no-cache"
            assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
            sse = SseReader(r.iter_lines())
            # snapshot first: the bridge socket is open but has not reported the UART yet
            assert sse.next("bridge")["data"] == {"bridge": "ws_open"}

            # exactly what bridge/ sends for a fresh board startup
            ws.send(json.dumps({"dir": "up", "bridge": "connected"}))
            ws.send(json.dumps({"dir": "up", "bridge": "board_unbound", "boot": "unbound"}))
            ws.send(json.dumps({"dir": "up", "bridge": "bound", "boot": BOOT_A}))
            assert sse.next("bridge", lambda d: d["bridge"] == "bound")["data"]["boot"] == BOOT_A
            # the backend answers "bound" with its own query_state: id 2 of the fresh session
            probe = json.loads(ws.recv(timeout=5))["frame"]
            assert (probe["action"], probe["id"], probe["boot"], probe["role"]) == ("query_state", 2, BOOT_A, "staff")
            ws.send(json.dumps({"dir": "up", "rx_ts": 1, "frame": state_frame(BOOT_A, 1, 4, "OFFERED")}))
            ws.send(json.dumps({"dir": "up", "rx_ts": 1, "frame": ack_frame(BOOT_A, 2, 2, 4)}))
            assert sse.next("state", lambda d: d["seq"] == 1)["data"]["state"] == "OFFERED"
            assert sse.next("ack", lambda d: d["id"] == 2)

            r2 = http.post(f"/api/rooms/{ROOM}/actions",
                           json={"action": "borrow", "params": {"session": "s-tab1", "duration_s": 1200},
                                 "token": TOK["borrower"]})
            assert r2.status_code == 202, r2.text
            rid = r2.json()["request_id"]
            assert sse.next("request", lambda d: d["request_id"] == rid)["data"]["status"] == "pending"

            down = json.loads(ws.recv(timeout=5))
            assert down["dir"] == "down"
            cmd = down["frame"]
            assert (cmd["boot"], cmd["id"], cmd["expect_rev"], cmd["action"], cmd["role"]) == \
                (BOOT_A, 3, 4, "borrow", "borrower")

            ws.send(json.dumps({"dir": "up", "rx_ts": 2, "frame": ack_frame(BOOT_A, cmd["id"], 3, 5, lease_id="L1")}))
            assert sse.next("ack", lambda d: d["id"] == cmd["id"])["data"]["lease_id"] == "L1"
            done = sse.next("request", lambda d: d["request_id"] == rid and d["status"] != "pending")
            assert done["data"]["status"] == "acked"
            assert http.get(f"/api/requests/{rid}").json()["status"] == "acked"

            ws.send(json.dumps({"dir": "up", "rx_ts": 3, "frame": evt_frame(BOOT_A, 3, "lent", rev=5)}))
            assert sse.next("evt")["data"]["type"] == "lent"
    # the bridge socket closed -> the backend says so
    with httpx.Client(base_url=base, timeout=5) as http:
        wait_for(lambda: http.get("/api/health").json()["link"]["bridge"] == "disconnected", timeout=5)
