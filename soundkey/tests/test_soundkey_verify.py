"""Verification outcomes, replay ring, restore floor, attempt guard, and vectors.json freshness."""
import json
import os

import pytest

from soundkey.py import codec, gen_vectors

KEY = bytes.fromhex(codec.TEST_KEY_HEX)
ROOM = codec.TEST_ROOM
E = gen_vectors.BASE_EPOCH
W = codec.window_index(E)


def load_vectors():
    with open(gen_vectors.VECTORS_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_vectors_json_is_up_to_date():
    """vectors.json must equal what gen_vectors.py produces now (regenerate after codec changes)."""
    assert load_vectors() == json.loads(json.dumps(gen_vectors.build(write_wav=False)))


def test_vectors_contain_only_the_public_test_key():
    v = load_vectors()
    assert v["test_key_hex"] == codec.TEST_KEY_HEX
    assert "PUBLIC TEST KEY" in v["note"]
    real = os.environ.get("SOUNDKEY_ROOM_KEY_HEX", "").strip().lower()
    if real:
        assert real not in json.dumps(v).lower()


@pytest.mark.parametrize("case", load_vectors()["verify"], ids=lambda c: c["name"])
def test_verify_vectors(case):
    rp = codec.ReplayRing() if case["use_replay"] else None
    if case["floor"]:
        rp.set_floor(*case["floor"])
    for i, st in enumerate(case["steps"]):
        b = st.get("booking_id", case["booking_id"])
        res, win = codec.verify_ex(KEY, case["room"], b, int(st["payload"], 16), st["epoch_s"], rp)
        assert res == st["expect"], (case["name"], i)
        if st["window"] is not None:
            assert win == st["window"], (case["name"], i)


def test_payload_vectors():
    for v in load_vectors()["payloads"]:
        p = codec.make_payload(KEY, v["room"], v["booking_id"], v["epoch_s"])
        assert f"0x{p:08x}" == v["payload"]
        assert codec.payload_tones(p) == v["tones"]
        assert codec.hmac_message(v["room"], v["booking_id"], v["window"]).decode() == v["msg"]


def test_all_five_outcomes_with_a_plain_set():
    replay = set()
    P = lambda off: codec.make_payload_for_window(KEY, ROOM, 7, W + off)   # noqa: E731
    assert codec.verify(KEY, ROOM, 7, P(0), E, replay) == "ok"
    assert (7, W) in replay                                                # added on ok
    assert codec.verify(KEY, ROOM, 7, P(0), E, replay) == "replay"
    assert codec.verify(KEY, ROOM, 7, P(-1), E, replay) == "ok"
    assert codec.verify(KEY, ROOM, 7, P(1), E, replay) == "ok"
    assert codec.verify(KEY, ROOM, 7, P(-2), E, replay) == "expired"
    assert codec.verify(KEY, ROOM, 7, P(-3), E, replay) == "expired"
    assert codec.verify(KEY, ROOM, 7, P(-4), E, replay) == "invalid"
    assert codec.verify(KEY, ROOM, 7, P(2), E, replay) == "invalid"
    assert codec.verify(KEY, ROOM, 7, P(0) ^ 0x100, E, replay) == "crc"
    assert codec.verify(KEY, ROOM, 8, P(0), E, replay) == "invalid"         # tag mismatch
    assert codec.verify(KEY, ROOM, 7, codec.make_payload(KEY, ROOM, 23, E), E, None) == "invalid"
    assert len(replay) == 3


def test_window_of():
    p = codec.make_payload_for_window(KEY, ROOM, 7, W - 2)
    assert codec.window_of(p, KEY, ROOM, 7, E) == W - 2
    assert codec.window_of(p, KEY, ROOM, 7, E + 120) is None
    assert codec.window_of(p ^ 1, KEY, ROOM, 7, E) is None


def test_replay_ring_is_16_and_floor():
    r = codec.ReplayRing()
    for i in range(17):
        r.add((100 + i, W))
    assert (100, W) not in r and (101, W) in r and (116, W) in r and len(r) == 16
    r.add((116, W))
    assert len(r) == 16
    r.set_floor(7, W)
    assert (7, W) in r and (7, W - 5) in r and (7, W + 1) not in r and (8, W) not in r


@pytest.mark.parametrize("case", load_vectors()["guard"], ids=lambda c: c["name"])
def test_guard_vectors(case):
    g = codec.Guard()
    for op in case["ops"]:
        if op[0] == "sync":
            g.time_synced(op[1])
        elif op[0] == "record":
            g.record(op[2], op[1])
        else:
            assert (g.check(op[1]) or "ok") == op[2], (case["name"], op)
