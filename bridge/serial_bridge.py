#!/usr/bin/env python3
"""HANDOVER lab-PC bridge: board (COM4 UART, TCP or MQTT) <-> backend WebSocket.

Bridge 1.2.0 for CONTRACTS v1.2: section 1 (framing, incl. the v1.0.2 bridge rules), 4a (session
binding), 6 (bridge <-> backend WebSocket); section 12 (v1.2 normative rules) wins on conflict.
Single file. Dependencies: pyserial + websockets, plus paho-mqtt only for --mqtt. See README.md.

Board side (exactly one):
  --serial COM4              KitProg3 USB-UART, 115200 8N1, no flow control (Infineon Live Lab)
                             (any pyserial URL also works, e.g. socket://127.0.0.1:7001)
  --tcp 127.0.0.1:7001       connect to the board simulator (sim/) or firmware/host/serve.py
  --tcp-listen 0.0.0.0:50007 CONTRACTS section 1 alternative: the board is the TCP client
  --mqtt HOST[:PORT] --topic-prefix P
                             Velxio ESP32-S3 target: subscribe P/up (board -> host NDJSON frames),
                             publish P/down (host -> board cmds). Same binding/relay rules.

Backend side (exactly one):
  --backend wss://host/ws/bridge   token from env BRIDGE_TOKEN (or .env), sent as "Authorization: Bearer"
                                   (never in the URL, which access logs print; --token-in-url = old backends)
  --local                          ws://127.0.0.1:8000/ws/bridge (lab PC without internet)
  --no-backend                     board only: bind + log (Slot 1 COM4 round-trip check)

Checks:
  --probe URL          one HTTPS GET to URL + one WSS connect to the backend, with round-trip times.
                       With a board option it also listens on that link for a few seconds (never
                       writes to it, never binds). Exit code 0 = everything OK.
  --new-topic-prefix   print a random 16-hex MQTT topic prefix and exit.
  --version
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import datetime as dt
import hashlib
import importlib
import ipaddress
import json
import os
import random
import re
import secrets
import ssl
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

BRIDGE_VERSION = "1.2.1"
CONTRACT_VERSION = "CONTRACTS v1.2"   # section 1/4a/6 incl. the v1.0.2 bridge rules; section 12 wins

BAUD = 115200
MAX_FRAME_BYTES = 768          # CONTRACTS section 1: max line length, counted incl. the "\n"
HARD_LINE_CAP = 8192           # longer board lines are garbage: discarded without keeping the text
DOWN_QUEUE_MAX = 64            # downlink commands waiting for the board
UP_QUEUE_MAX = 2000            # uplink messages buffered while the backend is unreachable
LOCAL_BACKEND = "ws://127.0.0.1:8000/ws/bridge"
UNBOUND = "unbound"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}

# MQTT (--mqtt, the Velxio ESP32-S3 second target)
PAHO_PIN = "paho-mqtt==2.1.0"
MQTT_DEFAULT_PORT = 1883
MQTT_TLS_PORT = 8883
MQTT_QOS = 1
MQTT_KEEPALIVE_S = 20
MQTT_TIMEOUT_S = 10.0
KNOWN_PUBLIC_BROKERS = {"broker.hivemq.com", "test.mosquitto.org", "broker.emqx.io",
                        "mqtt.eclipseprojects.io", "public.mqtthq.com"}
PUBLIC_BROKER_NOTICE = (
    "MQTT through a public broker: anyone who knows the topic prefix can read and inject messages. "
    "It carries DEMO data only (room state, demo session ids, nonces); no personal data is sent. "
    "Use a random 16-hex --topic-prefix (python serial_bridge.py --new-topic-prefix).")
# security review: a public broker is OUTSIDE the CONTRACTS 12.3 trust model (trust boundary = the bridge
# host): the board executes any well-formed cmd on P/down, and the boot nonce + rev are readable there,
# so anyone subscribed to the broker (some allow '#') can send any command, incl. demo-only ones.
PUBLIC_BROKER_REFUSED = (
    "error: {host} is not a loopback/private broker. A public MQTT broker is outside the CONTRACTS 12.3 trust "
    "model: whoever reads the topic sees the boot nonce and rev and can inject ANY command (incl. demo-only "
    "reset_scenario / set_clock). Only for a demo with demo data: add --allow-public-broker (and use a random "
    "16-hex --topic-prefix; --mqtt-tls where the board supports it), or run a broker on the lab LAN.")

# bind_state values
S_UNKNOWN = "unknown"   # link is up, no frame seen yet: we do not know if the board is bound
S_BINDING = "binding"   # saw "boot":"unbound", bind_session handled once for this startup, waiting
S_BOUND = "bound"       # board reports a bound boot (ours, or adopted from a heartbeat)

OVERSIZE = object()     # sentinel for a discarded over-long line (> HARD_LINE_CAP)


class LinkNotice:
    """A non-line event from a board link (e.g. an ignored retained MQTT message): logged, never forwarded."""

    def __init__(self, tag: str, text: str, say: bool = False):
        self.tag, self.text, self.say = tag, text, say


def now_ms() -> int:
    return int(time.time() * 1000)


def short_boot(boot) -> str:
    if isinstance(boot, str) and len(boot) > 12:
        return f"{boot[:4]}..{boot[-4:]}"
    return str(boot)


def dep_versions() -> str:
    out = []
    for mod, name in (("websockets", "websockets"), ("serial", "pyserial"), ("paho.mqtt", "paho-mqtt")):
        try:
            m = importlib.import_module(mod)
            out.append(f"{name} {getattr(m, '__version__', '?')}")
        except Exception:
            out.append(f"{name} not installed")
    return ", ".join(out)


# --------------------------------------------------------------------------- framing
class LineSplitter:
    """Splits a byte stream into '\\n'-terminated lines (without the '\\n').

    Lines longer than `cap` bytes are discarded and reported once as OVERSIZE.
    """

    def __init__(self, cap: int = HARD_LINE_CAP):
        self._buf = bytearray()
        self._cap = cap
        self._discarding = False

    def feed(self, data: bytes) -> list:
        out: list = []
        self._buf += data
        while True:
            i = self._buf.find(b"\n")
            if i < 0:
                if len(self._buf) > self._cap:
                    if not self._discarding:
                        out.append(OVERSIZE)
                    self._discarding = True
                    self._buf.clear()
                break
            line = bytes(self._buf[:i])
            del self._buf[: i + 1]
            if self._discarding:          # tail of an over-long line
                self._discarding = False
                continue
            if len(line) > self._cap:
                out.append(OVERSIZE)
                continue
            out.append(line)
        return out


# --------------------------------------------------------------------------- board links
class TcpBoardLink:
    """Bridge is the TCP client (board simulator in sim/ listens)."""

    kind = "tcp"

    def __init__(self, host: str, port: int):
        self.host, self.port = host, port
        self._reader = None
        self._writer = None
        self._split = LineSplitter()
        self._pending: collections.deque = collections.deque()

    @property
    def name(self) -> str:
        return f"tcp://{self.host}:{self.port}"

    async def open(self) -> None:
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port), timeout=5)
        self._split = LineSplitter()
        self._pending.clear()

    async def readline(self):
        while not self._pending:
            data = await self._reader.read(4096)
            if not data:
                return None
            self._pending.extend(self._split.feed(data))
        return self._pending.popleft()

    async def write(self, data: bytes) -> None:
        self._writer.write(data)
        await self._writer.drain()

    async def close(self) -> None:
        w, self._writer = self._writer, None
        if w is not None:
            w.close()
            try:
                await asyncio.wait_for(w.wait_closed(), timeout=1)
            except Exception:
                pass


class TcpListener:
    """Listening socket for --tcp-listen (board = TCP client). One board at a time."""

    def __init__(self, host: str, port: int, log):
        self.host, self.port, self._log = host, port, log
        self._server = None
        self._conns: asyncio.Queue = asyncio.Queue()
        self.busy = False

    async def start(self) -> None:
        if self._server is None:
            self._server = await asyncio.start_server(self._on_conn, self.host, self.port)
            self.port = self._server.sockets[0].getsockname()[1]

    async def _on_conn(self, reader, writer) -> None:
        peer = writer.get_extra_info("peername")
        if self.busy:
            self._log("BR", f"rejecting extra board TCP connection from {peer} (one board at a time)")
            writer.close()
            return
        self.busy = True
        await self._conns.put((reader, writer, peer))

    async def accept(self):
        return await self._conns.get()

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            try:
                await asyncio.wait_for(self._server.wait_closed(), timeout=1)
            except Exception:
                pass
            self._server = None


class TcpAcceptedBoardLink(TcpBoardLink):
    kind = "tcp-listen"

    def __init__(self, listener: TcpListener):
        super().__init__(listener.host, listener.port)
        self._listener = listener
        self.peer = None

    @property
    def name(self) -> str:
        return f"tcp-listen://{self._listener.host}:{self._listener.port} <- {self.peer}"

    async def open(self) -> None:
        await self._listener.start()
        self._reader, self._writer, self.peer = await self._listener.accept()
        self._split = LineSplitter()
        self._pending.clear()

    async def close(self) -> None:
        await super().close()
        self._listener.busy = False


class SerialBoardLink:
    """pyserial port (COM4) read by a background thread, lines handed to asyncio."""

    kind = "serial"

    def __init__(self, port: str):
        self.port = port
        self._ser = None
        self._thread = None
        self._stop = threading.Event()
        self._q: asyncio.Queue | None = None
        self._loop = None
        self.error: Exception | None = None

    @property
    def name(self) -> str:
        return f"serial {self.port} @ {BAUD} 8N1"

    def _open_blocking(self):
        import serial  # pyserial
        s = serial.serial_for_url(self.port, do_not_open=True)
        s.baudrate = BAUD
        s.bytesize = serial.EIGHTBITS
        s.parity = serial.PARITY_NONE
        s.stopbits = serial.STOPBITS_ONE
        s.xonxoff = False
        s.rtscts = False
        s.dsrdtr = False
        s.timeout = 0.1
        s.write_timeout = 2.0
        s.open()
        try:
            s.reset_input_buffer()   # never act on stale bytes from before we opened
        except Exception:
            pass
        return s

    async def open(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._ser = await self._loop.run_in_executor(None, self._open_blocking)
        self._q = asyncio.Queue()
        self._stop = threading.Event()
        self.error = None
        self._thread = threading.Thread(target=self._read_thread, name="serial-rx", daemon=True)
        self._thread.start()

    def _post(self, item) -> None:
        try:
            self._loop.call_soon_threadsafe(self._q.put_nowait, item)
        except RuntimeError:     # loop already closed
            pass

    def _read_thread(self) -> None:
        split = LineSplitter()
        try:
            while not self._stop.is_set():
                waiting = self._ser.in_waiting
                data = self._ser.read(waiting if waiting else 1)
                if data:
                    for line in split.feed(data):
                        self._post(line)
        except Exception as e:  # unplugged / port closed / socket closed
            if not self._stop.is_set():
                self.error = e
        finally:
            self._post(None)

    async def readline(self):
        item = await self._q.get()
        if item is None:
            if self.error is not None:
                raise ConnectionError(f"serial read failed: {self.error}")
            return None
        return item

    def _write_blocking(self, data: bytes) -> None:
        self._ser.write(data)
        self._ser.flush()

    async def write(self, data: bytes) -> None:
        await self._loop.run_in_executor(None, self._write_blocking, data)

    async def close(self) -> None:
        self._stop.set()
        ser, t = self._ser, self._thread
        if t is not None and t.is_alive():
            await asyncio.get_running_loop().run_in_executor(None, t.join, 1.0)
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass
        self._ser = None


def mqtt_topics(prefix: str) -> tuple[str, str]:
    """(up, down): board -> host frames on <prefix>/up, host -> board cmds on <prefix>/down."""
    return f"{prefix}/up", f"{prefix}/down"


def mqtt_client_id(prefix: str, role: str = "br") -> str:
    """Stable per prefix (a second bridge on the same prefix takes the connection over instead of
    binding in parallel). Random-looking, carries no project or personal name."""
    return f"{role}-" + hashlib.sha256(f"bridge-client|{prefix}".encode("utf-8")).hexdigest()[:16]


class MqttBoardLink:
    """MQTT 3.1.1 via paho-mqtt (pinned 2.1.0). One broker connection = one link session.

    - subscribes <prefix>/up (QoS 1): each message = one board NDJSON line (several '\\n'-separated
      lines in one message are accepted). Retained messages are ignored: they are stored old
      frames, not live board output.
    - publishes <prefix>/down (QoS 1, never retained): the command line + "\\n", the same bytes
      the UART link writes.
    - clean session, no paho auto-reconnect: the bridge's own reconnect loop opens a fresh client,
      so nothing queued in an old session is ever replayed.
    """

    kind = "mqtt"

    def __init__(self, host: str, port: int, prefix: str, *, client_id: str, tls: bool = False,
                 username: str | None = None, password: str | None = None, qos: int = MQTT_QOS,
                 keepalive: int = MQTT_KEEPALIVE_S, timeout: float = MQTT_TIMEOUT_S):
        self.host, self.port, self.prefix = host, port, prefix
        self.up_topic, self.down_topic = mqtt_topics(prefix)
        self.client_id, self.tls = client_id, tls
        self._username, self._password = username, password
        self.qos, self.keepalive, self.timeout = qos, keepalive, timeout
        self._client = None
        self._loop = None
        self._q: asyncio.Queue | None = None
        self._connack = None
        self._suback = None
        self._closing = False
        self.error: Exception | None = None
        self.granted_qos: int | None = None

    @property
    def name(self) -> str:
        scheme = "mqtts" if self.tls else "mqtt"
        return f"{scheme}://{self.host}:{self.port} (sub {self.up_topic}, pub {self.down_topic})"

    # ---- thread -> loop helpers
    def _call(self, fn, *args) -> None:
        loop = self._loop
        if loop is None:
            return
        try:
            loop.call_soon_threadsafe(fn, *args)
        except RuntimeError:    # loop already closed
            pass

    def _post(self, item) -> None:
        self._call(self._q.put_nowait, item)

    @staticmethod
    def _settle(fut, value=None, exc=None) -> None:     # runs in the event loop
        if fut is not None and not fut.done():
            if exc is not None:
                fut.set_exception(exc)
            else:
                fut.set_result(value)

    # ---- paho callbacks (paho network thread)
    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        self._call(self._settle, self._connack, reason_code)

    def _on_subscribe(self, client, userdata, mid, reason_codes, properties) -> None:
        self._call(self._settle, self._suback, list(reason_codes))

    def _on_message(self, client, userdata, msg) -> None:
        payload = bytes(msg.payload or b"")
        if msg.retain:
            head = payload[:200].decode("utf-8", errors="replace")
            self._post(LinkNotice("RX?", f"<ignored a retained MQTT message on {msg.topic} ({len(payload)} bytes): "
                                         f"a stored old message, not a live board frame> {head}", say=True))
            return
        if msg.topic != self.up_topic:
            self._post(LinkNotice("RX?", f"<ignored an MQTT message on unexpected topic {msg.topic}>"))
            return
        if len(payload) > HARD_LINE_CAP:
            self._post(OVERSIZE)
            return
        for line in payload.split(b"\n"):
            if line.strip(b" \t\r\x00"):
                self._post(line)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        if self._closing:
            return
        err = ConnectionError(f"MQTT broker connection lost ({reason_code})")
        self.error = err
        self._call(self._settle, self._connack, None, err)
        self._call(self._settle, self._suback, None, err)
        self._post(None)

    # ---- link API
    async def open(self) -> None:
        try:
            import paho.mqtt.client as mqtt
        except ImportError as e:
            raise RuntimeError(f"--mqtt needs paho-mqtt: pip install {PAHO_PIN}") from e
        loop = asyncio.get_running_loop()
        self._loop, self._q = loop, asyncio.Queue()
        self._connack, self._suback = loop.create_future(), loop.create_future()
        self._closing, self.error, self.granted_qos = False, None, None
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.client_id, clean_session=True,
                        protocol=mqtt.MQTTv311, reconnect_on_failure=False)
        if self._username:
            c.username_pw_set(self._username, self._password)
        if self.tls:
            c.tls_set_context(ssl.create_default_context())
        c.max_inflight_messages_set(20)
        c.max_queued_messages_set(DOWN_QUEUE_MAX)
        c.on_connect = self._on_connect
        c.on_subscribe = self._on_subscribe
        c.on_message = self._on_message
        c.on_disconnect = self._on_disconnect
        self._client = c
        try:
            await asyncio.wait_for(loop.run_in_executor(None, c.connect, self.host, self.port, self.keepalive),
                                   self.timeout)
            c.loop_start()
            rc = await asyncio.wait_for(self._connack, self.timeout)
            if rc is None or getattr(rc, "is_failure", False):
                raise ConnectionError(f"MQTT broker refused the connection ({rc})")
            res, _mid = c.subscribe(self.up_topic, qos=self.qos)
            if res != mqtt.MQTT_ERR_SUCCESS:
                raise ConnectionError(f"MQTT subscribe to {self.up_topic} failed (rc {res})")
            codes = await asyncio.wait_for(self._suback, self.timeout)
            if not codes or getattr(codes[0], "is_failure", False):
                raise ConnectionError(f"MQTT broker refused the subscription to {self.up_topic}")
            self.granted_qos = getattr(codes[0], "value", None)
        except BaseException:
            await self.close()
            raise

    async def readline(self):
        item = await self._q.get()
        if item is None:
            if self.error is not None:
                raise self.error
            return None
        return item

    async def write(self, data: bytes) -> None:
        c = self._client
        if c is None or not c.is_connected():
            raise ConnectionError("not connected to the MQTT broker")
        info = c.publish(self.down_topic, data, qos=self.qos, retain=False)
        if info.rc != 0:
            raise ConnectionError(f"MQTT publish failed (rc {info.rc})")

    async def close(self) -> None:
        self._closing = True
        c, self._client = self._client, None
        if c is None:
            return

        def stop():
            try:
                c.disconnect()
            except Exception:
                pass
            try:
                c.loop_stop()
            except Exception:
                pass

        await asyncio.get_running_loop().run_in_executor(None, stop)


def is_port_busy(e: BaseException) -> bool:
    if isinstance(e, PermissionError):
        return True
    s = str(e)
    return ("PermissionError" in s or "Access is denied" in s
            or "Zugriff verweigert" in s or "Resource busy" in s)


def is_port_missing(e: BaseException) -> bool:
    if isinstance(e, FileNotFoundError):
        return True
    s = str(e)
    return "FileNotFoundError" in s or "cannot find the file" in s or "No such file" in s


def busy_message(target: str, retry: float, attempt: int) -> str:
    return (f"{target} is busy (access denied). Close Tera Term / any app using {target}, "
            f"then retry. Retrying every {retry:g} s (attempt {attempt}).")


def busy_details(target: str, tera_term: bool | None) -> str:
    """The once-per-outage operator guidance (CONTRACTS section 1 v1.0.2: the bridge never closes programs)."""
    s = (f" Only one program may own {target}: close Tera Term (File > Exit), the ModusToolbox/VS Code serial "
         f"monitor and PuTTY. The bridge never closes other programs.")
    if tera_term:
        s += " Tera Term (ttermpro.exe) IS running on this PC right now."
    return s


def tera_term_running() -> bool | None:
    """True/False on Windows (read-only `tasklist` check), None where we cannot tell."""
    if sys.platform != "win32":
        return None
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ttermpro.exe", "/NH", "/FO", "CSV"],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return None
    return "ttermpro.exe" in (out or "").lower()


# --------------------------------------------------------------------------- logging
class BridgeLog:
    """bridge/logs/<name>-<timestamp>.log: one timestamped line per event, raw board lines verbatim.

    Tags: RX = board protocol frame, RX# = board diagnostic ('#'), RX? = other/invalid/dropped board line,
          TX = line written to the board, WS< = message from backend, UP = bridge status sent up,
          BR = bridge event, PR = probe result, ERR = error.
    """

    def __init__(self, log_dir: Path, echo: bool = True, name: str = "bridge"):
        log_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = log_dir / f"{name}-{stamp}.log"
        n = 1
        while path.exists():
            path = log_dir / f"{name}-{stamp}-{n}.log"
            n += 1
        self.path = path
        self.name = name
        self._f = open(path, "a", encoding="utf-8", newline="\n")
        self._secrets: list[str] = []
        self.echo = echo

    def add_secret(self, s: str | None) -> None:
        if s:
            self._secrets.append(s)

    def mask(self, text: str) -> str:
        for s in self._secrets:
            text = text.replace(s, "***")
        return text

    def write(self, tag: str, text: str) -> None:
        if self._f is None:
            return
        ts = dt.datetime.now().astimezone().isoformat(timespec="milliseconds")
        self._f.write(f"{ts} {tag} {self.mask(text)}\n")
        self._f.flush()

    def say(self, text: str, tag: str = "BR") -> None:
        self.write(tag, text)
        if self.echo:
            print(f"[{self.name} {dt.datetime.now().strftime('%H:%M:%S')}] {self.mask(text)}", flush=True)

    def close(self) -> None:
        if self._f is not None:
            self._f.close()
            self._f = None


# --------------------------------------------------------------------------- config
@dataclass
class Config:
    board_mode: str | None          # "serial" | "tcp" | "tcp-listen" | "mqtt" | None (probe only)
    board_target: str | None        # "COM4" / "127.0.0.1:7001" / "0.0.0.0:50007" / "broker:1883"
    backend_url: str | None         # final URL (no token unless token_in_url) or None for --no-backend
    log_dir: Path
    token: str | None = None        # sent as "Authorization: Bearer" (and masked in logs)
    token_in_url: bool = False      # --token-in-url: the old ?token= form (puts it in access logs)
    retry_s: float = 3.0            # board reconnect interval
    ws_backoff_initial: float = 1.0
    ws_backoff_max: float = 30.0
    forward_diag: bool = False
    quiet: bool = False             # no per-heartbeat console lines
    echo: bool = True               # console output at all
    bind_warn_s: float = 5.0
    silence_warn_s: float = 5.0
    use_proxy: bool = True          # system proxy for non-loopback backends
    # --mqtt
    topic_prefix: str | None = None
    mqtt_tls: bool = False
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_client_id: str | None = None
    # --probe
    probe_url: str | None = None
    probe_listen_s: float = 3.0
    backend_derived: bool = False   # probe: WSS URL derived from the probe URL
    notes: list = field(default_factory=list)   # warnings printed at start


def split_host_port(s: str) -> tuple[str, int]:
    s = s.strip()
    for prefix in ("tcp://", "socket://"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    host, _, port = s.rpartition(":")
    if not host or not port.isdigit():
        raise ValueError(f"expected HOST:PORT, got {s!r}")
    return host.strip("[]"), int(port)


def parse_mqtt_target(s: str, tls: bool = False) -> tuple[str, int]:
    """'host', 'host:port', 'mqtt://host:port' or 'mqtts://host' -> (host, port)."""
    s = s.strip()
    for prefix in ("mqtt://", "mqtts://", "tcp://"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    s = s.rstrip("/")
    if s.startswith("[") and "]" in s:                       # [::1]:1883
        host, _, rest = s[1:].partition("]")
        port = rest[1:] if rest.startswith(":") else ""
    elif s.count(":") == 1:
        host, _, port = s.partition(":")
    else:
        host, port = s, ""
    if not host or (port and not port.isdigit()):
        raise ValueError(f"expected HOST or HOST:PORT for --mqtt, got {s!r}")
    return host, int(port) if port else (MQTT_TLS_PORT if tls else MQTT_DEFAULT_PORT)


def validate_topic_prefix(p: str | None) -> str:
    if not p or not p.strip():
        raise ValueError("--mqtt needs --topic-prefix P (a random one: python serial_bridge.py --new-topic-prefix)")
    if p != p.strip() or any(ch in p for ch in "+#\x00") or p.startswith("$") or p.startswith("/") \
            or p.endswith("/") or "//" in p:
        raise ValueError(f"invalid --topic-prefix {p!r}: no '+', '#', NUL, leading '$', or leading/trailing/"
                         f"double '/'")
    if len(p.encode("utf-8")) > 200:
        raise ValueError("--topic-prefix is longer than 200 bytes")
    return p


def prefix_looks_random(p: str) -> bool:
    return re.search(r"[0-9a-fA-F]{16}", p) is not None


def is_private_host(host: str) -> bool:
    h = host.strip("[]").lower()
    if h in LOOPBACK_HOSTS or h.endswith(".local") or h.endswith(".localhost") or h.endswith(".lan"):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def apply_token(url: str, token: str | None) -> str:
    parts = urlsplit(url)
    q = parse_qsl(parts.query, keep_blank_values=True)
    if token and not any(k == "token" for k, _ in q):
        q.append(("token", token))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))


def url_token(url: str) -> str | None:
    for k, v in parse_qsl(urlsplit(url).query, keep_blank_values=True):
        if k == "token":
            return v
    return None


def strip_token(url: str) -> str:
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "token"]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))


def ws_target(url: str, token: str | None, token_in_url: bool = False) -> tuple[str, dict]:
    """(url, extra connect kwargs): the token leaves the URL and rides in an Authorization header
    (backend app.py accepts both), so uvicorn's access log never prints it."""
    tok = url_token(url) or token
    if token_in_url:
        return apply_token(url, tok), {}
    url = strip_token(url)
    return url, ({"additional_headers": {"Authorization": f"Bearer {tok}"}} if tok else {})


