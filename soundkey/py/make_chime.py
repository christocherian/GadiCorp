"""Render a Sound Key chime WAV (2 copies + 0.2 s gap = 2.44 s, -12 dBFS peak).

    set SOUNDKEY_ROOM_KEY_HEX=<64 hex chars>          (or export; never commit / print it)
    python soundkey/py/make_chime.py --room Z.2.11b --booking 7 --out chime.wav [--epoch 1764270015]

The key is read from the environment variable named by --key-hex-env (default SOUNDKEY_ROOM_KEY_HEX).
Only the payload, window and validity are printed, never the key.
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


def load_key(env_name: str) -> bytes:
    val = os.environ.get(env_name, "")
    if not val:
        raise SystemExit(f"error: environment variable {env_name} is not set (see soundkey/.env.example)")
    try:
        return codec.key_from_hex(val)
    except ValueError as e:
        raise SystemExit(f"error: {env_name}: {e}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render a Sound Key chime WAV.")
    ap.add_argument("--room", required=True)
    ap.add_argument("--booking", type=int, required=True, help="booking.id (small int)")
    ap.add_argument("--epoch", type=int, default=None, help="real Unix seconds (default: now)")
    ap.add_argument("--key-hex-env", default="SOUNDKEY_ROOM_KEY_HEX", help="env var holding the room key hex")
    ap.add_argument("--out", required=True, help="output .wav path")
    ap.add_argument("--sample-rate", type=int, default=codec.SAMPLE_RATE)
    ap.add_argument("--json", action="store_true", help="print one JSON line instead of text")
    a = ap.parse_args(argv)

    key = load_key(a.key_hex_env)
    epoch = int(time.time()) if a.epoch is None else a.epoch
    p = codec.make_payload(key, a.room, a.booking, epoch)
    with open(a.out, "wb") as f:
        f.write(codec.render_wav(p, a.sample_rate))
    w = codec.window_index(epoch)
    info = {"out": a.out, "payload": f"0x{p:08x}", "room": a.room, "booking_id": a.booking, "epoch_s": epoch,
            "window": w, "valid_until_epoch": codec.valid_until_epoch(epoch),
            "next_code_in_s": round(codec.seconds_left_in_window(epoch), 1),
            "duration_s": round(codec.TOTAL_SAMPLES / codec.SAMPLE_RATE, 2), "sample_rate": a.sample_rate}
    if a.json:
        print(json.dumps(info))
    else:
        print(f"wrote {a.out}: payload 0x{p:08x} room {a.room} booking {a.booking} window {w} "
              f"(valid until epoch {info['valid_until_epoch']}, single use)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
