"""Live Lab audio-path test (BLUEPRINT Slot-1 GO/NO-GO: >= 9/10 chimes decoded).

    python soundkey/py/labtest.py make  --out labtest_10x.wav          # 10 different chimes, PUBLIC test key
    python soundkey/py/labtest.py score recording.wav                  # any rate / bit depth WAV

`make` writes 10 playbacks (each = the normal 2.44 s chime: 2 copies + gap) of 10 *different*
payloads (test key, room Z.2.11b, bookings 1..10, fixed epoch), 1.5 s of silence between them and
1 s lead-in. `score` decodes a recording of that file (e.g. the Live Lab mic return captured in
Audacity, or the board's PCM dumped over UART and converted to WAV) and counts how many of the 10
expected payloads appear. GO if >= 9/10 and no unexpected payloads. No secret key is involved:
this proves the acoustic path, not the crypto.
"""
from __future__ import annotations

import argparse
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from soundkey.py import codec  # noqa: E402

LAB_EPOCH = 1764320400   # fixed: the payloads only need to be known, not current


def expected_payloads(count: int = 10):
    key = bytes.fromhex(codec.TEST_KEY_HEX)
    return [codec.make_payload(key, codec.TEST_ROOM, b, LAB_EPOCH) for b in range(1, count + 1)]


def make(out: str, count: int = 10, spacing_s: float = 1.5, sample_rate: int = codec.SAMPLE_RATE) -> list:
    sig = [0.0] * int(1.0 * sample_rate)
    for i, p in enumerate(expected_payloads(count)):
        if i:
            sig += [0.0] * int(spacing_s * sample_rate)
        sig += codec.render_pcm(p, sample_rate)
    sig += [0.0] * int(1.0 * sample_rate)
    with open(out, "wb") as f:
        f.write(codec.float_to_wav_bytes(sig, sample_rate))
    return expected_payloads(count)


def score(path: str, count: int = 10):
    samples, sr = codec.read_wav(path)
    garbled = []
    got = codec.decode_pcm(samples, sr, garbled=garbled)
    exp = expected_payloads(count)
    found = [p for p in exp if p in got]
    unexpected = [p for p in got if p not in exp]
    return found, unexpected, garbled, exp


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Sound Key Live Lab audio-path test")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--out", default="labtest_10x.wav")
    m.add_argument("--count", type=int, default=10)
    m.add_argument("--spacing", type=float, default=1.5)
    m.add_argument("--sample-rate", type=int, default=codec.SAMPLE_RATE)
    s = sub.add_parser("score")
    s.add_argument("wav")
    s.add_argument("--count", type=int, default=10)
    a = ap.parse_args(argv)
    if a.cmd == "make":
        exp = make(a.out, a.count, a.spacing, a.sample_rate)
        dur = 2.0 + a.count * codec.TOTAL_SAMPLES / codec.SAMPLE_RATE + (a.count - 1) * a.spacing
        print(f"wrote {a.out}: {a.count} chimes, {dur:.1f} s, {a.sample_rate} Hz (PUBLIC test key)")
        for i, p in enumerate(exp, 1):
            print(f"  #{i:2d} 0x{p:08x}")
        return 0
    found, unexpected, garbled, exp = score(a.wav, a.count)
    need = max(1, (9 * a.count + 9) // 10)
    go = len(found) >= need and not unexpected
    for i, p in enumerate(exp, 1):
        print(f"  #{i:2d} 0x{p:08x} {'FOUND' if p in found else 'missing'}")
    print(f"{len(found)}/{a.count} decoded, {len(unexpected)} unexpected, {len(garbled)} garbled -> "
          f"{'GO' if go else 'NO-GO'} (need >= {need}/{a.count})")
    return 0 if go else 1


if __name__ == "__main__":
    raise SystemExit(main())