def is_loopback_url(url: str) -> bool:
    return (urlsplit(url).hostname or "") in LOOPBACK_HOSTS


def derive_ws_url(http_url: str) -> str:
    """https://host/anything -> wss://host/ws/bridge (http -> ws)."""
    p = urlsplit(http_url)
    scheme = "wss" if p.scheme.lower() == "https" else "ws"
    return urlunsplit((scheme, p.netloc, "/ws/bridge", "", ""))


def load_dotenv(paths) -> list[Path]:
    """Minimal KEY=VALUE .env loader (no dependency). Never overrides real env vars."""
    loaded = []
    for p in paths:
        p = Path(p)
        if not p.is_file():
            continue
        for raw in p.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:]
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            if k and k not in os.environ:
                os.environ[k] = v
        loaded.append(p)
    return loaded


def link_hint(mode: str | None, what: str) -> str:
    """Operator hint per link type: what="reset" (lost bind) or "silence" (no board output)."""
    if what == "reset":
        return {"serial": "press the board RESET (a new startup gets a new bind)",
                "mqtt": "restart the Velxio simulation (a new startup gets a new bind)",
                }.get(mode, "restart the board / simulator (a new startup gets a new bind)")
    return {"serial": "Firmware running? Right COM port? 115200 baud?",
            "mqtt": "Velxio simulation running and connected to the same broker? Same topic prefix "
                    "in the firmware? It must publish to <prefix>/up.",
            }.get(mode, "Board / simulator running and sending?")


