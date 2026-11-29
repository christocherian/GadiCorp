"""Command pipeline: id / expect_rev assignment, pending -> ack, no fabricated
success, ack timeout -> checking + query_state, same-id retry, board_reset."""
from __future__ import annotations

import time

import pytest
from starlette.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.protocol import HERO_POLICY, MAX_LINE_BYTES, encode_line

from .conftest import (
    BOOT_A, BOOT_B, BRIDGE_TOKEN, ROOM, TOK, FakeBridge, ack_frame, act, bind, evt_frame, get_req,
    probe_request, state_frame, wait_for,
)


# ---------------------------------------------------------------- link preconditions
def test_no_bridge_is_503_and_nothing_tracked(client):
    r = act(client, "query_state", "staff")
    assert r.status_code == 503 and r.json()["error"] == "bridge_not_connected"
    assert client.get("/api/requests").json() == []


def test_unbound_board_is_409(client, bridge):
    bridge.status("connected", boot="unbound")
    bridge.frame(state_frame("unbound", 1, 0, "CHECKING"))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["state"] is not None)
    room = client.get(f"/api/rooms/{ROOM}").json()
    assert room["state"]["state"] == "CHECKING" and room["link"]["bound"] is False
    r = act(client, "still_here", "borrower")
    assert r.status_code == 409 and r.json()["error"] == "board_not_bound"
    bridge.no_down()


def test_bound_but_no_state_yet_is_409(client, bridge):
    bridge.status("board_unbound", boot="unbound")
    bridge.status("bound", boot=BOOT_A)
    # the bound probe is non-mutating, so it goes out before any state frame (expect_rev 0)
    probe = bridge.down()
    assert (probe["action"], probe["id"], probe["expect_rev"], probe["boot"]) == ("query_state", 2, 0, BOOT_A)
    wait_for(lambda: client.get("/api/health").json()["link"]["boot"] == BOOT_A)
    r = act(client, "still_here", "borrower")  # mutating: needs the rev of a state frame
    assert r.status_code == 409 and r.json()["error"] == "no_board_state"
    bridge.no_down()


def test_serial_lost_is_503(client, bridge):
    bind(client, bridge)
    bridge.status("serial_lost", boot=BOOT_A)
    wait_for(lambda: client.get("/api/health").json()["link"]["bridge"] == "serial_lost")
    assert act(client, "still_here", "borrower").status_code == 503


# ---------------------------------------------------------------- id / expect_rev
def test_cmd_fields_id_and_expect_rev(client, bridge):
    bind(client, bridge, rev=18)
    r = act(client, "borrow", "borrower", {"session": "s-tab1", "duration_s": 1200})
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "pending" and isinstance(body["request_id"], int)
    f1 = bridge.down()
    assert f1 == {
        "v": 1, "kind": "cmd", "room": ROOM, "boot": BOOT_A, "id": f1["id"], "expect_rev": 18,
        "action": "borrow", "role": "borrower", "session": "s-tab1", "duration_s": 1200,
    }
    assert f1["id"] == 3  # 1 = the bridge's bind_session (§4a), 2 = the backend's bound probe
    assert len(encode_line(f1)) + 1 <= MAX_LINE_BYTES
    assert body["cmd_id"] == f1["id"] == get_req(client, body["request_id"])["cmd_id"]

    # same rev -> same expect_rev, id strictly increases
    act(client, "still_here", "owner")
    f2 = bridge.down()
    assert f2["id"] > f1["id"] and f2["expect_rev"] == 18

    # a newer state frame moves expect_rev
    bridge.frame(state_frame(BOOT_A, 81, 19, "LENT"))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["link"]["rev"] == 19)
    act(client, "owner_arrived", "owner")
    f3 = bridge.down()
    assert f3["id"] > f2["id"] and f3["expect_rev"] == 19 and f3["boot"] == BOOT_A

    # an out-of-order (older seq) state frame does not move rev backwards
    bridge.frame(state_frame(BOOT_A, 70, 5, "OFFERED"))
    bridge.frame(state_frame(BOOT_A, 82, 19, "LENT"))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["link"]["seq"] == 82)
    act(client, "query_state", "staff")
    assert bridge.down()["expect_rev"] == 19


