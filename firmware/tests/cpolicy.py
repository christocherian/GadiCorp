"""HOST ONLY: the C policy core (the same ho_core.c that runs on the CM55) behind the Python
`BoardPolicy` interface of sim/policy.py, so the reference simulator's own tests (sim/tests) and the
simulated board server (sim/server.py -> bridge -> backend) can be run against the C core unchanged.

    import cpolicy; cpolicy.install()      # BEFORE importing sim.tests.* / sim.server
    -> sim.policy.BoardPolicy is now CBoardPolicy (C core via ctypes, firmware/host/out/ho_host.dll)

Every public input of BoardPolicy (handle_line/handle_cmd/on_observation/press_btn1/press_btn2/
set_pot/key_event/tick/run_tick/drain) is one C call; the outputs are the C core's own NDJSON lines.
Attribute reads (state, rev, lease, ...) come from a read-only C introspection call. The only writes
are the test hooks used by the 768-byte worst-case frame test (lease.id, key_last, key_at_ms,
frame_id, infer_ms, mask_pct). Nothing here is board evidence.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
from collections import namedtuple
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

ROOT = Path(__file__).resolve().parents[2]
FW = ROOT / "firmware"
CORE = FW / "app" / "proj_cm55" / "source" / "handover"
DLL = FW / "host" / "out" / "ho_host.dll"
TCC = FW / "tools" / "tcc" / "tcc.exe"
C_SOURCES = [FW / "host" / "ho_host_api.c", CORE / "ho_core.c", CORE / "ho_json.c", CORE / "ho_audio.c", CORE / "ho_probe.c"] + \
    [CORE / "soundkey" / n for n in ("sk_sha256.c", "sk_hmac.c", "sk_crc8.c", "sk_verify.c", "sk_decoder.c")]
C_HEADERS = list(CORE.glob("*.h")) + list((CORE / "soundkey").glob("*.h"))

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SOURCES = ("camera_live_optical", "recorded_input_on_board", "injected_observation", "simulator")
ROOM = "Z.2.11b"
Booking = namedtuple("Booking", "id start end start_s end_s lend_ok")


def build(force: bool = False) -> Path:
    """Compile the DLL with the portable TinyCC (host only) when a source is newer than the DLL."""
    newest = max(p.stat().st_mtime for p in C_SOURCES + C_HEADERS)
    if not force and DLL.exists() and DLL.stat().st_mtime >= newest:
        return DLL
    DLL.parent.mkdir(parents=True, exist_ok=True)
    tmp = DLL.with_name(f"ho_host_{os.getpid()}.dll")
    cmd = [str(TCC), "-std=c99", "-Wall", "-Werror", "-shared", "-I" + str(CORE), "-o", str(tmp)] + [str(p) for p in C_SOURCES]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("C core build failed:\n" + r.stdout + r.stderr)
    try:
        os.replace(tmp, DLL)
    except PermissionError:          # the DLL is loaded by another process: use the fresh copy
        return tmp
    return DLL


_LIB = None


def lib() -> ctypes.CDLL:
    global _LIB
    if _LIB is None:
        override = os.environ.get("HO_HOST_DLL")      # mutation tests: a separately built DLL
        path = Path(override) if override else build()
        L = ctypes.CDLL(str(path))
        P, I, LL, D, S = ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong, ctypes.c_double, ctypes.c_char_p
        sig = {
            "hh_new": (P, [I, I, ctypes.c_char_p, I, I, LL]),
            "hh_free": (None, [P]), "hh_set_now": (None, [P, LL]), "hh_take": (S, [P]),
            "hh_line": (None, [P, ctypes.c_char_p, I]), "hh_json": (None, [P, ctypes.c_char_p]),
            "hh_obs": (None, [P, LL, LL, I, I, D, I, I, I, I, I, I, I]),
            "hh_btn": (None, [P, I]), "hh_pot": (None, [P, D]), "hh_key": (None, [P, I, ctypes.c_uint, I, I]),
            "hh_tick": (None, [P]), "hh_batch_begin": (None, [P]), "hh_batch_end": (None, [P]),
            "hh_line_id": (I, [ctypes.c_char_p, I, ctypes.POINTER(LL)]),
            "hh_info": (S, [P]), "hh_poke": (I, [P, S, S]),
            "hh_audio_config": (None, [P, I, I, I]), "hh_audio_feed": (None, [P, ctypes.POINTER(ctypes.c_short), I]),
            "hh_audio_flush": (None, [P]), "hh_audio_mute": (None, [P, I]),
            "hh_audio_take": (I, [P, ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(I), I]),
            "hh_sizeof_core": (I, []), "hh_sizeof_audio": (I, []),
            "hh_probe_replay": (None, [P, ctypes.POINTER(ctypes.c_short), I]),
        }
        for name, (res, args) in sig.items():
            fn = getattr(L, name)
            fn.restype = res
            fn.argtypes = args
        _LIB = L
    return _LIB


def parse_outputs(text: str) -> List[Union[Dict[str, Any], str]]:
    out: List[Union[Dict[str, Any], str]] = []
    for line in text.split("\n"):
        if not line:
            continue
        out.append(json.loads(line) if line.startswith("{") else line)
    return out


def line_id(line: Union[str, bytes]) -> Optional[int]:
    raw = line if isinstance(line, bytes) else line.encode("utf-8")
    v = ctypes.c_longlong()
    return v.value if lib().hh_line_id(raw, len(raw), ctypes.byref(v)) else None


def sort_lines(lines: Iterable[Union[str, bytes]]) -> List[Union[str, bytes]]:
    """§12.5 precedence 4 as the board adapter does it: lines with an id in id order (bind = 1
    first), unreadable ones after them in arrival order."""
    keyed = []
    for i, line in enumerate(lines):
        cid = line_id(line)
        keyed.append(((0, cid, i) if cid is not None else (1, 0, i), line))
    keyed.sort(key=lambda kv: kv[0])
    return [line for _, line in keyed]


class _ClockView:
    """`board.clock` as the tests use it: policy_s() is the C core's policy clock."""

    def __init__(self, board: "CBoardPolicy"):
        self._b = board

    def policy_s(self) -> float:
        return self._b._info()["policy_ms"] / 1000.0

    def real_ms(self) -> int:
        return int(self._b._clock.real_ms())

    @property
    def scale(self) -> int:
        return self._b._info()["clock_scale"]