def make_board_link(cfg: Config, listener_holder: dict | None = None, log=None, client_role: str = "br"):
    """Build the board link for cfg.board_mode (a fresh object per connection attempt)."""
    mode, target = cfg.board_mode, cfg.board_target
    if mode == "serial":
        return SerialBoardLink(target)
    if mode == "tcp":
        return TcpBoardLink(*split_host_port(target))
    if mode == "tcp-listen":
        holder = listener_holder if listener_holder is not None else {}
        if holder.get("listener") is None:
            holder["listener"] = TcpListener(*split_host_port(target), log=log or (lambda *a: None))
        return TcpAcceptedBoardLink(holder["listener"])
    if mode == "mqtt":
        host, port = parse_mqtt_target(target, cfg.mqtt_tls)
        cid = cfg.mqtt_client_id or mqtt_client_id(cfg.topic_prefix, client_role)
        if client_role != "br" and cfg.mqtt_client_id:
            cid = f"{cfg.mqtt_client_id}-{client_role}"
        return MqttBoardLink(host, port, cfg.topic_prefix, client_id=cid, tls=cfg.mqtt_tls,
                             username=cfg.mqtt_username, password=cfg.mqtt_password)
    raise ValueError(f"unknown board mode {mode!r}")


# --------------------------------------------------------------------------- the bridge
class Bridge:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.log = BridgeLog(cfg.log_dir, echo=cfg.echo)
        self.log.add_secret(cfg.token)
        self.log.add_secret(cfg.mqtt_password)
        # board side
        self.link = None
        self.link_up = False
        self.bind_state = S_UNKNOWN
        self.boot: str | None = None
        self.last_boot: str | None = None
        self.adopted = False
        self.nonce: str | None = None
        self.unbound_seq: int | None = None     # highest unbound seq seen for the startup being bound
        self.bind_written = False               # the one bind_session of this startup reached the link
        self.bind_sent_mono: float | None = None
        self._bind_warned_at: float | None = None
        self._resync = False                    # next board frame is the first after a link (re)connect
        self.binds_sent = 0
        self.last_rx_mono: float | None = None
        self._listener_holder: dict = {}
        # queues
        self._down: collections.deque = collections.deque()
        self._down_evt = asyncio.Event()
        self._up: collections.deque = collections.deque(maxlen=UP_QUEUE_MAX)
        self._up_evt = asyncio.Event()
        self._write_lock = asyncio.Lock()
        self.ws_connected = False
        self.stats: collections.Counter = collections.Counter()

    @property
    def _listener(self) -> TcpListener | None:
        return self._listener_holder.get("listener")

    # ------------------------------------------------------------------ lifecycle
    async def run(self) -> None:
        # Python 3.8/3.9 bind asyncio.Event/Lock to the loop current at creation, and __init__ runs before
        # asyncio.run(): create them again under the running loop (3.10+ binds lazily; same behaviour there)
        self._down_evt, self._up_evt, self._write_lock = asyncio.Event(), asyncio.Event(), asyncio.Lock()
        if self._down:
            self._down_evt.set()
        if self._up:
            self._up_evt.set()
        cfg = self.cfg
        self.log.write("BR", f"HANDOVER bridge {BRIDGE_VERSION} ({CONTRACT_VERSION}) python "
                             f"{sys.version.split()[0]}; {dep_versions()}")
        self.log.say(f"bridge {BRIDGE_VERSION} ({CONTRACT_VERSION}) | board: {cfg.board_mode} {cfg.board_target}"
                     + (f" topic prefix {cfg.topic_prefix}" if cfg.board_mode == "mqtt" else "")
                     + f" | backend: {cfg.backend_url or 'none (--no-backend)'} | log: {self.log.path}")
        for note in cfg.notes:
            self.log.say(note, tag="ERR" if note.startswith("WARNING") else "BR")
        tasks = [asyncio.create_task(self._board_loop(), name="board"),
                 asyncio.create_task(self._writer_loop(), name="writer"),
                 asyncio.create_task(self._watchdog_loop(), name="watchdog")]
        if cfg.backend_url:
            tasks.append(asyncio.create_task(self._ws_loop(), name="ws"))
        try:
            await asyncio.gather(*tasks)
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if self.link is not None:
                try:
                    await self.link.close()
                except Exception:
                    pass
            if self._listener is not None:
                await self._listener.close()
            self.log.write("BR", f"bridge stopped; stats {dict(self.stats)}")
            self.log.close()

    def _make_link(self):
        return make_board_link(self.cfg, self._listener_holder, log=self.log.write)

    def _hint(self, what: str) -> str:
        return link_hint(self.cfg.board_mode, what)

    def _link_info(self) -> dict:
        return {"link": self.cfg.board_mode, "bridge_version": BRIDGE_VERSION}

    # ------------------------------------------------------------------ board side
    async def _board_loop(self) -> None:
        attempt = 0
        while True:
            link = self._make_link()
            if self.cfg.board_mode == "tcp-listen":
                await self._listener.start()
                self.log.say(f"waiting for the board to connect on TCP {self._listener.host}:{self._listener.port}")
            try:
                await link.open()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                attempt += 1
                await self._report_open_failure(e, attempt)
                await asyncio.sleep(self.cfg.retry_s)
                continue
            attempt = 0
            await self._link_session(link)
            if self.cfg.board_mode != "tcp-listen":
                await asyncio.sleep(self.cfg.retry_s)

    async def _report_open_failure(self, e: Exception, attempt: int) -> None:
        self.stats["board_open_fail"] += 1
        target, retry, mode = self.cfg.board_target, self.cfg.retry_s, self.cfg.board_mode
        if mode == "serial" and is_port_busy(e):
            msg = busy_message(target, retry, attempt)
            if attempt == 1:     # full guidance once per outage, the short line on every retry
                tt = await asyncio.get_running_loop().run_in_executor(None, tera_term_running)
                msg += busy_details(target, tt)
        elif mode == "serial" and is_port_missing(e):
            msg = (f"{target} not found. Is the kit plugged in and is KitProg3 USB-UART really {target}? "
                   f"(Device Manager > Ports). Retrying every {retry:g} s (attempt {attempt}).")
        elif mode == "mqtt":
            msg = (f"cannot connect to the MQTT broker {target}: {e!r}. Internet up? Right host:port? "
                   f"Retrying every {retry:g} s (attempt {attempt}).")
        else:
            msg = f"cannot open board link {target}: {e!r}. Retrying every {retry:g} s (attempt {attempt})."
        self.log.say(msg, tag="ERR")

    async def _link_session(self, link) -> None:
        self.link, self.link_up = link, True
        self.log.say(f"board link up: {link.name}")
        if self.bind_state == S_BINDING:
            # CONTRACTS section 1 v1.0.2: keep the binding state across a link reconnect for the same
            # startup. The first frame decides (unbound seq still increasing = same startup).
            self.log.say(f"board link up again while the bind of the previous startup is pending "
                         f"(nonce {short_boot(self.nonce)}, bind {'sent' if self.bind_written else 'not yet sent'}); "
                         f"kept: no second bind_session for that startup")
        else:
            self.bind_state, self.boot, self.nonce, self.adopted = S_UNKNOWN, None, None, False
        self._resync = True
        self.last_rx_mono = time.monotonic()
        self.stats["board_connects"] += 1
        self._up_bridge("connected", **self._link_info())
        reason = "closed by peer"
        try:
            while True:
                line = await link.readline()
                if line is None:
                    break
                await self._on_board_line(line)
        except asyncio.CancelledError:
            reason = "bridge stopping"
            raise
        except Exception as e:
            reason = repr(e)
        finally:
            self.link_up = False
            self.link = None
            dropped = self._drop_down_queue("board link lost")
            if self.boot:
                self.last_boot = self.boot
            if self.bind_state != S_BINDING:
                self.bind_state, self.boot, self.nonce = S_UNKNOWN, None, None
            try:
                await link.close()
            except Exception:
                pass
            self.log.say(f"board link lost ({reason}); dropped {dropped} queued downlink command(s)", tag="ERR")
            lost = {"boot": self.last_boot} if self.last_boot else {}
            self._up_bridge("serial_lost", **lost, link=self.cfg.board_mode)

    async def _on_board_line(self, raw) -> None:
        rx_ts = now_ms()
        self.last_rx_mono = time.monotonic()
        if raw is OVERSIZE:
            self.stats["rx_oversize"] += 1
            self.log.write("RX?", f"<discarded line longer than {HARD_LINE_CAP} bytes>")
            return
        if isinstance(raw, LinkNotice):
            self.stats["rx_ignored"] += 1
            self.log.write(raw.tag, raw.text)
            if raw.say and self.stats["rx_ignored_said"] == 0:
                self.stats["rx_ignored_said"] += 1
                self.log.say("ignored a retained MQTT message on the up topic (old stored data). The firmware "
                             "must publish with retain=false; clear it by publishing an empty retained message.",
                             tag="ERR")
            return
        stripped = raw.strip(b" \t\r\n\x00")
        if not stripped:
            return
        text = stripped.decode("utf-8", errors="replace")
        if text.startswith("{"):
            nbytes = len(stripped) + 1
            if nbytes > MAX_FRAME_BYTES:
                # CONTRACTS section 1 v1.0.2: frames over 768 bytes are dropped and logged, never forwarded
                self.stats["rx_over_768_dropped"] += 1
                n = self.stats["rx_over_768_dropped"]
                msg = (f"dropped a board frame of {nbytes} bytes incl. newline (max {MAX_FRAME_BYTES}, "
                       f"CONTRACTS section 1); not forwarded, not used for binding")
                if n == 1 or n % 60 == 0:
                    self.log.say(msg + (f" [{n} so far]" if n > 1 else ""), tag="ERR")
                else:
                    self.log.write("ERR", msg)
                self.log.write("RX?", text)
                return
            try:
                frame = json.loads(text)
            except ValueError:
                frame = None
            if not isinstance(frame, dict):
                self.stats["rx_bad_json"] += 1
                self.log.write("RX?", text)
                return
            self.log.write("RX", text)
            self.stats["rx_frames"] += 1
            await self._on_board_frame(frame, text, rx_ts)
        elif text.startswith("#"):
            self.stats["rx_diag"] += 1
            self.log.write("RX#", text)
            if self.cfg.forward_diag:
                self._up_put(json.dumps({"dir": "up", "rx_ts": rx_ts, "diag": text}, ensure_ascii=False))
        else:
            self.stats["rx_other"] += 1
            self.log.write("RX?", text)

    async def _on_board_frame(self, frame: dict, text: str, rx_ts: int) -> None:
        kind = frame.get("kind")
        fboot = frame.get("boot")
        is_boot_evt = kind == "evt" and frame.get("type") == "boot"
        seq = frame.get("seq")
        seq = seq if isinstance(seq, int) and not isinstance(seq, bool) else None
        resync, self._resync = self._resync, False

        if fboot == UNBOUND or (is_boot_evt and fboot is None):
            if is_boot_evt:
                # evt boot = a fresh startup: always a new binding cycle
                await self._start_binding("evt boot", seq)
            elif self.bind_state != S_BINDING:
                await self._start_binding(f"{kind} with boot=unbound", seq)
            elif seq is not None and self.unbound_seq is not None and seq < self.unbound_seq:
                # the unbound seq went back: the board restarted (its evt boot did not reach us)
                await self._start_binding(f"unbound seq went back ({seq} < {self.unbound_seq}): a new startup", seq)
            else:
                # the same startup (unbound seq still increasing): never a second bind_session
                prev = self.unbound_seq
                if seq is not None:
                    self.unbound_seq = seq if prev is None else max(prev, seq)
                if resync:
                    await self._resume_binding(seq, prev)
        elif isinstance(fboot, str) and fboot:
            if self.bind_state == S_BINDING and fboot == self.nonce:
                self._set_bound(fboot, adopted=False)
            elif self.bind_state == S_BOUND and fboot == self.boot:
                pass
            elif self.bind_state == S_UNKNOWN:
                # (Re)connected to an already-bound board: adopt its boot, never rebind.
                if self.last_boot is not None and fboot != self.last_boot:
                    self._drop_down_queue("board session changed while disconnected")
                self._set_bound(fboot, adopted=True)
            else:
                self.log.say(f"WARNING: board reports boot {short_boot(fboot)} but bridge expected "
                             f"{short_boot(self.nonce if self.bind_state == S_BINDING else self.boot)}; "
                             f"adopting the board's boot (board is the authority)", tag="ERR")
                self._drop_down_queue("unexpected board boot")
                self._set_bound(fboot, adopted=True)

        self._print_frame(frame)
        self._up_put('{"dir":"up","rx_ts":%d,"frame":%s}' % (rx_ts, text))

    async def _start_binding(self, why: str, seq: int | None = None) -> None:
        dropped = self._drop_down_queue("board unbound")
        self.bind_state = S_BINDING
        self.boot = None
        self.adopted = False
        self.nonce = secrets.token_hex(16)
        self.unbound_seq = seq
        self.bind_written = False
        self.bind_sent_mono = None
        self._bind_warned_at = None
        self.stats["startups"] += 1
        self.log.say(f"board is UNBOUND ({why}); dropped {dropped} queued downlink command(s); "
                     f"sending bind_session once (nonce {short_boot(self.nonce)})")
        self._up_bridge("board_unbound", boot=UNBOUND)
        await self._write_bind()

    async def _resume_binding(self, seq: int | None, prev: int | None) -> None:
        how = (f"unbound seq {seq} > {prev}" if seq is not None and prev is not None
               else "no comparable seq; treated as the same startup")
        self.stats["bind_resumed"] += 1
        self.log.say(f"same board startup after the link reconnect ({how}): binding state kept "
                     f"(nonce {short_boot(self.nonce)}), no second bind_session")
        self._up_bridge("board_unbound", boot=UNBOUND)
        if not self.bind_written:
            # the startup's one bind never reached the link: this is still its first and only one
            await self._write_bind()

    async def _write_bind(self) -> bool:
        cmd = {"v": 1, "kind": "cmd", "action": "bind_session", "boot": UNBOUND, "nonce": self.nonce, "id": 1}
        ok = await self._link_write(json.dumps(cmd, separators=(",", ":")))
        if ok:
            self.bind_written = True
            self.binds_sent += 1
            self.stats["bind_sent"] += 1
            self.bind_sent_mono = time.monotonic()
            self._bind_warned_at = None
        else:
            self.log.say("bind_session could not be written (board link down). It is written once when the "
                         "link is back and the board still reports this startup.", tag="ERR")
        return ok

    def _set_bound(self, boot: str, adopted: bool) -> None:
        self.bind_state, self.boot, self.nonce, self.adopted = S_BOUND, boot, None, adopted
        self.unbound_seq, self.bind_written = None, False
        self.last_boot = boot
        self.stats["adopted" if adopted else "bound"] += 1
        how = "adopted from the board heartbeat (no rebind)" if adopted else "bound with our nonce"
        self.log.say(f"board BOUND boot={boot} ({how})")
        msg = {"boot": boot}
        if adopted:
            msg["adopted"] = True
        self._up_bridge("bound", **msg)
        self._down_evt.set()

    def _drop_down_queue(self, why: str) -> int:
        n = len(self._down)
        if n:
            for line in self._down:
                self.log.write("BR", f"dropped downlink ({why}): {line}")
            self._down.clear()
            self.stats["down_dropped"] += n
        return n

    async def _link_write(self, line: str) -> bool:
        link = self.link
        if link is None or not self.link_up:
            self.log.write("ERR", f"not written (board link down): {line}")
            return False
        async with self._write_lock:
            if link is not self.link:
                self.log.write("ERR", f"not written (board link changed): {line}")
                return False
            try:
                await link.write((line + "\n").encode("utf-8"))
            except Exception as e:
                self.log.write("ERR", f"write failed {e!r}: {line}")
                return False
        self.log.write("TX", line)
        self.stats["tx_lines"] += 1
        return True

    async def _writer_loop(self) -> None:
        while True:
            await self._down_evt.wait()
            self._down_evt.clear()
            while self._down and self.link_up and self.bind_state == S_BOUND:
                line = self._down.popleft()
                await self._link_write(line)

    def _print_frame(self, f: dict) -> None:
        if not self.cfg.echo:
            return
        kind = f.get("kind")
        if kind == "state":
            if self.cfg.quiet:
                return
            print(f"  HB  seq={f.get('seq')} rev={f.get('rev')} {f.get('state')} presence={f.get('presence')} "
                  f"src={f.get('source')} age={f.get('sensor_age_ms')}ms boot={short_boot(f.get('boot'))}",
                  flush=True)
        elif kind == "ack":
            print(f"  ACK id={f.get('id')} ok={f.get('ok')} reason={f.get('reason')} rev={f.get('rev')}", flush=True)
        elif kind == "evt":
            print(f"  EVT {f.get('type')} seq={f.get('seq')} boot={short_boot(f.get('boot'))}", flush=True)

    # ------------------------------------------------------------------ backend side
    def _up_put(self, text: str) -> None:
        if not self.cfg.backend_url:
            return
        if len(self._up) == self._up.maxlen:
            self.stats["up_dropped_oldest"] += 1
        self._up.append(text)
        self._up_evt.set()

    def _up_bridge(self, status: str, **extra) -> None:
        msg = {"dir": "up", "bridge": status, **extra}
        text = json.dumps(msg, separators=(",", ":"))
        self.log.write("UP", text)
        self._up_put(text)

    def _ws_snapshot(self) -> None:
        """On every backend (re)connect: tell the backend the current truth (after any buffered msgs)."""
        if self.link_up:
            self._up_bridge("connected", **({"boot": self.boot} if self.bind_state == S_BOUND else {}),
                            **self._link_info())
            if self.bind_state == S_BINDING:
                self._up_bridge("board_unbound", boot=UNBOUND)
            elif self.bind_state == S_BOUND:
                self._up_bridge("bound", boot=self.boot, **({"adopted": True} if self.adopted else {}))
        else:
            self._up_bridge("serial_lost", **({"boot": self.last_boot} if self.last_boot else {}),
                            link=self.cfg.board_mode)

    def _on_ws_message(self, msg) -> None:
        if isinstance(msg, bytes):
            msg = msg.decode("utf-8", errors="replace")
        self.log.write("WS<", msg)
        try:
            data = json.loads(msg)
        except ValueError:
            self.log.write("ERR", "ignored backend message: not JSON")
            return
        if not isinstance(data, dict) or data.get("dir") != "down" or not isinstance(data.get("frame"), dict):
            self.log.write("ERR", "ignored backend message: expected {\"dir\":\"down\",\"frame\":{...}}")
            return
        frame = data["frame"]
        if frame.get("kind") != "cmd":
            self._reject_down("host->board frames must be kind=cmd")
            return
        if frame.get("action") == "bind_session":
            self._reject_down("the bridge owns bind_session (CONTRACTS 4a); never relayed/replayed")
            return
        if not self.link_up:
            self._reject_down("board link down")
            return
        if self.bind_state == S_BINDING:
            self._reject_down("board unbound / binding in progress; commands from before are discarded")
            return
        line = json.dumps(frame, ensure_ascii=False, separators=(",", ":"))
        if len(line.encode("utf-8")) + 1 > MAX_FRAME_BYTES:
            self._reject_down(f"command longer than {MAX_FRAME_BYTES} bytes")
            return
        if len(self._down) >= DOWN_QUEUE_MAX:
            self._reject_down("downlink queue full")
            return
        self._down.append(line)
        self._down_evt.set()

    def _reject_down(self, why: str) -> None:
        self.stats["down_rejected"] += 1
        self.log.say(f"downlink command NOT sent to board: {why}", tag="ERR")

    async def _ws_loop(self) -> None:
        from websockets.asyncio.client import connect
        from websockets.exceptions import InvalidStatus

        url, auth = ws_target(self.cfg.backend_url, self.cfg.token, self.cfg.token_in_url)
        kwargs = dict(open_timeout=10, ping_interval=20, ping_timeout=20, close_timeout=2, max_size=2 ** 20)
        kwargs.update(auth)
        kwargs.update(_ws_proxy_kwargs(connect, url, self.cfg.use_proxy))
        delay = self.cfg.ws_backoff_initial
        while True:
            try:
                async with connect(url, **kwargs) as ws:
                    delay = self.cfg.ws_backoff_initial
                    self.ws_connected = True
                    self.stats["ws_connects"] += 1
                    self.log.say(f"backend connected: {url}")
                    self._ws_snapshot()
                    recv = asyncio.create_task(self._ws_recv(ws))
                    send = asyncio.create_task(self._ws_send(ws))
                    try:
                        done, _ = await asyncio.wait({recv, send}, return_when=asyncio.FIRST_COMPLETED)
                        for t in done:
                            if t.exception() is not None:
                                self.log.write("ERR", f"backend link: {t.exception()!r}")
                    finally:
                        recv.cancel()
                        send.cancel()
                        await asyncio.gather(recv, send, return_exceptions=True)
                        self.ws_connected = False
                reason = "closed"
            except asyncio.CancelledError:
                raise
            except InvalidStatus as e:
                code = getattr(e.response, "status_code", "?")
                hint = " (check BRIDGE_TOKEN)" if code in (401, 403) else ""
                reason = f"HTTP {code}{hint}"
            except Exception as e:
                reason = repr(e)
            self.ws_connected = False
            wait = delay * (0.8 + 0.4 * random.random())
            self.log.say(f"backend not connected ({reason}); retrying in {wait:.1f} s", tag="ERR")
            await asyncio.sleep(wait)
            delay = min(delay * 2, self.cfg.ws_backoff_max)

    async def _ws_recv(self, ws) -> None:
        async for msg in ws:
            self._on_ws_message(msg)

    async def _ws_send(self, ws) -> None:
        while True:
            await self._up_evt.wait()
            self._up_evt.clear()
            while self._up:
                await ws.send(self._up[0])
                self._up.popleft()          # only after a successful send

    # ------------------------------------------------------------------ watchdog
    async def _watchdog_loop(self) -> None:
        silence_warned = False
        while True:
            await asyncio.sleep(0.5)
            t = time.monotonic()
            if (self.link_up and self.bind_state == S_BINDING and self.bind_written
                    and self.bind_sent_mono is not None):
                waited = t - self.bind_sent_mono
                last = self._bind_warned_at
                if waited >= self.cfg.bind_warn_s and (last is None or t - last >= 2 * self.cfg.bind_warn_s):
                    self._bind_warned_at = t
                    self.log.say(f"WARNING: board still unbound {waited:.0f} s after bind_session. The bridge "
                                 f"does not resend it (CONTRACTS 4a). Fix: {self._hint('reset')}, or restart "
                                 f"this bridge (Ctrl+C, run again).", tag="ERR")
            if self.link_up and self.last_rx_mono is not None:
                quiet_s = t - self.last_rx_mono
                if quiet_s >= self.cfg.silence_warn_s and not silence_warned:
                    silence_warned = True
                    self.log.say(f"WARNING: no line from the board for {quiet_s:.0f} s (state heartbeat "
                                 f"expected every 1000 ms). {self._hint('silence')}", tag="ERR")
                elif quiet_s < self.cfg.silence_warn_s:
                    silence_warned = False