def test_ids_start_at_2_for_every_fresh_session(client, bridge):
    probe = bind(client, bridge, boot=BOOT_A)
    assert probe["id"] == 2
    ids = []
    for _ in range(3):
        act(client, "query_state", "staff")
        ids.append(bridge.down()["id"])
    assert ids == [3, 4, 5]
    # board reset -> the bridge rebinds with a new nonce -> a new session starts at 2 again
    bridge.status("board_unbound", boot="unbound")
    probe_b = bind(client, bridge, boot=BOOT_B, rev=1, seq=3, state="CHECKING")
    assert probe_b["id"] == 2 and probe_b["boot"] == BOOT_B
    act(client, "query_state", "staff")
    f = bridge.down()
    assert (f["boot"], f["id"]) == (BOOT_B, 3)
    link = client.get("/api/health").json()["link"]
    assert link["id_origin"] == "fresh" and link["next_cmd_id"] == 4


def test_adopted_reattach_continues_ids_and_probes(client, bridge):
    bind(client, bridge, boot=BOOT_A, rev=18, seq=80)
    act(client, "query_state", "staff")
    assert bridge.down()["id"] == 3
    # UART drops and comes back to the SAME bound board: the bridge adopts the boot
    bridge.status("serial_lost", boot=BOOT_A)
    bridge.status("connected")
    bridge.up({"dir": "up", "bridge": "bound", "boot": BOOT_A, "adopted": True})
    probe = bridge.down()
    assert (probe["action"], probe["boot"], probe["id"], probe["expect_rev"]) == ("query_state", BOOT_A, 4, 18)
    req = probe_request(client, BOOT_A, 4)
    assert req["internal"] is True and req["origin"] == "bridge:bound" and req["status"] == "pending"
    bridge.frame(state_frame(BOOT_A, 81, 18))
    bridge.frame(ack_frame(BOOT_A, 4, 82, 18))
    wait_for(lambda: probe_request(client, BOOT_A, 4)["status"] == "acked")
    act(client, "still_here", "borrower")
    assert bridge.down()["id"] == 5
    assert client.get("/api/health").json()["link"]["id_origin"] == "fresh"


def test_repeated_bound_snapshot_keeps_counter_and_sends_one_probe(client, bridge):
    bind(client, bridge, boot=BOOT_A)
    # the bridge repeats connected+bound in its snapshot on every backend (re)connect
    bridge.status("connected", boot=BOOT_A)
    bridge.status("bound", boot=BOOT_A)
    probe = bridge.down()
    assert (probe["action"], probe["id"]) == ("query_state", 3)
    bridge.status("bound", boot=BOOT_A)  # while that probe is still pending: no second probe
    bridge.no_down()
    act(client, "query_state", "staff")
    assert bridge.down()["id"] == 4


def test_adopted_unknown_session_starts_above_the_clock_floor(client, bridge, monkeypatch):
    """A backend that did not see the session start (restart without the event log) cannot
    know which ids the board has used; re-using one would return a foreign cached ack."""
    import backend.hub as hub_mod
    monkeypatch.setattr(hub_mod, "clock_floor_id", lambda: 777000)
    bridge.status("connected", boot=BOOT_A)
    bridge.up({"dir": "up", "bridge": "bound", "boot": BOOT_A, "adopted": True})
    probe = bridge.down()
    assert (probe["action"], probe["id"]) == ("query_state", 777000)
    link = client.get("/api/health").json()["link"]
    assert link["id_origin"] == "unknown_session" and link["next_cmd_id"] == 777001


