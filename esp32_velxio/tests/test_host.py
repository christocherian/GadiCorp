"""Host tests for the XIAO ESP32-S3 Sense target: recorded frames + PCM into the board's adapters.

    .venv\\Scripts\\python -m pytest esp32_velxio/tests -q

Everything below runs the SAME portable C as the Arduino sketch (built with TinyCC, virtual clock):
hx_app/hx_vision/hx_audio/hx_card + the copied v1.2 policy core + soundkey/c. Not covered here
(no ESP32 toolchain/emulator on this PC): the Arduino C++ glue (Wi-Fi, PubSubClient, esp32-camera,
ESP_I2S, Adafruit_ILI9341) and Velxio itself.
"""
from __future__ import annotations

import os

import pytest

import hostboard as hb
from hostboard import Board, hero_sync

from soundkey.py import codec  # noqa: E402  (hostboard puts the repo root on sys.path)

KEY = bytes.fromhex(codec.TEST_KEY_HEX)
EPOCH0 = 1_764_300_000          # epoch_s sent with sync_policy (a fixed instant, divisible by 30)
OUT = os.path.join(hb.HERE, "out")
CARDS = os.path.join(OUT, "cards")


@pytest.fixture(scope="session", autouse=True)
def built():
    if not os.path.exists(os.path.join(hb.FRAMES, "empty.pgm")):
        import subprocess
        import sys
        subprocess.run([sys.executable, os.path.join(hb.ESP, "tools", "make_demo_images.py")], check=True)
    hb.build()
    os.makedirs(CARDS, exist_ok=True)


@pytest.fixture
def board():
    b = Board()
    yield b
    b.close()


def chime(b: Board, payload: int, name: str) -> str:
    path = os.path.join(OUT, name + ".wav")
    with open(path, "wb") as fh:
        fh.write(codec.render_wav(payload))
    return path.replace("\\", "/")


def board_epoch(b: Board, sync_t_ms: int) -> int:
    return EPOCH0 + (b.t_ms - sync_t_ms) // 1000


def boot_and_sync(b: Board, scene: str = "empty") -> int:
    """Boot with the camera on the empty room (calibration), bind, hero sync_policy. Returns the
    virtual time of the sync (for the board epoch)."""
    b.img("empty")
    b.send("@noise 3")
    b.run(5000)                      # 6 calibration frames (1.2 s) + a complete absence run (>= 3 s)
    assert b.bind()["ok"]
    ack = b.cmd("sync_policy", "director", **hero_sync(EPOCH0))
    assert ack["ok"], ack
    t_sync = b.t_ms - 60
    st = b.run_until(lambda s: s.get("presence") == "none", 4000, step=250)
    assert st["presence"] == "none", st
    if scene != "empty":
        b.img(scene)
    return t_sync


def play(b: Board, wav: str, ms: int = 3500) -> None:
    b.send(f"@pcm {wav}")
    b.run(ms)


# ---------------------------------------------------------------------------- protocol basics
def test_boot_unbound_then_bind(board: Board):
    first = [f for f in board.frames[:2]]
    assert first[0]["kind"] == "evt" and first[0]["type"] == "boot" and first[0]["boot"] == "unbound"
    assert first[1]["kind"] == "state" and first[1]["state"] == "CHECKING" and first[1]["boot"] == "unbound"
    assert first[1]["source"] == "camera_live_optical" and first[1]["color"] == "grey"
    # T1: ordinary commands are refused while unbound
    out = board.send('{"v":1,"kind":"cmd","room":"Z.2.11b","boot":"unbound","id":2,"expect_rev":0,'
                     '"action":"still_here","role":"borrower"}')
    acks = [l for l in out if '"kind":"ack"' in l]
    assert acks and '"reason":"unbound"' in acks[0]
    # T1b
    assert board.bind()["ok"]
    assert board.evts("bound")
    out = board.send('{"v":1,"kind":"cmd","action":"bind_session","boot":"unbound","nonce":"%s","id":1}' % hb.NONCE)
    assert any('"already_bound"' in l or '"wrong_boot"' in l for l in out)


