"""Sound Key (CONTRACTS §11.4 + §12.2): chime.wav (owner, ownership), /current, expired.wav,
the director's inject_key variants, used-window tracking from key_ok evts, the signal format."""
from __future__ import annotations

import hashlib
import hmac
import io
import math
import struct
import time
import wave

import pytest

from backend import soundkey_glue as sk

from .conftest import (
    BOOKING8, BOOT_A, ROOM, TOK, act, bind, evt_frame, hub_of, make_client, state12, wait_for,
)

KEY = sk.DEV_ROOM_KEY


def _crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def reference_payload(room: str, booking_id: int, epoch_s: int, key: bytes = KEY) -> int:
    """§11.4 written out independently of the backend code."""
    window = epoch_s // 30
    mac = hmac.new(key, f"{room}|{booking_id}|{window}".encode("ascii"), hashlib.sha256).digest()
    code20 = int.from_bytes(mac[:3], "big") >> 4
    head = ((booking_id & 0xF) << 20) | code20
    return (head << 8) | _crc8(head.to_bytes(3, "big"))


def decode_known_alignment(wav_bytes: bytes) -> list[int]:
    """A test-side decoder: Goertzel on the middle 60 ms of each 80-ms symbol (alignment known
    because the WAV starts with the preamble), 2 copies separated by 200 ms."""
    with wave.open(io.BytesIO(wav_bytes)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        n = w.getnframes()
        x = struct.unpack("<%dh" % n, w.readframes(n))
    sym = 1280
    out = []
    for copy_start in (0, 14 * sym + 3200):
        tones = []
        for i in range(14):
            seg = x[copy_start + i * sym + 160: copy_start + (i + 1) * sym - 160]
            best, best_e = None, -1.0
            for k in range(9):
                f = 1000 + 200 * k
                coeff = 2 * math.cos(2 * math.pi * f / 16000)
                s1 = s2 = 0.0
                for v in seg:
                    s0 = v + coeff * s1 - s2
                    s2, s1 = s1, s0
                e = s1 * s1 + s2 * s2 - coeff * s1 * s2
                if e > best_e:
                    best, best_e = k, e
            tones.append(best)
        assert tones[:3] == [0, 4, 8], tones
        bits = 0
        for i in range(3, 14):
            v = (tones[i] - tones[i - 1] - 1) % 9
            assert 0 <= v <= 7, tones
            bits = (bits << 3) | v
        assert bits & 1 == 0, "the pad bit must be 0"
        out.append(bits >> 1)
    return out


def owner_get(client, path, role="owner"):
    return client.get(path, headers={"Authorization": f"Bearer {TOK[role]}"})


def _room_with_booking(client, bridge, booking=None, seq=90):
    bind(client, bridge)
    kw = {} if booking is None else {"booking": booking}
    bridge.frame(state12(BOOT_A, seq, 18, "BOOKED_HELD", **kw))
    wait_for(lambda: hub_of(client).state_seq == seq)


# ---------------------------------------------------------------- payload + signal
def test_payload_matches_the_written_out_spec():
    for epoch in (1_795_800_000, 1_795_800_029, 1_795_800_030, 1_800_000_123):
        for bid in (7, 8, 23):
            assert sk.make_payload(KEY, ROOM, bid, epoch) == reference_payload(ROOM, bid, epoch)
    p = sk.make_payload(KEY, ROOM, 7, 1_795_800_000)
    assert (p >> 28) == 7 and _crc8(((p >> 8)).to_bytes(3, "big")) == (p & 0xFF)
    assert sk.make_payload(KEY, ROOM, 7, 1_795_800_000) == sk.make_payload(KEY, ROOM, 7, 1_795_800_029)  # same window


def test_wav_is_2_44_s_minus_12_dbfs_and_decodes():
    p = sk.make_payload(KEY, ROOM, 7, int(time.time()))
    data = sk.render_wav(p)
    with wave.open(io.BytesIO(data)) as w:
        n = w.getnframes()
        x = struct.unpack("<%dh" % n, w.readframes(n))
    assert n == int(2.44 * 16000)
    peak_dbfs = 20 * math.log10(max(abs(v) for v in x) / 32767)
    assert -12.6 <= peak_dbfs <= -11.4, peak_dbfs
    assert decode_known_alignment(data) == [p, p]


def test_host_verify_results():
    now = int(time.time())
    p = sk.make_payload(KEY, ROOM, 7, now)
    replay: set = set()
    assert sk.verify(KEY, ROOM, 7, p, now, replay) == "ok"
    assert sk.verify(KEY, ROOM, 7, p, now, replay) == "replay"
    assert sk.verify(KEY, ROOM, 7, sk.make_payload(KEY, ROOM, 7, now - 75), now, set()) == "expired"
    assert sk.verify(KEY, ROOM, 7, sk.garble(p), now, set()) == "crc"
    assert sk.verify(KEY, ROOM, 7, sk.make_payload(KEY, ROOM, 23, now), now, set()) == "invalid"  # 23 & 0xF == 7
    assert sk.verify(KEY, ROOM, 7, sk.make_payload(KEY, ROOM, 7, now - 30), now, set()) == "ok"   # w-1 accepted


def test_codec_library_agrees_with_the_spec_when_present():
    codec = pytest.importorskip("soundkey.py.codec")
    now = int(time.time())
    for bid in (7, 8):
        assert codec.make_payload(KEY, ROOM, bid, now) == reference_payload(ROOM, bid, now)
    p = reference_payload(ROOM, 7, now)
    wav_bytes = codec.render_wav(p)
    assert decode_known_alignment(bytes(wav_bytes)) == [p, p]


# ---------------------------------------------------------------- chime.wav
def test_chime_requires_the_owner_of_the_current_booking(client, bridge):
    assert client.get(f"/api/soundkey/{ROOM}/chime.wav").status_code == 401
    _room_with_booking(client, bridge)
    assert owner_get(client, f"/api/soundkey/{ROOM}/chime.wav", "borrower").status_code == 403
    assert owner_get(client, f"/api/soundkey/{ROOM}/chime.wav", "director").status_code == 403
    r = owner_get(client, f"/api/soundkey/{ROOM}/chime.wav")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert r.headers["cache-control"] == "no-store" and r.headers["x-soundkey-booking"] == "7"
    w = int(r.headers["x-soundkey-window"])
    assert abs(w - int(time.time()) // 30) <= 1 and r.headers["x-soundkey-dev-key"] == "1"
    expect = reference_payload(ROOM, 7, w * 30)
    assert decode_known_alignment(r.content) == [expect, expect]
    # security review: never ?token= (URLs land in access logs); the web fetches with the header
    assert client.get(f"/api/soundkey/{ROOM}/chime.wav?token={TOK['owner']}").status_code == 401
    # the next booking belongs to another booker: no chime for this owner token
    bridge.frame(state12(BOOT_A, 91, 18, "BOOKED_HELD", booking=dict(BOOKING8), policy_time="15:01"))
    wait_for(lambda: hub_of(client).state_seq == 91)
    r = owner_get(client, f"/api/soundkey/{ROOM}/chime.wav")
    assert r.status_code == 403 and r.json()["error"] == "not_owner"
    assert owner_get(client, "/api/soundkey/Smart%20Box%201/chime.wav").status_code == 404


def test_chime_without_booking_or_key(client, bridge):
    _room_with_booking(client, bridge, booking=None)
    bridge.frame(state12(BOOT_A, 91, 18, "FREE", booking=None, policy_time="16:30"))
    wait_for(lambda: hub_of(client).state_seq == 91)
    r = owner_get(client, f"/api/soundkey/{ROOM}/chime.wav")
    assert r.status_code == 409 and r.json()["error"] == "no_booking"
    with make_client(soundkey_dev=False) as c:
        r = c.get(f"/api/soundkey/{ROOM}/chime.wav", headers={"Authorization": f"Bearer {TOK['owner']}"})
        assert r.status_code == 503 and r.json()["error"] == "soundkey_not_configured"


def test_real_key_from_env_is_used_and_never_echoed():
    from backend.config import Settings
    key_hex = "11" * 32
    s = Settings.from_env({"BRIDGE_TOKEN": "x" * 24, "SOUNDKEY_ROOM_KEY_HEX": key_hex})
    assert s.soundkey_key == bytes.fromhex(key_hex) and key_hex not in repr(s)
    with pytest.raises(ValueError) as e:
        Settings.from_env({"BRIDGE_TOKEN": "x" * 24, "SOUNDKEY_ROOM_KEY_HEX": "zz" + key_hex})
    assert key_hex not in str(e.value)


def test_current_and_already_used(client, bridge):
    _room_with_booking(client, bridge)
    cur = owner_get(client, f"/api/soundkey/{ROOM}/current").json()
    assert cur["booking_id"] == 7 and abs(cur["window"] - int(time.time()) // 30) <= 1
    assert cur["payload_hex"] == f"0x{reference_payload(ROOM, 7, cur['window'] * 30):08x}"
    # the current window's code; the board accepts w-1..w+1, so it stays valid until (w+2)*30:
    # 31-60 s after the fetch (the 90 s in §12.2 is the whole acceptance span w-1..w+1)
    assert 30 < cur["valid_for_s"] <= 60 and 1 <= cur["next_window_in_s"] <= 30
    assert cur["already_used"] is False and cur["ui_hint"] == "valid ~1 min, single use"
    owner_get(client, f"/api/soundkey/{ROOM}/chime.wav")       # fetched -> recorded as served
    bridge.frame(evt_frame(BOOT_A, 95, "key_ok", rev=19, booking=7))
    wait_for(lambda: owner_get(client, f"/api/soundkey/{ROOM}/current").json()["already_used"] is True)
    assert hub_of(client).campus.last_key_window[7] == cur["window"]
    # same window twice -> the same code (§12.2)
    a = owner_get(client, f"/api/soundkey/{ROOM}/chime.wav")
    b = owner_get(client, f"/api/soundkey/{ROOM}/chime.wav")
    if a.headers["x-soundkey-window"] == b.headers["x-soundkey-window"]:
        assert a.content == b.content


def test_expired_wav_is_director_only_and_expired(client, bridge):
    _room_with_booking(client, bridge)
    assert owner_get(client, f"/api/soundkey/{ROOM}/expired.wav").status_code == 403
    r = owner_get(client, f"/api/soundkey/{ROOM}/expired.wav", "director")
    assert r.status_code == 200 and r.headers["x-soundkey-demo"] == "expired"
    p = decode_known_alignment(r.content)[0]
    assert sk.verify(KEY, ROOM, 7, p, int(time.time()), set()) == "expired"


# ---------------------------------------------------------------- inject_key (director, demo only)
def test_inject_key_variants(client, bridge):
    _room_with_booking(client, bridge)
    now = int(time.time())

    def inject(**body):
        r = client.post("/api/demo/inject_key", json={"token": TOK["director"], **body})
        return r, (bridge.down() if r.status_code == 202 else None)

    r, f = inject()
    assert r.status_code == 202 and f["action"] == "inject_key" and f["role"] == "director"
    assert sk.verify(KEY, ROOM, 7, int(f["code32"], 16), now, set()) == "ok"
    _, f = inject(variant="expired")
    assert sk.verify(KEY, ROOM, 7, int(f["code32"], 16), int(time.time()), set()) == "expired"
    _, f = inject(variant="garbled")
    assert sk.verify(KEY, ROOM, 7, int(f["code32"], 16), int(time.time()), set()) == "crc"
    _, f = inject(variant="wrong_booking")
    assert sk.verify(KEY, ROOM, 7, int(f["code32"], 16), int(time.time()), set()) == "invalid"
    r, _ = inject(variant="replay")
    assert r.status_code == 409 and r.json()["error"] == "nothing_to_replay"
    bridge.frame(evt_frame(BOOT_A, 96, "key_ok", rev=19, booking=7, source="injected_observation"))
    wait_for(lambda: (7, sk.window_of_epoch(time.time())) in hub_of(client).campus.used
             or len(hub_of(client).campus.used) == 1)
    r, f = inject(variant="replay")
    assert r.status_code == 202 and f["action"] == "inject_key"
    used_w = max(w for (_b, w) in hub_of(client).campus.used)
    assert int(f["code32"], 16) == reference_payload(ROOM, 7, used_w * 30)
    r, f = inject(code32="0xdeadbeef")
    assert r.status_code == 202 and f["code32"] == "0xdeadbeef"
    assert inject(variant="nope")[0].status_code == 400
    r = client.post("/api/demo/inject_key", json={"token": TOK["owner"]})
    assert r.status_code == 403
    assert act(client, "inject_key", "director", {"code32": "0xDEADBEEF"}).status_code == 202
    bridge.down()
