"""
CONTRACTS v1.2 acceptance tests T1-T25 (section 10 + section 11.6, read with the section 12
normative rules) against sim/policy.py.

Deterministic: tests/rig.py = ManualClock (real ms only move when the test says so) +
ScriptedCamera (one observation per 200 real ms) + BoardPolicy with the codec's PUBLIC test key.
Hero booking id 7, 14:00-15:00, clock_scale 20 => 1 real s = 20 policy s; sensor TTL/windows and
Sound Key windows stay REAL time.
"""
from __future__ import annotations

import math
import random
import secrets

import pytest

from soundkey.py import codec
from sim.policy import BoardPolicy, ManualClock
from sim.tests.rig import ROOM, TEST_KEY, Rig


def states_seen(r: Rig, since: int = 0):
    return [s["state"] for s in r.states(since)]


# ============================================================================ T1 / T1b binding
def test_T1_boot_unbound_checking_ordinary_cmds_rejected():
    r = Rig()
    boot_evts = r.evts("boot")
    assert len(boot_evts) == 1 and boot_evts[0]["boot"] == "unbound"
    first_state = r.states()[0]
    assert first_state["boot"] == "unbound" and first_state["state"] == "CHECKING"
    assert first_state["color"] == "grey"
    m = r.mark()
    r.run(2100)
    hb = r.states(m)
    assert len(hb) >= 2 and all(s["boot"] == "unbound" and s["state"] == "CHECKING" for s in hb)
    for boot in ("unbound", secrets.token_hex(16)):
        for action, role in (("query_state", "director"), ("still_here", "borrower"),
                             ("sync_policy", "director"), ("borrow", "borrower"),
                             ("inject_key", "director"), ("time_sync", "director")):
            ack = r.cmd(action, role, boot=boot, session="s-x")
            assert ack["ok"] is False and ack["reason"] == "unbound", ack
            assert ack["boot"] == "unbound"
    assert r.state == "CHECKING" and r.b.local_hold is False


def test_T1b_bind_then_already_bound():
    r = Rig()
    m = r.mark()
    nonce = r.bind()
    assert r.b.boot == nonce and r.state == "CHECKING"
    assert r.evts("bound", m) and r.evts("bound", m)[0]["boot"] == nonce
    st = r.states(m)[-1]
    assert st["boot"] == nonce and st["state"] == "CHECKING"
    for boot in ("unbound", nonce):
        outs = r.send({"v": 1, "kind": "cmd", "action": "bind_session", "boot": boot,
                       "nonce": secrets.token_hex(16), "id": 1})
        ack = r.ack_of(outs, 1)
        assert ack["ok"] is False and ack["reason"] == "already_bound"
    assert r.b.boot == nonce


def test_T1b_id1_reserved_for_bind_and_ordinary_ids_start_at_2():
    r = Rig()
    for bad in ({"id": 2, "nonce": secrets.token_hex(16)}, {"id": 1, "nonce": "xyz"},
                {"id": 1, "nonce": secrets.token_hex(16).upper()}):
        ack = r.ack_of(r.send({"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound", **bad}),
                       bad["id"])
        assert ack["ok"] is False and ack["reason"] == "bad_params"
        assert r.b.boot == "unbound"
    r.bind()
    assert r.cmd("query_state", "director", id=1)["reason"] == "stale_id"
    assert r.cmd("query_state", "director", id=2)["ok"] is True


# ============================================================================ T2 stale sensor
def test_T2_stale_sensor_presence_unknown_no_offer():
    r = Rig()
    r.to_offered()
    r.cam.freeze()
    m = r.mark()
    r.run(5400)                            # > sensor_ttl_ms 5000 REAL
    assert r.b.presence() == "unknown"
    assert r.state == "BOOKED_HELD"
    assert r.evts("sensor_unknown", m) and r.evts("offer_closed", m)
    ack = r.cmd("borrow", "borrower", session="s-x")
    assert ack["ok"] is False and ack["reason"] == "sensor_unknown"
    m2 = r.mark()
    r.run(10000)
    assert "OFFERED" not in states_seen(r, m2)


def test_T2_no_frames_ever_is_unknown_not_none():
    r = Rig()
    r.cam.freeze()
    r.bind()
    assert r.sync()["ok"]
    r.run(3000)
    assert r.b.presence() == "unknown" and r.state == "BOOKED_HELD"
    assert r.snap()["sensor_age_ms"] is None


def test_T2_invalid_inferences_never_count_as_none():
    r = Rig()
    r.bind()
    assert r.sync(booking=None)["ok"]
    r.cam.set_valid(False)
    r.run(8000)
    assert r.b.presence() == "unknown"
    assert r.state == "CHECKING"
    assert not set(states_seen(r)) & {"FREE", "ECO"}


# ============================================================================ T3 offer
def test_T3_offer_needs_window_grace_vacancy_lend_ok_and_no_hold():
    r = Rig()
    r.cam.freeze()
    r.bind()
    assert r.sync()["ok"]                  # 14:13: grace (14:10) is over
    assert r.state == "BOOKED_HELD"
    r.cam.unfreeze(r.clock.real_ms())
    r.run(2000)                            # 'none' frames for 2 s REAL: no absence yet (§12.7)
    assert r.b.presence() == "unknown" and not r.b.absence_window_complete()
    r.run(1300)                            # >= 5 frames spanning >= 3 s REAL -> absence
    assert r.b.presence() == "none" and r.b.absence_window_complete()
    assert r.state == "BOOKED_HELD"        # R3: vacancy_s 120 policy s after grace not yet
    m = r.mark()
    waited = r.run_until(lambda: r.state == "OFFERED", 8000)
    assert 5000 <= waited <= 6500          # 120 policy s = 6 real s at x20
    assert r.evts("offer_open", m) and r.snap()["color"] == "purple"