def _ws_proxy_kwargs(connect, url: str, use_proxy: bool) -> dict:
    """websockets >= 15 understands proxies; never proxy a loopback backend (--local)."""
    try:
        import inspect
        if "proxy" in inspect.signature(connect.__init__).parameters:
            return {"proxy": None if (is_loopback_url(url) or not use_proxy) else True}
    except (TypeError, ValueError):
        pass
    return {}


# --------------------------------------------------------------------------- --probe
def _ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000.0


def http_probe(url: str, use_proxy: bool = True, timeout: float = 10.0) -> dict:
    """One GET with per-phase timings: DNS, TCP+TLS connect, first byte, total. Never raises."""
    import http.client
    import socket
    import urllib.request

    r: dict = {"url": url, "ok": False, "got_response": False}
    p = urlsplit(url)
    scheme = (p.scheme or "").lower()
    host = p.hostname
    if scheme not in ("http", "https") or not host:
        r["error"] = f"not an http(s) URL: {url!r}"
        return r
    port = p.port or (443 if scheme == "https" else 80)
    path = (p.path or "/") + (f"?{p.query}" if p.query else "")
    proxy = None
    if use_proxy and host not in LOOPBACK_HOSTS:
        try:
            if not urllib.request.proxy_bypass(host):
                proxy = urllib.request.getproxies().get(scheme)
        except Exception:
            proxy = None
    r["proxy"] = proxy
    t0 = time.perf_counter()
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        r["dns_ms"], r["ip"] = _ms(t0), infos[0][4][0]
    except OSError as e:
        r["dns_ms"] = _ms(t0)
        if not proxy:
            r["error"] = f"DNS lookup of {host} failed: {e}"
            return r
    conn = None
    try:
        t1 = time.perf_counter()
        if proxy:
            pp = urlsplit(proxy if "://" in proxy else "http://" + proxy)
            phost, pport = pp.hostname, pp.port or 8080
        if scheme == "https":
            ctx = ssl.create_default_context()
            if proxy:
                conn = http.client.HTTPSConnection(phost, pport, timeout=timeout, context=ctx)
                conn.set_tunnel(host, port)
            else:
                conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
        else:
            conn = http.client.HTTPConnection(phost if proxy else host, pport if proxy else port, timeout=timeout)
            if proxy:
                path = url
        conn.connect()
        r["connect_ms"] = _ms(t1)
        t2 = time.perf_counter()
        conn.request("GET", path, headers={"User-Agent": f"bridge-probe/{BRIDGE_VERSION}", "Accept": "*/*",
                                           "Connection": "close"})
        resp = conn.getresponse()
        r["ttfb_ms"] = _ms(t2)
        body = resp.read()
        r["total_ms"] = _ms(t0)
        r.update(got_response=True, status=resp.status, reason=resp.reason, bytes=len(body),
                 body_head=body[:200].decode("utf-8", errors="replace"), ok=resp.status < 400)
    except ssl.SSLError as e:
        r["error"] = f"TLS error: {e}"
    except Exception as e:
        r["error"] = f"{type(e).__name__}: {e}"
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return r


