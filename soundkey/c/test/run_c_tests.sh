#!/usr/bin/env bash
# Build + run the Sound Key C harness. Regenerates vectors.json + the WAV set with Python first.
#   bash soundkey/c/test/run_c_tests.sh            (TinyCC from firmware/tools by default)
#   CC=gcc bash soundkey/c/test/run_c_tests.sh     (any C99 compiler; no libm needed)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SK="$(cd "$HERE/../.." && pwd)"
ROOT="$(cd "$SK/.." && pwd)"
PY="${PYTHON:-$ROOT/.venv/Scripts/python}"
[ -x "$PY" ] || PY="${PYTHON:-python3}"
CC="${CC:-$(find "$ROOT/firmware/tools" -name tcc.exe 2>/dev/null | head -1)}"
[ -n "$CC" ] || { echo "no compiler: set CC"; exit 2; }

(cd "$ROOT" && "$PY" -m soundkey.py.gen_vectors)
mkdir -p "$HERE/out"
"$CC" -std=c99 -Wall -Werror -I"$SK/c" -o "$HERE/out/sk_test.exe" "$HERE/sk_test.c" \
  "$SK/c/sk_sha256.c" "$SK/c/sk_hmac.c" "$SK/c/sk_crc8.c" "$SK/c/sk_verify.c" "$SK/c/sk_decoder.c"
"$HERE/out/sk_test.exe" "$SK" --bench
