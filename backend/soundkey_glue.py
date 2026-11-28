"""Sound Key glue (CONTRACTS §11.4 + §12.2).

Prefers the shared library `soundkey.py.codec` (soundkey/, repo root on sys.path). If that
package is not importable, a small fallback in this file implements the same exact spec,
so the backend keeps working; `CODEC_SOURCE` says which one is in use and the chime
response carries it in `X-Soundkey-Codec`. When both exist, the tests cross-check them.

Payload (32 bits) = [tag:4][code:20][crc8:8]
  tag  = booking_id & 0xF
  code = first 20 bits (big-endian) of HMAC-SHA256(room_key, ascii("{room}|{booking_id}|{window}")),
         window = floor(epoch_s / 30)
  crc8 = CRC-8 over the first 24 bits (poly 0x07, init 0x00)
Audio: 16 kHz mono, 9 tones f_k = 1000 + 200 k Hz, 80 ms symbols with 10 ms raised-cosine ramps,
preamble tones 0, 4, 8, then 11 differential data symbols t_i = (t_{i-1} + 1 + v_i) mod 9
(v_i = 3 bits, MSB first; 33 bits = 32 payload + 1 pad bit 0; t_{-1} = the last preamble tone),
2 copies with a 200 ms gap = 2.44 s, peak about -12 dBFS.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import logging
import math
import struct
import wave

log = logging.getLogger("backend.soundkey")

WINDOW_S = 30
SAMPLE_RATE = 16000

# A PUBLIC, clearly-marked development key (SOUNDKEY_DEV=1 only). It is not a secret: it is the
# shared library's TEST_KEY_HEX (soundkey/py/codec.py, vectors.json), which sim/ also uses when no
# key is set, so a dev stack (sim + backend) agrees. The real demo key comes from SOUNDKEY_ROOM_KEY_HEX.
DEV_KEY_LABEL = b"HANDOVER-SOUNDKEY-PUBLIC-TEST-KEY-NOT-SECRET"
DEV_ROOM_KEY = hashlib.sha256(DEV_KEY_LABEL).digest()

try:  # the shared library (soundkey/py/codec.py)
    from soundkey.py import codec as _codec  # type: ignore
    CODEC_SOURCE = "soundkey.py.codec"
except Exception as e:  # pragma: no cover - depends on the parallel build
    _codec = None
    CODEC_SOURCE = "backend-fallback"
    log.warning("soundkey.py.codec not importable (%s); using the backend's spec fallback", e)


def window_of_epoch(epoch_s: int) -> int:
    return int(epoch_s) // WINDOW_S


# ---------------------------------------------------------------- fallback (exact spec)
def _crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def _code20(room_key: bytes, room: str, booking_id: int, window: int) -> int:
    mac = hmac.new(room_key, f"{room}|{booking_id}|{window}".encode("ascii"), hashlib.sha256).digest()
    return int.from_bytes(mac[:3], "big") >> 4


def _fb_payload_for_window(room_key: bytes, room: str, booking_id: int, window: int) -> int:
    head = ((booking_id & 0xF) << 20) | _code20(room_key, room, booking_id, window)  # 24 bits
    return (head << 8) | _crc8(head.to_bytes(3, "big"))


def _fb_render_wav(payload: int, sample_rate: int = SAMPLE_RATE) -> bytes:
    sym_n = int(round(0.080 * sample_rate))
    ramp_n = int(round(0.010 * sample_rate))
    amp = 10 ** (-12 / 20)  # -12 dBFS peak
    bits = ((payload & 0xFFFFFFFF) << 1)  # 33 bits, pad bit 0 at the end
    vals = [(bits >> (30 - 3 * i)) & 0x7 for i in range(11)]
    tones = [0, 4, 8]
    t = tones[-1]
    for v in vals:
        t = (t + 1 + v) % 9
        tones.append(t)
    env = []
    for n in range(sym_n):
        if n < ramp_n:
            env.append(0.5 - 0.5 * math.cos(math.pi * n / ramp_n))
        elif n >= sym_n - ramp_n:
            env.append(0.5 - 0.5 * math.cos(math.pi * (sym_n - 1 - n) / ramp_n))
        else:
            env.append(1.0)
    frame: list[float] = []
    for k in tones:
        f = 1000 + 200 * k
        w = 2 * math.pi * f / sample_rate
        frame.extend(amp * env[n] * math.sin(w * n) for n in range(sym_n))
    gap = [0.0] * int(round(0.200 * sample_rate))
    samples = frame + gap + frame
    pcm = struct.pack("<%dh" % len(samples), *(int(max(-1.0, min(1.0, s)) * 32767) for s in samples))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


# ---------------------------------------------------------------- public API
def make_payload(room_key: bytes, room: str, booking_id: int, epoch_s: int) -> int:
    if _codec is not None:
        return int(_codec.make_payload(room_key, room, booking_id, int(epoch_s)))
    return _fb_payload_for_window(room_key, room, booking_id, window_of_epoch(epoch_s))


def render_wav(payload: int, sample_rate: int = SAMPLE_RATE) -> bytes:
    if _codec is not None:
        return bytes(_codec.render_wav(payload, sample_rate=sample_rate))
    return _fb_render_wav(payload, sample_rate)


def verify(room_key: bytes, room: str, booking_id: int, payload: int, epoch_s: int, replay: set | None = None) -> str:
    """Host-side verify (diagnostics/tests only; the board is the verifier)."""
    if _codec is not None:
        return str(_codec.verify(room_key, room, booking_id, payload, int(epoch_s), replay))
    payload &= 0xFFFFFFFF
    head = payload >> 8
    if _crc8(head.to_bytes(3, "big")) != (payload & 0xFF):
        return "crc"
    if (head >> 20) != (booking_id & 0xF):
        return "invalid"
    w = window_of_epoch(epoch_s)
    for cand in range(w - 3, w + 2):
        if _fb_payload_for_window(room_key, room, booking_id, cand) == payload:
            if replay is not None and (booking_id, cand) in replay:
                return "replay"
            if cand < w - 1:
                return "expired"
            if replay is not None:
                replay.add((booking_id, cand))
            return "ok"
    return "invalid"


def payload_window(room_key: bytes, room: str, booking_id: int, payload: int, epoch_s: int) -> int | None:
    """Which window (w-3 .. w+1) a payload belongs to, or None."""
    w = window_of_epoch(epoch_s)
    for cand in range(w - 3, w + 2):
        if make_payload(room_key, room, booking_id, cand * WINDOW_S) == (payload & 0xFFFFFFFF):
            return cand
    return None


def garble(payload: int) -> int:
    """A frame with a broken CRC (for the director's 'crc' demo injection)."""
    return (payload ^ 0x01) & 0xFFFFFFFF
