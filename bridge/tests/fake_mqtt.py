"""A minimal in-process MQTT 3.1.1 broker for the bridge tests (pure asyncio, works on Windows).

Supports what the bridge and a Velxio-style board need: CONNECT/CONNACK (optional refusal),
SUBSCRIBE/SUBACK with '+'/'#' filters, UNSUBSCRIBE, PUBLISH QoS 0/1 (PUBACK), retained messages,
PINGREQ, DISCONNECT and client-id takeover. Not supported: QoS 2, wills are parsed but never sent.

Test helpers: `inject()` publishes as if a board did it, `published` records every PUBLISH a
client sent, `kick()` drops client connections (a broker restart / network blip).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import struct
import time
from dataclasses import dataclass, field


def topic_matches(flt: str, topic: str) -> bool:
    f, t = flt.split("/"), topic.split("/")
    for i, part in enumerate(f):
        if part == "#":
            return True
        if i >= len(t):
            return False
        if part != "+" and part != t[i]:
            return False
    return len(f) == len(t)


def _enc_str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("!H", len(b)) + b


def _enc_len(n: int) -> bytes:
    out = bytearray()
    while True:
        byte, n = n % 128, n // 128
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


async def _read_len(reader) -> int:
    mult, value = 1, 0
    for _ in range(4):
        b = (await reader.readexactly(1))[0]
        value += (b & 0x7F) * mult
        if not b & 0x80:
            return value
        mult *= 128
    raise ValueError("malformed remaining length")


@dataclass
class Published:
    client_id: str
    topic: str
    payload: bytes
    qos: int
    retain: bool
    t: float = field(default_factory=time.monotonic)


class _Conn:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.client_id = None
        self.subs: dict[str, int] = {}
        self.clean_session = None
        self.username = None
        self.keepalive = None
        self.next_pid = 1
        self.closed = False

    def pid(self) -> int:
        p = self.next_pid
        self.next_pid = 1 if p >= 65535 else p + 1
        return p

    async def send(self, data: bytes) -> None:
        if self.closed:
            return
        try:
            self.writer.write(data)
            await self.writer.drain()
        except (ConnectionError, RuntimeError):
            self.closed = True

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            with contextlib.suppress(Exception):
                self.writer.close()


class FakeMqttBroker:
    def __init__(self):
        self.server = None
        self.port = None
        self.conns: list[_Conn] = []
        self.published: list[Published] = []
        self.retained: dict[str, tuple[bytes, int]] = {}
        self.connects: list[dict] = []       # every CONNECT seen
        self.refuse_rc = 0                   # e.g. 5 = not authorised
        self.drop_qos1_puback = False

    async def start(self, port: int = 0):
        self.server = await asyncio.start_server(self._on_conn, "127.0.0.1", port)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    @property
    def target(self) -> str:
        return f"127.0.0.1:{self.port}"

    # ------------------------------------------------------------ connection handling
    async def _on_conn(self, reader, writer):
        c = _Conn(reader, writer)
        self.conns.append(c)
        try:
            while not c.closed:
                hdr = (await reader.readexactly(1))[0]
                n = await _read_len(reader)
                body = await reader.readexactly(n) if n else b""
                await self._handle(c, hdr, body)
        except (asyncio.IncompleteReadError, ConnectionError, ValueError, OSError):
            pass
        finally:
            c.close()
            if c in self.conns:
                self.conns.remove(c)

    async def _handle(self, c: _Conn, hdr: int, body: bytes):
        ptype = hdr >> 4
        if ptype == 1:
            await self._on_connect(c, body)
        elif ptype == 3:
            await self._on_publish(c, hdr, body)
        elif ptype == 4:          # PUBACK from a client (for our QoS 1 deliveries)
            pass
        elif ptype == 8:
            await self._on_subscribe(c, body)
        elif ptype == 10:         # UNSUBSCRIBE
            pid = body[:2]
            i = 2
            while i < len(body):
                ln = struct.unpack("!H", body[i:i + 2])[0]
                c.subs.pop(body[i + 2:i + 2 + ln].decode(), None)
                i += 2 + ln
            await c.send(b"\xb0\x02" + pid)
        elif ptype == 12:         # PINGREQ
            await c.send(b"\xd0\x00")
        elif ptype == 14:         # DISCONNECT
            c.close()
        else:
            c.close()

    async def _on_connect(self, c: _Conn, body: bytes):
        i = 0
        ln = struct.unpack("!H", body[i:i + 2])[0]
        proto = body[2:2 + ln].decode()
        i = 2 + ln
        level, flags = body[i], body[i + 1]
        keepalive = struct.unpack("!H", body[i + 2:i + 4])[0]
        i += 4

        def read_str():
            nonlocal i
            n = struct.unpack("!H", body[i:i + 2])[0]
            s = body[i + 2:i + 2 + n]
            i += 2 + n
            return s

        cid = read_str().decode()
        if flags & 0x04:
            read_str()
            read_str()
        username = read_str().decode() if flags & 0x80 else None
        password = read_str().decode() if flags & 0x40 else None
        info = {"client_id": cid, "proto": proto, "level": level, "clean_session": bool(flags & 0x02),
                "keepalive": keepalive, "username": username, "password": password}
        self.connects.append(info)
        if self.refuse_rc:
            await c.send(bytes([0x20, 0x02, 0x00, self.refuse_rc]))
            c.close()
            return
        for other in list(self.conns):        # client-id takeover (MQTT 3.1.1 section 3.1.4)
            if other is not c and other.client_id == cid:
                other.close()
        c.client_id, c.clean_session, c.username, c.keepalive = cid, info["clean_session"], username, keepalive
        await c.send(b"\x20\x02\x00\x00")

    async def _on_subscribe(self, c: _Conn, body: bytes):
        pid = body[:2]
        i, granted, new = 2, [], []
        while i < len(body):
            ln = struct.unpack("!H", body[i:i + 2])[0]
            flt = body[i + 2:i + 2 + ln].decode()
            qos = min(body[i + 2 + ln] & 0x03, 1)
            i += 3 + ln
            c.subs[flt] = qos
            granted.append(qos)
            new.append((flt, qos))
        await c.send(b"\x90" + _enc_len(2 + len(granted)) + pid + bytes(granted))
        for flt, qos in new:                   # retained messages go to a new subscription, retain=1
            for topic, (payload, rqos) in list(self.retained.items()):
                if topic_matches(flt, topic):
                    await self._deliver(c, topic, payload, min(qos, rqos), retain=True)

    async def _on_publish(self, c: _Conn, hdr: int, body: bytes):
        qos, retain = (hdr >> 1) & 0x03, bool(hdr & 0x01)
        ln = struct.unpack("!H", body[:2])[0]
        topic = body[2:2 + ln].decode()
        i = 2 + ln
        pid = None
        if qos:
            pid = body[i:i + 2]
            i += 2
        payload = body[i:]
        self.published.append(Published(c.client_id, topic, payload, qos, retain))
        if qos == 1 and not self.drop_qos1_puback:
            await c.send(b"\x40\x02" + pid)
        await self._route(topic, payload, qos, retain)

    async def _route(self, topic: str, payload: bytes, qos: int, retain: bool):
        if retain:
            if payload:
                self.retained[topic] = (payload, qos)
            else:
                self.retained.pop(topic, None)
        for c in list(self.conns):
            if c.client_id is None:
                continue
            best = None
            for flt, sq in c.subs.items():
                if topic_matches(flt, topic):
                    best = sq if best is None else max(best, sq)
            if best is not None:
                await self._deliver(c, topic, payload, min(best, qos), retain=False)

    async def _deliver(self, c: _Conn, topic: str, payload: bytes, qos: int, retain: bool):
        hdr = 0x30 | (qos << 1) | (1 if retain else 0)
        var = _enc_str(topic) + (struct.pack("!H", c.pid()) if qos else b"")
        await c.send(bytes([hdr]) + _enc_len(len(var) + len(payload)) + var + payload)

    # ------------------------------------------------------------ test helpers
    async def inject(self, topic: str, payload, qos: int = 0, retain: bool = False):
        """Publish as if a client (the board) did it."""
        if isinstance(payload, dict):
            payload = json.dumps(payload)
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        self.published.append(Published("<inject>", topic, payload, qos, retain))
        await self._route(topic, payload, qos, retain)

    def on_topic(self, topic: str, from_inject: bool = False) -> list[Published]:
        return [p for p in self.published if p.topic == topic and (from_inject or p.client_id != "<inject>")]

    def subscribed(self, flt: str) -> bool:
        return any(flt in c.subs for c in self.conns if not c.closed)

    def client_ids(self) -> list[str]:
        return [c.client_id for c in self.conns if not c.closed and c.client_id is not None]

    async def kick(self, client_id_prefix: str | None = None):
        for c in list(self.conns):
            if client_id_prefix is None or (c.client_id or "").startswith(client_id_prefix):
                c.close()

    async def close(self):
        await self.kick()
        if self.server:
            self.server.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.server.wait_closed(), 2)