def test_T3_no_offer_during_grace_or_without_lend_ok():
    r = Rig()
    r.bind()
    r.empty_room()
    assert r.sync(policy_time="14:05")["ok"]       # grace runs until 14:10
    r.run(12000)                                   # 14:09: still grace
    assert r.state == "BOOKED_HELD"
    assert r.cmd("borrow", "borrower", session="s-x")["reason"] == "not_offered"   # R2
    r.run_until(lambda: r.state == "OFFERED", 12000)
    assert r.b.clock.policy_s() >= 14 * 3600 + 600 + 120   # grace end + vacancy_s
    assert r.sync(lend_ok=False)["ok"]
    assert r.state == "BOOKED_HELD"
    assert r.cmd("borrow", "borrower", session="s-x")["reason"] == "not_offered"


# ============================================================================ T4 / T4b hold
def test_T4_btn1_hold_withdraws_offer_and_only_staff_director_clear_it():
    r = Rig()
    r.to_offered()
    m = r.mark()
    r.btn1()
    assert r.b.local_hold is True and r.state == "BOOKED_HELD"
    assert r.snap()["color"] == "red"                       # §12.6: held -> red
    assert r.evts("btn1", m) and r.evts("offer_closed", m)
    r.run(20000)                                            # camera none, silence, timers
    assert r.b.local_hold is True and r.state == "BOOKED_HELD"
    assert r.cmd("borrow", "borrower", session="s-x")["reason"] == "local_hold"
    assert r.cmd("checkout", "borrower", session="s-x")["reason"] == "not_holder"
    assert r.cmd("checkout", "owner")["reason"] == "not_holder"
    assert r.b.local_hold is True
    m = r.mark()
    ack = r.cmd("checkout", "staff")
    assert ack["ok"] is True and r.b.local_hold is False
    assert r.evts("hold_cleared", m)[0]["by"] == "staff"
    r.run_until(lambda: r.state == "OFFERED", 8000)


def test_T4b_still_here_accepted_with_presence_none_or_unknown_in_any_state():
    r = Rig()
    r.cam.freeze()
    r.bind()
    assert r.b.presence() == "unknown"
    ack = r.cmd("still_here", "borrower")
    assert ack["ok"] is True and ack["reason"] == "accepted" and r.b.local_hold is True
    r2 = Rig()
    r2.to_offered()
    assert r2.b.presence() == "none"
    assert r2.cmd("still_here", "borrower")["ok"] is True
    assert r2.b.local_hold is True and r2.state == "BOOKED_HELD"
    r3 = Rig()
    r3.to_offered()
    r3.cam.freeze()
    r3.run(5400)
    assert r3.b.presence() == "unknown"
    assert r3.cmd("still_here", "owner")["ok"] is True and r3.b.local_hold is True


def test_T4_still_here_during_loan_never_creates_or_extends_a_loan():
    r = Rig()
    r.to_lent()
    until = r.b.lease.until_s
    ack = r.cmd("still_here", "borrower")
    assert ack["ok"] and "lease_id" not in ack
    assert r.state == "LENT" and r.b.lease.until_s == until and r.b._lease_counter == 1
    assert r.cmd("owner_arrived", "owner")["ok"]
    notice = r.b.notice_until_s
    r.btn1()
    assert r.state == "RETURN_NOTICE" and r.b.notice_until_s == notice
    assert r.cmd("checkout", "borrower", session="s-other")["reason"] == "not_holder"
    assert r.cmd("checkout", "borrower", session="s-mira")["ok"] is True
    assert r.b.local_hold is False


# ============================================================================ T5-T7 borrow
def test_T5_borrow_one_ack_ok_lent():
    r = Rig()
    r.to_offered()
    r.pot(20)
    m = r.mark()
    now = r.b.clock.policy_s()
    f = r.build("borrow", "borrower", session="s-mira")
    outs = r.send(f)
    acks = [o for o in outs if isinstance(o, dict) and o["kind"] == "ack"]
    assert len(acks) == 1
    ack = acks[0]
    assert ack["ok"] is True and ack["reason"] == "accepted" and ack["lease_id"] == "L1"
    assert ack["id"] == f["id"] and ack["boot"] == r.boot and ack["rev"] == r.b.rev
    assert r.state == "LENT"
    st = r.states(m)[-1]
    assert st["state"] == "LENT" and st["color"] == "red"
    assert st["lease"]["id"] == "L1" and st["lease"]["session"] == "s-mira"
    assert st["lease"]["remaining_s"] == 1200 and r.b.lease.until_s == pytest.approx(now + 1200)
    assert r.evts("lent", m)[0]["lease_id"] == "L1"
    assert r.clips(m) == ["lent"]


def test_T6_duplicate_id_same_ack_no_second_lease_even_if_body_differs():
    r = Rig()
    r.to_offered()
    f = r.build("borrow", "borrower", session="s-mira")
    a1 = r.ack_of(r.send(f), f["id"])
    m = r.mark()
    retry = dict(f, expect_rev=r.b.rev)
    a2 = r.ack_of(r.send(retry), f["id"])
    for k in ("ok", "reason", "lease_id", "rev", "id", "boot"):
        assert a1[k] == a2[k], k
    assert a2["seq"] > a1["seq"]
    assert r.b._lease_counter == 1 and r.b.lease.id == "L1"
    assert not r.evts("lent", m) and not r.clips(m)
    # v1.0.2: the same id with a different body -> the cached ack (the body isn't fingerprinted)
    a3 = r.ack_of(r.send(dict(f, session="s-other")), f["id"])
    assert (a3["ok"], a3["reason"], a3["lease_id"]) == (True, "accepted", "L1")
    assert r.b.lease.session == "s-mira" and r.b._lease_counter == 1


