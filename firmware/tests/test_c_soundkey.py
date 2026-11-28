"""Sound Key in the firmware's C path (HOST evidence, TinyCC x86-64; no board claim):
the vendored soundkey/ copy is byte-identical to soundkey/c; vectors.json verify cases go through the
C policy core's key path (inject_key = exactly a decoded chime); the WAV vectors and the T25 set
(noise SNR 10 dB, +-2 % speed, -6 dB @ 3.4 kHz, AGC-like level steps) go through ho_audio.c
(sk_decoder) and then the core: key_ok, the 2nd copy ignored, replay, expired, mute while the
board's own clip plays.

    .venv\\Scripts\\python -m pytest firmware\\tests\\test_c_soundkey.py -q
"""
import hashlib
import json
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import cpolicy  # noqa: E402

cpolicy.install()

from soundkey.py import codec  # noqa: E402
from sim.policy import ManualClock  # noqa: E402
from sim.tests.rig import ROOM, TEST_KEY, Rig  # noqa: E402
from sim.tests.test_contract import _impair, _yellow_room  # noqa: E402

VECTORS = json.loads((ROOT / "soundkey" / "vectors.json").read_text(encoding="utf-8"))
VENDORED = ROOT / "firmware" / "app" / "proj_cm55" / "source" / "handover" / "soundkey"
UPSTREAM = ROOT / "soundkey" / "c"


def test_vendored_soundkey_is_byte_identical_to_upstream():
    names = sorted(p.name for p in UPSTREAM.glob("sk_*.[ch]"))
    assert len(names) == 10
    for n in names:
        a = hashlib.sha256((UPSTREAM / n).read_bytes()).hexdigest()
        b = hashlib.sha256((VENDORED / n).read_bytes()).hexdigest()
        assert a == b, f"{n}: vendored copy differs from soundkey/c (re-copy it)"
    assert (VENDORED / "VERSION.txt").is_file()


def _board_for_vectors(booking_id, floor=None):
    """A bound, synced C core with booking `booking_id` active all day; inject_key = a decoded chime."""
    clock = ManualClock(1_000_000)
    b = cpolicy.CBoardPolicy(clock, room_key=bytes.fromhex(VECTORS["test_key_hex"]))
    b.drain()
    nonce = "ab" * 16
    b.handle_cmd({"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound", "nonce": nonce, "id": 1})
    ids = iter(range(2, 1000))

    def cmd(action, **kw):
        f = {"v": 1, "kind": "cmd", "room": ROOM, "boot": nonce, "id": next(ids), "role": "director",
             "action": action, "expect_rev": b.rev}
        f.update(kw)
        out = b.handle_cmd(f)
        return [o for o in out if isinstance(o, dict) and o["kind"] == "ack"][0], out

    sync = dict(booking={"id": booking_id, "start": "00:00", "end": "23:59", "lend_ok": False},
                policy_time="12:00", clock_scale=1, epoch_s=0)
    if floor is not None:
        sync["restore"] = {"claimed": False, "last_key_window": floor[1]}
    ack, _ = cmd("sync_policy", **sync)
    assert ack["ok"], ack
    return b, cmd


@pytest.mark.parametrize("case", [c for c in VECTORS["verify"] if c["use_replay"] and
                                  all("booking_id" not in s for s in c["steps"]) and
                                  (c["floor"] is None or c["floor"][0] == c["booking_id"])],
                         ids=lambda c: c["name"])
def test_vectors_verify_through_the_c_core_key_path(case):
    b, cmd = _board_for_vectors(case["booking_id"], case["floor"])
    for step in case["steps"]:
        ack, _ = cmd("time_sync", epoch_s=step["epoch_s"])       # board epoch = this step's epoch_s
        assert ack["ok"], ack
        ack, out = cmd("inject_key", code32=step["payload"])
        assert ack["ok"], ack
        evts = [o for o in out if isinstance(o, dict) and o["kind"] == "evt" and o["type"] in ("key_ok", "key_bad")]
        assert len(evts) == 1, out
        got = "ok" if evts[0]["type"] == "key_ok" else evts[0]["reason"]
        assert got == step["expect"], (case["name"], step, evts[0])
        assert b.key_last == step["expect"]
        if got == "ok":
            assert evts[0]["window"] == step["window"] and evts[0]["source"] == "injected_observation"


@pytest.mark.parametrize("w", VECTORS["wav"], ids=lambda w: Path(w["file"]).stem)
def test_wav_vectors_through_ho_audio(w):
    x, sr = codec.read_wav(str(ROOT / "soundkey" / w["file"]))
    assert sr == 16000
    a = cpolicy.CAudio()
    a.feed(x)
    a.flush()
    got = a.take()
    good = [f"0x{p:08x}" for p, pad in got if pad == 0 and codec.crc_ok(p)]
    garbled = [g for g in got if not (g[1] == 0 and codec.crc_ok(g[0]))]
    assert good == [e.lower() for e in w["expect"]], (w["file"], got)
    assert w["garbled_min"] <= len(garbled) <= w["garbled_max"], (w["file"], got)


