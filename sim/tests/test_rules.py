"""
CONTRACTS v1.2 section 12 normative rules against sim/policy.py: one test per R1-R14 (12.5),
the buttons + hold rules (12.6), sensing (12.7), the Sound Key limits (12.2), the event
precedence (12.5), the v1.0.2 fixes, and frame shape/size.
"""
from __future__ import annotations

import json
import secrets

import pytest

from soundkey.py import codec
from sim.policy import (BoardPolicy, ManualClock, Observation, STATE_KEYS, encode, sort_by_id)
from sim.tests.rig import ROOM, TEST_KEY, Rig


def states_seen(r: Rig, since: int = 0):
    return [s["state"] for s in r.states(since)]


def _room(r: Rig, baseline: bool = True) -> None:
    r.bind()
    r.cam.desk_clear()
    r.empty_room()
    if baseline:
        assert r.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]


# ============================================================================ R1-R14 (12.5)
def test_R1_booking_start_free_to_booked_held_yellow_or_red_with_occupant():
    r = Rig()
    _room(r)
    assert r.sync(policy_time="13:59")["ok"]
    assert r.state == "FREE" and r.snap()["color"] == "yellow"        # starts within soon_s
    r.run(3100)
    assert r.state == "BOOKED_HELD" and r.snap()["color"] == "yellow" and r.b.claimed_by is None
    r2 = Rig()
    r2.bind()
    r2.person()
    assert r2.sync(policy_time="13:59")["ok"]
    assert r2.state == "IN_USE"
    r2.run(3100)
    assert r2.state == "BOOKED_HELD" and r2.snap()["color"] == "red"  # "occupied, booker not yet checked in"
    assert r2.snap()["claimed"] is False
    assert not r2.evts("no_show_suspected")


def test_R2_grace_and_owner_on_way_once_no_lending_during_grace():
    r = Rig()
    _room(r)
    assert r.sync(policy_time="14:05")["ok"]
    m = r.mark()
    ack = r.cmd("owner_on_way", "owner")                  # email "I'm on my way +10 min"
    assert ack["ok"] is True
    assert r.evts("grace_extended", m)[0]["until"] == "14:20"
    assert r.b.grace_end_s() == 14 * 3600 + 1200          # max grace 1200 s
    assert r.cmd("owner_on_way", "owner")["reason"] == "busy"     # only once
    assert r.cmd("owner_on_way", "borrower")["reason"] == "not_owner"
    assert r.cmd("set_clock", "director", policy_time="14:15", clock_scale=20)["ok"]
    r.run(4000)
    assert r.state == "BOOKED_HELD"                       # still in the extended grace
    assert r.cmd("borrow", "borrower", session="s-x")["reason"] == "not_offered"
    r.run_until(lambda: r.state == "OFFERED", 30000)
    assert r.b.clock.policy_s() >= 14 * 3600 + 1200 + 120


def test_R3_offer_after_vacancy_s_never_when_claimed():
    r = Rig()
    _room(r)
    assert r.sync(policy_time="14:10", vacancy_s=300)["ok"]
    r.run(10000)                                          # 200 policy s < 300
    assert r.state == "BOOKED_HELD"
    r.run_until(lambda: r.state == "OFFERED", 8000)
    r2 = Rig()
    r2.to_claimed(policy_time="14:09")
    r2.run(20000)                                         # past grace + vacancy, empty
    assert r2.state == "BOOKED_HELD" and "OFFERED" not in states_seen(r2)


def test_R4_loan_never_crosses_the_booking_end_and_duration_at_most_max_loan():
    r = Rig()
    r.to_offered()
    assert r.cmd("borrow", "borrower", session="s-x", duration_s=1801)["reason"] == "bad_params"
    assert r.cmd("set_clock", "director", policy_time="14:50", clock_scale=20)["ok"]
    assert r.state == "OFFERED"
    ack = r.cmd("borrow", "borrower", session="s-mira", duration_s=1800)
    assert ack["ok"] and r.snap()["lease"]["until"] == "15:00"
    assert r.snap()["lease"]["remaining_s"] == 600


def test_R5_owner_arrival_notice_is_min_notice_s_and_loan_remaining():
    r = Rig()
    r.to_lent(duration_s=120)
    r.person()
    until = r.b.lease.until_s
    m = r.mark()
    assert r.cmd("owner_arrived", "owner")["ok"]
    left = until - r.b.clock.policy_s()
    assert 100 <= left < 120
    assert r.snap()["notice_remaining_s"] == pytest.approx(left, abs=1)    # not 300
    assert r.b.lease.until_s == until                     # never longer
    r2 = Rig()
    r2.to_lent()                                          # 20-min loan
    r2.person()
    r2.key(r2.chime())
    assert r2.snap()["notice_remaining_s"] == 300
    assert r2.b.lease.until_s == pytest.approx(r2.b.notice_until_s)   # the loan was shortened