async def ws_probe(url: str, use_proxy: bool = True, pings: int = 3, timeout: float = 10.0,
                   token: str | None = None, token_in_url: bool = False) -> dict:
    """One WebSocket connect (handshake time) + `pings` ping/pong round trips. Sends no data frame."""
    url, auth = ws_target(url, token, token_in_url)
    r: dict = {"url": url, "ok": False, "reachable": False, "rtt_ms": []}
    try:
        from websockets.asyncio.client import connect
        from websockets.exceptions import InvalidStatus
    except ImportError as e:   # offline lab PC: pip failed; still run the [BOARD] listen below
        r["error"] = f"websockets >= 13 not installed ({e}); python -m pip install -r requirements.txt"
        return r
    kwargs = dict(open_timeout=timeout, ping_interval=None, close_timeout=2, max_size=2 ** 20)
    kwargs.update(auth)
    kwargs.update(_ws_proxy_kwargs(connect, url, use_proxy))
    t0 = time.perf_counter()
    try:
        async with connect(url, **kwargs) as ws:
            r["open_ms"], r["reachable"] = _ms(t0), True
            for _ in range(pings):
                t = time.perf_counter()
                pong = await ws.ping()
                await asyncio.wait_for(pong, timeout)
                r["rtt_ms"].append(_ms(t))
            r["ok"] = True
    except InvalidStatus as e:
        code = getattr(e.response, "status_code", None)
        r.update(status=code, reachable=True, open_ms=_ms(t0))
        hint = {401: " (BRIDGE_TOKEN missing or wrong)", 403: " (BRIDGE_TOKEN missing or wrong)",
                404: " (no /ws/bridge at this host: pass --backend wss://<backend-host>/ws/bridge)"}.get(code, "")
        r["error"] = f"handshake rejected: HTTP {code}{hint}"
    except Exception as e:
        r["error"] = f"{type(e).__name__}: {e}"
    return r


