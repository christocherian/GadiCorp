"""Builds soundkey/c with the portable TinyCC (firmware/tools, execute only) and runs the C harness,
which checks vectors.json and decodes the Python-generated WAVs (incl. the T25 set)."""
import glob
import os
import re
import subprocess

import pytest

from soundkey.py import gen_vectors

SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(SK)
SRC = ["sk_sha256.c", "sk_hmac.c", "sk_crc8.c", "sk_verify.c", "sk_decoder.c"]


def find_tcc(name):
    hits = glob.glob(os.path.join(ROOT, "firmware", "tools", "**", name), recursive=True)
    return hits[0] if hits else None


@pytest.fixture(scope="module")
def wavs():
    gen_vectors.build(write_wav=True)          # (re)writes c/test/wav/*.wav, not vectors.json
    return True


@pytest.mark.parametrize("compiler", ["tcc.exe", "i386-win32-tcc.exe"])
def test_c_harness(compiler, wavs):
    tcc = find_tcc(compiler)
    if not tcc:
        pytest.skip(f"{compiler} not found under firmware/tools")
    cdir = os.path.join(SK, "c")
    out_dir = os.path.join(cdir, "test", "out")
    os.makedirs(out_dir, exist_ok=True)
    exe = os.path.join(out_dir, "sk_test_" + compiler.replace(".exe", "") + ".exe")
    build = subprocess.run([tcc, "-std=c99", "-Wall", "-Werror", "-I" + cdir, "-o", exe,
                            os.path.join(cdir, "test", "sk_test.c")] + [os.path.join(cdir, s) for s in SRC],
                           capture_output=True, text=True, timeout=120)
    assert build.returncode == 0, build.stdout + build.stderr
    r = subprocess.run([exe, SK], capture_output=True, text=True, timeout=300)
    print(r.stdout)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASS:" in r.stdout and ", 0 failed" in r.stdout
    m = re.search(r"T25 C decoder: (\d+)/(\d+)", r.stdout)
    assert m and int(m.group(1)) >= 19 and int(m.group(2)) == 20