def test_R6_notice_end_fresh_absence_completes_person_or_unknown_handover_check():
    # fresh absence at the end, without borrower_left -> desk check -> OWNER_READY
    r = Rig()
    r.to_lent()
    r.person()
    assert r.cmd("owner_arrived", "owner")["ok"]
    r.cam.set_presence("none")
    r.run(8000)
    assert r.state == "RETURN_NOTICE"                     # the full notice still runs
    r.run(8000)
    assert r.state == "OWNER_READY" and r.b.lease is None and "HANDOVER_CHECK" not in states_seen(r)
    # a person at the end -> HANDOVER_CHECK
    r2 = Rig()
    r2.to_lent()
    r2.person()
    assert r2.cmd("owner_arrived", "owner")["ok"]
    r2.run(15200)
    assert r2.state == "HANDOVER_CHECK" and r2.evts("handover_check")[-1]["evidence"] == "person"
    # the loan ends with presence unknown -> HANDOVER_CHECK
    r3 = Rig()
    r3.to_lent(duration_s=120)
    r3.cam.freeze()
    r3.run(7000)
    assert r3.state == "HANDOVER_CHECK"
    ev = r3.evts("handover_check")[-1]
    assert ev["cause"] == "loan_expired" and ev["evidence"] == "unknown"
    # ... and with fresh absence at the loan end the return completes (booking end -> FREE)
    r4 = Rig()
    r4.to_offered()
    assert r4.cmd("set_clock", "director", policy_time="14:58", clock_scale=20)["ok"]
    assert r4.cmd("borrow", "borrower", session="s-mira")["ok"]
    r4.run(7000)
    assert r4.state == "FREE" and r4.b.lease is None


def test_R7_unknown_during_a_hand_back_timers_continue_unknown_at_the_end_handover_check():
    r = Rig()
    r.to_lent()
    r.person()
    assert r.cmd("owner_arrived", "owner")["ok"]
    assert r.cmd("borrower_left", "borrower", session="s-mira")["ok"]
    r.cam.freeze()
    r.run(8000)
    assert r.b.presence() == "unknown" and r.state == "RETURN_NOTICE"     # no early jump
    assert r.snap()["notice_remaining_s"] < 160
    r.run(8000)
    assert r.state == "HANDOVER_CHECK"
    assert r.evts("handover_check")[-1]["evidence"] == "unknown"
    # completion needs fresh absence: unknown -> thaw -> none -> completes during the notice
    r2 = Rig()
    r2.to_lent()
    r2.person()
    assert r2.cmd("owner_arrived", "owner")["ok"]
    assert r2.cmd("borrower_left", "borrower", session="s-mira")["ok"]
    r2.cam.freeze()
    r2.run(5500)
    assert r2.state == "RETURN_NOTICE"
    r2.cam.set_presence("none")
    r2.cam.unfreeze(r2.clock.real_ms())
    r2.run(3600)
    assert r2.state == "OWNER_READY"


def test_R8_claimed_booking_ends_occupied_in_use_or_next_booking_r1_and_its_key_notice():
    r = Rig()
    r.to_claimed()
    r.person()
    assert r.cmd("set_clock", "director", policy_time="14:59", clock_scale=20)["ok"]
    r.run(3200)
    assert r.state == "IN_USE" and r.snap()["color"] == "red" and r.snap()["booking"] is None
    # with a next booking: it starts fresh (R1), its booker's key -> 5-min notice to the occupants
    r2 = Rig()
    r2.to_claimed(next_booking={"id": 8, "start": "15:00", "end": "16:00"})
    r2.person()
    assert r2.cmd("set_clock", "director", policy_time="14:59", clock_scale=20)["ok"]
    m = r2.mark()
    r2.run(3200)
    snap = r2.snap()
    assert r2.state == "BOOKED_HELD" and snap["booking"]["id"] == 8 and snap["claimed"] is False
    assert snap["booking"]["lend_ok"] is False and snap["next_booking"] is None
    assert snap["color"] == "red"
    r2.key(r2.chime(booking_id=7))                        # the old booker's code: wrong tag
    assert r2.b.key_last == "invalid"
    r2.key(r2.chime(booking_id=8))
    assert r2.state == "RETURN_NOTICE" and r2.snap()["notice_remaining_s"] == 300
    assert "key_handback" in r2.clips(m)


def test_R9_a_loan_ends_at_the_booking_boundary_then_r6_and_the_next_booking():
    r = Rig()
    r.to_offered(next_booking={"id": 8, "start": "15:00", "end": "16:00"})
    assert r.cmd("set_clock", "director", policy_time="14:55", clock_scale=20)["ok"]
    ack = r.cmd("borrow", "borrower", session="s-mira", duration_s=1800)
    assert ack["ok"] and r.snap()["lease"]["until"] == "15:00"
    r.person()
    r.run(15000)                                          # past 15:00 with the borrower inside
    assert r.state == "HANDOVER_CHECK" and r.snap()["booking"]["id"] == 8
    assert r.cmd("resolve_handover", "owner", outcome="borrower_extends")["reason"] == "bad_params"


