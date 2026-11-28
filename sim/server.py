"""
Simulated HANDOVER board as a TCP NDJSON endpoint (stands in for COM4 115200 8N1).
CONTRACTS v1.2 (the reference policy is sim/policy.py).

  board port   127.0.0.1:7001  exactly the UART protocol (one client; a 2nd is refused).
               Startup = unbound (evt boot + state CHECKING "boot":"unbound"); state heartbeat
               every 1000 ms real time + immediately on change; '#' lines are diagnostics.
  control port 127.0.0.1:7002  JSON lines that act on the simulated hardware / room:
      {"hw":"btn1"} {"hw":"btn2"} {"hw":"pot","min":20} {"hw":"pot","raw":2048}
      {"obs":"person"} {"obs":"none"} {"obs":"invalid"|"unknown"} {"obs":"valid"}
      {"obs":{"mask_pct":1.0}}  frames carry exactly this mask area (p_on/p_off threshold tests)
      {"desk":"changed","zone":"window"} {"desk":"clear"} {"desk":"clear","zone":"window"}
      {"desk":"global"} / {"desk":"global_off"}  lighting change / camera moved (> g_max)
      {"sensor":"freeze"} {"sensor":"thaw"} (alias "unfreeze")
      {"key_payload":"0x7ee60278"} (+ optional "pad":1)  a decoded Sound Key frame (post-decoder)
      {"audio_wav":"<path to a .wav>"}  what mic 1 hears: decoded with codec.decode_pcm; each
          distinct payload of the playback becomes one key event (the 2nd copy is ignored);
          muted while the board's own clip plays + 300 ms
      {"reset":true} (alias {"hw":"reset"}) = board reset -> new power-on, unbound, RX cleared
      {"uart":"stall"} {"uart":"resume"} = host->board lines stay queued in the board's RX
          (policy task busy) until resume; a reset clears them (T16 "reset while queued")
      {"scenario":"leave_item"} {"query":"camera"} {"query":"board"} {"query":"uart"}
      {"advance_real_ms":301000}  TEST ONLY: the board's monotonic clock jumps forward N ms at once
          (1..3600000), as if N real ms passed with no host traffic (the camera delivers the frames
          of that span; policy timers advance by N x clock_scale). Used by run_e2e for the R14
          "no sync for > 5 real min" and Sound Key clock_stale checks without waiting 5 minutes.
      Each control line gets exactly one JSON reply line ({"ok":true,...} or {"ok":false,"error":..}).
  console      optional interactive line commands on stdin (type 'help').

Inputs are queued and processed once per policy tick (50 ms) in the CONTRACTS 12.5 precedence:
camera frames (sensor freshness) -> buttons -> Sound Key results -> host commands (id order) ->
policy timers. The Sound Key room key comes from the environment (SOUNDKEY_ROOM_KEY_HEX, as in the
backend's .env, never printed); without it the codec's PUBLIC test key is used and a '#' line says so.

Run:  .venv\\Scripts\\python -m sim.server           (from C:\\Users\\chris\\Desktop\\hackathon)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

if __package__ in (None, ""):                      # allow `python sim\server.py`
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim.observations import SCENARIOS, ScriptedCamera
from sim.policy import (CHECKED_ZONES, MAX_LINE_BYTES, ROOM, BoardPolicy, Clock, Out, encode,
                        parse_code32, snap_dial)

try:
    from soundkey.py import codec
except Exception:                                   # pragma: no cover
    codec = None

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7001
DEFAULT_CTL_PORT = 7002
ECO_FRAME_PERIOD_MS = 1000          # reduced duty cycle while ECO
RX_STALL_MAX_LINES = 64             # a stalled RX queue keeps at most this many host lines
DEFAULT_CLIP_MS = 1000              # nominal own-clip length for the decoder mute window
MUTE_TAIL_MS = 300                  # 11.4: muted while the board's own clip plays + 300 ms


def room_key_from_env() -> Tuple[Optional[bytes], str]:
    """(key, label). SOUNDKEY_ROOM_KEY_HEX from the environment (never printed), else the codec's
    PUBLIC test key."""
    if codec is None:
        return None, "none (soundkey codec not importable)"
    hexkey = os.environ.get("SOUNDKEY_ROOM_KEY_HEX", "").strip()
    if hexkey:
        try:
            return codec.key_from_hex(hexkey), "from env SOUNDKEY_ROOM_KEY_HEX"
        except ValueError:
            return codec.key_from_hex(codec.TEST_KEY_HEX), "PUBLIC test key (env key invalid)"
    return codec.key_from_hex(codec.TEST_KEY_HEX), "PUBLIC test key (SOUNDKEY_ROOM_KEY_HEX not set)"


def real_clock() -> Clock:
    return Clock(lambda: time.monotonic() * 1000.0)


class _BoardProtocol(asyncio.Protocol):
    """The 'UART': raw bytes in, NDJSON lines out. Owns its own RX buffer so a board reset
    can clear RX exactly like the firmware does at startup."""

    def __init__(self, server: "SimServer"):
        self.server = server
        self.transport: Optional[asyncio.Transport] = None
        self.rx = bytearray()
        self.rejected = False

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]
        if self.server.client is not None:
            self.rejected = True
            transport.write(b"# sim: busy, one client only (like COM4)\n")  # type: ignore[attr-defined]
            transport.close()
            return
        self.server.client = self
        self.server._console_note("host connected on board port")

    def data_received(self, data: bytes) -> None:
        if self.rejected:
            return
        self.rx.extend(data)
        while True:
            nl = self.rx.find(b"\n")
            if nl < 0:
                break
            line = bytes(self.rx[:nl])
            del self.rx[:nl + 1]
            self.server.rx_line(line)
        if len(self.rx) > 4 * MAX_LINE_BYTES:      # runaway line without newline
            self.rx.clear()
            self.server.send(["# rx dropped: line > 768 bytes"])

    def connection_lost(self, exc: Optional[Exception]) -> None:
        if not self.rejected and self.server.client is self:
            self.server.client = None
            self.server._console_note("host disconnected")

    def write_line(self, line: str) -> None:
        if self.transport is not None and not self.transport.is_closing():
            self.transport.write(line.encode("utf-8") + b"\n")


class SimServer:
    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT,
                 ctl_port: int = DEFAULT_CTL_PORT, frame_period_ms: int = 200, tick_ms: int = 50,
                 seed: int = 7, echo: str = "none", console: bool = False,
                 scenario: Optional[str] = None, eco_duty_cycle: bool = True,
                 room_key: Any = "env", clip_ms: int = DEFAULT_CLIP_MS):
        self.host, self.port, self.ctl_port = host, port, ctl_port
        self.frame_period_ms = frame_period_ms
        self.tick_ms = tick_ms
        self.echo = echo                    # none | events | all
        self.console = console
        self.eco_duty_cycle = eco_duty_cycle
        self.camera = ScriptedCamera(frame_period_ms=frame_period_ms, seed=seed)
        self.real_offset_ms = 0.0           # control {"advance_real_ms":N} (test-only time skip)
        self.clock = Clock(self._mono_ms)
        self.policy: BoardPolicy = None  # type: ignore[assignment]
        self.client: Optional[_BoardProtocol] = None
        self.boots = 0
        self.rx_stalled = False             # control {"uart":"stall"}: host lines wait in RX
        self.rx_held: List[bytes] = []
        self.rx_dropped_on_reset = 0        # held lines a reset threw away (total)
        # inputs waiting for the next policy tick (12.5 precedence)
        self._q_hw: List[Tuple[Any, ...]] = []
        self._q_keys: List[Dict[str, Any]] = []
        self._q_lines: List[bytes] = []
        if room_key == "env":
            self.room_key, self.key_label = room_key_from_env()
        else:
            self.room_key, self.key_label = room_key, "given by the caller"
        self.clip_ms = int(clip_ms)
        self.mute_until_ms = 0
        self._initial_scenario = scenario
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._board_srv: Optional[asyncio.AbstractServer] = None
        self._ctl_srv: Optional[asyncio.AbstractServer] = None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.ready = threading.Event()

    # ---------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        self._board_srv = await self.loop.create_server(lambda: _BoardProtocol(self), self.host, self.port)
        self._ctl_srv = await asyncio.start_server(self._ctl_client, self.host, self.ctl_port)
        self.port = self._board_srv.sockets[0].getsockname()[1]
        self.ctl_port = self._ctl_srv.sockets[0].getsockname()[1]
        self._running = True
        self.reset_board()
        if self._initial_scenario:
            self.camera.load_scenario(self._initial_scenario, self.clock.real_ms())
        self._task = self.loop.create_task(self._run())
        self.ready.set()

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        for srv in (self._board_srv, self._ctl_srv):
            if srv:
                srv.close()
                await srv.wait_closed()
        if self.client and self.client.transport:
            self.client.transport.close()

    async def serve_forever(self) -> None:
        await self.start()
        if self.console:
            self._start_console_thread()
        print(f"# sim: board NDJSON on {self.host}:{self.port}  control on {self.host}:{self.ctl_port}"
              f"  room {ROOM}  source=simulator  (Ctrl+C to stop)", flush=True)
        try:
            while self._running:
                await asyncio.sleep(0.5)
        finally:
            await self.stop()

    def reset_board(self) -> None:
        """Power-cycle/reset: new policy instance (unbound, seq/rev from 0), RX cleared."""
        if self.client is not None:
            self.client.rx.clear()
        # the firmware clears UART RX at startup: queued (stalled) host lines never run
        self.rx_dropped_on_reset += len(self.rx_held)
        self.rx_held.clear()
        self.rx_stalled = False
        self._q_hw.clear()                    # a power cut loses everything not yet processed
        self._q_keys.clear()
        self._q_lines.clear()
        self.mute_until_ms = 0
        self.camera.reboot()
        self.clock = Clock(self._mono_ms)
        self.policy = BoardPolicy(self.clock, room=ROOM, source="simulator", scene="na",
                                  room_key=self.room_key)
        self.boots += 1
        self.send(self.policy.drain())
        self.send([f"# sim: sound key room key = {self.key_label}"])

    def _mono_ms(self) -> float:
        """The board's monotonic ms: the host's monotonic clock + the test-only skip offset."""
        return time.monotonic() * 1000.0 + self.real_offset_ms

    async def _run(self) -> None:
        while self._running:
            try:
                self.step()
            except Exception as exc:                   # keep the board alive, report on the wire
                self.send([f"# sim internal error: {exc!r}"])
            await asyncio.sleep(self.tick_ms / 1000.0)

    def step(self) -> None:
        """One policy tick: sensor -> buttons -> Sound Key -> host cmds (id order) -> timers."""
        now = self.clock.real_ms()
        if self.eco_duty_cycle:
            self.camera.frame_period_ms = (ECO_FRAME_PERIOD_MS if self.policy.state == "ECO"
                                           else self.frame_period_ms)
        obs = self.camera.poll(now)
        hw, self._q_hw = self._q_hw, []
        keys, self._q_keys = self._q_keys, []
        lines, self._q_lines = self._q_lines, []
        self.send(self.policy.run_tick(obs, hw, keys, lines))

    # ---------------------------------------------------------------- I/O
    def send(self, outs: List[Out]) -> None:
        for o in outs:
            if isinstance(o, dict) and o.get("kind") == "evt" and o.get("type") == "audio":
                # the decoder is muted while the board's own clip plays, plus 300 ms (11.4)
                self.mute_until_ms = self.clock.real_ms() + self.clip_ms + MUTE_TAIL_MS
            line = encode(o)
            if self.client is not None:
                self.client.write_line(line)
            self._echo(o, line)

    def rx_line(self, raw: bytes) -> None:
        if self.rx_stalled:
            if len(self.rx_held) < RX_STALL_MAX_LINES:
                self.rx_held.append(bytes(raw))
            return
        self._q_lines.append(bytes(raw))      # processed at the next policy tick

    def hear_wav(self, path: str) -> Dict[str, Any]:
        """Mic 1 hears a WAV: decode it (codec.decode_pcm) and queue one key event per distinct
        payload of the playback (the identical 2nd copy is ignored, 12.2). A garbled frame with
        nothing decodable -> one crc result."""
        if codec is None:
            return {"ok": False, "error": "soundkey codec not available"}
        now = self.clock.real_ms()
        if now < self.mute_until_ms:
            self.send(["# sim mic: muted (own clip playing), chime ignored"])
            return {"ok": True, "muted": True, "decoded": [], "garbled": 0}
        samples, sr = codec.read_wav(path)
        garbled: List[Any] = []
        payloads = codec.decode_pcm(samples, sr, garbled=garbled)
        seen: List[int] = []
        for p in payloads:
            if p not in seen:
                seen.append(p)
        for p in seen:
            self._q_keys.append({"payload": p, "pad": 0, "source": "simulator"})
        if not seen and garbled:
            self._q_keys.append({"payload": None, "pad": 1, "source": "simulator"})
        self.send([f"# sim mic: {len(seen)} payload(s), {len(garbled)} garbled frame(s)"])
        return {"ok": True, "muted": False, "decoded": [f"0x{p:08x}" for p in seen],
                "garbled": len(garbled)}

    def _uart_status(self) -> Dict[str, Any]:
        return {"stalled": self.rx_stalled, "held": len(self.rx_held),
                "dropped_on_reset": self.rx_dropped_on_reset}

    def _echo(self, o: Out, line: str) -> None:
        if self.echo == "none":
            return
        if self.echo == "all":
            print(line, flush=True)
            return
        if isinstance(o, str):
            print(line, flush=True)
        elif o.get("kind") in ("ack", "evt"):
            print(_pretty(o), flush=True)
        elif o.get("kind") == "state":
            key = (o["state"], o["presence"], o["local_hold"], o["rev"], o["boot"])
            if key != getattr(self, "_last_echo_key", None):
                self._last_echo_key = key
                print(_pretty(o), flush=True)

    def _console_note(self, text: str) -> None:
        if self.echo != "none":
            print(f"# sim: {text}", flush=True)

    # ---------------------------------------------------------------- control
    def control(self, obj: Any) -> Dict[str, Any]:
        """Apply one control-port JSON object; returns the reply object."""
        if not isinstance(obj, dict):
            return {"ok": False, "error": "expected a JSON object"}
        try:
            now = self.clock.real_ms()
            if "reset" in obj:
                if obj["reset"] is not True:
                    return {"ok": False, "error": "reset must be true"}
                self.reset_board()
                self.send(["# sim reset: new power-on, board unbound"])
                return {"ok": True, "reset": True, "boots": self.boots}
            if "hw" in obj:
                hw = obj["hw"]
                dial = self.policy.dial_min
                if hw in ("btn1", "btn2"):
                    self._q_hw.append((hw,))           # processed at the next policy tick
                elif hw == "pot":
                    if "min" in obj:
                        minutes = float(obj["min"])
                    elif "raw" in obj:                # 12-bit SAR ADC reading
                        raw = max(0, min(4095, int(obj["raw"])))
                        minutes = 10 + 20 * raw / 4095.0
                    else:
                        return {"ok": False, "error": "pot needs min or raw"}
                    self._q_hw.append(("pot", minutes))
                    dial = snap_dial(minutes)
                elif hw == "reset":
                    self.reset_board()
                else:
                    return {"ok": False, "error": f"unknown hw {hw!r}"}
                self.send([f"# sim hw {hw}"])
                return {"ok": True, "hw": hw, "dial_min": dial}
            if "key_payload" in obj:
                payload = parse_code32(obj["key_payload"])
                pad = obj.get("pad", 0)
                if payload is None or pad not in (0, 1):
                    return {"ok": False, "error": "key_payload must be '0x' + up to 8 hex digits, pad 0|1"}
                self._q_keys.append({"payload": payload, "pad": pad, "source": "simulator"})
                self.send([f"# sim mic: key payload 0x{payload:08x} pad {pad}"])
                return {"ok": True, "queued": f"0x{payload:08x}"}
            if "audio_wav" in obj:
                path = obj["audio_wav"]
                if not isinstance(path, str) or not os.path.isfile(path):
                    return {"ok": False, "error": "audio_wav must be an existing WAV file path"}
                return self.hear_wav(path)
            if "obs" in obj:
                o = obj["obs"]
                if isinstance(o, dict) and "mask_pct" in o:
                    self.camera.set_mask(float(o["mask_pct"]))
                    self.send([f"# sim camera mask {o['mask_pct']}%"])
                    return {"ok": True, "camera": self.camera.status()}
                if o in ("person", "none"):
                    self.camera.set_presence(o)
                elif o in ("invalid", "unknown"):
                    self.camera.set_valid(False)
                elif o == "valid":
                    self.camera.set_valid(True)
                else:
                    return {"ok": False, "error": f"unknown obs {o!r}"}
                self.send([f"# sim camera {o}"])
                return {"ok": True, "camera": self.camera.status()}
            if "desk" in obj:
                d, zone = obj["desk"], obj.get("zone")
                if d == "changed":
                    if zone not in CHECKED_ZONES:
                        return {"ok": False, "error": f"zone must be one of {CHECKED_ZONES}"}
                    self.camera.desk_change(zone)
                elif d == "clear":
                    if zone not in (None, "all") + CHECKED_ZONES:
                        return {"ok": False, "error": f"zone must be one of {CHECKED_ZONES}"}
                    self.camera.desk_clear(zone)
                elif d in ("global", "global_off"):
                    self.camera.set_global_change(d == "global")
                else:
                    return {"ok": False, "error": "desk must be changed|clear|global|global_off"}
                self.send([f"# sim desk {d} {zone or 'all'}"])
                return {"ok": True, "camera": self.camera.status()}
            if "sensor" in obj:
                s = obj["sensor"]
                if s == "freeze":
                    self.camera.freeze()
                elif s in ("thaw", "unfreeze"):
                    self.camera.unfreeze(now)
                else:
                    return {"ok": False, "error": "sensor must be freeze|thaw"}
                self.send([f"# sim sensor {s}"])
                return {"ok": True, "camera": self.camera.status()}
            if "uart" in obj:
                u = obj["uart"]
                if u == "stall":
                    self.rx_stalled = True
                elif u == "resume":
                    self.rx_stalled = False
                    held, self.rx_held = self.rx_held, []
                    self._q_lines.extend(held)            # in arrival order, as the FIFO would
                else:
                    return {"ok": False, "error": "uart must be stall|resume"}
                return {"ok": True, "uart": self._uart_status()}
            if "advance_real_ms" in obj:
                n = obj["advance_real_ms"]
                if isinstance(n, bool) or not isinstance(n, (int, float)) or not 1 <= n <= 3_600_000:
                    return {"ok": False, "error": "advance_real_ms must be a number 1..3600000"}
                self.real_offset_ms += float(n)
                self.send([f"# sim TEST: board monotonic clock skipped forward {int(n)} ms"])
                return {"ok": True, "advanced_ms": int(n), "real_ms": self.clock.real_ms()}
            if "scenario" in obj:
                name = obj["scenario"]
                if name not in SCENARIOS:
                    return {"ok": False, "error": f"unknown scenario; have {sorted(SCENARIOS)}"}
                self.camera.load_scenario(name, now)
                self.send([f"# sim scenario {name}"])
                return {"ok": True, "scenario": name}
            if "query" in obj:
                if obj["query"] == "camera":
                    return {"ok": True, "camera": self.camera.status()}
                if obj["query"] == "board":
                    return {"ok": True, "board": self.policy.snapshot()}
                if obj["query"] == "uart":
                    return {"ok": True, "uart": self._uart_status()}
                return {"ok": False, "error": "query must be camera|board|uart"}
        except (ValueError, TypeError) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": False, "error": "unknown control object"}

    async def _ctl_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                text = line.decode("utf-8", "replace").strip()
                if not text:
                    continue
                try:
                    reply = self.control(json.loads(text))
                except ValueError:
                    reply = {"ok": False, "error": "bad JSON"}
                writer.write((json.dumps(reply, separators=(",", ":")) + "\n").encode())
                await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    # ---------------------------------------------------------------- console
    def _start_console_thread(self) -> None:
        print(CONSOLE_HELP, flush=True)

        def reader() -> None:
            for line in sys.stdin:
                if self.loop is None:
                    return
                self.loop.call_soon_threadsafe(self._console_line, line.strip())
            # EOF: leave the server running (e.g. started with stdin closed)

        threading.Thread(target=reader, name="sim-console", daemon=True).start()

    def _console_line(self, line: str) -> None:
        if not line:
            return
        parts = line.split(None, 1)
        word, rest = parts[0].lower(), (parts[1] if len(parts) > 1 else "")
        table = {"b1": {"hw": "btn1"}, "btn1": {"hw": "btn1"}, "b2": {"hw": "btn2"},
                 "global": {"desk": "global"}, "global_off": {"desk": "global_off"},
                 "btn2": {"hw": "btn2"}, "reset": {"hw": "reset"}, "p": {"obs": "person"},
                 "person": {"obs": "person"}, "n": {"obs": "none"}, "none": {"obs": "none"},
                 "invalid": {"obs": "invalid"}, "valid": {"obs": "valid"},
                 "freeze": {"sensor": "freeze"}, "unfreeze": {"sensor": "thaw"},
                 "thaw": {"sensor": "thaw"}, "stall": {"uart": "stall"},
                 "resume": {"uart": "resume"}}
        if word in ("h", "help", "?"):
            print(CONSOLE_HELP, flush=True)
            return
        if word in ("q", "quit", "exit"):
            self._running = False
            return
        if word in ("s", "state"):
            print(json.dumps(self.policy.snapshot()), flush=True)
            return
        if word == "cmd":
            self.rx_line(rest.encode("utf-8"))
            return
        if word in table:
            obj: Dict[str, Any] = table[word]
        elif word == "pot":
            obj = {"hw": "pot", "min": rest or "20"}
        elif word == "desk":
            obj = {"desk": "changed", "zone": rest.strip() or "window"}
        elif word == "clear":
            obj = {"desk": "clear", "zone": rest.strip() or None}
        elif word == "scenario":
            obj = {"scenario": rest.strip()}
        elif word == "key":
            obj = {"key_payload": rest.strip()}
        elif word == "wav":
            obj = {"audio_wav": rest.strip().strip('"')}
        elif word == "mask":
            obj = {"obs": {"mask_pct": rest.strip() or "0"}}
        else:
            print(f"# unknown console command {word!r} (type help)", flush=True)
            return
        reply = self.control(obj)
        if not reply.get("ok"):
            print(f"# control error: {reply.get('error')}", flush=True)


CONSOLE_HELP = """# console: b1 | b2 | pot <10..30> | p(erson) | n(one) | invalid | valid | freeze | thaw
#          desk <window|center|door> | clear [zone] | global | global_off | mask <pct>
#          key <0x8hex> | wav <path.wav> | scenario <name> | reset | s(tate)
#          stall | resume   (host lines wait in the board RX until resume; reset drops them)
#          cmd {json cmd line as the host would send it} | help | quit"""