def test_frames_fit_768_and_seq_rises(board: Board):
    boot_and_sync(board)
    board.run(5000)
    seqs = [f["seq"] for f in board.frames if "seq" in f]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    # Board.send() asserts <= 768 bytes for every frame it saw


# ---------------------------------------------------------------------------- vision adapter
def test_vision_scenes(board: Board):
    board.img("empty")
    board.send("@noise 4")
    board.run(2000)
    v = board.view()["vision"]
    assert v["calibrated"] and v["valid"] and not v["person"] and v["mask_pct"] == 0.0
    base = v["desk"]
    board.img("person")
    board.run(1000)
    v = board.view()["vision"]
    assert v["person"] and v["mask_pct"] > 1.5, v       # well above the core's p_on
    assert not v["has_desk"]                            # desk diff suspended while a person is in view
    board.img("umbrella")
    board.run(1000)
    v = board.view()["vision"]
    assert not v["person"] and v["has_desk"]
    assert abs(v["desk"][0] - base[0]) > 40 and v["desk"][1] == base[1] and v["desk"][2] == base[2], (base, v)
    board.img("empty")
    board.run(1000)
    v = board.view()["vision"]
    assert v["desk"] == base, (base, v)                 # anchored: back to the identical signature
    board.img("dim")
    board.run(1000)
    v = board.view()["vision"]
    assert v["valid"] and not v["person"] and not v["global"], v   # exposure compensation
    board.img("moved")
    board.run(1000)
    v = board.view()["vision"]
    assert v["global"] and not v["valid"], v            # camera moved -> no valid inference


def test_no_camera_means_unknown_never_free(board: Board):
    boot_and_sync(board)
    board.run_until(lambda s: s.get("state") == "BOOKED_HELD", 8000)
    board.img(None)                                     # Velxio "Camera" button off
    st = board.run_until(lambda s: s.get("presence") == "unknown", 8000)
    assert st["color"] != "green"
    assert board.evts("sensor_unknown")


def test_global_change_frames_lose_the_baseline(board: Board):
    boot_and_sync(board)
    board.run_until(lambda s: s.get("presence") == "none", 6000)
    assert board.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]
    assert board.state()["desk"]["status"] == "clear"
    board.img("moved")
    board.run(1500)
    assert board.evts("baseline_lost")
    assert board.state()["desk"]["status"] == "no_baseline"


# ---------------------------------------------------------------------------- the hero beats
def test_hero_offer_borrow_soundkey_umbrella(board: Board):
    t_sync = boot_and_sync(board)
    st = board.run_until(lambda s: s.get("state") == "BOOKED_HELD", 6000)
    assert st["color"] == "yellow" and st["booking"]["id"] == 7
    ack = board.cmd("capture_baseline", "director", confirmed_clean=True)
    assert ack["ok"], ack
    assert board.evts("no_show_suspected")              # R1/I18: unclaimed, empty, during grace
    # grace 600 policy s + vacancy 120 policy s at x20 = 36 real s -> OFFERED (purple)
    st = board.run_until(lambda s: s.get("state") == "OFFERED", 45000)
    assert st["color"] == "purple"
    ack = board.cmd("borrow", "borrower", session="s-mira", duration_s=1200)
    assert ack["ok"] and ack.get("lease_id"), ack
    st = board.state()
    assert st["state"] == "LENT" and st["color"] == "red" and st["lease"]["session"] == "s-mira"

    # Mira is inside (webcam/person image)
    board.img("person")
    board.run_until(lambda s: s.get("presence") == "person", 4000)

    # Beat 1: Leon's phone plays the chime -> the PDM path -> decoder -> verify on the board
    w = codec.window_index(board_epoch(board, t_sync))
    payload = codec.make_payload_for_window(KEY, hb.ROOM, 7, w)
    wav = chime(board, payload, "chime_ok")
    play(board, wav)
    assert any(l.startswith("@decoded payload=0x%08x" % payload) for l in board.lines), "decoder did not fire"
    ok = board.evts("key_ok")
    assert ok and ok[-1]["booking"] == 7, board.evts("key_bad")
    st = board.state()
    assert st["state"] == "RETURN_NOTICE" and st["claimed"] is True
    assert 0 < st["notice_remaining_s"] <= 300
    assert any(e.get("clip") == "key_handback" for e in board.evts("audio"))
    v = board.view()
    assert v["key_banner"] == "ok_handback" and v["card_ok"]
    board.send(f"@svg {CARDS}/hero_return_notice.svg".replace("\\", "/"))

    # Beat 2: Mira leaves (borrower_left) and forgets the umbrella on the window desk
    assert board.cmd("borrower_left", "borrower", session="s-mira")["ok"]
    board.img("umbrella")
    st = board.run_until(lambda s: s.get("state") == "DESK_CHECK", 6000, step=250)
    assert st["color"] == "coral" and st["desk"]["zone"] == "window" and st["desk"]["status"] == "changed"
    assert any(e.get("clip") == "check_desk_window" for e in board.evts("audio"))
    v = board.view()
    assert v["subline"] == "coral_desk_window" and v["card_ok"]
    board.send(f"@svg {CARDS}/hero_desk_check.svg".replace("\\", "/"))
    # she comes back, takes it, leaves: the clear diff resolves it (by: diff)
    board.img("person")
    board.run(1500)
    board.img("empty")
    st = board.run_until(lambda s: s.get("state") == "OWNER_READY", 8000, step=250)
    res = board.evts("desk_resolved")
    assert res and res[-1]["by"] == "diff"
    assert any(e.get("clip") == "desk_clear" for e in board.evts("audio"))
    assert st["color"] == "red" and st["claimed"] is True