def test_R10_release_green_guard():
    # clean + fresh absence -> FREE green
    r = Rig()
    r.to_offered()
    assert r.cmd("release", "owner")["ok"] and r.state == "FREE" and r.snap()["color"] == "green"
    # a person present -> IN_USE red
    r = Rig()
    r.to_offered()
    r.person()
    assert r.state == "BOOKED_HELD"
    assert r.cmd("release", "owner")["ok"] and r.state == "IN_USE" and r.snap()["color"] == "red"
    # unknown -> CHECKING grey until fresh, then FREE
    r = Rig()
    r.to_offered()
    r.cam.freeze()
    r.run(5400)
    assert r.cmd("release", "owner")["ok"] and r.state == "CHECKING" and r.snap()["color"] == "grey"
    r.cam.unfreeze(r.clock.real_ms())
    r.run(3600)
    assert r.state == "FREE"
    # desk changed -> DESK_CHECK first
    r = Rig()
    r.to_offered()
    r.cam.desk_change("center")
    r.run(600)
    m = r.mark()
    assert r.cmd("release", "owner")["ok"]
    assert r.state == "DESK_CHECK" and "check_desk_center" in r.clips(m)
    assert r.cmd("resolve_desk", "staff")["ok"] and r.state == "FREE"
    # not during a loan; not while held
    r = Rig()
    r.to_lent()
    assert r.cmd("release", "owner")["reason"] == "already_lent"
    r.person()
    assert r.cmd("owner_arrived", "owner")["ok"]
    assert r.cmd("release", "owner")["reason"] == "already_lent"
    r = Rig()
    r.to_offered()
    r.btn1()
    assert r.cmd("release", "owner")["reason"] == "local_hold"
    # OWNER_READY is releasable
    r = Rig()
    r.to_desk_check()
    r.cam.desk_clear()
    r.run(600)                                            # clear diff -> auto-resolve
    assert r.state == "OWNER_READY"
    assert r.cmd("release", "owner")["ok"] and r.state == "FREE"


def test_R10_release_without_desk_baseline():
    """§12.9 item 5: with no desk baseline a release goes green on a fresh absence alone, and the
    frame says no_baseline (nothing may claim the desk was checked; no desk_clear clip)."""
    r = Rig()
    r.bind()
    r.cam.desk_clear()
    r.empty_room()
    assert r.sync(policy_time="14:05")["ok"]
    r.run(500)
    assert r.state == "BOOKED_HELD"
    m = r.mark()
    assert r.cmd("release", "owner")["ok"] and r.state == "FREE" and r.snap()["color"] == "green"
    st = r.states(m)[-1]
    assert st["state"] == "FREE" and st["desk"] == {"zone": "none", "status": "no_baseline"}
    assert "desk_clear" not in r.clips(m)


def test_R11_late_email_responses():
    # owner_on_way after grace, room OFFERED (not borrowed) -> the extension applies
    r = Rig()
    r.to_offered()
    m = r.mark()
    assert r.cmd("owner_on_way", "owner")["ok"]
    assert r.state == "BOOKED_HELD" and r.evts("offer_closed", m)
    # ... if lent -> already_lent, the loan continues
    r = Rig()
    r.to_lent()
    assert r.cmd("owner_on_way", "owner")["reason"] == "already_lent"
    assert r.state == "LENT"
    # release after the booker re-claimed with the Sound Key -> busy ("you're checked in")
    r = Rig()
    _room(r)
    assert r.sync(policy_time="14:01")["ok"]
    r.run(200)
    assert r.evts("no_show_suspected")
    r.key(r.chime())
    assert r.b.claimed_by == "sound_key"
    assert r.cmd("release", "owner")["reason"] == "busy"
    # a SECOND key check-in after a newer early-leave email (claimed_by already sound_key)
    # still re-claims: the release from that email -> busy (gap found by the fixer, Sat 28 Nov)
    r = Rig()
    r.to_claimed()
    r.run_until(lambda: bool(r.evts("early_leave_suspected")), 40000)
    assert r.b.claimed_by == "sound_key"
    r.run(31000)                                          # next Sound Key window: a fresh code
    m = r.mark()
    r.key(r.chime())
    assert r.evts("key_ok", m)
    assert r.cmd("release", "owner")["reason"] == "busy"
    # links after the booking end -> busy
    r = Rig()
    _room(r)
    assert r.sync(policy_time="15:05")["ok"]
    assert r.cmd("owner_on_way", "owner")["reason"] == "busy"
    assert r.cmd("release", "owner")["reason"] == "busy"


def test_R12_at_most_one_no_show_and_one_early_leave_evt_per_booking():
    r = Rig()
    _room(r)
    assert r.sync(policy_time="14:01")["ok"]
    r.run(1000)
    r.person()                                            # someone in ... (weak claim during grace)
    r.cam.set_presence("none")
    r.run(4000)                                           # ... and out again
    assert len(r.evts("no_show_suspected")) == 1
    r2 = Rig()
    r2.to_claimed()
    r2.run_until(lambda: bool(r2.evts("early_leave_suspected")), 40000)
    r2.person()                                           # "Keep": Leon comes back ...
    r2.cam.set_presence("none")                           # ... and leaves again
    r2.run(40000)                                         # > early_leave_s again
    assert len(r2.evts("early_leave_suspected")) == 1