async def board_probe(cfg: Config, listen_s: float) -> dict:
    """Open the board link, listen for `listen_s` seconds, close. Never writes, never binds."""
    r: dict = {"ok": False, "lines": 0, "frames": 0, "diag": 0, "other": 0, "first": None}
    holder: dict = {}
    link = make_board_link(cfg, holder, client_role="pr")
    r["name"] = getattr(link, "name", cfg.board_target)
    t0 = time.perf_counter()
    try:
        await asyncio.wait_for(link.open(), timeout=max(listen_s + 2, MQTT_TIMEOUT_S + 2))
    except asyncio.TimeoutError:
        r["error"] = "timed out opening the board link"
        await _close_quietly(link, holder)
        return r
    except Exception as e:
        r["error"] = repr(e)
        r["busy"] = cfg.board_mode == "serial" and is_port_busy(e)
        await _close_quietly(link, holder)
        return r
    r["open_ms"] = _ms(t0)
    if isinstance(link, MqttBoardLink):
        r["granted_qos"] = link.granted_qos
    deadline = time.monotonic() + listen_s
    try:
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            try:
                item = await asyncio.wait_for(link.readline(), left)
            except asyncio.TimeoutError:
                break
            if item is None:
                break
            if item is OVERSIZE or isinstance(item, LinkNotice):
                r["other"] += 1
                continue
            text = item.strip(b" \t\r\n\x00").decode("utf-8", errors="replace")
            if not text:
                continue
            r["lines"] += 1
            if text.startswith("{"):
                r["frames"] += 1
                if r["first"] is None:
                    try:
                        f = json.loads(text)
                        r["first"] = (f"kind={f.get('kind')} state={f.get('state')} seq={f.get('seq')} "
                                      f"boot={short_boot(f.get('boot'))}")
                    except ValueError:
                        r["first"] = text[:80]
            elif text.startswith("#"):
                r["diag"] += 1
            else:
                r["other"] += 1
    except Exception as e:
        r["error"] = f"link lost while listening: {e!r}"
    finally:
        await _close_quietly(link, holder)
    r["ok"] = "error" not in r and r["lines"] > 0
    return r


