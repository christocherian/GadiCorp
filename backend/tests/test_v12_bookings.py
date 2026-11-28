"""The MRBS-like store (R14): write-back of loans / releases / cancellations, the conflict path
(keep the store's truth, revert the board with release or a re-sync, tell the user), the cancel
endpoint and the public booking listing."""
from __future__ import annotations

from .conftest import (
    BOOT_A, ROOM, TOK, ack_frame, act, bind, down_action, get_req, hero_synced, hub_of, state12, wait_for,
)

LEASE = {"id": "L1", "session": "s-mira", "until": "14:40", "remaining_s": 1200}


def bookings(client, room=ROOM):
    return client.get(f"/api/rooms/{room.replace(' ', '%20')}/bookings").json()


def b(client, bid):
    return next(x for x in bookings(client)["bookings"] if x["id"] == bid)


def notices(client, kind=None):
    ns = client.get("/api/notices").json()
    return [n for n in ns if kind is None or n["kind"] == kind]


def edit(client, bid, op, **kw):
    r = client.post(f"/api/demo/bookings/{bid}/external_edit", json={"token": TOK["director"], "op": op, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_public_listing_has_no_owner_identity(client):
    data = bookings(client)
    assert [x["id"] for x in data["bookings"]] == [7, 8]
    for x in data["bookings"]:
        assert "owner" not in x and "owner_email" not in x
    assert bookings(client, "Smart Box 2")["bookings"][0]["id"] == 5
    assert client.get("/api/rooms/nope/bookings").status_code == 404
    me = client.get("/api/me/bookings", headers={"Authorization": f"Bearer {TOK['owner']}"}).json()
    assert [x["id"] for x in me["bookings"]] == [7]  # booking 8 belongs to another booker
    assert client.get("/api/me/bookings", headers={"Authorization": f"Bearer {TOK['borrower']}"}).status_code == 403


def test_loan_is_written_back_under_its_booking(client, bridge):
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state="OFFERED", policy_time="14:20")
    bridge.frame(state12(BOOT_A, 200, 22, "LENT", lease=dict(LEASE), policy_time="14:20"))
    wait_for(lambda: bookings(client)["loans"])
    loan = bookings(client)["loans"][0]
    assert (loan["parent_id"], loan["lease_id"], loan["start"], loan["end"], loan["kind"]) == (7, "L1", "14:20", "14:40", "loan")
    bridge.frame(state12(BOOT_A, 201, 22, "LENT", lease=dict(LEASE), policy_time="14:21"))  # idempotent
    wait_for(lambda: hub_of(client).state_seq == 201)
    assert len(bookings(client)["loans"]) == 1 and notices(client, "writeback_conflict") == []


def test_release_ack_writes_back_released_with_truncated_end(client, bridge):
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state="BOOKED_HELD", policy_time="14:30", claimed=True)
    rid = act(client, "release", "owner").json()["request_id"]
    f = bridge.down()
    assert f["action"] == "release"
    assert b(client, 7)["status"] == "booked"  # nothing written before the board's ack
    bridge.frame(ack_frame(BOOT_A, f["id"], 300, 23))
    wait_for(lambda: b(client, 7)["status"] == "released")
    assert b(client, 7)["end"] == "14:30" and get_req(client, rid)["status"] == "acked"


def test_refused_release_writes_nothing(client, bridge):
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state="LENT", lease=dict(LEASE))
    act(client, "release", "owner")
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_A, f["id"], 300, 23, ok=False, reason="already_lent"))
    wait_for(lambda: get_req(client, max(r["request_id"] for r in client.get("/api/requests").json()))["status"]
             == "refused")
    assert b(client, 7)["status"] == "booked"