def test_R13_early_leave_no_answer_by_the_booking_end_nothing_no_auto_release():
    r = Rig()
    r.to_claimed()
    r.run_until(lambda: bool(r.evts("early_leave_suspected")), 40000)
    m = r.mark()
    assert r.cmd("set_clock", "director", policy_time="14:58", clock_scale=20)["ok"]
    r.run(2000)
    assert r.state == "BOOKED_HELD" and "OFFERED" not in states_seen(r, m)    # never lent/freed
    r.run(4500)                                           # past 15:00: the booking simply ends
    assert r.state == "FREE"


def test_R14_sync_stale_after_5_real_min_no_new_offers_or_loans_state_kept():
    r = Rig()
    r.to_offered(clock_scale=1, vacancy_s=0)
    assert r.state == "OFFERED" and r.snap()["sync_stale"] is False
    r.run(299_000, step_ms=500)
    assert r.state == "OFFERED"
    m = r.mark()
    r.run(2000, step_ms=500)                              # > 5 real min without a sync
    snap = r.snap()
    assert snap["sync_stale"] is True and r.state == "BOOKED_HELD" and r.evts("offer_closed", m)
    assert snap["color"] == "yellow" and snap["booking"]["id"] == 7          # colours still shown
    assert r.cmd("borrow", "borrower", session="s-x")["reason"] == "not_offered"
    assert r.time_sync()["ok"]                            # the backend is back
    r.run(500)
    assert r.snap()["sync_stale"] is False and r.state == "OFFERED"
    # an existing loan is kept while stale
    r2 = Rig()
    r2.to_lent(duration_s=1800) if False else None
    r2 = Rig()
    r2.to_offered(clock_scale=1, vacancy_s=0)
    assert r2.cmd("borrow", "borrower", session="s-mira")["ok"]
    r2.run(301_000, step_ms=500)
    assert r2.snap()["sync_stale"] is True and r2.state == "LENT"


# ============================================================================ buttons + holds (12.6)
def test_BTN1_is_still_here_everywhere_and_never_resolves_desk_check():
    r = Rig()
    r.to_desk_check()
    m = r.mark()
    r.btn1()
    assert r.state == "DESK_CHECK" and r.b.local_hold is True and not r.evts("desk_resolved", m)
    r.cam.desk_clear()
    r.run(3000)
    assert r.state == "DESK_CHECK"                        # the hold blocks the auto-resolve


def test_BTN2_desk_checked_in_desk_check_else_spoken_status():
    r = Rig()
    r.to_desk_check()
    m = r.mark()
    r.btn2()
    assert r.state == "OWNER_READY"
    ev = r.evts("desk_resolved", m)
    assert ev and ev[0]["by"] == "manual" and "chime" in r.clips(m)
    assert "desk_clear" not in r.clips(m)                 # never "no change detected" for a manual ack
    rev = r.b.rev
    m = r.mark()
    r.btn2()
    assert r.clips(m) == ["owner_ready"] and r.b.rev == rev and r.state == "OWNER_READY"
    r2 = Rig()
    r2.to_offered()
    m = r2.mark()
    r2.btn2()
    assert r2.clips(m) == ["status_in_use"] and r2.state == "OFFERED"


def test_hold_cleared_at_the_end_of_its_booking_period():
    r = Rig()
    r.to_offered()
    r.btn1()
    assert r.cmd("set_clock", "director", policy_time="14:59", clock_scale=20)["ok"]
    m = r.mark()
    r.run(3200)
    ev = r.evts("hold_cleared", m)
    assert ev and ev[0]["by"] == "period_end"
    assert r.b.local_hold is False and r.state == "FREE"
    # a hold pressed outside a booking ends when the next booking starts (it starts fresh)
    r2 = Rig()
    _room(r2)
    assert r2.sync(policy_time="13:59")["ok"]
    r2.person()
    r2.btn1()
    assert r2.state == "IN_USE" and r2.b.local_hold is True
    r2.run(3100)
    assert r2.b.local_hold is False and r2.evts("hold_cleared")[0]["by"] == "period_end"
    assert r2.state == "BOOKED_HELD" and r2.snap()["color"] == "red"
    # a hold pressed before the first sync is NOT cleared by that sync
    r3 = Rig()
    r3.bind()
    r3.btn1()
    r3.empty_room()
    assert r3.sync()["ok"]
    r3.run(500)
    assert r3.b.local_hold is True and r3.state == "BOOKED_HELD"


def test_hold_cleared_after_60_real_min_of_fresh_absence_with_no_booking():
    r = Rig(frame_ms=1000)
    r.bind()
    r.empty_room(6000)                                    # 1 fps: >= 5 frames over >= 3 s
    assert r.b.absence_window_complete()
    assert r.sync(booking=None, clock_scale=1)["ok"]
    r.btn1()
    assert r.state == "IN_USE"
    r.run(30 * 60_000, step_ms=1000)
    r.cam.set_presence("person")                          # someone passes: the 60 min restart
    r.run(5000, step_ms=500)
    r.cam.set_presence("none")
    r.run(50 * 60_000, step_ms=1000)
    assert r.b.local_hold is True                         # 50 min since the last person
    m = r.mark()
    r.run(11 * 60_000, step_ms=1000)
    ev = r.evts("hold_cleared", m)
    assert ev and ev[0]["by"] == "absence_60min"
    assert r.b.local_hold is False and r.state == "FREE"


