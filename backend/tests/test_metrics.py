"""Staff metrics are computed only from board frames (state + evt)."""
from __future__ import annotations

from backend.metrics import Metrics

from .conftest import BOOT_A, BOOT_B, ROOM, TOK, ack_frame, act, bind, evt_frame, state_frame, wait_for

LEASE = {"id": "L3", "session": "s-tab1", "until": "14:45", "remaining_s": 1180}


def _feed(m: Metrics, frames):
    for f in frames:
        m.on_frame(f)


def hero_frames(boot=BOOT_A):
    """The PLAN §2 hero run as the board would report it."""
    return [
        state_frame(boot, 10, 5, "OFFERED", policy_time="14:24"),
        evt_frame(boot, 11, "lent", rev=6),
        state_frame(boot, 12, 6, "LENT", lease=LEASE, policy_time="14:25"),
        state_frame(boot, 13, 6, "LENT", lease={**LEASE, "remaining_s": 1100}, policy_time="14:26"),
        evt_frame(boot, 14, "return_notice", rev=7),
        state_frame(boot, 15, 7, "RETURN_NOTICE", lease={**LEASE, "remaining_s": 1000}, policy_time="14:27",
                    notice_remaining_s=300, presence="person"),
        evt_frame(boot, 16, "desk_changed", rev=8, zone="window"),
        state_frame(boot, 17, 8, "DESK_CHECK", policy_time="14:31", desk={"zone": "window", "status": "changed"}),
        evt_frame(boot, 18, "desk_resolved", rev=9, zone="window"),
        state_frame(boot, 19, 9, "OWNER_READY", policy_time="14:32"),
    ]


def test_hero_run_gives_20_min_1_desk_check_0_conflicts():
    m = Metrics(ROOM)
    _feed(m, hero_frames())
    s = m.snapshot()
    assert s["computed_from"] == "board_frames"
    assert (s["reclaimed_min"], s["loans_completed"], s["desk_checks_resolved"], s["conflicts"]) == (20, 1, 1, 0)
    assert s["used_min"] == 31 - 25 and s["loans_active"] == 0 and s["desk_checks_open"] == 0


def test_duplicate_and_out_of_order_frames_do_not_double_count():
    m = Metrics(ROOM)
    frames = hero_frames()
    _feed(m, frames + frames + list(reversed(frames)))
    s = m.snapshot()
    assert (s["reclaimed_min"], s["loans_completed"], s["desk_checks_resolved"]) == (20, 1, 1)


def test_desk_resolved_by_state_only_counts_once():
    m = Metrics(ROOM)
    frames = [f for f in hero_frames() if f.get("type") != "desk_resolved"]
    _feed(m, frames)
    assert m.snapshot()["desk_checks_resolved"] == 1


def test_handover_check_is_a_conflict_and_manual_resolution_is_logged():
    m = Metrics(ROOM)
    _feed(m, [
        state_frame(BOOT_A, 1, 1, "LENT", lease=LEASE, policy_time="14:25"),
        state_frame(BOOT_A, 2, 2, "RETURN_NOTICE", lease=LEASE, policy_time="14:27"),
        evt_frame(BOOT_A, 3, "handover_check", rev=3),
        state_frame(BOOT_A, 4, 3, "HANDOVER_CHECK", lease=LEASE, policy_time="14:32"),
        state_frame(BOOT_A, 5, 3, "HANDOVER_CHECK", lease=LEASE, policy_time="14:33"),
        evt_frame(BOOT_A, 6, "manual_resolution", rev=4),
        state_frame(BOOT_A, 7, 4, "OWNER_READY", policy_time="14:34"),
    ])
    s = m.snapshot()
    assert (s["conflicts"], s["conflicts_open"], s["manual_resolutions"]) == (1, 0, 1)
    assert s["loans_completed"] == 1


def test_board_reset_mid_loan_is_not_reclaimed():
    m = Metrics(ROOM)
    _feed(m, [
        state_frame(BOOT_A, 1, 1, "LENT", lease=LEASE, policy_time="14:25"),
        state_frame("unbound", 0, 0, "CHECKING"),
        state_frame(BOOT_B, 1, 0, "CHECKING"),
    ])
    s = m.snapshot()
    assert s["reclaimed_min"] == 0 and s["loans_completed"] == 0 and s["loans_interrupted"] == 1


def test_refusals_count_refused_events():
    m = Metrics(ROOM)
    _feed(m, [evt_frame(BOOT_A, 1, "refused"), evt_frame(BOOT_A, 2, "refused")])
    assert m.snapshot()["refusals"] == 2


def test_backend_requests_alone_never_move_metrics(client, bridge):
    """An acked borrow with no board state frames showing the loan: still 0 reclaimed."""
    bind(client, bridge)
    act(client, "borrow", "borrower", {"session": "s-tab1"})
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_A, f["id"], 81, 19))
    wait_for(lambda: client.get("/api/requests").json()[0]["status"] == "acked")
    s = client.get("/api/metrics").json()
    assert s["reclaimed_min"] == 0 and s["loans_completed"] == 0 and s["loans_active"] == 0


def test_metrics_endpoint_follows_board_frames_and_hero_ack_resets(client, bridge):
    bind(client, bridge, seq=1, rev=1)
    for f in hero_frames():
        bridge.frame(f)
    wait_for(lambda: client.get("/api/metrics").json()["reclaimed_min"] == 20)
    s = client.get("/api/metrics").json()
    assert s["desk_checks_resolved"] == 1 and s["conflicts"] == 0
    # a new hero run starts counting from zero once the board acks the sync_policy
    client.post("/api/demo/scenario", json={"name": "hero", "policy_time": "14:00", "token": TOK["director"]})
    sp = bridge.down()
    assert client.get("/api/metrics").json()["reclaimed_min"] == 20  # not before the ack
    bridge.frame(ack_frame(BOOT_A, sp["id"], 30, 10))
    wait_for(lambda: client.get("/api/metrics").json()["reclaimed_min"] == 0)
    assert client.get("/api/metrics").json()["reset_reason"] == "hero_scenario"