async def _close_quietly(link, holder: dict) -> None:
    try:
        await link.close()
    except Exception:
        pass
    if holder.get("listener") is not None:
        await holder["listener"].close()


def _fmt(x) -> str:
    return "?" if x is None else f"{x:.0f}"


async def run_probe(cfg: Config) -> int:
    log = BridgeLog(cfg.log_dir, echo=cfg.echo, name="probe")
    log.add_secret(cfg.token)
    log.add_secret(cfg.mqtt_password)
    say = lambda text, tag="PR": log.say(text, tag=tag)   # noqa: E731
    say(f"probe {BRIDGE_VERSION} ({CONTRACT_VERSION}) python {sys.version.split()[0]}; {dep_versions()}; "
        f"log: {log.path}")
    for note in cfg.notes:
        say(note, tag="ERR" if note.startswith("WARNING") else "PR")
    parts: list[str] = []
    all_ok = True
    loop = asyncio.get_running_loop()

    # 1. HTTPS GET
    url = cfg.probe_url
    say(f"[HTTPS] GET {url}" + ("   (note: plain http://, not HTTPS)" if url.lower().startswith("http://") else ""))
    h = await loop.run_in_executor(None, http_probe, url, cfg.use_proxy)
    if h.get("proxy"):
        say(f"[HTTPS] via system proxy {h['proxy']}")
    if h.get("got_response"):
        say(f"[HTTPS] HTTP {h['status']} {h.get('reason', '')}, {h['bytes']} bytes | DNS {_fmt(h.get('dns_ms'))} ms"
            f"{' -> ' + h['ip'] if h.get('ip') else ''} | TCP+TLS connect {_fmt(h.get('connect_ms'))} ms | "
            f"request -> first byte {_fmt(h.get('ttfb_ms'))} ms | total {_fmt(h.get('total_ms'))} ms")
        say("[HTTPS] internet / this host reachable from this PC: YES"
            + ("" if h["ok"] else f" (but HTTP {h['status']})"))
    else:
        say(f"[HTTPS] FAILED: {h.get('error')} (DNS {_fmt(h.get('dns_ms'))} ms)", tag="ERR")
        say("[HTTPS] internet / this host reachable from this PC: NO -> use --local (backend on this PC)", tag="ERR")
    all_ok &= bool(h["ok"])
    parts.append(f"HTTPS {'OK' if h['ok'] else 'FAIL'}"
                 + (f" {h['status']} in {_fmt(h.get('total_ms'))} ms" if h.get("got_response") else ""))

    # 2. WSS connect to the backend
    if cfg.backend_url:
        derived = " (derived from the probe URL; pass --backend to choose)" if cfg.backend_derived else ""
        say(f"[WSS] connect {cfg.backend_url}{derived}")
        say("[WSS] note: the backend counts this as its bridge link for about 1 s; a running bridge "
            "reconnects by itself")
        w = await ws_probe(cfg.backend_url, cfg.use_proxy, token=cfg.token, token_in_url=cfg.token_in_url)
        if w["ok"]:
            rtts = w["rtt_ms"]
            say(f"[WSS] handshake (DNS+TCP+TLS+upgrade) {_fmt(w['open_ms'])} ms | ping round trips "
                f"{' / '.join(_fmt(x) for x in rtts)} ms (min {_fmt(min(rtts))}, avg {_fmt(sum(rtts) / len(rtts))})")
            parts.append(f"WSS OK open {_fmt(w['open_ms'])} ms, ping min {_fmt(min(rtts))} ms")
        else:
            say(f"[WSS] FAILED: {w.get('error')}"
                + (f" after {_fmt(w.get('open_ms'))} ms; the host IS reachable" if w.get("reachable") else ""),
                tag="ERR")
            parts.append("WSS FAIL" + (f" (HTTP {w.get('status')})" if w.get("status") else ""))
        all_ok &= bool(w["ok"])
    else:
        say("[WSS] skipped (--no-backend)")

    # 3. optional: listen on the board link (read only)
    if cfg.board_mode:
        say(f"[BOARD] listening on {cfg.board_mode} {cfg.board_target} for {cfg.probe_listen_s:g} s "
            f"(read only: nothing is written, no bind)")
        b = await board_probe(cfg, cfg.probe_listen_s)
        if "error" in b:
            msg = f"[BOARD] FAILED to open {b.get('name')}: {b['error']}"
            if b.get("busy"):
                tt = await loop.run_in_executor(None, tera_term_running)
                msg += "\n        " + busy_message(cfg.board_target, cfg.retry_s, 1) + busy_details(cfg.board_target, tt)
            say(msg, tag="ERR")
            parts.append("BOARD FAIL")
        else:
            opened = f"opened in {_fmt(b.get('open_ms'))} ms"
            if cfg.board_mode == "mqtt":
                opened = f"broker connect+subscribe {_fmt(b.get('open_ms'))} ms (granted QoS {b.get('granted_qos')})"
            say(f"[BOARD] {b['name']}: {opened}; {b['lines']} line(s) in {cfg.probe_listen_s:g} s "
                f"({b['frames']} frames, {b['diag']} '#' diagnostics, {b['other']} other)"
                + (f"; first frame {b['first']}" if b["first"] else ""))
            if not b["lines"]:
                say(f"[BOARD] no board output seen. {link_hint(cfg.board_mode, 'silence')}", tag="ERR")
            parts.append(f"BOARD {'OK' if b['ok'] else 'SILENT'} {b['lines']} lines")
        all_ok &= bool(b["ok"])

    say(("PROBE OK: " if all_ok else "PROBE FAILED: ") + " | ".join(parts), tag="PR" if all_ok else "ERR")
    log.close()
    return 0 if all_ok else 1