def test_loan_conflict_reverts_with_release_after_the_loan(client, bridge):
    """MRBS shows booking 7 cancelled (edited outside the board) while the board lends the room:
    the store's truth stays, the borrower is told, and the board gets `release` once the loan is over
    (R10: the loan finishes first)."""
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state="OFFERED", policy_time="14:20")
    edit(client, 7, "cancel")
    bridge.frame(state12(BOOT_A, 200, 22, "LENT", lease=dict(LEASE), policy_time="14:20"))
    wait_for(lambda: notices(client, "writeback_conflict"))
    n = notices(client, "writeback_conflict")[0]
    assert n["audience"] == {"role": "borrower", "session": "s-mira", "booking_id": 7}
    assert n["data"]["revert"] == "release" and n["data"]["conflict"] == "already_cancelled"
    assert "booking system" in n["text_en"] and n["text_de"]
    bridge.no_down(0.4)                        # no release during the loan
    assert client.get(f"/api/rooms/{ROOM}").json()["pending_revert"]["kind"] == "release"
    bridge.frame(state12(BOOT_A, 201, 23, "OWNER_READY", policy_time="14:41"))
    f = down_action(bridge, "release")
    assert f["role"] == "owner"
    req = next(r for r in client.get("/api/requests").json() if r["cmd_id"] == f["id"])
    assert req["origin"] == "writeback_revert:7" and req["internal"] is True
    bridge.frame(ack_frame(BOOT_A, f["id"], 202, 24))
    wait_for(lambda: notices(client, "writeback_reverted"))
    assert client.get(f"/api/rooms/{ROOM}").json()["pending_revert"] is None
    assert b(client, 7)["status"] == "cancelled"  # the store's version stands


def test_refused_revert_is_not_resent(client, bridge):
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state="OFFERED", policy_time="14:20")
    edit(client, 7, "cancel")
    bridge.frame(state12(BOOT_A, 200, 22, "BOOKED_HELD", lease=dict(LEASE), policy_time="14:20"))
    f = down_action(bridge, "release")
    bridge.frame(ack_frame(BOOT_A, f["id"], 201, 22, ok=False, reason="local_hold"))
    wait_for(lambda: notices(client, "writeback_revert_failed"))
    bridge.frame(state12(BOOT_A, 202, 22, "BOOKED_HELD", policy_time="14:21"))
    bridge.no_down(0.5)


def test_release_conflict_on_a_moved_booking_resyncs(client, bridge):
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state="BOOKED_HELD", policy_time="14:30", claimed=True)
    edit(client, 7, "move", start="14:00", end="15:30")  # changed in MRBS after the board's sync
    act(client, "release", "owner")
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_A, f["id"], 300, 23))
    bridge.frame(state12(BOOT_A, 301, 23, "FREE", booking=None, policy_time="14:30"))
    wait_for(lambda: notices(client, "writeback_conflict"))
    n = notices(client, "writeback_conflict")[0]
    assert n["data"]["conflict"] == "changed" and n["data"]["revert"] == "resync" and n["audience"]["role"] == "owner"
    s = down_action(bridge, "sync_policy")
    assert s["booking"] == {"id": 7, "start": "14:00", "end": "15:30", "lend_ok": True}
    assert s["policy_time"][:5] in ("14:30", "14:31", "14:32") and len(s["policy_time"]) == 8 and s["clock_scale"] == 20
    assert b(client, 7)["status"] == "booked" and b(client, 7)["end"] == "15:30"


def test_cancel_endpoint(client, bridge):
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state="BOOKED_HELD", policy_time="14:12")
    r = client.post("/api/bookings/8/cancel", json={"token": TOK["owner"]})
    assert r.status_code == 403 and r.json()["error"] == "not_owner"
    assert client.post("/api/bookings/8/cancel", json={"token": TOK["borrower"]}).status_code == 403
    assert client.post("/api/bookings/99/cancel", json={"token": TOK["owner"]}).status_code == 404
    r = client.post("/api/bookings/7/cancel", json={"token": TOK["owner"]})
    assert r.status_code == 202 and r.json()["via"] == "board_release"
    f = bridge.down()
    assert f["action"] == "release" and f["role"] == "owner"
    bridge.frame(ack_frame(BOOT_A, f["id"], 300, 23))
    wait_for(lambda: b(client, 7)["status"] == "cancelled")
    assert client.post("/api/bookings/7/cancel", json={"token": TOK["owner"]}).status_code == 409


def test_cancel_a_later_booking_in_the_store_only(client, bridge):
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state="BOOKED_HELD", policy_time="14:12")
    store = hub_of(client).campus.store
    later = store.add_external(ROOM, "17:00", "18:00", owner=hub_of(client).s.owner_account)
    r = client.post(f"/api/bookings/{later.id}/cancel", json={"token": TOK["owner"]})
    assert r.status_code == 202 and r.json()["via"] == "store"
    assert store.get(later.id).status == "cancelled"
    bridge.no_down(0.3)