def _pretty(f: Dict[str, Any]) -> str:
    k = f.get("kind")
    if k == "ack":
        lease = f" lease={f['lease_id']}" if "lease_id" in f else ""
        return f"  ack  id={f['id']} ok={f['ok']} reason={f['reason']} rev={f['rev']}{lease}"
    if k == "evt":
        extra = {x: v for x, v in f.items() if x not in ("v", "kind", "boot", "seq", "type", "rev")}
        return f"  evt  {f['type']} {json.dumps(extra) if extra else ''} rev={f['rev']}"
    lease = f" lease={f['lease']['id']}->{f['lease']['until']}" if f.get("lease") else ""
    return (f"state {f['state']:<14} presence={f['presence']:<7} hold={f['local_hold']!s:<5} "
            f"rev={f['rev']} {f['policy_time']} x{f['clock_scale']} boot={str(f['boot'])[:8]}{lease}")


class ServerThread:
    """Run a SimServer on its own event loop in a background thread (tests, hero.py)."""

    def __init__(self, **kwargs: Any):
        kwargs.setdefault("port", 0)
        kwargs.setdefault("ctl_port", 0)
        self.server = SimServer(**kwargs)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._main, name="sim-server", daemon=True)
        self._stopped = threading.Event()

    def _main(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self.server.start())
        try:
            self._loop.run_forever()
        finally:
            self._loop.run_until_complete(self.server.stop())
            self._loop.close()
            self._stopped.set()

    def start(self, timeout: float = 5.0) -> "ServerThread":
        self._thread.start()
        if not self.server.ready.wait(timeout):
            raise RuntimeError("sim server did not start")
        return self

    @property
    def port(self) -> int:
        return self.server.port

    @property
    def ctl_port(self) -> int:
        return self.server.ctl_port

    def call(self, fn, *args: Any) -> Any:
        """Run fn(*args) on the server loop thread and return its result."""
        done = threading.Event()
        box: Dict[str, Any] = {}

        def run() -> None:
            try:
                box["v"] = fn(*args)
            except Exception as exc:  # pragma: no cover
                box["e"] = exc
            done.set()

        self._loop.call_soon_threadsafe(run)
        done.wait(5)
        if "e" in box:
            raise box["e"]
        return box.get("v")

    def stop(self) -> None:
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._stopped.wait(5)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="HANDOVER board simulator (NDJSON over TCP)")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="board NDJSON port (UART stand-in)")
    ap.add_argument("--ctl-port", type=int, default=DEFAULT_CTL_PORT, help="hardware/room control port")
    ap.add_argument("--frame-ms", type=int, default=200, help="camera frame period, real ms")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--scenario", choices=sorted(SCENARIOS), default=None, help="camera script at start")
    ap.add_argument("--echo", choices=("none", "events", "all"), default="events",
                    help="console echo of board output")
    ap.add_argument("--no-console", action="store_true", help="do not read console commands from stdin")
    ap.add_argument("--clip-ms", type=int, default=DEFAULT_CLIP_MS,
                    help="nominal own-clip length for the Sound Key decoder mute (+300 ms)")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass
    srv = SimServer(host=args.host, port=args.port, ctl_port=args.ctl_port,
                    frame_period_ms=args.frame_ms, seed=args.seed, echo=args.echo,
                    console=not args.no_console, scenario=args.scenario, clip_ms=args.clip_ms)
    try:
        asyncio.run(srv.serve_forever())
    except KeyboardInterrupt:
        print("# sim: stopped", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