# --------------------------------------------------------------------------- CLI
def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="serial_bridge.py",
        description=f"HANDOVER lab-PC bridge {BRIDGE_VERSION}: board UART/TCP/MQTT <-> backend WebSocket "
                    f"({CONTRACT_VERSION}: sections 1, 4a, 6).")
    p.add_argument("--version", action="version", version=f"%(prog)s {BRIDGE_VERSION} ({CONTRACT_VERSION})")
    b = p.add_mutually_exclusive_group()
    b.add_argument("--serial", metavar="PORT", help="serial port, e.g. COM4 (or a pyserial URL)")
    b.add_argument("--tcp", metavar="HOST:PORT", help="connect to the board simulator, e.g. 127.0.0.1:7001")
    b.add_argument("--tcp-listen", metavar="HOST:PORT",
                   help="listen for the board as a TCP client (CONTRACTS 1 alternative), e.g. 0.0.0.0:50007")
    b.add_argument("--mqtt", metavar="HOST[:PORT]",
                   help="Velxio ESP32-S3 target via an MQTT broker, e.g. broker.hivemq.com:1883 (needs --topic-prefix)")
    m = p.add_argument_group("MQTT options (with --mqtt)")
    m.add_argument("--topic-prefix", metavar="P",
                   help="subscribe P/up (board -> host frames), publish P/down (host -> board cmds)")
    m.add_argument("--mqtt-tls", action="store_true",
                   help=f"TLS to the broker (default port then {MQTT_TLS_PORT}); system CA store")
    m.add_argument("--mqtt-client-id", metavar="ID", help="override the client id (default: derived from the prefix)")
    m.add_argument("--allow-public-broker", action="store_true",
                   help="allow a non-loopback/non-private broker (outside the CONTRACTS 12.3 trust model: anyone "
                        "reading the topic can inject commands); demo data only, random prefix required")
    k = p.add_mutually_exclusive_group()
    k.add_argument("--backend", metavar="URL",
                   help="backend WS URL, e.g. wss://example.org/ws/bridge (default: env BRIDGE_BACKEND)")
    k.add_argument("--local", action="store_true", help=f"backend on this PC: {LOCAL_BACKEND}")
    k.add_argument("--no-backend", action="store_true", help="board only: bind + log, no WebSocket")
    p.add_argument("--probe", metavar="URL",
                   help="check mode: one HTTPS GET to URL + one WSS connect to the backend (--backend/--local/"
                        "BRIDGE_BACKEND, else derived from URL), round-trip times; with a board option also "
                        "listens on it (read only). Exit 0 = all OK")
    p.add_argument("--probe-listen-s", type=float, default=3.0, metavar="S",
                   help="--probe: seconds to listen on the board link (default 3)")
    p.add_argument("--new-topic-prefix", action="store_true", help="print a random 16-hex MQTT topic prefix and exit")
    p.add_argument("--env-file", metavar="PATH", help="extra .env file (default: bridge/.env, then ./.env)")
    p.add_argument("--log-dir", metavar="DIR", default=str(Path(__file__).resolve().parent / "logs"))
    p.add_argument("--retry-s", type=float, default=3.0, help="board reconnect interval (default 3 s)")
    p.add_argument("--forward-diag", action="store_true",
                   help="also forward '#' diagnostic lines up as {\"dir\":\"up\",\"diag\":...} (default: log only)")
    p.add_argument("--quiet", action="store_true", help="do not print every state heartbeat")
    p.add_argument("--no-proxy", action="store_true", help="ignore system proxy settings for the backend")
    p.add_argument("--token-in-url", action="store_true",
                   help="send BRIDGE_TOKEN as ?token= (old backends only; access logs then print it)")
    return p.parse_args(argv)


def build_config(args) -> Config:
    here = Path(__file__).resolve().parent
    env_files = [Path(args.env_file)] if args.env_file else []
    load_dotenv(env_files + [here / ".env", Path.cwd() / ".env"])
    notes: list[str] = []

    mode = target = None
    if args.serial:
        mode, target = "serial", args.serial
    elif args.tcp:
        mode, target = "tcp", args.tcp
        split_host_port(target)
    elif args.tcp_listen:
        mode, target = "tcp-listen", args.tcp_listen
        split_host_port(target)
    elif args.mqtt:
        mode, target = "mqtt", args.mqtt
    if mode is None and not args.probe:
        raise SystemExit("error: give one board link: --serial PORT, --tcp HOST:PORT, --tcp-listen HOST:PORT or "
                         "--mqtt HOST[:PORT] --topic-prefix P (or --probe URL)")

    prefix = None
    if mode == "mqtt":
        try:
            host, port = parse_mqtt_target(target, args.mqtt_tls)
            prefix = validate_topic_prefix(args.topic_prefix)
        except ValueError as e:
            raise SystemExit(f"error: {e}")
        target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
        try:
            importlib.import_module("paho.mqtt.client")
        except ImportError:
            raise SystemExit(f"error: --mqtt needs paho-mqtt: python -m pip install {PAHO_PIN}")
        if not is_private_host(host):
            if not args.allow_public_broker:
                raise SystemExit(PUBLIC_BROKER_REFUSED.format(host=host))
            if not prefix_looks_random(prefix):
                raise SystemExit(f"error: topic prefix {prefix!r} has no 16 random hex characters; on a public broker "
                                 f"that is guessable. Get one with --new-topic-prefix.")
            notes.append(PUBLIC_BROKER_NOTICE)
            notes.append("WARNING: public broker allowed (--allow-public-broker): outside the CONTRACTS 12.3 trust "
                         "model, anyone reading the topic can inject commands. Demo data only; stop the bridge "
                         "after the demo.")
            if not args.mqtt_tls:
                notes.append("note: plain MQTT (no TLS) to a public broker: anyone on the path can read the demo "
                             "frames. --mqtt-tls encrypts the bridge side (the Velxio board side is separate).")
    elif args.topic_prefix or args.mqtt_tls or args.mqtt_client_id or args.allow_public_broker:
        raise SystemExit("error: --topic-prefix / --mqtt-tls / --mqtt-client-id / --allow-public-broker need --mqtt")

    token = os.environ.get("BRIDGE_TOKEN") or None
    url = None
    derived = False
    if args.probe:
        if urlsplit(args.probe).scheme.lower() not in ("http", "https") or not urlsplit(args.probe).hostname:
            raise SystemExit(f"error: --probe needs an http(s) URL, got {args.probe!r}")
        if not args.no_backend:
            url = LOCAL_BACKEND if args.local else (args.backend or os.environ.get("BRIDGE_BACKEND"))
            if not url:
                url, derived = derive_ws_url(args.probe), True
            if urlsplit(url).scheme not in ("ws", "wss"):
                raise SystemExit(f"error: backend URL must start with ws:// or wss://, got {url!r}")
            token = url_token(url) or token
            url = apply_token(url, token) if args.token_in_url else strip_token(url)
            if not token and not is_loopback_url(url):
                notes.append("note: BRIDGE_TOKEN is not set: the WSS probe expects HTTP 403, which still proves "
                             "the backend host is reachable")
    elif not args.no_backend:
        url = LOCAL_BACKEND if args.local else (args.backend or os.environ.get("BRIDGE_BACKEND"))
        if not url:
            raise SystemExit("error: give --backend URL, --local or --no-backend (or set BRIDGE_BACKEND)")
        if urlsplit(url).scheme not in ("ws", "wss"):
            raise SystemExit(f"error: backend URL must start with ws:// or wss://, got {url!r}")
        token = url_token(url) or token
        url = apply_token(url, token) if args.token_in_url else strip_token(url)
        if not token and not is_loopback_url(url):
            raise SystemExit("error: BRIDGE_TOKEN is not set (env var or bridge/.env) and the backend is remote")
    return Config(board_mode=mode, board_target=target, backend_url=url, log_dir=Path(args.log_dir),
                  token=token, token_in_url=bool(args.token_in_url),
                  retry_s=args.retry_s, forward_diag=args.forward_diag, quiet=args.quiet,
                  use_proxy=not args.no_proxy, topic_prefix=prefix, mqtt_tls=bool(args.mqtt_tls),
                  mqtt_username=os.environ.get("MQTT_USERNAME") or None,
                  mqtt_password=os.environ.get("MQTT_PASSWORD") or None,
                  mqtt_client_id=args.mqtt_client_id, probe_url=args.probe,
                  probe_listen_s=args.probe_listen_s, backend_derived=derived, notes=notes)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    args = parse_args(argv)
    if args.new_topic_prefix:
        print(secrets.token_hex(8))
        return 0
    cfg = build_config(args)
    if cfg.probe_url:
        try:
            return asyncio.run(run_probe(cfg))
        except KeyboardInterrupt:
            return 130
    bridge = Bridge(cfg)
    try:
        asyncio.run(bridge.run())
    except KeyboardInterrupt:
        pass
    print(f"[bridge] stopped. Log: {bridge.log.path}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
