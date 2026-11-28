"""End-to-end tests through the TCP board + control ports (sim/server.py), CONTRACTS v1.2."""
from __future__ import annotations

import socket
import time

import pytest

from soundkey.py import codec

ROOM = "Z.2.11b"
HERO_BOOKING = {"id": 7, "start": "14:00", "end": "15:00", "lend_ok": True}
POLICY = {"grace_s": 600, "max_loan_s": 1800, "notice_s": 300, "obs_window_s": 3, "sensor_ttl_ms": 5000}


@pytest.fixture
def tcp():
    from sim.host import HostLink
    from sim.server import ServerThread
    srv = ServerThread(frame_period_ms=100).start()
    link = HostLink("127.0.0.1", srv.port, srv.ctl_port)
    yield srv, link
    link.close()
    srv.stop()


def _sync(link, policy_time="14:13", **extra):
    return link.cmd_retry("sync_policy", "director", booking=HERO_BOOKING, policy=dict(POLICY, **extra),
                          policy_time=policy_time, clock_scale=20, epoch_s=int(time.time()))


def _baseline(link):
    assert link.control({"obs": "none"})["ok"]
    assert link.control({"desk": "clear"})["ok"]
    for _ in range(30):
        ack = link.cmd("capture_baseline", "director", confirmed_clean=True)
        if ack["ok"]:
            return ack
        time.sleep(0.25)
    raise AssertionError(ack)


def test_tcp_unbound_heartbeat_bind_offer_borrow(tcp):
    srv, link = tcp
    st = link.wait(lambda f: f.get("kind") == "state", 3)
    assert st["boot"] == "unbound" and st["state"] == "CHECKING" and st["color"] == "grey"
    ack = link.send_cmd(link.build_cmd("query_state", "director", boot="unbound", expect_rev=0))
    assert ack["reason"] == "unbound"
    nonce = link.bind()
    assert len(nonce) == 32
    m = link.mark()
    time.sleep(2.3)
    hb = [f for f in link.frames[m:] if f.get("kind") == "state"]
    assert len(hb) >= 2 and all(f["boot"] == nonce for f in hb)
    assert link.control({"hw": "pot", "min": 20})["dial_min"] == 20
    _baseline(link)
    m = link.mark()
    assert _sync(link)["ok"]
    link.wait_state("OFFERED", 10, since=m)
    ack = link.cmd_retry("borrow", "borrower", session="s-mira")
    assert ack["ok"] is True and ack["lease_id"] == "L1"
    link.wait_state("LENT", 3, since=m)
    ack = link.cmd_retry("borrow", "borrower", session="s-jonas")
    assert ack["ok"] is False and ack["reason"] == "already_lent"
    assert any(d.startswith("# sim") for d in link.diags)
    assert "key" in srv.server.key_label


def test_tcp_T16_reset_via_control_port_queued_request_fails(tcp):
    srv, link = tcp
    link.bind()
    old = link.boot
    queued = link.build_cmd("still_here", "borrower")
    m = link.mark()
    assert link.control({"reset": True})["ok"]
    link.wait(lambda f: f.get("kind") == "evt" and f.get("type") == "boot" and f.get("boot") == "unbound", 3, m)
    link.wait(lambda f: f.get("kind") == "state" and f.get("boot") == "unbound"
              and f.get("state") == "CHECKING", 3, m)
    ack = link.send_cmd(dict(queued))
    assert ack["ok"] is False and ack["reason"] == "unbound"
    # the power-on diagnostic names the Sound Key key SOURCE, never the key itself
    diag = [d for d in link.diags if "room key" in d]
    assert diag and srv.server.key_label in diag[-1]
    assert link.bind() != old
    ack = link.send_cmd(dict(queued))
    assert ack["ok"] is False and ack["reason"] == "wrong_boot"
    assert link.last_state["local_hold"] is False