class _LeaseView:
    def __init__(self, board: "CBoardPolicy", d: Dict[str, Any]):
        object.__setattr__(self, "_b", board)
        object.__setattr__(self, "_d", d)

    def __getattr__(self, name: str) -> Any:
        d = object.__getattribute__(self, "_d")
        if name == "until_s":
            return d["until_ms"] / 1000.0
        if name == "granted_s":
            return d["granted_ms"] / 1000.0
        if name in ("id", "session", "booking_id"):
            return d[name]
        raise AttributeError(name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name != "id":
            raise AttributeError(f"C lease view: only id is writable (test hook), not {name}")
        b = object.__getattribute__(self, "_b")
        b._poke("lease_id", str(value))
        object.__getattribute__(self, "_d")["id"] = value


class CBoardPolicy:
    """sim.policy.BoardPolicy, implemented by the C core."""

    def __init__(self, clock: Any, room: str = ROOM, source: str = "simulator", scene: str = "na",
                 dial_min: int = 20, demo: bool = True, room_key: Optional[bytes] = None, codec: Any = "default"):
        if source not in SOURCES or scene != "na" or room != ROOM:
            raise ValueError("C core adapter: room Z.2.11b, scene na and a known source only")
        if codec is None:
            room_key = None                   # "no codec on this image" = no room key -> invalid
        self._clock = clock
        self._lib = lib()
        key = bytes(room_key) if room_key else None
        self._h = self._lib.hh_new(1 if demo else 0, SOURCES.index(source), key, len(key) if key else 0,
                                   int(dial_min), int(clock.real_ms()))
        if not self._h:
            raise MemoryError("hh_new")
        self.native_source = source
        self.room = room
        self.demo = demo
        self.room_key = room_key
        self.clock = _ClockView(self)

    def __del__(self) -> None:
        h = getattr(self, "_h", None)
        if h:
            self._lib.hh_free(h)
            self._h = None

    # ------------------------------------------------------------ plumbing
    def _now(self) -> None:
        self._lib.hh_set_now(self._h, int(self._clock.real_ms()))

    def _take(self) -> List[Union[Dict[str, Any], str]]:
        return parse_outputs(self._lib.hh_take(self._h).decode("utf-8"))

    def _info(self) -> Dict[str, Any]:
        self._now()
        return json.loads(self._lib.hh_info(self._h).decode("utf-8"))

    def _poke(self, field: str, value: str) -> None:
        if not self._lib.hh_poke(self._h, field.encode(), value.encode()):
            raise ValueError(f"poke {field}={value!r} refused")

    # ------------------------------------------------------------ public inputs (BoardPolicy API)
    def drain(self) -> List[Any]:
        return self._take()

    def handle_line(self, line: Union[str, bytes]) -> List[Any]:
        self._now()
        raw = line if isinstance(line, bytes) else line.encode("utf-8")
        self._lib.hh_line(self._h, raw, len(raw))
        return self._take()

    def handle_cmd(self, cmd: Any) -> List[Any]:
        self._now()
        self._lib.hh_json(self._h, json.dumps(cmd, separators=(",", ":")).encode("utf-8"))
        return self._take()

    def _obs(self, obs: Any) -> None:
        pres = {"none": 1, "person": 2}.get(obs.presence, 0)
        desk = obs.desk
        mask_bits, vals = 0, [0, 0, 0]
        if desk is not None:
            for i, z in enumerate(("window", "center", "door")):
                if z in desk and desk[z] is not None:
                    mask_bits |= 1 << i
                    vals[i] = int(desk[z])
        self._lib.hh_obs(self._h, int(obs.frame_id), int(obs.t_ms), pres, 0 if obs.mask_pct is None else 1,
                         float(obs.mask_pct or 0.0), int(obs.infer_ms), 0 if desk is None else 1, mask_bits,
                         vals[0], vals[1], vals[2], 1 if obs.global_change else 0)

    def on_observation(self, obs: Any) -> List[Any]:
        self._now()
        self._obs(obs)
        return self._take()

    def press_btn1(self) -> List[Any]:
        self._now()
        self._lib.hh_btn(self._h, 1)
        return self._take()

    def press_btn2(self) -> List[Any]:
        self._now()
        self._lib.hh_btn(self._h, 2)
        return self._take()

    def set_pot(self, minutes: float) -> List[Any]:
        self._now()
        self._lib.hh_pot(self._h, float(minutes))
        return self._take()

    def _key(self, payload: Optional[int], pad: int = 0, source: Optional[str] = None) -> None:
        src = -1 if source is None else SOURCES.index(source)
        self._lib.hh_key(self._h, 0 if payload is None else 1, 0 if payload is None else int(payload) & 0xFFFFFFFF,
                         int(pad), src)

    def key_event(self, payload: Optional[int], pad: int = 0, source: Optional[str] = None) -> List[Any]:
        self._now()
        self._key(payload, pad, source)
        return self._take()

    def tick(self) -> List[Any]:
        self._now()
        self._lib.hh_tick(self._h)
        return self._take()

    def run_tick(self, observations: Iterable[Any] = (), hw: Iterable[Tuple[Any, ...]] = (),
                 keys: Iterable[Dict[str, Any]] = (), lines: Iterable[Union[str, bytes]] = ()) -> List[Any]:
        """One policy tick in the §12.5 precedence, as ho_board.c runs it on the CM55."""
        self._now()
        self._lib.hh_batch_begin(self._h)
        try:
            for obs in observations:
                self._obs(obs)
            for item in hw:
                if item[0] == "btn1":
                    self._lib.hh_btn(self._h, 1)
                elif item[0] == "btn2":
                    self._lib.hh_btn(self._h, 2)
                elif item[0] == "pot":
                    self._lib.hh_pot(self._h, float(item[1]))
            for k in keys:
                self._key(k.get("payload"), k.get("pad", 0), k.get("source"))
            for line in sort_lines(lines):
                raw = line if isinstance(line, bytes) else line.encode("utf-8")
                self._lib.hh_line(self._h, raw, len(raw))
        finally:
            self._lib.hh_batch_end(self._h)
        return self._take()

    # ------------------------------------------------------------ read-only views
    def presence(self) -> str:
        return self._info()["presence"]

    def absence_window_complete(self) -> bool:
        return self._info()["win"]

    def color(self) -> str:
        return self._info()["color"]

    def snapshot(self) -> Dict[str, Any]:
        return self._info()["snapshot"]

    def grace_end_s(self) -> Optional[float]:
        g = self._info()["grace_end_ms"]
        return None if g is None else g / 1000.0

    @property
    def state(self) -> str:
        return self._info()["state"]

    @property
    def rev(self) -> int:
        return self._info()["rev"]

    @property
    def seq(self) -> int:
        return self._info()["seq"]

    @property
    def boot(self) -> str:
        return self._info()["boot"]

    @property
    def local_hold(self) -> bool:
        return self._info()["local_hold"]

    @property
    def hold_session(self) -> Optional[str]:
        return self._info()["hold_session"]

    @property
    def dial_min(self) -> int:
        return self._info()["dial_min"]

    @property
    def claimed_by(self) -> Optional[str]:
        return self._info()["claimed_by"]

    @property
    def lease(self) -> Optional[_LeaseView]:
        d = self._info()["lease"]
        return None if d is None else _LeaseView(self, d)

    @property
    def _lease_counter(self) -> int:
        return self._info()["lease_counter"]

    @property
    def notice_until_s(self) -> Optional[float]:
        n = self._info()["notice_until_ms"]
        return None if n is None else n / 1000.0

    @property
    def booking(self) -> Optional[Booking]:
        b = self._info()["booking"]
        return None if b is None else Booking(b["id"], b["start"], b["end"], b["start_s"], b["end_s"], b["lend_ok"])

    def _get_key_last(self) -> str:
        return self._info()["key_last"]

    def _set_key_last(self, v: str) -> None:
        self._poke("key_last", v)

    key_last = property(_get_key_last, _set_key_last)

    def _get_key_at(self) -> Optional[int]:
        return self._info()["key_at_ms"]

    def _set_key_at(self, v: Optional[int]) -> None:
        self._poke("key_at_ms", "null" if v is None else str(int(v)))

    key_at_ms = property(_get_key_at, _set_key_at)

    def _get_frame(self) -> Optional[int]:
        return self._info()["frame_id"]

    def _set_frame(self, v: Optional[int]) -> None:
        self._poke("frame_id", "null" if v is None else str(int(v)))

    frame_id = property(_get_frame, _set_frame)

    def _get_infer(self) -> Optional[int]:
        return self._info()["infer_ms"]

    def _set_infer(self, v: Optional[int]) -> None:
        self._poke("infer_ms", "null" if v is None else str(int(v)))

    infer_ms = property(_get_infer, _set_infer)

    def _get_mask(self) -> Optional[float]:
        t = self._info()["mask_tenths"]
        return None if t is None else t / 10.0

    def _set_mask(self, v: Optional[float]) -> None:
        self._poke("mask_pct", "null" if v is None else repr(float(v)))

    mask_pct = property(_get_mask, _set_mask)


class CAudio:
    """The board's audio adapter (ho_audio.c: sk_decoder + sink) on its own, for decoder tests."""

    def __init__(self, board: Optional[CBoardPolicy] = None, deliver: bool = False):
        self._own = board is None
        if board is None:
            class _C:
                def real_ms(self) -> int:
                    return 0
            board = CBoardPolicy(_C(), room_key=None)
        self.board = board
        lib().hh_audio_config(board._h, 1 if deliver else 0, 0, 1000)

    def feed(self, samples: Iterable[float]) -> None:
        self.board._now()
        arr = [max(-32768, min(32767, int(round(x * 32767.0)))) for x in samples]
        buf = (ctypes.c_short * len(arr))(*arr)
        for i in range(0, len(arr), 3200):        # 200 ms blocks, as a PDM task would hand them over
            n = min(3200, len(arr) - i)
            lib().hh_audio_feed(self.board._h, ctypes.cast(ctypes.byref(buf, i * 2), ctypes.POINTER(ctypes.c_short)), n)

    def flush(self) -> None:
        lib().hh_audio_flush(self.board._h)

    def mute(self, clip_ms: int) -> None:
        lib().hh_audio_mute(self.board._h, int(clip_ms))

    def probe_replay(self, samples: Iterable[float]) -> List[str]:
        """The board's HO_PROBE=1 audio loop on these samples: returns the "#P ..." lines it would print."""
        self.board._now()
        arr = [max(-32768, min(32767, int(round(x * 32767.0)))) for x in samples]
        buf = (ctypes.c_short * len(arr))(*arr)
        lib().hh_probe_replay(self.board._h, buf, len(arr))
        return [o for o in self.board._take() if isinstance(o, str) and o.startswith("#P ")]

    def take(self) -> List[Tuple[int, int]]:
        p = (ctypes.c_uint * 64)()
        q = (ctypes.c_int * 64)()
        n = lib().hh_audio_take(self.board._h, p, q, 64)
        return [(p[i], q[i]) for i in range(n)]


def install() -> None:
    """Make sim.policy.BoardPolicy the C core for everything imported after this call."""
    import sim.policy as sp
    sp.BoardPolicy = CBoardPolicy           # type: ignore[misc]
    for name in ("sim.tests.rig", "sim.tests.test_contract", "sim.tests.test_rules", "sim.server"):
        mod = sys.modules.get(name)
        if mod is not None and hasattr(mod, "BoardPolicy"):
            setattr(mod, "BoardPolicy", CBoardPolicy)