def test_leased_hold_cleared_by_its_borrower_unleased_only_by_staff_director():
    r = Rig()
    r.to_lent()
    r.btn1()
    assert r.b.hold_session == "s-mira"
    assert r.cmd("checkout", "borrower", session="s-mira")["ok"] and r.b.local_hold is False
    r2 = Rig()
    r2.to_offered()
    r2.btn1()
    assert r2.b.hold_session is None
    for role, kw in (("borrower", {"session": "s-x"}), ("owner", {})):
        assert r2.cmd("checkout", role, **kw)["reason"] == "not_holder"
    assert r2.cmd("checkout", "director")["ok"] and r2.b.local_hold is False


# ============================================================================ sensing (12.7)
def test_sensing_p_on_3_of_5_and_p_off_window_with_hysteresis():
    r = Rig()
    r.bind()
    r.cam.set_mask(0.2)                                   # < p_off 0.5
    r.run(3400)
    assert r.b.presence() == "none" and r.b.absence_window_complete()
    r.cam.set_mask(1.0)                                   # between p_off and p_on: hold
    r.run(1000)
    assert r.b.presence() == "none" and not r.b.absence_window_complete()
    r.cam.set_mask(2.0)                                   # >= p_on 1.5
    r.run(250)                                            # 1-2 frames: not yet 3 of 5
    assert r.b.presence() == "none"
    r.run(400)
    assert r.b.presence() == "person"
    r.cam.set_mask(1.0)
    r.run(5000)
    assert r.b.presence() == "person"                     # held in the band
    r.cam.set_mask(0.2)
    r.run(2000)
    assert r.b.presence() == "person"                     # absence needs >= 3 real s
    r.run(1600)
    assert r.b.presence() == "none"


def test_sensing_thresholds_are_parameters():
    r = Rig()
    _room(r)
    assert r.sync(p_on=5.0, p_off=3.0, on_k=2, on_n=4, obs_frames=6, obs_window_s=4)["ok"]
    r.cam.set_mask(2.5)                                   # below the new p_off -> absence
    r.run(4500)
    assert r.b.presence() == "none" and r.b.absence_window_complete()
    r.cam.set_mask(6.0)
    r.run(450)                                            # 2 of 4 suffice now
    assert r.b.presence() == "person"
    assert r.sync(p_on=1.0, p_off=2.0)["reason"] == "bad_params"        # p_off > p_on
    assert r.sync(on_k=5, on_n=4)["reason"] == "bad_params"
    assert r.sync(obs_frames=4)["reason"] == "bad_params"              # the §5 floor of 5
    assert r.sync(obs_window_s=2)["reason"] == "bad_params"
    assert r.sync(sensor_ttl_ms=1000)["reason"] == "bad_params"


def test_global_change_invalidates_the_baseline_generic_line_no_callback_no_claim():
    r = Rig()
    _room(r)
    assert r.sync(booking=None)["ok"]
    r.person()
    assert r.state == "IN_USE"
    r.cam.desk_change("window")
    r.cam.set_global_change(True)                         # the lights go off / camera bumped
    m = r.mark()
    r.run(600)
    assert r.evts("baseline_lost", m) and r.snap()["desk"]["status"] == "no_baseline"
    r.cam.set_global_change(False)
    r.cam.set_presence("none")
    r.run(3600)
    assert r.state == "FREE" and "DESK_CHECK" not in states_seen(r, m)
    assert "take_belongings" in r.clips(m) and not [c for c in r.clips(m) if c.startswith("check_desk")]
    assert r.cmd("capture_baseline", "director", confirmed_clean=True)["ok"]    # the only re-baseline


def test_last_out_in_a_free_room_runs_the_desk_check_before_green():
    r = Rig()
    _room(r)
    assert r.sync(booking=None)["ok"]
    r.person()
    r.cam.desk_change("window")
    r.run(600)
    m = r.mark()
    r.cam.set_presence("none")
    r.run(3600)
    assert r.state == "DESK_CHECK" and "FREE" not in states_seen(r, m)
    r.cam.desk_clear()
    r.run(600)
    assert r.state == "FREE" and r.evts("desk_resolved", m)[0]["by"] == "diff"


# ============================================================================ Sound Key limits (12.2)
def test_key_crc_pad_bit_and_invalid():
    r = Rig()
    r.to_claimed()
    m = r.mark()
    r.key(r.chime(), pad=1)                               # the 33rd bit isn't 0
    r.key(r.chime() ^ 0x1)                                # garbled crc
    r.key(codec.make_payload(b"x" * 32, ROOM, 7, r.epoch()))          # another room key
    reasons = [e["reason"] for e in r.evts("key_bad", m)]
    assert reasons == ["crc", "crc", "invalid"]
    assert r.clips(m) == ["key_rejected"] * 3


def test_key_same_window_twice_replay_and_next_window_ok():
    r = Rig()
    r.to_claimed()                                        # used the window-w code
    m = r.mark()
    r.key(r.chime())
    assert r.evts("key_bad", m)[0]["reason"] == "replay"
    r.run(31000)                                          # the next 30-s window
    r.key(r.chime())
    assert r.b.key_last == "ok"
    assert r.clips(m)[-1] == "key_welcome"                # already claimed: welcome, no change