def test_T7_second_borrow_already_lent():
    r = Rig()
    r.to_lent()
    m = r.mark()
    ack = r.cmd("borrow", "borrower", session="s-jonas")
    assert ack["ok"] is False and ack["reason"] == "already_lent"
    assert r.evts("refused", m)[0]["reason"] == "already_lent"
    assert r.clips(m) == ["refused"]
    assert r.b.lease.session == "s-mira" and r.b._lease_counter == 1


# ============================================================================ T8 / T8b
def test_T8_old_boot_wrong_boot_no_side_effects():
    r = Rig()
    r.to_offered()
    rev0 = r.b.rev
    for boot in (secrets.token_hex(16), "unbound", None):
        f = r.build("borrow", "borrower", boot=boot, session="s-old", id=50)
        if boot is None:
            del f["boot"]
        ack = r.ack_of(r.send(f), 50)
        assert ack["ok"] is False and ack["reason"] == "wrong_boot"
    assert r.state == "OFFERED" and r.b.lease is None and r.b.rev == rev0
    assert r.cmd("borrow", "borrower", session="s-mira", id=50)["ok"] is True


def test_T8b_stale_expect_rev_rev_mismatch_no_side_effect():
    r = Rig()
    r.to_offered()
    r.btn1()
    stale = r.b.rev - 1
    ack = r.cmd("checkout", "director", expect_rev=stale)
    assert ack["ok"] is False and ack["reason"] == "rev_mismatch"
    assert r.b.local_hold is True and r.b.rev == stale + 1
    assert r.cmd("checkout", "director", expect_rev=None)["reason"] == "rev_mismatch"
    r = Rig()
    r.to_lent()
    rev = r.b.rev
    ack = r.cmd("owner_arrived", "owner", expect_rev=rev - 1)
    assert ack["ok"] is False and ack["reason"] == "rev_mismatch"
    assert r.state == "LENT" and r.b.notice_until_s is None and r.b.rev == rev
    r = Rig()
    r.to_desk_check()
    rev = r.b.rev
    m = r.mark()
    ack = r.cmd("resolve_desk", "owner", expect_rev=rev + 7)
    assert ack["ok"] is False and ack["reason"] == "rev_mismatch"
    assert r.state == "DESK_CHECK" and r.b.rev == rev and not r.evts("desk_resolved", m)
    assert r.cmd("still_here", "borrower", expect_rev=rev - 1)["reason"] == "rev_mismatch"
    assert r.b.local_hold is False
    for action, params in (("inject_key", {"code32": "0x12345678"}), ("owner_on_way", {}),
                           ("reset_scenario", {})):
        assert r.cmd(action, "director" if action != "owner_on_way" else "owner",
                     expect_rev=rev - 1, **params)["reason"] == "rev_mismatch"
    assert r.state == "DESK_CHECK" and r.b.rev == rev
    # the non-mutating say / query_state / time_sync need no expect_rev
    assert r.cmd("query_state", "borrower", expect_rev=None)["ok"] is True
    assert r.cmd("say", "director", expect_rev=None, clip="chime")["ok"] is True
    assert r.cmd("time_sync", "director", expect_rev=None, epoch_s=int(r.epoch()))["ok"] is True


# ============================================================================ T9 owner arrival
def test_T9_owner_arrived_with_person_present_full_notice():
    r = Rig()
    r.to_lent()
    r.person()
    m = r.mark()
    ack = r.cmd("owner_arrived", "owner")
    assert ack["ok"] is True and r.state == "RETURN_NOTICE"
    st = r.states(m)[-1]
    assert st["state"] == "RETURN_NOTICE" and st["notice_remaining_s"] == 300
    assert st["presence"] == "person" and st["claimed"] is True
    assert r.evts("claimed", m)[0]["by"] == "owner_tap"
    assert r.evts("return_notice", m)[0]["notice_for"] == "loan"
    assert r.clips(m) == ["return_notice"]


# ============================================================================ T10 / T11 desk
def test_T10_borrower_left_absence_desk_change_desk_check_clip():
    r = Rig()
    m = r.mark()
    r.to_desk_check("window")
    ev = r.evts("desk_changed", m)
    assert len(ev) == 1 and ev[0]["zone"] == "window"
    assert "check_desk_window" in r.clips(m)
    snap = r.snap()
    assert snap["desk"] == {"zone": "window", "status": "changed"} and snap["color"] == "coral"
    assert snap["lease"] is None
    r2 = Rig()
    m2 = r2.mark()
    r2.to_desk_check("center")
    assert "check_desk_center" in r2.clips(m2)


def test_T10_absence_alone_is_not_a_return_clean_return_skips_desk_check():
    r = Rig()
    r.to_lent()
    r.run(5000)                                       # empty, no borrower_left, loan running
    assert r.state == "LENT" and r.b.lease is not None
    m = r.mark()
    assert r.cmd("borrower_left", "borrower", session="s-other")["reason"] == "not_borrower"
    assert r.cmd("borrower_left", "borrower", session="s-mira")["ok"]
    r.run(200)
    assert r.state == "OWNER_READY" and "DESK_CHECK" not in states_seen(r, m)


def test_T11_resolve_desk_owner_ready_booking_protected():
    r = Rig()
    r.to_desk_check()
    m = r.mark()
    ack = r.cmd("resolve_desk", "borrower")           # any role ("desk checked" on the phone)
    assert ack["ok"] is True and r.state == "OWNER_READY"
    ev = r.evts("desk_resolved", m)
    assert ev and ev[0]["by"] == "manual" and r.clips(m)[:1] == ["chime"]
    assert r.evts("owner_ready", m) and r.snap()["desk"]["status"] == "resolved"
    m2 = r.mark()
    r.run(20000)
    assert r.state == "OWNER_READY" and "OFFERED" not in states_seen(r, m2)
    assert r.cmd("borrow", "borrower", session="s-x")["reason"] == "not_offered"