def test_bound_without_adopted_flag_but_unseen_start_is_unknown(client, bridge, monkeypatch):
    import backend.hub as hub_mod
    monkeypatch.setattr(hub_mod, "clock_floor_id", lambda: 4242)
    bridge.status("bound", boot=BOOT_A)  # no board_unbound seen by this backend first
    assert bridge.down()["id"] == 4242


def test_ids_survive_backend_restart_with_event_log(tmp_path, monkeypatch):
    import backend.hub as hub_mod
    monkeypatch.setattr(hub_mod, "clock_floor_id", lambda: 2)  # only the event log can carry the id over
    s1 = Settings.for_tests(event_log_path=tmp_path / "events.db")
    with TestClient(create_app(s1)) as c1, c1.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws1:
        b1 = FakeBridge(ws1)
        bind(c1, b1)
        for _ in range(3):
            act(c1, "query_state", "staff")
        assert [b1.down()["id"] for _ in range(3)] == [3, 4, 5]
        rid_last = c1.get("/api/requests").json()[0]["request_id"]
    s2 = Settings.for_tests(event_log_path=tmp_path / "events.db")
    with TestClient(create_app(s2)) as c2, c2.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws2:
        b2 = FakeBridge(ws2)
        # the bridge's snapshot after the backend restart: the same bound board
        b2.status("connected", boot=BOOT_A)
        b2.status("bound", boot=BOOT_A)
        probe = b2.down()
        assert (probe["action"], probe["id"]) == ("query_state", 6)
        assert c2.get("/api/health").json()["link"]["id_origin"] == "stored"
        b2.frame(state_frame(BOOT_A, 200, 25, "LENT"))
        wait_for(lambda: c2.get(f"/api/rooms/{ROOM}").json()["link"]["rev"] == 25)
        r = act(c2, "query_state", "staff").json()
        assert b2.down()["id"] == 7
        assert r["request_id"] > rid_last  # request ids are not re-used either


def test_request_id_and_cmd_id_are_different_numbers(client, bridge):
    bind(client, bridge)
    body = act(client, "still_here", "borrower").json()
    f = bridge.down()
    assert body["cmd_id"] == f["id"] == 3
    assert body["request_id"] >= 100001 and body["request_id"] != body["cmd_id"]


# ---------------------------------------------------------------- pending -> ack
def test_pending_until_board_ack_then_acked(client, bridge):
    bind(client, bridge)
    rid = act(client, "borrow", "borrower", {"session": "s-tab1"}).json()["request_id"]
    f = bridge.down()
    assert get_req(client, rid)["status"] == "pending"
    # A state frame that already shows LENT is NOT an ack: the request stays pending.
    bridge.frame(state_frame(BOOT_A, 81, 19, "LENT", lease={"id": "L1", "session": "s-tab1", "until": "14:33", "remaining_s": 1200}))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["state"]["state"] == "LENT")
    assert get_req(client, rid)["status"] == "pending"
    bridge.frame(ack_frame(BOOT_A, f["id"], 82, 19, lease_id="L1"))
    req = wait_for(lambda: (r := get_req(client, rid))["status"] != "pending" and r)
    assert req["status"] == "acked" and req["ok"] is True and req["reason"] == "accepted"
    assert req["ack"]["lease_id"] == "L1" and req["ack"]["id"] == f["id"]


def test_refused_ack_is_refused_not_success(client, bridge):
    bind(client, bridge)
    rid = act(client, "borrow", "borrower", {"session": "s-tab2"}).json()["request_id"]
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_A, f["id"], 81, 18, ok=False, reason="already_lent"))
    req = wait_for(lambda: (r := get_req(client, rid))["status"] != "pending" and r)
    assert req["status"] == "refused" and req["ok"] is False and req["reason"] == "already_lent"


