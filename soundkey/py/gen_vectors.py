"""Generate soundkey/vectors.json (PUBLIC TEST key only) and the WAV set the C harness decodes.

    python -m soundkey.py.gen_vectors            (from C:\\Users\\chris\\Desktop\\hackathon)
    python soundkey/py/gen_vectors.py [--no-wav]

Deterministic: fixed seeds, no timestamps. Both pytest (soundkey/tests) and the C harness
(soundkey/c/test/sk_test.c) check every entry.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import random
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from soundkey.py import channel, codec  # noqa: E402

SK_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VECTORS_PATH = os.path.join(SK_DIR, "vectors.json")
WAV_DIR_REL = "c/test/wav"

ROOM = codec.TEST_ROOM
BASE_EPOCH = 1764270015          # 2025-11-27 ~19:00 UTC, 15 s into its window


def test_key() -> bytes:
    return bytes.fromhex(codec.TEST_KEY_HEX)


def other_key() -> bytes:
    return hashlib.sha256(b"HANDOVER-SOUNDKEY-OTHER-TEST-KEY").digest()


def h(p: int) -> str:
    return f"0x{p & 0xFFFFFFFF:08x}"


# ---------------------------------------------------------------------------------------------
def t25_trials(n: int = 20):
    """The T25 set shared by pytest and the C harness: (payload, seed, speed)."""
    key = test_key()
    out = []
    for i in range(n):
        p = codec.make_payload(key, ROOM, 1 + i, BASE_EPOCH + 37 * i)
        speed = 0.98 + 0.04 * i / (n - 1)          # 0.98 .. 1.02 inclusive
        out.append((p, 5000 + i, speed))
    return out


def t25_signal(payload: int, seed: int, speed: float):
    return channel.simulate(codec.render_pcm(payload), seed=seed, speed=speed, snr_db=10.0,
                            lp_hz=3400.0, hp_hz=300.0, agc=True)


def wav_cases():
    """-> list of (name, kind, float samples, expected payloads, (garbled_min, garbled_max))."""
    key = test_key()
    cases = []
    for i in range(5):
        p = codec.make_payload(key, ROOM, 3 + i, BASE_EPOCH + 30 * i)
        lead = [0.0] * (1600 + 67 * i)               # different sub-hop alignments
        cases.append((f"clean_{i:02d}", "clean", lead + codec.render_pcm(p) + [0.0] * 4000, [p], (0, 0)))
    for i, (p, seed, speed) in enumerate(t25_trials()):
        cases.append((f"t25_{i:02d}", "t25", t25_signal(p, seed, speed), [p], (0, 1)))

    p = codec.make_payload(key, ROOM, 7, BASE_EPOCH)
    q = codec.make_payload(key, ROOM, 8, BASE_EPOCH)
    one = codec.render_pcm(p)
    sil = [0.0] * 8000
    cases.append(("pad1", "pad1", sil + codec.render_pcm(p, pad_bit=1) + sil, [], (1, 1)))
    bad = p ^ 0x1                                    # CRC broken by one bit
    cases.append(("crc_bitflip", "crc", sil + codec.render_pcm(bad) + sil, [], (1, 1)))
    rng = random.Random(42)
    cases.append(("noise_10s", "noise", [rng.gauss(0.0, 0.05) for _ in range(160000)], [], (0, 0)))
    burst = list(one)
    rng = random.Random(43)
    for n in range(2000, codec.FRAME_SAMPLES - 2000):
        burst[n] += rng.gauss(0.0, 0.6)              # copy 1 destroyed
    burst = [max(-1.0, min(1.0, v)) for v in burst]
    cases.append(("copy1_burst", "dedup", sil + burst + sil, [p], (0, 0)))
    cases.append(("copy2_only", "dedup", one[codec.FRAME_SAMPLES // 2:] + sil, [p], (0, 0)))
    cases.append(("two_playbacks", "dedup", sil + one + [0.0] * 8000 + one + sil, [p, p], (0, 0)))
    cases.append(("two_payloads", "dedup", sil + one + [0.0] * 8000 + codec.render_pcm(q) + sil, [p, q], (0, 0)))
    return cases


# ---------------------------------------------------------------------------------------------
def payload_vectors():
    key = test_key()
    out = []
    for room, booking, epoch in [(ROOM, 7, BASE_EPOCH), (ROOM, 0, 0), (ROOM, 1, 29), (ROOM, 1, 30),
                                 (ROOM, 15, 1767225600), (ROOM, 16, 1767225600), (ROOM, 4242, 1764270000),
                                 ("Z.3.04a", 7, BASE_EPOCH), ("Smart Box 1", 3, BASE_EPOCH)]:
        w = codec.window_index(epoch)
        msg = codec.hmac_message(room, booking, w)
        mac = hmac.new(key, msg, hashlib.sha256).hexdigest()
        p = codec.make_payload(key, room, booking, epoch)
        tag, c20, crc = codec.split_payload(p)
        out.append({"room": room, "booking_id": booking, "epoch_s": epoch, "window": w,
                    "msg": msg.decode("ascii"), "hmac": mac, "code20": f"0x{c20:05x}", "tag": tag,
                    "crc8": f"0x{crc:02x}", "payload": h(p), "tones": codec.payload_tones(p)})
    return out


def verify_cases():
    key = test_key()
    E = BASE_EPOCH
    w = codec.window_index(E)
    b = 7

    def P(off, booking=b, room=ROOM, k=key):
        return codec.make_payload_for_window(k, room, booking, w + off)

    def step(payload, expect, window=None, epoch=E, booking=None):
        s = {"payload": h(payload), "epoch_s": epoch, "expect": expect, "window": window}
        if booking is not None:
            s["booking_id"] = booking
        return s

    cases = [
        {"name": "ok_current", "steps": [step(P(0), "ok", w)]},
        {"name": "ok_prev_window", "steps": [step(P(-1), "ok", w - 1)]},
        {"name": "ok_next_window", "steps": [step(P(1), "ok", w + 1)]},
        {"name": "expired_w-2", "steps": [step(P(-2), "expired", w - 2)]},
        {"name": "expired_w-3", "steps": [step(P(-3), "expired", w - 3)]},
        {"name": "invalid_w-4", "steps": [step(P(-4), "invalid")]},
        {"name": "invalid_w+2", "steps": [step(P(2), "invalid")]},
        {"name": "invalid_same_tag_other_booking", "steps": [step(P(0, booking=23), "invalid")]},
        {"name": "invalid_tag", "steps": [step(P(0, booking=8), "invalid")]},
        {"name": "invalid_other_room", "steps": [step(P(0, room="Z.3.04a"), "invalid")]},
        {"name": "invalid_other_key", "steps": [step(P(0, k=other_key()), "invalid")]},
        {"name": "crc_flip_crc_bit", "steps": [step(P(0) ^ 0x1, "crc")]},
        {"name": "crc_flip_code_bit", "steps": [step(P(0) ^ (1 << 12), "crc")]},
        {"name": "crc_flip_tag_bit", "steps": [step(P(0) ^ (1 << 30), "crc")]},
        {"name": "replay_second_use", "steps": [step(P(0), "ok", w), step(P(0), "replay", w, E + 5)]},
        {"name": "replay_refetch_same_window",
         "steps": [step(codec.make_payload(key, ROOM, b, E), "ok", w),
                   step(codec.make_payload(key, ROOM, b, E + 10), "replay", w, E + 10)]},
        {"name": "replay_beats_expired", "steps": [step(P(0), "ok", w), step(P(0), "replay", w, E + 60)]},
        {"name": "expired_unused_later", "steps": [step(P(0), "expired", w, E + 60)]},
        {"name": "next_window_ok_after_use", "steps": [step(P(0), "ok", w), step(P(1), "ok", w + 1, E + 30)]},
        {"name": "crc_precedes_replay", "steps": [step(P(0), "ok", w), step(P(0) ^ 0x80, "crc")]},
        {"name": "restore_floor", "floor": [b, w],
         "steps": [step(P(0), "replay", w), step(P(-1), "replay", w - 1), step(P(1), "ok", w + 1)]},
        {"name": "restore_floor_other_booking", "floor": [8, w], "steps": [step(P(0), "ok", w)]},
        {"name": "no_replay_ctx", "use_replay": False,
         "steps": [step(P(0), "ok", w), step(P(0), "ok", w)]},
    ]
    ring = [step(codec.make_payload(key, ROOM, 100 + i, E), "ok", w, booking=100 + i) for i in range(17)]
    ring.append(step(codec.make_payload(key, ROOM, 116, E), "replay", w, booking=116))
    ring.append(step(codec.make_payload(key, ROOM, 100, E), "ok", w, booking=100))   # evicted from the 16-ring
    cases.append({"name": "ring_of_16_eviction", "steps": ring})
    for c in cases:
        c.setdefault("booking_id", b)
        c.setdefault("room", ROOM)
        c.setdefault("floor", None)
        c.setdefault("use_replay", True)
    return cases


def guard_cases():
    return [
        {"name": "stale_before_first_sync", "ops": [["check", 1000, "clock_stale"]]},
        {"name": "cooldown_after_5_fails",
         "ops": [["sync", 0], ["check", 1000, "ok"], ["record", 1000, "invalid"], ["record", 2000, "crc"],
                 ["record", 3000, "expired"], ["record", 4000, "replay"], ["check", 4500, "ok"],
                 ["record", 5000, "invalid"], ["check", 6000, "cooldown"], ["check", 64999, "cooldown"],
                 ["check", 65000, "ok"]]},
        {"name": "fails_spread_over_more_than_60s",
         "ops": [["sync", 0], ["record", 0, "invalid"], ["record", 20000, "invalid"], ["record", 40000, "invalid"],
                 ["record", 61000, "invalid"], ["record", 62000, "invalid"], ["check", 63000, "ok"]]},
        {"name": "ok_does_not_count",
         "ops": [["sync", 0], ["record", 100, "ok"], ["record", 200, "ok"], ["record", 300, "ok"],
                 ["record", 400, "ok"], ["record", 500, "ok"], ["record", 600, "ok"], ["check", 700, "ok"]]},
        {"name": "clock_stale_after_5_min",
         "ops": [["sync", 0], ["check", 300000, "ok"], ["check", 300001, "clock_stale"],
                 ["sync", 300500], ["check", 300600, "ok"]]},
    ]


def sha_vectors():
    msgs = [b"", b"abc", b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
            b"abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu",
            bytes(range(256)) * 3]
    return [{"msg_hex": m.hex(), "digest": hashlib.sha256(m).hexdigest()} for m in msgs]


def hmac_vectors():
    cases = [
        (b"\x0b" * 20, b"Hi There"),
        (b"Jefe", b"what do ya want for nothing?"),
        (b"\xaa" * 20, b"\xdd" * 50),
        (bytes(range(1, 26)), b"\xcd" * 50),
        (b"\xaa" * 131, b"Test Using Larger Than Block-Size Key - Hash Key First"),
        (b"\xaa" * 131, b"This is a test using a larger than block-size key and a larger than block-size data. "
                        b"The key needs to be hashed before being used by the HMAC algorithm."),
    ]
    return [{"rfc4231_case": n, "key_hex": k.hex(), "data_hex": d.hex(),
             "mac": hmac.new(k, d, hashlib.sha256).hexdigest()}
            for n, (k, d) in zip((1, 2, 3, 4, 6, 7), cases)]


def build(write_wav: bool = True) -> dict:
    wavs = []
    for name, kind, samples, expect, (gmin, gmax) in wav_cases():
        rel = f"{WAV_DIR_REL}/{name}.wav"
        if write_wav:
            path = os.path.join(SK_DIR, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(codec.float_to_wav_bytes(samples))
        wavs.append({"file": rel, "kind": kind, "expect": [h(p) for p in expect],
                     "garbled_min": gmin, "garbled_max": gmax})
    return {
        "schema": 1,
        "note": "PUBLIC TEST KEY ONLY. Never flash or deploy this key. Generated by soundkey/py/gen_vectors.py.",
        "test_key_hex": codec.TEST_KEY_HEX,
        "other_key_hex": other_key().hex(),
        "room": ROOM,
        "constants": {"sample_rate": codec.SAMPLE_RATE, "hop": codec.HOP, "symbol": codec.SYMBOL,
                      "ramp": codec.RAMP, "tones_hz": list(codec.TONES_HZ), "preamble": list(codec.PREAMBLE),
                      "frame_samples": codec.FRAME_SAMPLES, "gap_samples": codec.GAP_SAMPLES,
                      "total_samples": codec.TOTAL_SAMPLES, "level_dbfs": codec.LEVEL_DBFS,
                      "window_s": codec.WINDOW_S, "replay_slots": codec.REPLAY_SLOTS},
        "crc8": [{"data_hex": b"123456789".hex(), "crc": "0xf4"},
                 {"data_hex": "000000", "crc": f"0x{codec.crc8(bytes(3)):02x}"},
                 {"data_hex": "ffffff", "crc": f"0x{codec.crc8(b'\xff' * 3):02x}"},
                 {"data_hex": "7a1b2c", "crc": f"0x{codec.crc8(bytes.fromhex('7a1b2c')):02x}"}],
        "sha256": sha_vectors(),
        "sha256_million_a": hashlib.sha256(b"a" * 1_000_000).hexdigest(),
        "hmac_sha256": hmac_vectors(),
        "payloads": payload_vectors(),
        "verify": verify_cases(),
        "guard": guard_cases(),
        "wav": wavs,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-wav", action="store_true", help="only write vectors.json")
    ap.add_argument("--out", default=VECTORS_PATH)
    a = ap.parse_args(argv)
    v = build(write_wav=not a.no_wav)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(v, f, indent=1)
        f.write("\n")
    print(f"wrote {a.out} ({len(v['payloads'])} payloads, {len(v['verify'])} verify cases, "
          f"{len(v['wav'])} wav cases{'' if not a.no_wav else ', WAVs skipped'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
