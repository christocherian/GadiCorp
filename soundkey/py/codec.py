"""Sound Key codec: the Python reference for CONTRACTS section 11.4 + section 12.2 (v1.2 wins).

Pure standard library (no numpy), so the backend can import it as-is:

    from soundkey.py import codec
    p = codec.make_payload(room_key, "Z.2.11b", 7, epoch_s)     # 32-bit [tag4|code20|crc8]
    wav = codec.render_wav(p)                                   # 2 copies + 0.2 s gap = 2.44 s, -12 dBFS peak
    codec.verify(room_key, "Z.2.11b", 7, p, epoch_s, replay)    # "ok"|"expired"|"invalid"|"replay"|"crc"
    codec.decode_pcm(samples)                                   # [payload, ...] (pad bit 0, CRC ok, 2nd copy deduped)

Signal (exact): 16 kHz mono, 9 tones f_k = 1000 + 200*k Hz, 80 ms symbols with 10 ms raised-cosine
ramps, preamble tones 0,4,8, then 11 differential data symbols t_i = (t_{i-1} + 1 + v_i) mod 9 carrying
33 bits MSB first (32 payload bits + 1 pad bit that must be 0). One frame = 14 symbols = 1.12 s.

Decoder (mirrored 1:1 by soundkey/c/sk_decoder.c): Hann-windowed Goertzel bank on 20 ms hops (320
samples, every tone sits exactly on a 50 Hz bin), per-hop normalised tone energies (level/AGC
invariant), preamble correlation with sub-hop peak interpolation for sync, 5 speed hypotheses
(0.98..1.02) for symbol timing, majority vote per symbol over the hops fully inside it (the previous
tone is excluded, because consecutive tones never repeat), then pad + CRC check, overlap suppression
and dedup of the identical second copy.
"""
from __future__ import annotations

import hashlib
import hmac as _hmac
import io
import math
import operator
import wave
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------------------------
# Constants (CONTRACTS 11.4 / 12.2)
# --------------------------------------------------------------------------------------------
SAMPLE_RATE = 16000
HOP = 320                      # 20 ms analysis hop
SYMBOL = 1280                  # 80 ms
RAMP = 160                     # 10 ms raised-cosine ramp at each symbol edge
NUM_TONES = 9
TONES_HZ = tuple(1000 + 200 * k for k in range(NUM_TONES))   # 1000 .. 2600 Hz
PREAMBLE = (0, 4, 8)
N_DATA = 11                    # 11 data symbols x 3 bits = 33 bits
N_SYMBOLS = len(PREAMBLE) + N_DATA          # 14
FRAME_SAMPLES = N_SYMBOLS * SYMBOL          # 17920 = 1.12 s
GAP_SAMPLES = 3200                          # 0.2 s
TOTAL_SAMPLES = 2 * FRAME_SAMPLES + GAP_SAMPLES   # 39040 = 2.44 s
LEVEL_DBFS = -12.0             # peak level of the rendered chime
AMPLITUDE = 10.0 ** (LEVEL_DBFS / 20.0)

WINDOW_S = 30                  # code window length, real seconds
ACCEPT_OFFSETS = (0, -1, 1)    # w-1 .. w+1 -> ok (preference order when picking the matched window)
EXPIRED_OFFSETS = (-2, -3)     # w-2, w-3 -> expired
SEARCH_OFFSETS = ACCEPT_OFFSETS + EXPIRED_OFFSETS
REPLAY_SLOTS = 16              # ring of accepted (booking_id, window)

# Attempt limit + clock rules (CONTRACTS 12.2)
MAX_FAILS = 5
FAIL_WINDOW_MS = 60_000
COOLDOWN_MS = 60_000
CLOCK_STALE_MS = 300_000

OK = "ok"
EXPIRED = "expired"
INVALID = "invalid"
REPLAY = "replay"
CRC = "crc"
CLOCK_STALE = "clock_stale"
COOLDOWN = "cooldown"          # not a contract reason name; the door shows "please wait 1 min"
RESULTS = (OK, EXPIRED, INVALID, REPLAY, CRC)