def test_ack_with_other_boot_or_unknown_id_is_ignored(client, bridge):
    bind(client, bridge)
    rid = act(client, "still_here", "borrower").json()["request_id"]
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_B, f["id"], 81, 18))        # same id, other boot
    bridge.frame(ack_frame(BOOT_A, f["id"] + 999, 82, 18))  # unknown id
    bridge.frame(ack_frame(BOOT_A, f["id"], 83, 18, ok=False, reason="wrong_boot"))  # cannot be ours
    bridge.frame(state_frame(BOOT_A, 84, 18))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["link"]["seq"] == 84)
    assert get_req(client, rid)["status"] == "pending"


def test_duplicate_ack_keeps_the_first_result(client, bridge):
    bind(client, bridge)
    rid = act(client, "borrow", "borrower", {"session": "s-tab1"}).json()["request_id"]
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_A, f["id"], 81, 19))
    bridge.frame(ack_frame(BOOT_A, f["id"], 82, 19, ok=False, reason="already_lent"))
    bridge.frame(state_frame(BOOT_A, 83, 19, "LENT"))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["link"]["seq"] == 83)
    req = get_req(client, rid)
    assert req["status"] == "acked" and req["ok"] is True


# ---------------------------------------------------------------- timeout / retry
@pytest.fixture
def fast_client():
    app = create_app(Settings.for_tests(ack_timeout_s=0.25))
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fast_bridge(fast_client):
    with fast_client.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
        yield FakeBridge(ws)


def test_ack_timeout_goes_checking_and_queries_never_succeeds(fast_client, fast_bridge):
    c, b = fast_client, fast_bridge
    bind(c, b)
    rid = act(c, "borrow", "borrower", {"session": "s-tab1"}).json()["request_id"]
    orig = b.down()
    q = b.down(timeout=2.0)  # after the 0.25 s timeout the backend asks for state
    assert q["action"] == "query_state" and q["id"] > orig["id"] and q["boot"] == BOOT_A
    req = wait_for(lambda: (r := get_req(c, rid))["status"] == "checking" and r.get("check_request_id") and r)
    assert req["ok"] is None and req["reason"] == "ack_timeout"
    internal = get_req(c, req["check_request_id"])
    assert internal["internal"] is True and internal["action"] == "query_state"
    # the board's state shows LENT -- still no success without an ack
    b.frame(state_frame(BOOT_A, 81, 19, "LENT"))
    time.sleep(0.6)
    assert get_req(c, rid)["status"] == "checking"
    # exactly one query_state: the internal one is never chased by another
    b.no_down(0.4)


def test_retry_resends_the_same_frame(fast_client, fast_bridge):
    c, b = fast_client, fast_bridge
    bind(c, b)
    rid = act(c, "borrow", "borrower", {"session": "s-tab1"}).json()["request_id"]
    orig = b.down()
    # retry while pending -> refused
    r = c.post(f"/api/requests/{rid}/retry", json={"token": TOK["borrower"]})
    assert r.status_code == 409 and r.json()["error"] == "not_retryable"
    b.down(timeout=2.0)  # the timeout's query_state
    wait_for(lambda: get_req(c, rid)["status"] == "checking")
    # someone else's role may not retry
    assert c.post(f"/api/requests/{rid}/retry", json={"token": TOK["owner"]}).status_code == 403
    r = c.post(f"/api/requests/{rid}/retry", json={"token": TOK["borrower"]})
    assert r.status_code == 202 and r.json()["request_id"] == rid
    again = b.down()
    assert again == orig  # SAME boot, id, expect_rev, params
    b.frame(ack_frame(BOOT_A, orig["id"], 85, 19))
    req = wait_for(lambda: (x := get_req(c, rid))["status"] == "acked" and x)
    assert req["attempts"] == 2
    # nothing left to retry
    assert c.post(f"/api/requests/{rid}/retry", json={"token": TOK["borrower"]}).status_code == 409


