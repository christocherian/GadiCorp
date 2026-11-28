"""Decode Sound Key chimes from a WAV recording and (optionally) verify them.

    python soundkey/py/decode_wav.py rec.wav
    python soundkey/py/decode_wav.py rec.wav --room Z.2.11b --booking 7 --epoch 1764270015
                                     [--key-hex-env SOUNDKEY_ROOM_KEY_HEX] [--json]
    python soundkey/py/decode_wav.py dump.pcm --raw 16000      (headerless s16le mono, e.g. UART dump)

Any PCM WAV (8/16/24/32-bit, any rate; other rates are resampled to 16 kHz, first channel used).
Prints one line per decoded payload (and per garbled frame = "crc"). Verification needs --room,
--booking and the key env var; --epoch is the real time of the recording (default: now). One
replay ring is shared across the file, so a second playback of the same code shows "replay".
Exit code 0 if at least one payload decoded, else 1.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from soundkey.py import codec  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Decode (and verify) Sound Key chimes in a WAV file.")
    ap.add_argument("wav")
    ap.add_argument("--room")
    ap.add_argument("--booking", type=int)
    ap.add_argument("--epoch", type=int, default=None, help="real Unix seconds of the recording (default: now)")
    ap.add_argument("--key-hex-env", default="SOUNDKEY_ROOM_KEY_HEX")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--raw", type=int, metavar="RATE", default=None,
                    help="input is headerless signed 16-bit little-endian mono PCM at RATE Hz (e.g. a UART dump)")
    a = ap.parse_args(argv)

    if a.raw:
        with open(a.wav, "rb") as f:
            data = f.read()
        samples, sr = codec._to_float(data[: len(data) // 2 * 2]), a.raw
    else:
        samples, sr = codec.read_wav(a.wav)
    if sr != codec.SAMPLE_RATE:
        samples = codec.resample(samples, sr, codec.SAMPLE_RATE)
    events = []
    dec = codec.Decoder(on_payload=lambda p: events.append(("payload", p, 0)),
                        on_garbled=lambda raw, pad: events.append(("garbled", raw, pad)))
    dec.feed(samples)
    dec.flush()

    key = None
    if a.room and a.booking is not None:
        val = os.environ.get(a.key_hex_env, "")
        if val:
            key = codec.key_from_hex(val)
        elif not a.json:
            print(f"note: {a.key_hex_env} not set, decoding without verification", file=sys.stderr)
    epoch = int(time.time()) if a.epoch is None else a.epoch
    replay = codec.ReplayRing()
    n_payload = 0
    for kind, value, pad in events:
        rec = {"kind": kind, "payload": f"0x{value:08x}"}
        if kind == "payload":
            n_payload += 1
            tag, code, crc = codec.split_payload(value)
            rec.update({"tag": tag, "code20": f"0x{code:05x}", "crc8": f"0x{crc:02x}"})
            if key is not None:
                res, win = codec.verify_ex(key, a.room, a.booking, value, epoch, replay)
                rec.update({"verify": res, "window": win})
        else:
            rec.update({"pad_bit": pad, "verify": codec.CRC})
        if a.json:
            print(json.dumps(rec))
        elif kind == "payload":
            extra = f" verify={rec['verify']} window={rec['window']}" if "verify" in rec else ""
            print(f"payload {rec['payload']} tag={rec['tag']} code={rec['code20']}{extra}")
        else:
            print(f"garbled {rec['payload']} pad={pad} -> crc")
    if not a.json:
        st = dec.stats
        print(f"{n_payload} payload(s) decoded from {len(samples) / codec.SAMPLE_RATE:.1f} s "
              f"(syncs={st['syncs']} dup={st['dup']} garbled={st['garbled']})")
    return 0 if n_payload else 1


if __name__ == "__main__":
    raise SystemExit(main())