def test_soundkey_replay_expired_and_yellow_claim(board: Board):
    t_sync = boot_and_sync(board)
    board.run_until(lambda s: s.get("state") == "BOOKED_HELD", 6000)
    # T17: a valid key in YELLOW with nobody inside -> claimed (red), welcome
    w = codec.window_index(board_epoch(board, t_sync))
    good = chime(board, codec.make_payload_for_window(KEY, hb.ROOM, 7, w), "chime_yellow")
    play(board, good)
    assert board.evts("key_ok")
    st = board.state()
    assert st["claimed"] is True and st["color"] == "red"
    assert any(e.get("clip") == "key_welcome" for e in board.evts("audio"))
    # T19: the same code again (a recording) -> replay, no state change
    rev_before = board.state()["state"]
    play(board, good)
    bad = board.evts("key_bad")
    assert bad and bad[-1]["reason"] == "replay"
    assert board.state()["state"] == rev_before
    assert board.view()["key_banner"] == "replay"
    # T20: a code from 2 windows ago -> expired
    w = codec.window_index(board_epoch(board, t_sync))
    old = chime(board, codec.make_payload_for_window(KEY, hb.ROOM, 7, w - 2), "chime_expired")
    play(board, old)
    assert board.evts("key_bad")[-1]["reason"] == "expired"
    # wrong room key -> invalid
    other = chime(board, codec.make_payload_for_window(b"\x01" * 32, hb.ROOM, 7, w), "chime_otherkey")
    play(board, other)
    assert board.evts("key_bad")[-1]["reason"] == "invalid"


def test_buttons(board: Board):
    boot_and_sync(board)
    board.run_until(lambda s: s.get("state") == "BOOKED_HELD", 6000)
    board.send("@btn 1 120")
    st = board.state()
    assert board.evts("btn1") and st["local_hold"] is True and st["color"] == "red"
    assert board.view()["subline"] == "red_hold"
    board.send("@btn 2 120")                            # short press outside DESK_CHECK = spoken status
    assert board.evts("btn2")
    # BTN2 long press (>= 3 s) = recalibrate the empty-room reference (local, not a policy event)
    n_btn2 = len(board.evts("btn2"))
    out = board.send("@btn 2 3200")
    assert any("new empty-room reference" in l for l in out)
    assert len(board.evts("btn2")) == n_btn2