# ---------------------------------------------------------------- board reset (T16)
def test_board_unbound_fails_open_requests_forever(fast_client, fast_bridge):
    c, b = fast_client, fast_bridge
    bind(c, b)
    checking = act(c, "borrow", "borrower", {"session": "s-tab1"}).json()["request_id"]
    f_checking = b.down()
    b.down(timeout=2.0)  # query_state after timeout
    wait_for(lambda: get_req(c, checking)["status"] == "checking")
    pending = act(c, "still_here", "borrower").json()["request_id"]
    f_pending = b.down()

    b.status("board_unbound", boot="unbound")
    for rid in (checking, pending):
        req = wait_for(lambda rid=rid: (r := get_req(c, rid))["status"] == "failed" and r)
        assert req["reason"] == "board_reset" and req["ok"] is None
    # nothing is resent automatically: no new request, no new attempt, no new id on the wire
    snap = c.get("/api/requests?limit=500").json()
    assert not [r for r in snap if r["status"] in ("pending", "checking")]
    assert all(r["status"] == "failed" and r["reason"] == "board_reset"
               for r in snap if r["origin"] != "bridge:bound")  # the bound probe was acked in bind()
    time.sleep(0.6)
    assert c.get("/api/requests?limit=500").json() == snap
    max_id = max(r["cmd_id"] for r in snap)
    while True:  # a query_state queued just before the reset may still be in the pipe; nothing newer
        try:
            assert b.down(0.2)["id"] <= max_id
        except TimeoutError:
            break

    # rebinding: late acks from the old session can never succeed
    bind(c, b, boot=BOOT_B, rev=1, seq=2, state="CHECKING")
    b.frame(ack_frame(BOOT_A, f_checking["id"], 90, 19))
    b.frame(ack_frame(BOOT_A, f_pending["id"], 91, 19))
    b.frame(ack_frame(BOOT_B, f_pending["id"], 3, 1))  # same id under the new boot: not ours either
    b.frame(state_frame(BOOT_B, 4, 1, "CHECKING"))
    wait_for(lambda: c.get(f"/api/rooms/{ROOM}").json()["link"]["seq"] == 4)
    for rid in (checking, pending):
        assert get_req(c, rid)["status"] == "failed"
        r = c.post(f"/api/requests/{rid}/retry", json={"token": TOK["director"]})
        assert r.status_code == 409


def test_boot_change_in_state_frame_fails_old_requests(client, bridge):
    bind(client, bridge, boot=BOOT_A)
    rid = act(client, "still_here", "borrower").json()["request_id"]
    old = bridge.down()
    bridge.frame(state_frame(BOOT_B, 1, 0, "CHECKING"))  # board came back with another session
    req = wait_for(lambda: (r := get_req(client, rid))["status"] == "failed" and r)
    assert req["reason"] == "board_reset"
    room = client.get(f"/api/rooms/{ROOM}").json()
    assert room["link"]["boot"] == BOOT_B and room["state"]["boot"] == BOOT_B
    act(client, "query_state", "staff")
    new = bridge.down()
    assert new["boot"] == BOOT_B and new["expect_rev"] == 0 and new["id"] > old["id"]
    # this backend never saw BOOT_B start (no unbound / bind seen) -> clock floor, not 2
    assert client.get("/api/health").json()["link"]["id_origin"] == "unknown_session"


def test_unbound_state_frame_or_boot_evt_resets(client, bridge):
    bind(client, bridge)
    r1 = act(client, "still_here", "borrower").json()["request_id"]
    bridge.down()
    bridge.frame(evt_frame("unbound", 0, "boot"))
    wait_for(lambda: get_req(client, r1)["status"] == "failed")
    bind(client, bridge, boot=BOOT_B, rev=2, seq=5)
    r2 = act(client, "still_here", "borrower").json()["request_id"]
    bridge.down()
    bridge.frame(state_frame("unbound", 0, 0, "CHECKING"))
    assert wait_for(lambda: (r := get_req(client, r2))["status"] == "failed" and r)["reason"] == "board_reset"
    assert client.get(f"/api/rooms/{ROOM}").json()["link"]["bound"] is False


