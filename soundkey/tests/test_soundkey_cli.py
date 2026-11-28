"""CLIs: make_chime -> decode_wav, gen_key_header, labtest. Keys only via the environment."""
import os
import secrets
import subprocess
import sys

from soundkey.py import codec

SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(SK)


def run(args, env_extra=None):
    env = dict(os.environ)
    env.pop("SOUNDKEY_ROOM_KEY_HEX", None)
    env.update(env_extra or {})
    return subprocess.run([sys.executable] + args, capture_output=True, text=True, env=env, cwd=ROOT, timeout=120)


def test_make_chime_then_decode_wav(tmp_path):
    key_hex = secrets.token_hex(32)
    out = tmp_path / "chime.wav"
    r = run([os.path.join(SK, "py", "make_chime.py"), "--room", "Z.2.11b", "--booking", "7",
             "--epoch", "1764270015", "--out", str(out)], {"SOUNDKEY_ROOM_KEY_HEX": key_hex})
    assert r.returncode == 0, r.stderr
    assert key_hex not in r.stdout + r.stderr
    p = codec.make_payload(bytes.fromhex(key_hex), "Z.2.11b", 7, 1764270015)
    assert f"0x{p:08x}" in r.stdout
    r = run([os.path.join(SK, "py", "decode_wav.py"), str(out), "--room", "Z.2.11b", "--booking", "7",
             "--epoch", "1764270040"], {"SOUNDKEY_ROOM_KEY_HEX": key_hex})
    assert r.returncode == 0, r.stderr
    assert f"payload 0x{p:08x}" in r.stdout and "verify=ok" in r.stdout
    assert key_hex not in r.stdout + r.stderr
    r = run(["-m", "soundkey.py.decode_wav", str(out), "--room", "Z.2.11b", "--booking", "7",
             "--epoch", "1764270100"], {"SOUNDKEY_ROOM_KEY_HEX": key_hex})
    assert "verify=expired" in r.stdout


def test_make_chime_needs_env(tmp_path):
    r = run([os.path.join(SK, "py", "make_chime.py"), "--room", "R", "--booking", "1", "--out",
             str(tmp_path / "x.wav")])
    assert r.returncode != 0 and "SOUNDKEY_ROOM_KEY_HEX" in r.stderr


def test_decode_wav_exit_1_on_silence(tmp_path):
    f = tmp_path / "silence.wav"
    f.write_bytes(codec.pcm16_to_wav_bytes([0] * 16000))
    assert run([os.path.join(SK, "py", "decode_wav.py"), str(f)]).returncode == 1


def test_gen_key_header(tmp_path):
    key_hex = secrets.token_hex(32)
    out = tmp_path / "sk_room_key.h"
    r = run([os.path.join(SK, "gen_key_header.py"), "--out", str(out)], {"SOUNDKEY_ROOM_KEY_HEX": key_hex})
    assert r.returncode == 0, r.stderr
    assert key_hex not in r.stdout + r.stderr                          # never printed
    text = out.read_text()
    assert "DO NOT COMMIT" in text and "#define SK_ROOM_KEY_LEN 32u" in text
    body = text.split("{", 1)[1].split("}", 1)[0]
    assert bytes(int(t, 16) for t in body.replace(",", " ").split()) == bytes.fromhex(key_hex)


def test_gen_key_header_refusals(tmp_path):
    out = str(tmp_path / "h.h")
    assert run([os.path.join(SK, "gen_key_header.py"), "--out", out]).returncode == 2          # no env
    assert run([os.path.join(SK, "gen_key_header.py"), "--out", out],
               {"SOUNDKEY_ROOM_KEY_HEX": "abcd"}).returncode == 2                               # too short
    assert run([os.path.join(SK, "gen_key_header.py"), "--out", out],
               {"SOUNDKEY_ROOM_KEY_HEX": codec.TEST_KEY_HEX}).returncode == 3                   # public test key
    assert run([os.path.join(SK, "gen_key_header.py"), "--out", out, "--allow-test-key"],
               {"SOUNDKEY_ROOM_KEY_HEX": codec.TEST_KEY_HEX}).returncode == 0


def test_labtest_make_and_score(tmp_path):
    wav = tmp_path / "lab.wav"
    r = run([os.path.join(SK, "py", "labtest.py"), "make", "--out", str(wav)])
    assert r.returncode == 0, r.stderr
    r = run([os.path.join(SK, "py", "labtest.py"), "score", str(wav)])
    assert r.returncode == 0 and "10/10 decoded" in r.stdout and "GO" in r.stdout