def test_key_cooldown_after_5_non_ok_in_60_s_then_60_s_wait():
    r = Rig()
    _room(r)
    assert r.sync(policy_time="14:05")["ok"]
    for _ in range(5):
        r.key(0x12345678)                                 # garbage
        r.run(1000)
    m = r.mark()
    r.key(r.chime())                                      # even a valid code is refused now
    assert r.evts("key_bad", m)[0]["reason"] == "cooldown"
    assert r.snap()["key"]["cooldown_s"] > 50 and r.b.claimed_by is None
    r.run(61000)
    assert r.snap()["key"]["cooldown_s"] == 0
    r.key(r.chime())
    assert r.b.key_last == "ok" and r.b.claimed_by == "sound_key"


def test_key_clock_stale_without_time_sync_and_after_5_real_min():
    r = Rig()
    _room(r)
    assert r.sync(policy_time="14:05", epoch=None)["ok"]  # no epoch: no board real time
    m = r.mark()
    r.key(r.chime())
    assert r.evts("key_bad", m)[0]["reason"] == "clock_stale" and r.snap()["key"]["clock_stale"]
    assert r.time_sync()["ok"]
    r.key(r.chime())
    assert r.b.key_last == "ok"
    r2 = Rig()
    _room(r2)
    assert r2.sync(policy_time="14:05", clock_scale=1)["ok"]
    r2.run(301_000, step_ms=1000)                         # > 5 real min without time_sync
    assert r2.snap()["key"]["clock_stale"] is True
    r2.key(r2.chime())
    assert r2.b.key_last == "clock_stale" and r2.b.claimed_by is None


def test_key_ok_in_owner_ready_is_welcome_no_change_and_no_booking_is_invalid():
    r = Rig()
    r.to_desk_check()
    r.cam.desk_clear()
    assert r.cmd("resolve_desk", "owner")["ok"]
    rev_state = r.state
    m = r.mark()
    r.key(r.chime())
    assert r.state == rev_state == "OWNER_READY" and r.clips(m) == ["key_welcome"]
    r2 = Rig()
    _room(r2)
    assert r2.sync(booking=None)["ok"]
    r2.key(r2.chime())
    assert r2.b.key_last == "invalid" and r2.state == "FREE"


def test_inject_key_params_and_demo_only():
    r = Rig()
    r.to_claimed()
    assert r.cmd("inject_key", "director", code32="nope")["reason"] == "bad_params"
    assert r.cmd("inject_key", "owner", code32="0x1")["reason"] == "bad_params"
    clock = ManualClock(0)
    b = BoardPolicy(clock, demo=False, room_key=TEST_KEY)
    b.drain()
    nonce = secrets.token_hex(16)
    b.handle_cmd({"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound", "nonce": nonce, "id": 1})
    for i, action in enumerate(("inject_key", "reset_scenario", "set_clock", "inject_observation"), 2):
        out = b.handle_cmd({"v": 1, "kind": "cmd", "room": ROOM, "boot": nonce, "id": i, "expect_rev": b.rev,
                            "action": action, "role": "director", "code32": "0x1",
                            "policy_time": "14:00", "clock_scale": 20})
        ack = [o for o in out if isinstance(o, dict) and o["kind"] == "ack"][0]
        assert ack["reason"] == "demo_only", action


# ============================================================================ precedence (12.5)
def test_precedence_host_commands_in_id_order_within_one_tick():
    lines = [json.dumps({"id": 9}), "garbage", json.dumps({"id": 3}), json.dumps({"id": 1})]
    assert [json.loads(l)["id"] if l.startswith("{") else l for l in sort_by_id(lines)] == [1, 3, 9, "garbage"]
    r = Rig()
    r.to_offered()
    a = r.build("query_state", "staff")
    b = r.build("borrow", "borrower", session="s-mira")
    outs = r._take(r.b.run_tick(lines=[json.dumps(b), json.dumps(a)]))
    acks = [o["id"] for o in outs if isinstance(o, dict) and o["kind"] == "ack"]
    assert acks == [a["id"], b["id"]]


def test_precedence_button_before_timer_in_the_same_tick():
    """The loan ends in this tick with fresh absence (R6 would complete the return), but BTN1 is
    pressed in the same tick: buttons come before policy timers, so the hold wins -> HANDOVER_CHECK."""
    def setup():
        r = Rig()
        r.to_lent(duration_s=60)
        until = r.b.lease.until_s
        while r.b.clock.policy_s() + 1.0 < until:         # stop just before the loan end
            r.run(50)
        r.clock.advance(100)                              # the loan end is inside this tick
        return r
    r = setup()
    r._take(r.b.run_tick(hw=[("btn1",)]))
    assert r.state == "HANDOVER_CHECK" and r.evts("handover_check")[-1]["evidence"] == "hold"
    r2 = setup()
    r2._take(r2.b.run_tick())
    assert r2.state == "OWNER_READY"                      # without the button: R6 completes