def test_T11_clear_diff_auto_resolves_with_desk_clear_clip():
    r = Rig()
    r.to_desk_check()
    m = r.mark()
    r.person()                                        # they come back for the umbrella
    assert r.state == "DESK_CHECK"
    r.cam.desk_clear()
    r.cam.set_presence("none")
    r.run(3600)
    assert r.state == "OWNER_READY"
    assert r.evts("desk_resolved", m)[0]["by"] == "diff"
    assert "desk_clear" in r.clips(m)                # 'No change detected in checked zones'


# ============================================================================ T12 free + eco
def test_T12_booking_end_idle_free_then_eco():
    r = Rig()
    r.to_desk_check()
    r.cam.desk_clear()
    assert r.cmd("resolve_desk", "owner")["ok"]
    assert r.state == "OWNER_READY"
    assert r.cmd("set_clock", "director", policy_time="14:59", clock_scale=20)["ok"]
    m = r.mark()
    r.run(3200)                                       # 64 policy s: the booking is over at 15:00
    assert r.state == "FREE" and r.evts("free", m) and r.snap()["booking"] is None
    assert r.snap()["color"] == "green"
    r.run(15200)                                      # eco_after_s 300 policy = 15 s real
    assert r.state == "ECO" and r.evts("eco_on", m) and r.snap()["eco"] is True
    m2 = r.mark()
    r.cam.set_presence("person")
    r.run(800)
    assert r.state == "IN_USE" and r.evts("eco_off", m2)


# ============================================================================ T13 / T13b
def test_T13_notice_expires_borrower_remains_handover_check_never_free():
    r = Rig()
    r.to_lent()
    r.person()
    assert r.cmd("owner_arrived", "owner")["ok"]
    m = r.mark()
    r.run(15200)                                      # notice 300 policy s = 15 s real
    assert r.state == "HANDOVER_CHECK" and r.snap()["color"] == "amber"
    ev = r.evts("handover_check", m)[0]
    assert ev["cause"] == "notice_expired" and ev["evidence"] == "person"
    assert r.cmd("set_clock", "director", policy_time="18:00", clock_scale=20)["ok"]
    r.cam.set_presence("none")
    r.run(20000)
    seen = set(states_seen(r, m))
    assert r.state == "HANDOVER_CHECK"
    assert not seen & {"FREE", "ECO", "OFFERED", "OWNER_READY"}
    assert r.b.lease is not None


def test_T13_loan_expiry_handover_check_then_manual_or_completed_return():
    r = Rig()
    r.to_lent(duration_s=60)
    r.person()
    r.run(2400)
    assert r.state == "HANDOVER_CHECK"
    assert r.evts("handover_check")[-1]["cause"] == "loan_expired"
    assert r.cmd("resolve_handover", "borrower", outcome="owner_takes_over")["reason"] == "not_owner"
    assert r.cmd("resolve_handover", "owner", outcome="nope")["reason"] == "bad_params"
    m = r.mark()
    ack = r.cmd("resolve_handover", "owner", outcome="owner_takes_over")
    assert ack["ok"] is True and r.state == "OWNER_READY" and r.b.lease is None
    ev = r.evts("manual_resolution", m)
    assert ev and ev[0]["outcome"] == "owner_takes_over"
    r2 = Rig()
    r2.to_lent(duration_s=60)
    r2.person()
    r2.run(2400)
    assert r2.state == "HANDOVER_CHECK"
    assert r2.cmd("borrower_left", "borrower", session="s-mira")["ok"]
    r2.cam.set_presence("none")
    r2.run(3600)
    assert r2.state == "OWNER_READY" and r2.b.lease is None
    # borrower_extends (v1.0.2): + max_loan_s, capped at the booking end; same lease id
    r3 = Rig()
    r3.to_lent(duration_s=60)
    r3.person()
    r3.run(2400)
    assert r3.state == "HANDOVER_CHECK"
    r3.pot(10)                                        # the pot is not used for extensions
    now = r3.b.clock.policy_s()
    ack = r3.cmd("resolve_handover", "director", outcome="borrower_extends")
    assert ack["ok"] is True and ack["lease_id"] == "L1" and r3.state == "LENT"
    assert r3.b.lease.until_s == pytest.approx(now + 1800)
    # ... capped at the booking end
    r4 = Rig()
    r4.to_lent(duration_s=60)
    r4.person()
    r4.run(2400)
    assert r4.state == "HANDOVER_CHECK"
    assert r4.cmd("set_clock", "director", policy_time="14:50", clock_scale=20)["ok"]
    assert r4.cmd("resolve_handover", "owner", outcome="borrower_extends")["ok"]
    assert r4.b.lease.until_s == 15 * 3600            # 14:50 + 30 min would cross 15:00


def test_T13b_hold_with_presence_none_and_clock_past_every_deadline_in_the_booking():
    r = Rig()
    r.to_offered()
    r.btn1()
    assert r.b.presence() == "none"
    m = r.mark()
    assert r.cmd("set_clock", "director", policy_time="14:40", clock_scale=20)["ok"]
    r.run(30000)                                      # grace, vacancy, early-leave, eco: all past
    seen = set(states_seen(r, m))
    assert not seen & {"OFFERED", "FREE", "ECO"}
    assert r.state == "BOOKED_HELD" and r.b.local_hold is True and r.snap()["color"] == "red"