def test_tcp_T16_command_queued_in_board_rx_is_dropped_by_reset(tcp):
    srv, link = tcp
    link.bind()
    assert link.control({"uart": "stall"})["uart"]["stalled"] is True
    m = link.mark()
    queued = link.build_cmd("still_here", "borrower")
    link.send_raw(queued)
    time.sleep(1.3)
    assert link.control({"query": "uart"})["uart"]["held"] == 1
    assert not [f for f in link.frames[m:] if f.get("kind") == "ack"]
    assert any(f.get("kind") == "state" for f in link.frames[m:])
    assert link.control({"reset": True})["ok"]
    assert link.control({"query": "uart"})["uart"] == {"stalled": False, "held": 0, "dropped_on_reset": 1}
    link.wait(lambda f: f.get("kind") == "evt" and f.get("type") == "boot", 3, m)
    link.bind()
    time.sleep(0.3)
    assert not [f for f in link.frames[m:] if f.get("kind") == "ack" and f.get("id") == queued["id"]]
    assert link.last_state["local_hold"] is False and link.last_state["state"] == "CHECKING"


def test_tcp_uart_stall_then_resume_processes_in_order(tcp):
    srv, link = tcp
    link.bind()
    assert link.control({"uart": "stall"})["ok"]
    a = link.build_cmd("query_state", "staff")
    link.send_raw(a)
    b = link.build_cmd("query_state", "staff")
    link.send_raw(b)
    time.sleep(0.3)
    m = link.mark()
    assert link.control({"uart": "resume"})["uart"] == {"stalled": False, "held": 0, "dropped_on_reset": 0}
    link.wait(lambda f: f.get("kind") == "ack" and f.get("id") == b["id"], 3, m)
    acks = [f["id"] for f in link.frames[m:] if f.get("kind") == "ack"]
    assert acks[:2] == [a["id"], b["id"]]
    assert link.control({"uart": "sideways"})["ok"] is False


def test_tcp_control_port_hardware_sensor_mask_global(tcp):
    srv, link = tcp
    link.bind()
    m = link.mark()
    assert link.control({"hw": "btn1"})["ok"]
    link.wait(lambda f: f.get("kind") == "state" and f.get("local_hold") is True, 3, m)
    assert link.wait_evt("btn1", 3, since=m)
    m = link.mark()
    assert link.control({"hw": "btn2"})["ok"]
    assert link.wait_evt("audio", 3, since=m)["clip"].startswith("status_")
    assert link.control({"desk": "changed", "zone": "window"})["camera"]["desk"]["window"] > 0
    assert link.control({"desk": "clear"})["camera"]["desk"]["window"] == 0
    assert link.control({"desk": "global"})["camera"]["global_change"] is True
    assert link.control({"desk": "global_off"})["camera"]["global_change"] is False
    assert link.control({"sensor": "freeze"})["camera"]["frozen"] is True
    assert link.control({"sensor": "thaw"})["camera"]["frozen"] is False
    assert link.control({"obs": {"mask_pct": 3.0}})["camera"]["mask_override"] == 3.0
    link.wait(lambda f: f.get("kind") == "state" and f.get("presence") == "person", 3, m)
    assert link.control({"obs": "none"})["camera"]["mask_override"] is None
    assert link.control({"bogus": 1})["ok"] is False
    assert link.control({"desk": "changed", "zone": "roof"})["ok"] is False
    assert link.control({"key_payload": "0xZZ"})["ok"] is False
    assert link.control({"audio_wav": "C:/does/not/exist.wav"})["ok"] is False
    s2 = socket.create_connection(("127.0.0.1", srv.port), timeout=2)
    s2.settimeout(2)
    assert s2.recv(200).startswith(b"# sim: busy")
    s2.close()