def test_precedence_sound_key_before_host_commands_in_the_same_tick():
    r = Rig()
    r.to_offered()
    borrow = r.build("borrow", "borrower", session="s-mira")
    outs = r._take(r.b.run_tick(keys=[{"payload": r.chime()}], lines=[json.dumps(borrow)]))
    ack = [o for o in outs if isinstance(o, dict) and o["kind"] == "ack"][0]
    # the booker's key came first (claimed, rev+1), so the phone's borrow is refused without effect
    assert ack["ok"] is False and ack["reason"] == "rev_mismatch"
    assert r.b.claimed_by == "sound_key" and r.b.lease is None and r.state == "BOOKED_HELD"


# ============================================================================ v1.0.2 fixes
def test_v102_set_source_mode_native_or_injected_only():
    r = Rig()
    r.bind()
    for src in ("camera_live_optical", "recorded_input_on_board", "bogus"):
        assert r.cmd("set_source_mode", "director", source=src, scene="na")["reason"] == "bad_params"
    assert r.cmd("set_source_mode", "director", source="injected_observation", scene="recorded_scene")["ok"]
    assert r.snap()["source"] == "injected_observation" and r.snap()["presence"] == "unknown"
    assert r.cmd("set_source_mode", "director", source="simulator", scene="na")["ok"]


def test_v102_injected_observation_mode():
    r = Rig()
    r.bind()
    r.cam.freeze()
    assert r.cmd("inject_observation", "director", presence="none", ttl_ms=10000)["reason"] == "bad_params"
    assert r.cmd("set_source_mode", "director", source="injected_observation", scene="recorded_scene")["ok"]
    assert r.cmd("inject_observation", "director", presence="none", ttl_ms=20000)["ok"]
    assert r.sync()["ok"]
    r.run_until(lambda: r.state == "OFFERED", 12000)
    assert r.snap()["source"] == "injected_observation"
    assert r.cmd("inject_observation", "director", presence="unknown", ttl_ms=1000)["ok"]
    assert r.b.presence() == "unknown" and r.state == "BOOKED_HELD"


def test_v102_reset_scenario_only_way_to_restart_while_owner_protected():
    r = Rig()
    r.to_desk_check()
    r.cam.desk_clear()
    assert r.cmd("resolve_desk", "owner")["ok"] and r.state == "OWNER_READY"
    assert r.sync()["reason"] == "busy"
    m = r.mark()
    ack = r.cmd("reset_scenario", "director")
    assert ack["ok"] and r.state == "CHECKING" and r.evts("scenario_reset", m)
    snap = r.snap()
    assert snap["booking"] is None and snap["lease"] is None and snap["local_hold"] is False
    assert snap["claimed"] is False and snap["desk"]["status"] == "clear"
    assert r.cmd("reset_scenario", "owner")["reason"] == "bad_params"
    assert r.sync()["ok"]
    r.run_until(lambda: r.state == "OFFERED", 10000)
    assert r.cmd("borrow", "borrower", session="s-lea")["lease_id"] == "L2"


def test_v102_dial_does_not_change_rev_and_query_state_neither():
    r = Rig()
    r.to_offered()
    rev = r.b.rev
    m = r.mark()
    r.pot(30)
    assert r.evts("dial", m)[0]["dial_min"] == 30 and r.states(m)
    r.btn2()
    r.run(3000)
    r.cmd("query_state", "borrower")
    assert r.b.rev == rev
    r.btn1()
    assert r.b.rev == rev + 1


def test_processing_order_boot_cache_highwater_rev():
    r = Rig()
    r.to_offered()
    f = r.build("still_here", "borrower")
    assert r.ack_of(r.send(f), f["id"])["ok"]
    assert r.ack_of(r.send(dict(f, boot=secrets.token_hex(16))), f["id"])["reason"] == "wrong_boot"
    a2 = r.ack_of(r.send(dict(f, expect_rev=0)), f["id"])
    assert a2["ok"] is True and a2["reason"] == "accepted"
    assert r.cmd("query_state", "director", id=f["id"] + 10)["ok"] is True
    assert r.cmd("query_state", "director", id=f["id"] + 5)["reason"] == "stale_id"
    r.next_id = f["id"] + 11
    g = r.build("checkout", "director", expect_rev=r.b.rev + 1)
    assert r.ack_of(r.send(g), g["id"])["reason"] == "rev_mismatch"
    assert r.ack_of(r.send(dict(g, expect_rev=r.b.rev)), g["id"])["reason"] == "rev_mismatch"
    assert r.b.local_hold is True


def test_id_cache_holds_last_32():
    r = Rig()
    r.bind()
    first = r.cmd("query_state", "director")
    for _ in range(31):
        r.cmd("query_state", "director")
    assert r.ack_of(r.send(r.build("query_state", "director", id=first["id"])), first["id"])["ok"] is True
    r.cmd("query_state", "director")
    late = r.ack_of(r.send(r.build("query_state", "director", id=first["id"])), first["id"])
    assert late["ok"] is False and late["reason"] == "stale_id"