def test_bridge_disconnect_does_not_fail_or_succeed(fast_client):
    c = fast_client
    with c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
        b = FakeBridge(ws)
        bind(c, b)
        rid = act(c, "still_here", "borrower").json()["request_id"]
        b.down()
    wait_for(lambda: c.get("/api/health").json()["link"]["bridge_ws"] is False)
    req = wait_for(lambda: (r := get_req(c, rid))["status"] == "checking" and r.get("note") and r)
    assert "query_state not sent" in req["note"] and req["ok"] is None
    assert c.get("/api/health").json()["link"]["bridge"] == "disconnected"


def test_stale_id_refusal_moves_the_counter(client, bridge):
    bind(client, bridge)
    rid = act(client, "still_here", "borrower").json()["request_id"]
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_A, f["id"], 81, 18, ok=False, reason="stale_id"))
    assert wait_for(lambda: (r := get_req(client, rid))["status"] == "refused" and r)["reason"] == "stale_id"
    act(client, "still_here", "borrower")
    assert bridge.down()["id"] >= f["id"] + 1000
    assert client.get("/api/health").json()["link"]["id_origin"] == "jumped"


def test_retry_answered_stale_id_is_refused_without_moving_the_counter(fast_client, fast_bridge):
    """The timeout's query_state raised the board's high-water mark, so a retry of an id the
    board never received comes back stale_id: the board did NOT run it (fewer than 32 cmds since)."""
    c, b = fast_client, fast_bridge
    bind(c, b)
    rid = act(c, "borrow", "borrower", {"session": "s-tab1"}).json()["request_id"]
    orig = b.down()  # pretend the bridge dropped it
    q = b.down(timeout=2.0)
    assert q["action"] == "query_state" and q["id"] == orig["id"] + 1
    wait_for(lambda: get_req(c, rid)["status"] == "checking")
    assert c.post(f"/api/requests/{rid}/retry", json={"token": TOK["borrower"]}).status_code == 202
    assert b.down() == orig
    b.frame(ack_frame(BOOT_A, orig["id"], 90, 18, ok=False, reason="stale_id"))
    req = wait_for(lambda: (r := get_req(c, rid))["status"] == "refused" and r)
    assert req["reason"] == "stale_id" and req["outcome_unknown"] is False and req["ok"] is False
    act(c, "still_here", "borrower")
    assert b.down()["id"] == q["id"] + 1  # no jump: the counter was not behind


# ---------------------------------------------------------------- demo endpoints
def test_hero_scenario_sends_sync_policy(client, bridge):
    bind(client, bridge, state="CHECKING")
    r = client.post("/api/demo/scenario", json={"name": "hero", "policy_time": "14:00", "token": TOK["director"]})
    assert r.status_code == 202 and r.json()["status"] == "pending" and r.json()["fixtures_reset"] is True
    f = bridge.down()
    assert f["action"] == "sync_policy" and f["role"] == "director" and f["boot"] == BOOT_A
    # v1.2 (CONTRACTS §11.1): booking{id,..} + next_booking + epoch_s + the §11.1 policy fields
    assert f["booking"] == {"id": 7, "start": "14:00", "end": "15:00", "lend_ok": True}
    assert f["next_booking"] == {"id": 8, "start": "15:00", "end": "16:00"}
    assert abs(f["epoch_s"] - time.time()) < 5
    assert f["policy"] == HERO_POLICY == {"grace_s": 600, "max_loan_s": 1800, "notice_s": 300,
                                          "obs_window_s": 3, "sensor_ttl_ms": 5000,
                                          "soon_s": 900, "on_way_s": 600, "early_leave_s": 600}
    assert f["policy_time"] == "14:00" and f["clock_scale"] == 20
    assert len(encode_line(f)) + 1 <= MAX_LINE_BYTES
    # the policy is only reported as the room's policy once the board acks it
    assert client.get(f"/api/rooms/{ROOM}").json()["policy"] is None
    bridge.frame(ack_frame(BOOT_A, f["id"], 81, 19))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["policy"] is not None)
    assert client.get(f"/api/rooms/{ROOM}").json()["policy"]["policy"]["notice_s"] == 300
    assert client.post("/api/demo/scenario", json={"name": "nope", "token": TOK["director"]}).status_code == 400