def test_T13b_hold_blocks_return_completion_until_the_holder_checks_out():
    r = Rig()
    r.to_lent(duration_s=60)
    assert r.cmd("still_here", "borrower")["ok"]
    assert r.cmd("borrower_left", "borrower", session="s-mira")["ok"]
    r.run(6000)                                       # lease over, fresh absence, but held
    assert r.state == "HANDOVER_CHECK" and r.b.local_hold is True
    assert r.evts("handover_check")[-1]["evidence"] == "hold"
    assert r.cmd("checkout", "borrower", session="s-mira")["ok"]
    r.run(100)
    assert r.state == "OWNER_READY" and r.b.local_hold is False


# ============================================================================ T14 busy
def test_T14_sync_policy_busy_in_loan_check_and_owner_ready_states():
    r = Rig()
    r.to_lent()
    booking = r.b.booking
    ack = r.sync(start="16:00", end="17:00")
    assert ack["ok"] is False and ack["reason"] == "busy"
    assert r.b.booking == booking and r.state == "LENT"
    r.person()
    assert r.cmd("owner_arrived", "owner")["ok"]
    assert r.sync()["reason"] == "busy"                       # RETURN_NOTICE
    r2 = Rig()
    r2.to_desk_check()
    assert r2.sync()["reason"] == "busy"                      # DESK_CHECK
    assert r2.cmd("resolve_desk", "owner")["ok"]
    assert r2.state == "OWNER_READY"
    assert r2.sync()["reason"] == "busy"                      # v1.0.2: OWNER_READY
    r3 = Rig()
    r3.to_lent(duration_s=60)
    r3.person()
    r3.run(2400)
    assert r3.state == "HANDOVER_CHECK"
    assert r3.sync()["reason"] == "busy"                      # HANDOVER_CHECK
    r4 = Rig()
    r4.to_offered()
    assert r4.sync()["ok"] is True                            # refresh outside those states
    assert r4.state == "OFFERED"


# ============================================================================ T15 audio
def test_T15_audio_while_seq_frame_id_and_countdown_advance():
    r = Rig()
    r.to_lent()
    rev = r.b.rev
    m = r.mark()
    ack = r.cmd("say", "director", clip="check_desk_window", expect_rev=None)
    assert ack["ok"] is True and ack["rev"] == rev
    assert r.clips(m) == ["check_desk_window"]
    r.btn2()                                                  # spoken status, non-mutating
    assert r.clips(m)[-1] == "status_lent"
    r.run(3100)
    sts = r.states(m)
    assert len(sts) >= 3
    seqs = [s["seq"] for s in sts]
    fids = [s["frame_id"] for s in sts]
    rem = [s["lease"]["remaining_s"] for s in sts]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    assert fids[-1] > fids[0] and rem[-1] < rem[0]
    assert r.b.rev == rev and r.state == "LENT"


# ============================================================================ T16 reset
def test_T16_reset_while_request_queued_cannot_succeed_after_rebind():
    r = Rig()
    r.to_offered()
    old_boot = r.boot
    queued = r.build("borrow", "borrower", session="s-mira")
    r.reset()
    assert r.b.boot == "unbound" and r.state == "CHECKING"
    ack = r.ack_of(r.send(dict(queued)), queued["id"])
    assert ack["ok"] is False and ack["reason"] == "unbound"
    r.bind()
    assert r.boot != old_boot
    ack = r.ack_of(r.send(dict(queued)), queued["id"])
    assert ack["ok"] is False and ack["reason"] == "wrong_boot"
    assert r.state == "CHECKING" and r.b.lease is None


# ============================================================================ T17-T20 Sound Key
def _yellow_room(r: Rig) -> None:
    """Hero booking in its grace period, empty room, not claimed -> BOOKED_HELD yellow."""
    r.bind()
    r.cam.desk_clear()
    r.empty_room()
    assert r.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]
    assert r.sync(policy_time="14:05")["ok"]
    r.run(200)
    assert r.state == "BOOKED_HELD" and r.snap()["color"] == "yellow"


def test_T17_valid_inject_key_in_yellow_red_claimed():
    r = Rig()
    _yellow_room(r)
    m = r.mark()
    ack = r.cmd("inject_key", "director", code32=f"0x{r.chime():08x}")
    assert ack["ok"] is True
    ok = r.evts("key_ok", m)
    assert len(ok) == 1 and ok[0]["source"] == "injected_observation" and ok[0]["booking"] == 7
    assert r.evts("claimed", m)[0] == {**r.evts("claimed", m)[0], "booking": 7, "by": "sound_key"}
    snap = r.snap()
    assert r.state == "BOOKED_HELD" and snap["color"] == "red" and snap["claimed"] is True
    assert snap["key"]["last"] == "ok"
    assert r.clips(m) == ["key_welcome"]
    # an OFFERED (purple) room is "yellow" for the Sound Key too: claimed -> red, offer closed
    r2 = Rig()
    r2.to_offered()
    m = r2.mark()
    r2.key(r2.chime())
    assert r2.state == "BOOKED_HELD" and r2.snap()["color"] == "red" and r2.evts("offer_closed", m)
    assert r2.cmd("borrow", "borrower", session="s-x")["reason"] == "not_offered"