def test_T25_c_decoder_19_of_20_synthetic_chimes_then_one_through_the_core():
    rng = random.Random(25)
    r = Rig()
    _yellow_room(r)
    ok = 0
    for _ in range(20):
        payload = codec.make_payload(TEST_KEY, ROOM, 7, r.epoch() + rng.uniform(-25, 25))
        x, _ = codec.read_wav(codec.render_wav(payload))
        speed = 1.0 + rng.choice((-0.02, -0.01, 0.0, 0.01, 0.02))
        a = cpolicy.CAudio()
        a.feed(_impair(x, rng, speed))
        a.flush()
        if payload in [p for p, pad in a.take() if pad == 0]:
            ok += 1
    print(f"T25 C decoder (ho_audio.c -> sk_decoder): {ok}/20")
    assert ok >= 19, ok
    # one impaired chime through the board's own audio adapter, delivered as a local key event
    payload = r.chime()
    x, _ = codec.read_wav(codec.render_wav(payload))
    mic = cpolicy.CAudio(r.b, deliver=True)
    m = r.mark()
    mic.feed(_impair(x, rng, 1.02))
    mic.flush()
    r.out.extend(r.b.drain())
    assert [e["type"] for e in r.evts(since=m) if e["type"] in ("key_ok", "key_bad")] == ["key_ok"]
    assert r.b.key_last == "ok" and r.b.claimed_by == "sound_key" and r.snap()["color"] == "red"


def test_audio_chime_second_copy_ignored_replay_expired_and_mute():
    r = Rig()
    _yellow_room(r)
    mic = cpolicy.CAudio(r.b, deliver=True)
    wav = codec.render_wav(r.chime())
    x, _ = codec.read_wav(wav)
    m = r.mark()
    mic.feed(x)                    # 2 copies + gap: exactly one key event
    mic.flush()
    r.out.extend(r.b.drain())
    keys = [e for e in r.evts(since=m) if e["type"] in ("key_ok", "key_bad")]
    assert [e["type"] for e in keys] == ["key_ok"] and keys[0]["source"] == "simulator"
    assert r.b.key_last == "ok" and r.snap()["color"] == "red"
    # the same chime again (same window) -> replay ("already used")
    m = r.mark()
    mic.feed(x)
    mic.flush()
    r.out.extend(r.b.drain())
    keys = [e for e in r.evts(since=m) if e["type"] in ("key_ok", "key_bad")]
    assert [(e["type"], e.get("reason")) for e in keys] == [("key_bad", "replay")]
    assert "key_rejected" in r.clips(m)
    # a chime from 2-3 windows ago -> expired
    old = codec.make_payload(TEST_KEY, ROOM, 7, r.epoch() - 70)
    xo, _ = codec.read_wav(codec.render_wav(old))
    m = r.mark()
    mic.feed(xo)
    mic.flush()
    r.out.extend(r.b.drain())
    assert [e.get("reason") for e in r.evts(since=m) if e["type"] == "key_bad"] == ["expired"]
    # muted while the board plays its own clip (clip length + 300 ms): nothing is decoded
    r.run(30000)                   # next window, so a fresh code would be ok
    fresh = codec.make_payload(TEST_KEY, ROOM, 7, r.epoch())
    xf, _ = codec.read_wav(codec.render_wav(fresh))
    mic.mute(len(xf) * 1000 // 16000)
    m = r.mark()
    mic.feed(xf)
    mic.flush()
    r.out.extend(r.b.drain())
    assert [e for e in r.evts(since=m) if e["type"] in ("key_ok", "key_bad")] == []


def test_c_core_and_audio_sizes_fit_the_cm55_budget():
    L = cpolicy.lib()
    core, audio = L.hh_sizeof_core(), L.hh_sizeof_audio()
    print(f"sizeof(ho_core)={core} B, sizeof(ho_audio)={audio} B (x86-64 TinyCC; Arm is similar or smaller)")
    assert core < 16 * 1024 and audio < 8 * 1024


def test_slot1_probe_pipeline_labtest_wav_scores_10_of_10(tmp_path):
    """The Slot-1 audio-path scoring end to end on the host: soundkey labtest_10x.wav -> the board's
    HO_PROBE audio loop (ho_audio.c decoder + ho_probe.c lines, no PDM driver) -> a probe log ->
    hardware_checks/probe.py --summary. On the board the same lines come from PDM mic 1."""
    import importlib.util
    from datetime import datetime, timezone
    from soundkey.py import labtest
    wav = tmp_path / "labtest_10x.wav"
    expected = labtest.make(str(wav))
    x, sr = codec.read_wav(str(wav))
    assert sr == 16000
    lines = cpolicy.CAudio().probe_replay(x)
    keys = [json.loads(l[3:]) for l in lines if '"p":"key"' in l]
    assert sorted(int(k["payload"], 16) for k in keys if k["pad"] == 0) == sorted(expected)
    tones = [json.loads(l[3:]) for l in lines if '"p":"tone"' in l]
    assert tones and all(len(t["e"]) == 9 for t in tones)
    log = tmp_path / "probe.ndjson"
    ts = datetime.now(timezone.utc).isoformat()
    log.write_text("".join(json.dumps({"host_ts": ts, "dir": "probe", "frame": json.loads(l[3:])}) + "\n" for l in lines),
                   encoding="utf-8")
    spec = importlib.util.spec_from_file_location("probe", ROOT / "hardware_checks" / "probe.py")
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        probe.summarize(str(log))
    out = buf.getvalue()
    print(out)
    assert "10/10" in out and "AUDIO PATH GO" in out
    import re
    assert int(re.search(r"ladders seen: (\d+)", out).group(1)) >= 18      # 2 copies x 10 chimes (some may merge)
