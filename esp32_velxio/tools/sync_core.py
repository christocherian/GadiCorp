"""Copy the shared portable C into the Arduino sketch folder and record exactly what was copied.

    python esp32_velxio/tools/sync_core.py            copy + write handover_xiao/SYNC_MANIFEST.txt
    python esp32_velxio/tools/sync_core.py --check    only report drift (exit 1 if a source changed)

Sources (owned by other folders; this script never writes there):
  firmware/app/proj_cm55/source/handover/ho_core.{c,h} ho_json.{c,h}   the board policy core
  soundkey/c/sk_*.{c,h}                                               Sound Key decoder + verify
  design/generated/handover_card_palette.h                            door-card colours + words

The Arduino IDE / arduino-cli and Velxio's project import only compile files in the sketch
root (Velxio's Wokwi-zip import even flattens folders), so every file is copied flat and one
mechanical rewrite is applied: `#include "soundkey/<x>.h"` -> `#include "<x>.h"`. Nothing
else is changed. The manifest lists the source and destination SHA-256 of every file.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ESP = os.path.dirname(HERE)
ROOT = os.path.dirname(ESP)
SKETCH = os.path.join(ESP, "handover_xiao")
MANIFEST = os.path.join(SKETCH, "SYNC_MANIFEST.txt")
TCC = os.path.join(ROOT, "firmware", "tools", "tcc", "tcc.exe")

CORE_DIR = os.path.join(ROOT, "firmware", "app", "proj_cm55", "source", "handover")
SK_DIR = os.path.join(ROOT, "soundkey", "c")
PALETTE = os.path.join(ROOT, "design", "generated", "handover_card_palette.h")

CORE_FILES = ["ho_core.c", "ho_core.h", "ho_json.c", "ho_json.h"]
SK_FILES = ["sk_crc8.c", "sk_crc8.h", "sk_decoder.c", "sk_decoder.h", "sk_hmac.c", "sk_hmac.h",
            "sk_sha256.c", "sk_sha256.h", "sk_verify.c", "sk_verify.h"]

INCLUDE_RE = re.compile(r'#include\s+"soundkey/([A-Za-z0-9_]+\.h)"')


def sources() -> list[tuple[str, str]]:
    out = [(os.path.join(CORE_DIR, f), f) for f in CORE_FILES]
    out += [(os.path.join(SK_DIR, f), f) for f in SK_FILES]
    out.append((PALETTE, "handover_card_palette.h"))
    return out


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def transform(text: str) -> tuple[str, int]:
    return INCLUDE_RE.subn(r'#include "\1"', text)


def rel(p: str) -> str:
    return os.path.relpath(p, ROOT).replace(os.sep, "/")


def compile_check() -> str:
    """Compile the copied core + Sound Key with TinyCC (object files only, nothing is run)."""
    if not os.path.exists(TCC):
        return "not checked (no TinyCC at firmware/tools/tcc)"
    outdir = os.path.join(ESP, "tests", "out", "sync_check")
    os.makedirs(outdir, exist_ok=True)
    bad = []
    for f in CORE_FILES + SK_FILES:
        if not f.endswith(".c"):
            continue
        r = subprocess.run([TCC, "-std=c99", "-Wall", "-c", os.path.join(SKETCH, f), "-I", SKETCH,
                            "-o", os.path.join(outdir, f[:-2] + ".o")], capture_output=True, text=True)
        if r.returncode != 0:
            bad.append(f"{f}: {(r.stderr or r.stdout).strip().splitlines()[:3]}")
    return "OK (tcc -std=c99 -Wall -c, every .c)" if not bad else "FAILED: " + " | ".join(bad)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="report drift only, copy nothing")
    a = ap.parse_args(argv)

    rows, drift = [], []
    old = {}
    if os.path.exists(MANIFEST):
        for line in open(MANIFEST, encoding="utf-8"):
            parts = line.split()
            if len(parts) >= 3 and parts[0].endswith((".c", ".h")) and len(parts[1]) == 64:
                old[parts[0]] = parts[1]
    for src, name in sources():
        if not os.path.exists(src):
            print(f"missing source: {rel(src)}", file=sys.stderr)
            return 2
        data = open(src, "rb").read()
        s_sha = sha(data)
        if old.get(name) and old[name] != s_sha:
            drift.append(name)
        if a.check:
            continue
        text, n = transform(data.decode("utf-8"))
        out = text.encode("utf-8")
        with open(os.path.join(SKETCH, name), "wb") as fh:
            fh.write(out)
        mtime = _dt.datetime.fromtimestamp(os.path.getmtime(src)).strftime("%Y-%m-%d %H:%M:%S")
        rows.append((name, s_sha, sha(out), mtime, rel(src), n))

    if a.check:
        if drift:
            print("sources changed since the last sync: " + ", ".join(drift))
            return 1
        print("no drift" if old else "no manifest yet")
        return 0

    check = compile_check()
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# SYNC_MANIFEST - files copied into esp32_velxio/handover_xiao/ by tools/sync_core.py",
        f"# synced at {now} (local time). Re-run the script to re-sync; never edit the copies by hand.",
        "# columns: file  source_sha256  copy_sha256  source_mtime  source_path  include_rewrites",
        "# include rewrite = '#include \"soundkey/x.h\"' -> '#include \"x.h\"' (flat sketch folder)",
    ]
    for name, s_sha, d_sha, mtime, src, n in rows:
        lines.append(f"{name} {s_sha} {d_sha} {mtime.replace(' ', 'T')} {src} {n}")
    lines.append(f"# compile check: {check}")
    with open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    if drift:
        print("note: these sources changed since the previous sync: " + ", ".join(drift))
    return 0 if check.startswith(("OK", "not checked")) else 1


if __name__ == "__main__":
    sys.exit(main())