def test_demo_clock_and_source_mode(client, bridge):
    bind(client, bridge)
    r = client.post("/api/demo/clock", json={"policy_time": "14:13", "clock_scale": 20, "token": TOK["director"]})
    assert r.status_code == 202
    f = bridge.down()
    assert (f["action"], f["policy_time"], f["clock_scale"]) == ("set_clock", "14:13", 20)
    r = client.post("/api/demo/source_mode",
                    json={"source": "recorded_input_on_board", "scene": "recorded_scene", "token": TOK["director"]})
    assert r.status_code == 202
    f = bridge.down()
    assert (f["action"], f["source"], f["scene"]) == ("set_source_mode", "recorded_input_on_board", "recorded_scene")
    r = client.post("/api/demo/clock", json={"policy_time": "1413", "clock_scale": 20, "token": TOK["director"]})
    assert r.status_code == 400


# ---------------------------------------------------------------- rooms
def test_rooms_list_instrumented_and_fixtures(client):
    rooms = client.get("/api/rooms").json()
    names = [r["room"] for r in rooms]
    assert names[0] == ROOM and rooms[0]["fixture"] is False
    assert set(names[1:]) == {"Z.3.04a", "Smart Box 1", "Smart Box 2", "Smart Box 3", "Smart Box 4"}
    for r in rooms[1:]:
        assert r["fixture"] is True and r["state"]["fixture"] is True
        assert r["state"]["source"] == "simulator" and r["state"]["state"]
    assert any(r["step_free"] is True for r in rooms[1:])
    sb1 = client.get("/api/rooms/Smart%20Box%201").json()
    assert sb1["fixture"] is True and sb1["step_free"] is True and sb1["state"]["state"] == "FREE"
    assert client.get("/api/rooms/nope").status_code == 404


def test_room_view_reflects_latest_board_state(client, bridge):
    bind(client, bridge, rev=18, seq=80)
    room = client.get(f"/api/rooms/{ROOM}").json()
    assert room["fixture"] is False
    assert room["state"]["state"] == "OFFERED" and room["booking"]["lend_ok"] is True
    assert room["link"] == {**room["link"], "bridge_ws": True, "bridge": "bound", "bound": True,
                            "boot": BOOT_A, "rev": 18, "seq": 80, "stale": False}


def test_state_for_another_room_is_ignored(client, bridge):
    bind(client, bridge)
    bridge.frame({**state_frame(BOOT_A, 99, 50, "FREE"), "room": "Smart Box 1"})
    bridge.frame(state_frame(BOOT_A, 100, 18, "OFFERED"))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["link"]["seq"] == 100)
    assert client.get("/api/rooms/Smart%20Box%201").json()["state"]["source"] == "simulator"


def test_diag_and_unknown_bridge_messages_are_ignored(client, bridge):
    bind(client, bridge)
    bridge.up({"dir": "up", "rx_ts": 1, "diag": "# cam fps 5.0"})
    bridge.up({"dir": "up", "bridge": "teleported"})
    bridge.up({"dir": "down", "frame": {"kind": "cmd"}})
    bridge.ws.send_text("not json")
    bridge.frame({"v": 2, "kind": "state", "room": ROOM, "boot": BOOT_A, "seq": 500, "rev": 99})
    bridge.frame(state_frame(BOOT_A, 81, 18))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["link"]["seq"] == 81)
    link = client.get("/api/health").json()["link"]
    assert (link["bridge"], link["rev"], link["boot"]) == ("bound", 18, BOOT_A)
    bridge.no_down()


def test_fixture_rooms_carry_signpost_fields(client):
    for r in client.get("/api/rooms").json()[1:]:
        assert r["fixture"] is True and r["distance"].endswith(" m") and isinstance(r["seats"], int)
        assert r["label"] and r["link"] is None