def test_T18_valid_key_with_a_person_present_return_notice_full_notice_key_handback():
    r = Rig()
    r.to_lent()                                       # lent to Mira, she is inside
    r.person()
    m = r.mark()
    r.key(r.chime())
    assert r.state == "RETURN_NOTICE"
    st = r.states(m)[-1]
    assert st["notice_remaining_s"] == 300 and st["claimed"] is True
    assert r.clips(m) == ["key_handback"]
    assert r.evts("return_notice", m)[0]["by"] == "sound_key"
    # occupants without a loan: someone was inside before the booking started (R1)
    r2 = Rig()
    r2.bind()
    r2.person()
    assert r2.sync(policy_time="13:59")["ok"]
    assert r2.state == "IN_USE"
    r2.run(3100)                                      # 14:00:02
    assert r2.state == "BOOKED_HELD" and r2.snap()["color"] == "red" and r2.b.claimed_by is None
    m = r2.mark()
    r2.key(r2.chime())
    assert r2.state == "RETURN_NOTICE" and r2.b.lease is None
    assert r2.snap()["notice_remaining_s"] == 300 and r2.clips(m) == ["key_handback"]
    assert r2.evts("return_notice", m)[0]["notice_for"] == "occupants"
    # a walk-in during grace makes a weak (presence) claim and the frame says claimed:true, so the
    # booker's key is "already claimed -> key_welcome, no change" (§11.3): the booker who walked in
    # first and then checks in is never told to leave their own room [I5]; the claim is upgraded
    r3 = Rig()
    _yellow_room(r3)
    r3.person()
    assert r3.b.claimed_by == "presence" and r3.snap()["color"] == "red" and r3.snap()["claimed"] is True
    m = r3.mark()
    r3.key(r3.chime())
    assert r3.state == "BOOKED_HELD" and r3.b.claimed_by == "sound_key" and r3.b.lease is None
    assert r3.clips(m) == ["key_welcome"] and not r3.evts("return_notice", m)
    assert r3.evts("claimed", m)[0]["by"] == "sound_key"
    r3.run(20_000)                                    # 400 policy s (x20) > notice_s: never amber
    assert r3.state == "BOOKED_HELD" and r3.snap()["color"] == "red" and not r3.evts("handover_check", m)
    # the same for the phone tap (owner_arrived, the no-presence-proof fallback) [I7]
    r4 = Rig()
    _yellow_room(r4)
    r4.person()
    assert r4.b.claimed_by == "presence"
    m = r4.mark()
    assert r4.cmd("owner_arrived", "owner")["ok"]
    assert r4.state == "BOOKED_HELD" and r4.b.claimed_by == "owner_tap" and r4.clips(m) == ["key_welcome"]


def test_T19_replayed_code_key_bad_replay():
    r = Rig()
    _yellow_room(r)
    code = r.chime()
    r.key(code)
    assert r.b.key_last == "ok"
    m = r.mark()
    r.key(code)                                       # the recorded chime played again
    bad = r.evts("key_bad", m)
    assert len(bad) == 1 and bad[0]["reason"] == "replay"
    assert r.clips(m) == ["key_rejected"] and r.snap()["key"]["last"] == "replay"
    assert r.state == "BOOKED_HELD"                   # no state change


def test_T20_code_from_two_windows_ago_expired():
    r = Rig()
    _yellow_room(r)
    m = r.mark()
    r.key(r.chime(windows=-2))
    assert r.evts("key_bad", m)[0]["reason"] == "expired"
    r.key(r.chime(windows=-3))
    assert r.evts("key_bad", m)[1]["reason"] == "expired"
    r.key(r.chime(windows=-4))
    assert r.evts("key_bad", m)[2]["reason"] == "invalid"     # older than w-3: no match at all
    assert r.b.claimed_by is None and r.snap()["color"] == "yellow"
    r.key(r.chime(windows=-1))                                # w-1 .. w+1 are accepted
    assert r.b.key_last == "ok" and r.b.claimed_by == "sound_key"


# ============================================================================ T21 / T22 email flows
def test_T21_no_show_suspected_once_then_release_green():
    r = Rig()
    r.bind()
    r.cam.desk_clear()
    r.empty_room()
    assert r.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]
    m = r.mark()
    assert r.sync(policy_time="13:58")["ok"]
    assert r.state == "FREE" and r.snap()["color"] == "yellow"          # starts within soon_s
    r.run(6200)                                                        # -> 14:00:04
    assert r.state == "BOOKED_HELD" and r.snap()["color"] == "yellow"
    ns = r.evts("no_show_suspected", m)
    assert len(ns) == 1 and ns[0]["booking"] == 7
    r.run(10000)
    assert len(r.evts("no_show_suspected", m)) == 1                     # once per booking
    m2 = r.mark()
    ack = r.cmd("release", "owner")                                    # magic link "Cancel booking"
    assert ack["ok"] is True
    assert r.state == "FREE" and r.snap()["color"] == "green" and r.snap()["booking"] is None
    assert r.evts("free", m2)


def test_T22_claimed_empty_early_leave_desk_check_first_then_evt_then_release_green():
    r = Rig()
    r.to_claimed()                                    # 14:05, key_ok in an empty room
    r.person()                                        # Leon works ...
    m = r.mark()
    r.cam.set_presence("none")                        # ... and leaves at ~14:05
    r.run(3600)                                       # last-out -> desk check (clear)
    assert r.state == "BOOKED_HELD" and r.snap()["desk"]["status"] == "clear"
    assert not r.evts("early_leave_suspected", m)
    r.run_until(lambda: bool(r.evts("early_leave_suspected", m)), 40000)
    ev = r.evts("early_leave_suspected", m)[0]
    assert ev["booking"] == 7 and ev["desk"] == "clear"
    assert r.state == "BOOKED_HELD" and r.snap()["color"] == "red"   # still the booker's (R13)
    ack = r.cmd("release", "owner")                   # email [Release]
    assert ack["ok"] is True and r.state == "FREE" and r.snap()["color"] == "green"