# Public TEST key used for vectors, tests and the Live Lab path test. NEVER flash it as a real key.
TEST_KEY_HEX = hashlib.sha256(b"HANDOVER-SOUNDKEY-PUBLIC-TEST-KEY-NOT-SECRET").hexdigest()
TEST_ROOM = "Z.2.11b"


# --------------------------------------------------------------------------------------------
# CRC-8 (poly 0x07, init 0x00, no reflection, no xorout = CRC-8/SMBUS; check("123456789") = 0xF4)
# --------------------------------------------------------------------------------------------
def crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def payload_crc(first24: int) -> int:
    return crc8((first24 & 0xFFFFFF).to_bytes(3, "big"))


def crc_ok(payload: int) -> bool:
    payload &= 0xFFFFFFFF
    return payload_crc(payload >> 8) == (payload & 0xFF)


def split_payload(payload: int) -> Tuple[int, int, int]:
    """-> (tag4, code20, crc8)"""
    payload &= 0xFFFFFFFF
    return payload >> 28, (payload >> 8) & 0xFFFFF, payload & 0xFF


# --------------------------------------------------------------------------------------------
# Code derivation
# --------------------------------------------------------------------------------------------
def window_index(epoch_s: float) -> int:
    """floor(epoch_s / 30) in real seconds."""
    return int(epoch_s // WINDOW_S)


def seconds_left_in_window(epoch_s: float) -> float:
    """For the phone's 30-s countdown (the same window always yields the same code)."""
    return WINDOW_S - (epoch_s % WINDOW_S)


def valid_until_epoch(epoch_s: float) -> int:
    """Last second (exclusive) at which a code fetched at epoch_s is still accepted (end of w+1)."""
    return (window_index(epoch_s) + 2) * WINDOW_S


def hmac_message(room: str, booking_id: int, window: int) -> bytes:
    return f"{room}|{int(booking_id)}|{int(window)}".encode("ascii")


def code20(room_key: bytes, room: str, booking_id: int, window: int) -> int:
    mac = _hmac.new(bytes(room_key), hmac_message(room, booking_id, window), hashlib.sha256).digest()
    return int.from_bytes(mac[:3], "big") >> 4


def make_payload_for_window(room_key: bytes, room: str, booking_id: int, window: int) -> int:
    tag = int(booking_id) & 0xF
    first24 = (tag << 20) | code20(room_key, room, booking_id, window)
    return ((first24 << 8) | payload_crc(first24)) & 0xFFFFFFFF


def make_payload(room_key: bytes, room: str, booking_id: int, epoch_s: float) -> int:
    """32-bit [tag4|code20|crc8] for the 30-s window containing epoch_s (deterministic per window)."""
    return make_payload_for_window(room_key, room, booking_id, window_index(epoch_s))


def key_from_hex(key_hex: str) -> bytes:
    key_hex = (key_hex or "").strip()
    if key_hex.lower().startswith("0x"):
        key_hex = key_hex[2:]
    key = bytes.fromhex(key_hex)
    if not 16 <= len(key) <= 64:
        raise ValueError("room key must be 16..64 bytes (the contract uses 32 random bytes)")
    return key


# --------------------------------------------------------------------------------------------
# Replay ring + verification
# --------------------------------------------------------------------------------------------
class ReplayRing:
    """Mirror of the C sk_replay_t: the last 16 accepted (booking_id, window) + an optional restore floor.

    Works wherever verify() accepts a `set`: supports `in` and `.add((booking_id, window))`.
    set_floor(booking_id, last_key_window) implements sync_policy.restore.last_key_window: every
    window <= floor for that booking counts as already used (replay).
    """

    def __init__(self, slots: int = REPLAY_SLOTS):
        self.slots = slots
        self.entries: List[Tuple[int, int]] = []
        self.floor: Optional[Tuple[int, int]] = None

    def set_floor(self, booking_id: int, last_key_window: int) -> None:
        self.floor = (int(booking_id), int(last_key_window))

    def add(self, item: Tuple[int, int]) -> None:
        item = (int(item[0]), int(item[1]))
        if item in self.entries:
            return
        self.entries.append(item)
        if len(self.entries) > self.slots:
            self.entries.pop(0)

    def __contains__(self, item) -> bool:
        b, w = int(item[0]), int(item[1])
        if self.floor is not None and self.floor[0] == b and w <= self.floor[1]:
            return True
        return (b, w) in self.entries

    def __len__(self) -> int:
        return len(self.entries)


def verify_ex(room_key: bytes, room: str, booking_id: int, payload: int, epoch_s: float,
              replay=None) -> Tuple[str, Optional[int]]:
    """-> (result, matched_window). Reason precedence (CONTRACTS 12.2): crc > invalid > replay > expired > ok.

    * crc      the CRC-8 over the first 24 bits fails (the decoder already drops pad-bit != 0 frames)
    * invalid  the tag != booking_id & 0xF, or the code matches no window w-3 .. w+1
    * replay   a matching window was already accepted for this booking (replay set / restore floor)
    * expired  it matches only w-2 / w-3
    * ok       it matches w-1 .. w+1; (booking_id, window) is then added to `replay`
    All 5 candidate codes are always computed and compared in constant time.
    """
    payload = int(payload) & 0xFFFFFFFF
    if not crc_ok(payload):
        return CRC, None
    tag, code, _ = split_payload(payload)
    w = window_index(epoch_s)
    target = code.to_bytes(3, "big")
    matches = []
    for off in SEARCH_OFFSETS:
        cand = code20(room_key, room, booking_id, w + off).to_bytes(3, "big")
        if _hmac.compare_digest(cand, target):
            matches.append(w + off)
    if tag != (int(booking_id) & 0xF) or not matches:
        return INVALID, None
    if replay is not None:
        for m in matches:
            if (int(booking_id), m) in replay:
                return REPLAY, m
    fresh = [m for m in matches if (m - w) in ACCEPT_OFFSETS]
    if not fresh:
        return EXPIRED, matches[0]
    m = fresh[0]
    if replay is not None:
        replay.add((int(booking_id), m))
    return OK, m


def verify(room_key: bytes, room: str, booking_id: int, payload: int, epoch_s: float,
           replay=None) -> str:
    return verify_ex(room_key, room, booking_id, payload, epoch_s, replay)[0]


def window_of(payload: int, room_key: bytes, room: str, booking_id: int, epoch_s: float) -> Optional[int]:
    """The window (w-3 .. w+1 around epoch_s) whose code equals the payload, ignoring replay; None if none."""
    payload = int(payload) & 0xFFFFFFFF
    if not crc_ok(payload) or (payload >> 28) != (int(booking_id) & 0xF):
        return None
    code = (payload >> 8) & 0xFFFFF
    w = window_index(epoch_s)
    for off in SEARCH_OFFSETS:
        if code20(room_key, room, booking_id, w + off) == code:
            return w + off
    return None


class Guard:
    """Board-side limits from CONTRACTS 12.2 (mirror of the C sk_guard_t), all in real milliseconds.

    * clock_stale: no time_sync / sync_policy yet, or the last one is > 5 real min old.
    * cooldown:    after 5 non-ok results within 60 real s, 60 real s of refusing every attempt.
    Usage: r = guard.check(now_ms) or verify(...); guard.record(r, now_ms).
    """

    def __init__(self):
        self.fails: List[int] = []
        self.cooldown_until: Optional[int] = None
        self.last_sync_ms: Optional[int] = None

    def time_synced(self, now_ms: int) -> None:
        self.last_sync_ms = int(now_ms)

    def check(self, now_ms: int) -> Optional[str]:
        if self.last_sync_ms is None or now_ms - self.last_sync_ms > CLOCK_STALE_MS:
            return CLOCK_STALE
        if self.cooldown_until is not None:
            if now_ms < self.cooldown_until:
                return COOLDOWN
            self.cooldown_until = None
        return None

    def record(self, result: str, now_ms: int) -> None:
        if result in (OK, CLOCK_STALE, COOLDOWN):
            return
        self.fails = [t for t in self.fails if now_ms - t < FAIL_WINDOW_MS]
        self.fails.append(int(now_ms))
        if len(self.fails) >= MAX_FAILS:
            self.cooldown_until = int(now_ms) + COOLDOWN_MS
            self.fails = []


# --------------------------------------------------------------------------------------------
# Modulation
# --------------------------------------------------------------------------------------------
def payload_bits(payload: int, pad_bit: int = 0) -> List[int]:
    payload &= 0xFFFFFFFF
    return [(payload >> (31 - i)) & 1 for i in range(32)] + [pad_bit & 1]


def bits_to_tones(bits33: Sequence[int]) -> List[int]:
    if len(bits33) != 3 * N_DATA:
        raise ValueError("need 33 bits")
    tones = list(PREAMBLE)
    prev = PREAMBLE[-1]
    for i in range(N_DATA):
        v = (bits33[3 * i] << 2) | (bits33[3 * i + 1] << 1) | bits33[3 * i + 2]
        prev = (prev + 1 + v) % NUM_TONES
        tones.append(prev)
    return tones


def payload_tones(payload: int, pad_bit: int = 0) -> List[int]:
    """The 14 absolute tone indices (3 preamble + 11 data) of one frame."""
    return bits_to_tones(payload_bits(payload, pad_bit))


def tones_to_bits(data_tones: Sequence[int]) -> Optional[List[int]]:
    """Inverse of the differential mapping for the 11 data tones (None if a tone repeats)."""
    prev = PREAMBLE[-1]
    bits: List[int] = []
    for d in data_tones:
        v = (d - prev - 1) % NUM_TONES
        if v > 7:
            return None
        bits += [(v >> 2) & 1, (v >> 1) & 1, v & 1]
        prev = d
    return bits


def synth_tones(tones: Sequence[int], sample_rate: int = SAMPLE_RATE,
                amplitude: float = AMPLITUDE) -> List[float]:
    sym = int(round(0.080 * sample_rate))
    ramp = int(round(0.010 * sample_rate))
    env = [1.0] * sym
    for n in range(ramp):
        e = 0.5 - 0.5 * math.cos(math.pi * n / ramp)
        env[n] = e
        env[sym - 1 - n] = e
    out: List[float] = []
    for t in tones:
        f = TONES_HZ[t]
        step = 2.0 * math.pi * f / sample_rate
        out.extend(amplitude * env[n] * math.sin(step * n) for n in range(sym))
    return out


def render_pcm(payload: int, sample_rate: int = SAMPLE_RATE, copies: int = 2,
               pad_bit: int = 0, amplitude: float = AMPLITUDE) -> List[float]:
    """Float samples in [-1, 1]: `copies` frames separated by the 0.2 s gap (2 copies -> 2.44 s)."""
    frame = synth_tones(payload_tones(payload, pad_bit), sample_rate, amplitude)
    gap = [0.0] * int(round(0.200 * sample_rate))
    out: List[float] = []
    for i in range(copies):
        if i:
            out.extend(gap)
        out.extend(frame)
    return out


def float_to_int16(samples: Iterable[float]) -> List[int]:
    out = []
    for s in samples:
        v = int(math.floor(s * 32767.0 + 0.5))
        out.append(32767 if v > 32767 else (-32768 if v < -32768 else v))
    return out


def pcm16_to_wav_bytes(pcm16: Sequence[int], sample_rate: int = SAMPLE_RATE) -> bytes:
    import array
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        a = array.array("h", pcm16)
        if a.itemsize != 2:
            raise RuntimeError("unexpected array item size")
        import sys
        if sys.byteorder == "big":
            a.byteswap()
        w.writeframes(a.tobytes())
    return buf.getvalue()


def float_to_wav_bytes(samples: Sequence[float], sample_rate: int = SAMPLE_RATE) -> bytes:
    return pcm16_to_wav_bytes(float_to_int16(samples), sample_rate)


def render_wav(payload: int, sample_rate: int = SAMPLE_RATE) -> bytes:
    """16-bit mono WAV bytes: 2 copies + 0.2 s gap = 2.44 s, -12 dBFS peak."""
    return float_to_wav_bytes(render_pcm(payload, sample_rate), sample_rate)


def read_wav(src) -> Tuple[List[float], int]:
    """Read a PCM WAV (path, bytes or file object) -> (mono float samples, sample_rate). 8/16/24/32-bit."""
    import array
    import sys
    if isinstance(src, (bytes, bytearray)):
        src = io.BytesIO(src)
    with wave.open(src, "rb") as w:
        ch, width, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if width == 2:
        a = array.array("h")
        a.frombytes(raw)
        if sys.byteorder == "big":
            a.byteswap()
        vals = [v / 32768.0 for v in a]
    elif width == 1:
        vals = [(b - 128) / 128.0 for b in raw]
    elif width in (3, 4):
        vals = []
        scale = float(1 << (8 * width - 1))
        for i in range(0, len(raw), width):
            vals.append(int.from_bytes(raw[i:i + width], "little", signed=True) / scale)
    else:
        raise ValueError(f"unsupported sample width {width}")
    if ch > 1:
        vals = vals[0::ch]        # first channel (= PDM mic 1 convention)
    return vals, sr


def resample(samples: Sequence[float], sr_in: int, sr_out: int, half_taps: int = 16) -> List[float]:
    """Windowed-sinc resampler (any ratio). Used by decode_pcm for non-16 kHz recordings."""
    if sr_in == sr_out:
        return list(samples)
    ratio = sr_in / sr_out
    cutoff = 0.45 * min(1.0, 1.0 / ratio)          # in cycles per input sample
    n_out = int(len(samples) / ratio)
    out = []
    n_in = len(samples)
    for i in range(n_out):
        t = i * ratio
        c = int(t)
        acc = 0.0
        for j in range(c - half_taps + 1, c + half_taps + 1):
            if 0 <= j < n_in:
                x = t - j
                arg = 2.0 * cutoff * x
                s = 1.0 if arg == 0 else math.sin(math.pi * arg) / (math.pi * arg)
                wv = 0.5 + 0.5 * math.cos(math.pi * x / half_taps) if abs(x) < half_taps else 0.0
                acc += samples[j] * s * wv * 2.0 * cutoff
        out.append(acc)
    return out


# --------------------------------------------------------------------------------------------
# Streaming decoder (mirrored 1:1 by soundkey/c/sk_decoder.c; keep the constants in sync)
# --------------------------------------------------------------------------------------------
HIST = 64                      # hops of normalised energies kept (1.28 s)
MAX_CAND = 8                   # pending sync candidates
SYNC_MIN = 6.0                 # preamble correlation threshold (max 12)
SYM_MIN = 1.0                  # every preamble tone must score >= this over its 4 hops (max 4)
CONF_VALID = 0.35              # mean decided-tone energy needed to emit a valid frame
CONF_GARBLED = 0.50            # ... and to report a garbled one (key_bad{crc})
HYPS = (1.00, 0.99, 1.01, 0.98, 1.02)   # playback speed hypotheses (tie -> earlier entry)
GUARD = 0.15                   # hop overlap slack when picking the hops of a symbol
DECODE_LAG = 58                # decode candidate c once hop c+58 has completed
EPS = 1e-4                     # soft noise gate in the energy normalisation (~ -70 dBFS)
OVERLAP = FRAME_SAMPLES - 2 * HOP          # syncs inside an accepted frame are ignored
DEDUP = 25600                  # 1.6 s: an identical payload this soon after is the 2nd copy
PENDING_TIMEOUT = DEDUP + FRAME_SAMPLES + 3 * HOP   # a garbled frame is reported if no copy decodes

_BINS = tuple(f * HOP // SAMPLE_RATE for f in TONES_HZ)          # 20, 24, ..., 52
_WIN = tuple(math.sin(math.pi * (n + 0.5) / HOP) ** 2 for n in range(HOP))
_COS = tuple(tuple(math.cos(2.0 * math.pi * b * n / HOP) for n in range(HOP)) for b in _BINS)
_SIN = tuple(tuple(math.sin(2.0 * math.pi * b * n / HOP) for n in range(HOP)) for b in _BINS)


def _ceil(x: float) -> int:
    return int(math.ceil(x))


def _floor(x: float) -> int:
    return int(math.floor(x))


class Decoder:
    """Streaming Sound Key decoder.

    on_payload(payload) gets every frame with pad bit 0 and a good CRC (first copy wins; the
    identical second copy of the same playback is ignored). on_garbled(raw32, pad_bit) gets a frame
    that synced and looked like a chime but failed pad/CRC, and only if no copy of that playback
    decoded (the board maps it to key_bad{crc}). Call mute_ms() while the board plays its own clip.
    """

    def __init__(self, on_payload: Optional[Callable[[int], None]] = None,
                 on_garbled: Optional[Callable[[int, int], None]] = None,
                 sample_rate: int = SAMPLE_RATE):
        if sample_rate != SAMPLE_RATE:
            raise ValueError("the decoder runs at 16 kHz; resample first (codec.resample)")
        self.on_payload = on_payload
        self.on_garbled = on_garbled
        self.reset()

    def reset(self) -> None:
        self._buf: List[float] = []
        self.hop = 0               # completed hops
        self.fed = 0               # samples fed
        self.mute_until = 0        # sample index
        self.hist = [[0.0] * NUM_TONES for _ in range(HIST)]
        self._scores: List[Tuple[int, float, float]] = []
        self._cands: List[Tuple[int, float]] = []
        self.have_valid = False
        self.last_payload = 0
        self.last_F = 0
        self.have_pending = False
        self.pending = (0, 0, 0)   # (F, raw, pad)
        self.stats = {"syncs": 0, "valid": 0, "garbled": 0, "dup": 0, "overlap": 0,
                      "weak": 0, "cand_drop": 0}
        self.log: List[dict] = []  # one entry per decoded candidate (diagnostics)

    # -- public API ---------------------------------------------------------------------------
    def mute_ms(self, ms: int) -> None:
        self.mute_until = max(self.mute_until, self.fed + int(ms) * SAMPLE_RATE // 1000)

    def feed(self, samples: Iterable[float]) -> None:
        buf = self._buf
        for s in samples:
            buf.append(s)
            self.fed += 1
            if len(buf) == HOP:
                self._process_hop(buf)
                buf = self._buf = []

    def flush(self) -> None:
        """End of stream: feed silence until every candidate and pending report has matured."""
        n = (DECODE_LAG + 2) * HOP + PENDING_TIMEOUT + HOP - len(self._buf)
        self.feed([0.0] * n)

    # -- internals ----------------------------------------------------------------------------
    def _process_hop(self, block: List[float]) -> None:
        h = self.hop
        if h * HOP < self.mute_until or not any(block):
            n = [0.0] * NUM_TONES
        else:
            xw = list(map(operator.mul, block, _WIN))
            p = []
            for k in range(NUM_TONES):
                re = sum(map(operator.mul, xw, _COS[k]))
                im = sum(map(operator.mul, xw, _SIN[k]))
                p.append(re * re + im * im)
            tot = sum(p) + EPS
            n = [v / tot for v in p]
        self.hist[h % HIST] = n
        self.hop = h + 1

        if h >= 11:
            c = h - 11
            q = [sum(self.hist[(c + 4 * j + i) % HIST][PREAMBLE[j]] for i in range(4)) for j in range(3)]
            if not self._scores:
                self._scores.append((c - 1, 0.0, 0.0))
            self._scores.append((c, sum(q), min(q)))
            if len(self._scores) > 3:
                self._scores.pop(0)
            if len(self._scores) == 3:
                self._peak(*self._scores)

        due = [cd for cd in self._cands if h >= cd[0] + DECODE_LAG]
        if due:
            self._cands = [cd for cd in self._cands if h < cd[0] + DECODE_LAG]
            for c, delta in due:
                self._decode(c, delta)

        if self.have_pending and self.hop * HOP - self.pending[0] > PENDING_TIMEOUT:
            self.have_pending = False
            self.stats["garbled"] += 1
            if self.on_garbled:
                self.on_garbled(self.pending[1], self.pending[2])

    def _peak(self, a, b, c) -> None:
        (_, sm1, _), (c0, s0, q0), (_, sp1, _) = a, b, c
        if s0 >= SYNC_MIN and q0 >= SYM_MIN and s0 >= sm1 and s0 > sp1:
            m = s0 - min(sm1, sp1)
            delta = (sp1 - sm1) / (2.0 * m) if m > 1e-9 else 0.0
            delta = max(-0.5, min(0.5, delta))
            self.stats["syncs"] += 1
            if len(self._cands) < MAX_CAND:
                self._cands.append((c0, delta))
            else:
                self.stats["cand_drop"] += 1

    def _decode(self, c: int, delta: float) -> None:
        F = c * HOP + _floor(delta * HOP + 0.5)
        if self.have_valid and abs(F - self.last_F) < OVERLAP:
            self.stats["overlap"] += 1
            return
        hist = self.hist
        best_conf, best_tones, best_sigma = -1.0, None, 1.0
        for sigma in HYPS:
            L = 4.0 / sigma
            prev = PREAMBLE[-1]
            tones: List[int] = []
            conf = 0.0
            for j in range(len(PREAMBLE), N_SYMBOLS):
                start = delta + j * L
                lo = _ceil(start - GUARD)
                hi = _floor(start + L + GUARD) - 1
                votes = [0] * NUM_TONES
                acc = [0.0] * NUM_TONES
                for r in range(lo, hi + 1):
                    row = hist[(c + r) % HIST]
                    bk, bv = -1, -1.0
                    for k in range(NUM_TONES):
                        if k != prev and row[k] > bv:
                            bk, bv = k, row[k]
                    votes[bk] += 1
                    acc[bk] += bv
                d, dv, da = -1, -1, -1.0
                for k in range(NUM_TONES):
                    if k == prev:
                        continue
                    if votes[k] > dv or (votes[k] == dv and acc[k] > da):
                        d, dv, da = k, votes[k], acc[k]
                s = 0.0
                for r in range(lo, hi + 1):
                    s += hist[(c + r) % HIST][d]
                conf += s / (hi - lo + 1)
                tones.append(d)
                prev = d
            if conf > best_conf + 1e-6:
                best_conf, best_tones, best_sigma = conf, tones, sigma
        mean_conf = best_conf / N_DATA
        bits = tones_to_bits(best_tones)
        raw = 0
        for b in bits[:32]:
            raw = (raw << 1) | b
        pad = bits[32]
        valid = pad == 0 and crc_ok(raw)
        self.log.append({"F": F, "payload": raw, "pad": pad, "valid": valid,
                         "conf": round(mean_conf, 3), "sigma": best_sigma})
        if valid:
            if mean_conf < CONF_VALID:
                self.stats["weak"] += 1
                return
            if self.have_pending and abs(F - self.pending[0]) <= DEDUP:
                self.have_pending = False
            if self.have_valid and raw == self.last_payload and 0 <= F - self.last_F <= DEDUP:
                self.stats["dup"] += 1
                return
            self.have_valid, self.last_payload, self.last_F = True, raw, F
            self.stats["valid"] += 1
            if self.on_payload:
                self.on_payload(raw)
        else:
            if mean_conf < CONF_GARBLED:
                self.stats["weak"] += 1
                return
            if self.have_valid and 0 <= F - self.last_F <= DEDUP:
                return
            if not self.have_pending:
                self.have_pending = True
                self.pending = (F, raw, pad)


def _to_float(samples) -> List[float]:
    if isinstance(samples, (bytes, bytearray)):
        import array
        import sys
        a = array.array("h")
        a.frombytes(bytes(samples))
        if sys.byteorder == "big":
            a.byteswap()
        return [v / 32768.0 for v in a]
    samples = list(samples)
    if samples and isinstance(samples[0], int):
        return [v / 32768.0 for v in samples]
    return [float(v) for v in samples]


def decode_pcm(samples, sample_rate: int = SAMPLE_RATE, garbled: Optional[list] = None) -> List[int]:
    """Decode a whole recording -> payloads (pad bit 0, CRC ok; the 2nd copy of a playback deduped).

    samples: floats in [-1, 1], int16 ints, or raw int16 little-endian bytes. Other sample rates
    are resampled to 16 kHz first. If `garbled` is a list, (raw32, pad_bit) of reported garbled
    frames are appended to it.
    """
    x = _to_float(samples)
    if sample_rate != SAMPLE_RATE:
        x = resample(x, sample_rate, SAMPLE_RATE)
    out: List[int] = []
    dec = Decoder(on_payload=out.append,
                  on_garbled=(lambda raw, pad: garbled.append((raw, pad))) if garbled is not None else None)
    dec.feed(x)
    dec.flush()
    return out