def test_role_and_param_checks():
    r = Rig()
    r.to_offered()
    assert r.cmd("borrow", "owner", session="s-x")["reason"] == "not_borrower"
    assert r.cmd("borrow", "borrower")["reason"] == "bad_params"
    assert r.cmd("borrow", "borrower", session="s-x", duration_s=99999)["reason"] == "bad_params"
    assert r.cmd("sync_policy", "owner")["reason"] == "bad_params"
    assert r.cmd("still_here", "king")["reason"] == "bad_params"
    assert r.cmd("teleport", "director")["reason"] == "bad_params"
    assert r.sync(booking={"start": "14:00", "end": "15:00", "lend_ok": True})["reason"] == "bad_params"  # id
    assert r.sync(clock_scale=101)["reason"] == "bad_params"
    assert r.sync(restore={"claimed": "yes"})["reason"] == "bad_params"
    assert r.cmd("time_sync", "director", expect_rev=None, epoch_s="now")["reason"] == "bad_params"
    assert r.cmd("release", "borrower")["reason"] == "not_owner"
    assert r.cmd("capture_baseline", "staff", confirmed_clean=True)["ok"] is True       # §12.7
    assert r.state == "OFFERED"


def test_capture_baseline_needs_absence_window_and_human_confirmation():
    r = Rig()
    r.bind()
    r.cam.set_presence("person")
    r.run(3600)
    assert r.cmd("capture_baseline", "director", confirmed_clean=True)["reason"] == "not_fresh"
    r.cam.set_presence("none")
    r.run(3600)
    assert r.cmd("capture_baseline", "director")["reason"] == "bad_params"
    assert r.cmd("capture_baseline", "owner", confirmed_clean=True)["reason"] == "bad_params"
    r.btn1()
    assert r.cmd("capture_baseline", "director", confirmed_clean=True)["reason"] == "local_hold"
    r.cmd("checkout", "director")
    assert r.cmd("capture_baseline", "director", confirmed_clean=True)["ok"] is True
    assert r.snap()["desk"] == {"zone": "none", "status": "clear"}


def test_real_time_sensor_window_is_never_scaled_by_the_policy_clock():
    r = Rig()
    r.cam.freeze()
    r.bind()
    assert r.sync(clock_scale=100)["ok"]
    r.cam.unfreeze(r.clock.real_ms())
    r.run(1500)
    assert not r.b.absence_window_complete() and r.state == "BOOKED_HELD"
    r.run(2000)
    assert r.b.absence_window_complete()
    r.cam.freeze()
    r.run(4000)
    assert r.b.presence() == "none"
    r.run(1200)
    assert r.b.presence() == "unknown"


# ============================================================================ frames
def test_frame_shapes_and_size():
    r = Rig()
    r.to_desk_check()
    r.btn2()
    r.key(r.chime())
    for f in r.frames():
        line = encode(f)
        assert len(line.encode("utf-8")) + 1 <= 768
        assert f["v"] == 1
        if f["kind"] == "state":
            assert tuple(f.keys()) == STATE_KEYS
            assert f["color"] in ("green", "yellow", "red", "purple", "grey", "amber", "coral")
            assert set(f["desk"]) == {"zone", "status"}
            assert set(f["key"]) == {"last", "at_ms", "cooldown_s", "clock_stale"}
            assert f["presence"] in ("none", "person", "unknown")
            if f["booking"] is not None:
                assert set(f["booking"]) == {"id", "start", "end", "lend_ok"}
            if f["lease"] is not None:
                assert set(f["lease"]) == {"id", "session", "until", "remaining_s"}
        elif f["kind"] == "ack":
            assert set(f) - {"lease_id"} == {"v", "kind", "boot", "id", "ok", "reason", "seq", "rev"}
        else:
            assert f["kind"] == "evt"
            assert {"v", "kind", "boot", "seq", "type", "rev"} <= set(f)
    seqs = [f["seq"] for f in r.frames()]
    assert seqs == list(range(1, len(seqs) + 1))


def test_worst_case_state_frame_fits_768_bytes():
    r = Rig()
    r.to_offered(next_booking={"id": 2147483647, "start": "15:00", "end": "16:00"})
    assert r.cmd("borrow", "borrower", session="s" + "x" * 31)["ok"]
    r.b.lease.id = "L999999"
    r.b.key_last, r.b.key_at_ms = "clock_stale", 4294967295123
    r.b.frame_id, r.b.infer_ms, r.b.mask_pct = 4294967295, 99999, 100.0
    assert len(encode(r.snap()).encode("utf-8")) + 1 <= 768


def test_line_framing_rules():
    r = Rig()
    assert r.b.handle_line("# just a diagnostic") == []
    out = r.b.handle_line("hello")
    assert out and isinstance(out[0], str) and out[0].startswith("#")
    out = r.b.handle_line("{not json")
    assert out and out[0].startswith("#")
    out = r.b.handle_line(("{" + '"x":"' + "a" * 800 + '"}').encode())
    assert out and "768" in out[0]
    nonce = secrets.token_hex(16)
    out = r.b.handle_line(json.dumps({"v": 1, "kind": "cmd", "action": "bind_session",
                                      "boot": "unbound", "nonce": nonce, "id": 1}) + "\r\n")
    assert any(isinstance(o, dict) and o["kind"] == "ack" and o["ok"] for o in out)