def test_tcp_sound_key_payload_audio_wav_replay_and_mute(tcp, tmp_path):
    srv, link = tcp
    key = srv.server.room_key
    assert key is not None
    link.bind()
    _baseline(link)
    m = link.mark()
    assert _sync(link, policy_time="14:05")["ok"]
    link.wait_state("BOOKED_HELD", 5, since=m, extra=lambda f: f.get("color") == "yellow")
    payload = codec.make_payload(key, ROOM, 7, time.time())
    wav = tmp_path / "chime.wav"
    wav.write_bytes(codec.render_wav(payload))
    time.sleep(1.4)                                      # past any earlier own-clip mute
    m = link.mark()
    reply = link.control({"audio_wav": str(wav)})
    assert reply["ok"] and reply["muted"] is False and reply["decoded"] == [f"0x{payload:08x}"]
    ok = link.wait_evt("key_ok", 3, since=m)
    assert ok["booking"] == 7 and ok["source"] == "simulator"
    link.wait(lambda f: f.get("kind") == "state" and f.get("claimed") is True and f.get("color") == "red", 3, m)
    assert link.wait_evt("audio", 3, since=m)["clip"] == "key_welcome"
    # the own clip mutes the decoder (+300 ms): the same chime right now is ignored
    reply = link.control({"audio_wav": str(wav)})
    assert reply["ok"] and reply["muted"] is True
    time.sleep(1.4)
    m = link.mark()
    assert link.control({"audio_wav": str(wav)})["muted"] is False
    assert link.wait_evt("key_bad", 3, since=m)["reason"] == "replay"
    # a post-decoder payload with the pad bit set -> crc
    time.sleep(1.4)
    m = link.mark()
    assert link.control({"key_payload": f"0x{payload:08x}", "pad": 1})["ok"]
    assert link.wait_evt("key_bad", 3, since=m)["reason"] == "crc"


def test_tcp_reset_scenario_and_time_sync(tcp):
    srv, link = tcp
    link.bind()
    _baseline(link)
    assert _sync(link)["ok"]
    link.wait_state("OFFERED", 10)
    ack = link.cmd("time_sync", "staff", epoch_s=int(time.time()))
    assert ack["reason"] == "bad_params"                 # director (the backend) only
    assert link.cmd("time_sync", "director", expect_rev=-1, epoch_s=int(time.time()))["ok"]   # no rev guard
    m = link.mark()
    ack = link.cmd_retry("reset_scenario", "director")
    assert ack["ok"]
    assert link.wait_evt("scenario_reset", 3, since=m)
    link.wait_state("CHECKING", 3, since=m, extra=lambda f: f.get("booking") is None)


def test_tcp_advance_real_ms_sync_stale_then_time_sync(tcp):
    """Test-only control {"advance_real_ms":N}: > 5 real min with no sync -> R14 sync_stale (no new
    offers) + Sound Key clock_stale; a time_sync makes the board fresh again (I4)."""
    srv, link = tcp
    link.bind()
    _baseline(link)
    ack = link.cmd_retry("sync_policy", "director", booking=HERO_BOOKING, policy=dict(POLICY), policy_time="14:00",
                         clock_scale=1, epoch_s=int(time.time()))   # x1: the 5-min skip moves policy time 5 min
    assert ack["ok"]
    link.wait_state("BOOKED_HELD", 5)
    assert not link.control({"advance_real_ms": 0})["ok"]          # range checked
    m = link.mark()
    rep = link.control({"advance_real_ms": 301_000})
    assert rep["ok"] and rep["advanced_ms"] == 301_000
    st = link.wait(lambda f: f.get("kind") == "state" and f.get("sync_stale") is True, 5, since=m)
    assert st["key"]["clock_stale"] is True
    m = link.mark()
    assert link.cmd_retry("set_clock", "director", policy_time="14:13", clock_scale=20)["ok"]
    time.sleep(3.5)                                                 # grace + vacancy over, absence fresh
    assert not [f for f in link.frames[m:] if f.get("kind") == "state" and f.get("state") == "OFFERED"]
    assert link.cmd("time_sync", "director", expect_rev=-1, epoch_s=int(time.time()))["ok"]
    link.wait_state("OFFERED", 10, since=m, extra=lambda f: f.get("sync_stale") is False)


@pytest.mark.slow
def test_tcp_hero_flow_end_to_end(tcp):
    from sim.scenarios.hero import Transcript, run_hero
    srv, link = tcp
    key = srv.server.room_key
    lines = []
    summary = run_hero(link, Transcript(lines.append), pace=0.05,
                       chime=lambda: codec.make_payload(key, ROOM, 7, time.time()))
    assert summary["final_state"] == "OWNER_READY"
    assert summary["refused"] == ["already_lent"]
    assert summary["clips"] == ["lent", "refused", "key_handback", "check_desk_window",
                                "desk_clear", "owner_ready"]
    assert summary["reclaimed_min"] == 20 and summary["desk_checks_resolved"] == 1
    assert summary["conflicts"] == 0 and summary["key_ok"] == 1
    assert any("CLIMAX" in ln for ln in lines)
