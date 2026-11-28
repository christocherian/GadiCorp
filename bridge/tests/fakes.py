"""Test doubles: a fake board (TCP server, like sim/) and a fake backend (WebSocket server)."""
from __future__ import annotations

import asyncio
import contextlib
import json
import time

from websockets.asyncio.server import serve

ROOM = "Z.2.11b"


def state(boot: str, seq: int = 1, rev: int = 1, st: str = "CHECKING", **extra) -> dict:
    f = {"v": 1, "kind": "state", "room": ROOM, "boot": boot, "seq": seq, "rev": rev, "state": st,
         "presence": "unknown", "source": "simulator", "scene": "na", "sensor_age_ms": 0,
         "frame_id": seq, "mask_pct": 0.0, "local_hold": False}
    f.update(extra)
    return f


def evt_boot(seq: int = 0) -> dict:
    return {"v": 1, "kind": "evt", "boot": "unbound", "seq": seq, "type": "boot", "rev": 0}


async def poll(pred, timeout: float = 3.0, interval: float = 0.01):
    deadline = time.monotonic() + timeout
    while True:
        r = pred()
        if r:
            return r
        if time.monotonic() > deadline:
            raise AssertionError("timed out waiting for condition")
        await asyncio.sleep(interval)


class FakeBoard:
    """TCP server standing in for the board / simulator. Records every line the bridge writes."""

    def __init__(self):
        self.server = None
        self.port = None
        self._conns: asyncio.Queue = asyncio.Queue()
        self.reader = self.writer = None
        self.rx: list[bytes] = []          # raw lines (with "\n") written by the bridge
        self._rx_task = None
        self.connections = 0

    async def start(self, port: int = 0):
        self.server = await asyncio.start_server(self._on_conn, "127.0.0.1", port)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def _on_conn(self, r, w):
        self.connections += 1
        await self._conns.put((r, w))

    async def accept(self, timeout: float = 5.0):
        self.reader, self.writer = await asyncio.wait_for(self._conns.get(), timeout)
        self._rx_task = asyncio.create_task(self._rx_loop(self.reader))

    async def _rx_loop(self, reader):
        while True:
            line = await reader.readline()
            if not line:
                return
            self.rx.append(line)

    async def send(self, obj):
        text = obj if isinstance(obj, str) else json.dumps(obj)
        self.writer.write((text + "\n").encode("utf-8"))
        await self.writer.drain()

    async def send_raw(self, data: bytes):
        self.writer.write(data)
        await self.writer.drain()

    def cmds(self, action: str | None = None) -> list[dict]:
        out = []
        for line in self.rx:
            f = json.loads(line)
            if action is None or f.get("action") == action:
                out.append(f)
        return out

    async def wait_cmd(self, action: str | None = None, count: int = 1, timeout: float = 3.0) -> list[dict]:
        return await poll(lambda: (c := self.cmds(action)) and len(c) >= count and c, timeout)

    async def drop(self):
        """Close the current bridge connection (board reset / USB unplug)."""
        if self._rx_task:
            self._rx_task.cancel()
            with contextlib.suppress(BaseException):
                await self._rx_task
        if self.writer:
            self.writer.close()
            with contextlib.suppress(Exception):
                await self.writer.wait_closed()
        self.reader = self.writer = None

    async def close(self):
        await self.drop()
        if self.server:
            self.server.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.server.wait_closed(), 1)


class FakeBackend:
    """WebSocket server at /ws/bridge recording every up message."""

    def __init__(self):
        self.server = None
        self.port = None
        self.msgs: list[dict] = []
        self.raw: list[str] = []
        self.paths: list[str] = []
        self.auth: list[str | None] = []         # the Authorization header of every handshake
        self.ws = None
        self.reject_status: int | None = None   # e.g. 503 / 401: refuse handshakes while set
        self.rejected = 0

    async def start(self):
        self.server = await serve(self._handler, "127.0.0.1", 0, process_request=self._process_request)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    def _process_request(self, connection, request):
        if self.reject_status is not None:
            self.rejected += 1
            return connection.respond(self.reject_status, "rejected by fake backend\n")
        return None

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/ws/bridge"

    async def _handler(self, ws):
        self.paths.append(ws.request.path)
        self.auth.append(ws.request.headers.get("Authorization"))
        self.ws = ws
        try:
            async for m in ws:
                self.raw.append(m)
                self.msgs.append(json.loads(m))
        except Exception:
            pass

    def find(self, pred, start: int = 0):
        for i in range(start, len(self.msgs)):
            if pred(self.msgs[i]):
                return i, self.msgs[i]
        return None

    async def wait_for(self, pred, timeout: float = 3.0, start: int = 0):
        return await poll(lambda: self.find(pred, start), timeout)

    def bridge_msgs(self, status: str | None = None) -> list[dict]:
        return [m for m in self.msgs if "bridge" in m and (status is None or m["bridge"] == status)]

    def frames(self) -> list[dict]:
        return [m["frame"] for m in self.msgs if "frame" in m]

    async def send_down(self, frame: dict):
        await self.ws.send(json.dumps({"dir": "down", "frame": frame}))

    async def kick(self):
        await self.ws.close()

    async def close(self):
        if self.server:
            self.server.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.server.wait_closed(), 2)