def test_T22_early_leave_with_a_changed_desk_runs_desk_check_before_the_evt():
    r = Rig()
    r.to_claimed()                                    # nobody was ever seen: no last-out
    r.cam.desk_change("window")
    m = r.mark()
    r.run_until(lambda: r.state == "DESK_CHECK", 40000)
    assert not r.evts("early_leave_suspected", m)     # the desk check comes first
    assert "check_desk_window" in r.clips(m)
    assert r.cmd("resolve_desk", "staff")["ok"]
    assert r.state == "BOOKED_HELD"
    ev = r.evts("early_leave_suspected", m)
    assert len(ev) == 1 and ev[0]["desk"] == "resolved"
    types = [e["type"] for e in r.evts(since=m)]
    assert types.index("desk_changed") < types.index("desk_resolved") < types.index("early_leave_suspected")


# ============================================================================ T23 colours
def test_T23_colour_derivation():
    r = Rig()
    assert r.snap()["color"] == "grey"                                 # CHECKING
    r.bind()
    r.cam.desk_clear()
    r.empty_room()
    assert r.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]
    assert r.sync(booking=None)["ok"]
    assert r.state == "FREE" and r.snap()["color"] == "green"          # FREE, nothing soon
    assert r.sync(policy_time="13:50")["ok"]                           # booking 14:00 in 10 min
    assert r.state == "FREE" and r.snap()["color"] == "yellow"
    assert r.sync(policy_time="13:40")["ok"]                           # 20 min > soon_s 900
    assert r.snap()["color"] == "green"
    assert r.sync(policy_time="14:30", booking=None,
                  next_booking={"id": 9, "start": "14:40", "end": "15:00"})["ok"]
    assert r.snap()["color"] == "yellow"                               # next_booking soon
    assert r.sync(policy_time="14:05")["ok"]
    assert r.state == "BOOKED_HELD" and r.snap()["color"] == "yellow"  # unclaimed, no person
    r.person()
    assert r.state == "BOOKED_HELD" and r.snap()["color"] == "red"     # a person present
    r2 = Rig()
    r2.to_offered()
    assert r2.snap()["color"] == "purple"                              # OFFERED
    r2.cmd("borrow", "borrower", session="s-m")
    assert r2.snap()["color"] == "red"                                 # LENT
    r2.person()
    r2.cmd("owner_arrived", "owner")
    assert r2.state == "RETURN_NOTICE" and r2.snap()["color"] == "red"
    r2.run(15200)
    assert r2.state == "HANDOVER_CHECK" and r2.snap()["color"] == "amber"
    r3 = Rig()
    r3.to_desk_check()
    assert r3.snap()["color"] == "coral"                               # desk alert overlay
    r4 = Rig()
    r4.bind()
    r4.person()
    assert r4.sync(booking=None)["ok"]
    assert r4.state == "IN_USE" and r4.snap()["color"] == "red"
    r5 = Rig()
    r5.to_claimed()
    assert r5.snap()["color"] == "red"                                 # claimed, nobody seen


# ============================================================================ T24 restore
def test_T24_reset_and_restore_within_60_s_same_lease_and_claimed_after_60_s_busy():
    r = Rig()
    r.to_lent()
    lease = r.snap()["lease"]
    r.reset()                                          # power cut: RAM gone
    r.bind()
    r.run(1000)
    m = r.mark()
    ack = r.sync(restore={"claimed": False, "lease": {"id": lease["id"], "session": lease["session"],
                                                        "until": lease["until"]},
                          "local_hold": False, "notice_until": None, "last_key_window": None})
    assert ack["ok"] is True
    assert r.state == "LENT" and r.snap()["lease"]["id"] == "L1" and r.snap()["lease"]["session"] == "s-mira"
    ev = r.evts("restored", m)
    assert ev and ev[0]["lease_id"] == "L1"
    assert r.cmd("borrow", "borrower", session="s-x")["reason"] == "already_lent"
    # claimed + hold + last key window
    r2 = Rig()
    r2.to_claimed()
    w = codec.window_index(r2.epoch())
    code = r2.chime()
    r2.reset()
    r2.bind()
    ack = r2.sync(policy_time="14:06", restore={"claimed": True, "claimed_by": "sound_key", "lease": None,
                                                  "local_hold": True, "notice_until": None, "last_key_window": w})
    assert ack["ok"] is True
    r2.run(200)
    snap = r2.snap()
    assert snap["claimed"] is True and snap["local_hold"] is True and snap["color"] == "red"
    m = r2.mark()
    r2.key(code)                                       # the code used before the reset
    assert r2.evts("key_bad", m)[0]["reason"] == "replay"
    # after 60 real s -> busy; outside CHECKING -> busy
    r3 = Rig()
    r3.bind()
    r3.run(61000)
    ack = r3.sync(restore={"claimed": True, "lease": None, "local_hold": False,
                           "notice_until": None, "last_key_window": None})
    assert ack["ok"] is False and ack["reason"] == "busy" and r3.state == "CHECKING"
    r4 = Rig()
    r4.bind()
    r4.empty_room()
    assert r4.sync()["ok"]
    assert r4.state != "CHECKING"
    assert r4.sync(restore={"claimed": True})["reason"] == "busy"


_BASE_RESTORE = {"claimed": False, "lease": None, "local_hold": False, "notice_until": None, "last_key_window": None}


def _power_cycle(r: Rig) -> None:
    r.reset()
    r.bind()
    r.run(1000)