def test_btn2_resolves_desk_check_manually(board: Board):
    boot_and_sync(board)
    board.run_until(lambda s: s.get("state") == "BOOKED_HELD", 6000)
    assert board.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]
    board.run_until(lambda s: s.get("state") == "OFFERED", 45000)
    assert board.cmd("borrow", "borrower", session="s-mira", duration_s=600)["ok"]
    board.img("person")
    board.run_until(lambda s: s.get("presence") == "person", 4000)
    assert board.cmd("borrower_left", "borrower", session="s-mira")["ok"]
    board.img("umbrella")
    board.run_until(lambda s: s.get("state") == "DESK_CHECK", 6000, step=250)
    board.send("@btn 1 100")                            # BTN1 = still here; never resolves the desk
    assert board.state()["state"] == "DESK_CHECK"
    board.send("@btn 2 100")                            # BTN2 = "checked, all fine"
    res = board.evts("desk_resolved")
    assert res and res[-1]["by"] == "manual"
    assert board.state()["state"] != "DESK_CHECK"


def test_notice_expiry_with_person_goes_amber(board: Board):
    t_sync = boot_and_sync(board)
    board.run_until(lambda s: s.get("state") == "OFFERED", 45000)
    assert board.cmd("borrow", "borrower", session="s-mira", duration_s=1200)["ok"]
    board.img("person")
    board.run_until(lambda s: s.get("presence") == "person", 4000)
    w = codec.window_index(board_epoch(board, t_sync))
    play(board, chime(board, codec.make_payload_for_window(KEY, hb.ROOM, 7, w), "chime_notice"))
    assert board.state()["state"] == "RETURN_NOTICE"
    # T13: the notice (300 policy s = 15 real s) runs out while Mira stays -> HANDOVER_CHECK, never FREE
    st = board.run_until(lambda s: s.get("state") == "HANDOVER_CHECK", 20000)
    assert st["color"] == "amber"
    v = board.view()
    assert v["subline"] == "amber_handover" and v["card_ok"]
    board.send(f"@svg {CARDS}/handover_check.svg".replace("\\", "/"))


# ---------------------------------------------------------------------------- the door card
@pytest.mark.parametrize("scene", ["checking", "yellow", "purple", "red_lent", "green"])
def test_card_layout_fits(board: Board, scene: str):
    if scene == "checking":
        board.img("empty")
        board.run(1500)
    else:
        boot_and_sync(board)
        board.run_until(lambda s: s.get("state") == "BOOKED_HELD", 6000)
        if scene in ("purple", "red_lent"):
            board.run_until(lambda s: s.get("state") == "OFFERED", 45000)
        if scene == "red_lent":
            assert board.cmd("borrow", "borrower", session="s-mira", duration_s=1200)["ok"]
        if scene == "green":
            assert board.cmd("release", "owner")["ok"]
            board.run_until(lambda s: s.get("state") in ("FREE", "ECO"), 8000)
    v = board.view()
    assert v["card_ok"] and v["dropped"] == 0, v
    expect = {"checking": 4, "yellow": 1, "purple": 3, "red_lent": 2, "green": 0}[scene]
    assert v["color"] == expect, v
    board.send(f"@svg {CARDS}/{scene}.svg".replace("\\", "/"))


def test_left_early_then_release_goes_green(board: Board):
    """Beat 3: a claimed booking, the room empty for early_leave_s -> desk check, then
    early_leave_suspected (-> email on the backend) -> the owner's release -> FREE (green)."""
    t_sync = boot_and_sync(board)
    board.run_until(lambda s: s.get("state") == "BOOKED_HELD", 6000)
    assert board.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]
    w = codec.window_index(board_epoch(board, t_sync))
    play(board, chime(board, codec.make_payload_for_window(KEY, hb.ROOM, 7, w), "chime_claim"))
    assert board.state()["claimed"] is True
    # Leon works a bit, then leaves; 600 policy s = 30 real s at x20
    board.img("person")
    board.run(3000)
    board.img("empty")
    board.run_until(lambda s: bool(board.evts("early_leave_suspected")), 45000)
    ev = board.evts("early_leave_suspected")[-1]
    assert ev["booking"] == 7
    st = board.state()
    assert st["state"] in ("BOOKED_HELD", "OWNER_READY") and st["claimed"] is True   # no auto-release, ever
    ack = board.cmd("release", "owner")
    assert ack["ok"], ack
    st = board.run_until(lambda s: s.get("state") == "FREE", 8000)
    assert st["color"] == "green"
