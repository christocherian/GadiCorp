#!/usr/bin/env bash
# Build the host harness (the XIAO board role with a virtual clock) with TinyCC (or CC=...).
#   bash esp32_velxio/tests/build_host.sh   -> esp32_velxio/tests/out/hx_host.exe
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ESP="$(cd "$HERE/.." && pwd)"
ROOT="$(cd "$ESP/.." && pwd)"
SK="$ESP/handover_xiao"
CC="${CC:-$ROOT/firmware/tools/tcc/tcc.exe}"
mkdir -p "$HERE/out"
SRCS=(hx_app.c hx_audio.c hx_card.c hx_vision.c ho_core.c ho_json.c sk_crc8.c sk_decoder.c sk_hmac.c sk_sha256.c sk_verify.c)
"$CC" -std=c99 -Wall -Werror -I"$SK" -o "$HERE/out/hx_host.exe" "$HERE/hx_host_main.c" "${SRCS[@]/#/$SK/}"
echo "built $HERE/out/hx_host.exe with $CC"