def test_T24b_restore_keeps_the_hold_owner_the_on_way_grace_the_claim_kind_and_seconds():
    """§12.4 restore scope (v1.2 review): hold_session, on_way_used, claimed_by and a policy_time /
    notice_until to the second, so R5 holds across a reset [I29]."""
    # (a) a BTN1 hold pressed during the loan belongs to that loan's session (hold_session)
    r = Rig()
    r.to_lent()
    r.btn1()
    assert r.b.local_hold is True and r.b.hold_session == "s-mira"
    lease = r.snap()["lease"]
    with_lease = {**_BASE_RESTORE, "local_hold": True,
                  "lease": {"id": lease["id"], "session": lease["session"], "until": lease["until"]}}
    _power_cycle(r)
    assert r.sync(restore=dict(with_lease))["ok"]                    # without hold_session: unleased hold
    assert r.b.hold_session is None
    assert r.cmd("checkout", "borrower", session="s-mira")["reason"] == "not_holder"
    _power_cycle(r)
    assert r.sync(restore={**with_lease, "hold_session": "s-mira"})["ok"]
    assert r.b.local_hold is True and r.b.hold_session == "s-mira"
    ack = r.cmd("checkout", "borrower", session="s-mira")           # the borrower's own hold again
    assert ack["ok"] and r.b.local_hold is False
    # (b) "+10 min" from on-my-way survives a reset: grace end = start + 600 + 600
    r2 = Rig()
    _yellow_room(r2)
    assert r2.cmd("owner_on_way", "owner")["ok"] and r2.b.grace_end_s() == 14 * 3600 + 1200
    _power_cycle(r2)
    assert r2.sync(policy_time="14:06", restore=dict(_BASE_RESTORE))["ok"]
    assert r2.b.grace_end_s() == 14 * 3600 + 600                     # without the field it is lost
    _power_cycle(r2)
    assert r2.sync(policy_time="14:06", restore={**_BASE_RESTORE, "on_way_used": True})["ok"]
    assert r2.b.grace_end_s() == 14 * 3600 + 1200
    assert r2.cmd("owner_on_way", "owner")["reason"] == "busy"       # still only once (R2)
    _power_cycle(r2)
    assert r2.sync(restore={**_BASE_RESTORE, "on_way_used": 1})["reason"] == "bad_params"
    # (c) the claim kind: a restored weak presence claim stays weak (the key upgrades it)
    r3 = Rig()
    _yellow_room(r3)
    r3.person()
    assert r3.b.claimed_by == "presence"
    _power_cycle(r3)
    assert r3.sync(policy_time="14:06", restore={**_BASE_RESTORE, "claimed": True, "claimed_by": "presence"})["ok"]
    assert r3.b.claimed_by == "presence" and r3.snap()["claimed"] is True
    m = r3.mark()
    r3.key(r3.chime())
    assert r3.clips(m) == ["key_welcome"] and r3.state == "BOOKED_HELD" and r3.b.claimed_by == "sound_key"
    # (d) R5 across a reset: policy_time and notice_until to the second give exactly the logged notice
    r4 = Rig()
    r4.to_lent()
    lease = r4.snap()["lease"]
    _power_cycle(r4)
    ack = r4.sync(policy_time="14:20:50", restore={
        **_BASE_RESTORE, "claimed": True, "notice_until": "14:25:50",
        "lease": {"id": lease["id"], "session": lease["session"], "until": lease["until"]}})
    assert ack["ok"] and r4.state == "RETURN_NOTICE"
    assert 295 <= r4.snap()["notice_remaining_s"] <= 300, r4.snap()   # never longer than notice_s


# ============================================================================ T25 host decoder
def _impair(x, rng: random.Random, speed: float, snr_db: float = 10.0):
    """Channel model: +-speed (linear resample), a one-pole low-pass at -6 dB @ 3.4 kHz,
    AGC-like level steps every 0.4 s, white noise at the given SNR."""
    n_out = int(len(x) / speed)
    y = []
    for i in range(n_out):
        t = i * speed
        j = int(t)
        f = t - j
        a = x[j] if j < len(x) else 0.0
        b = x[j + 1] if j + 1 < len(x) else 0.0
        y.append(a + (b - a) * f)
    fc = 3400.0 / math.sqrt(3.0)                       # |H(3.4 kHz)| = 0.5 = -6 dB
    alpha = 1.0 - math.exp(-2.0 * math.pi * fc / 16000.0)
    s = 0.0
    for i in range(len(y)):
        s += alpha * (y[i] - s)
        y[i] = s
    gains = [1.0, 0.5, 1.4, 0.7, 1.0, 0.35, 1.2]
    seg = 6400
    for i in range(len(y)):
        y[i] *= gains[(i // seg) % len(gains)]
    p_sig = sum(v * v for v in y) / max(1, len(y))
    sigma = math.sqrt(p_sig / (10 ** (snr_db / 10.0)))
    lead = [rng.gauss(0.0, sigma) for _ in range(4000)]
    return lead + [v + rng.gauss(0.0, sigma) for v in y] + [rng.gauss(0.0, sigma) for _ in range(4000)]


@pytest.mark.slow
def test_T25_decoder_19_of_20_synthetic_chimes_with_noise_speed_bandlimit_agc_through_the_board():
    rng = random.Random(25)
    r = Rig()
    _yellow_room(r)
    decoded_ok = 0
    for i in range(20):
        payload = codec.make_payload(TEST_KEY, ROOM, 7, r.epoch() + rng.uniform(-25, 25))
        x, sr = codec.read_wav(codec.render_wav(payload))
        speed = 1.0 + rng.choice((-0.02, -0.01, 0.0, 0.01, 0.02))
        out = codec.decode_pcm(_impair(x, rng, speed), 16000)
        if payload in out:
            decoded_ok += 1
    assert decoded_ok >= 19, decoded_ok
    # and one decoded chime through the board's verify path
    payload = r.chime()
    x, _ = codec.read_wav(codec.render_wav(payload))
    got = codec.decode_pcm(_impair(x, rng, 1.02), 16000)
    assert payload in got
    r.key(got[0])
    assert r.b.key_last == "ok" and r.snap()["color"] == "red"
