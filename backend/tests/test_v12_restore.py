"""Restore after a board reset (CONTRACTS §12.4): auto-send sync_policy with restore{claimed, lease,
local_hold, notice_until, last_key_window} after board_unbound -> bound for a session that had
state, from the last board-reported state the backend logged; once per session, never re-sent
when refused; the staff field restored_from_log_at; persistence across a backend restart."""
from __future__ import annotations

import re

from starlette.testclient import TestClient

from backend.app import create_app
from backend.config import Settings

from .conftest import (
    BOOT_A, BOOT_B, BRIDGE_TOKEN, ROOM, TOK, FakeBridge, ack_frame, bind, down_action, evt_frame, hero_synced,
    hub_of, make_client, state12, wait_for,
)

# remaining_s consistent with until at the frames' policy_time 14:25 (a real board cannot report 14:45 with
# 19 min left at 14:25); the restore checks the logged until against remaining_s (R5: never longer)
LEASE = {"id": "L3", "session": "s-mira", "until": "14:45", "remaining_s": 1200}


def _bridge(c):
    return c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}")


def _lent_session(c, b, **kw):
    bind(c, b, state="CHECKING")
    hero_synced(c, b, state="OFFERED", policy_time="14:20")
    b.frame(evt_frame(BOOT_A, 150, "key_ok", rev=21, booking=7, window=59_860_248))
    b.frame(state12(BOOT_A, 151, 22, "LENT", lease=dict(LEASE), claimed=True, policy_time="14:25", **kw))
    wait_for(lambda: hub_of(c).campus.snapshot and hub_of(c).campus.snapshot["seq"] == 151)


def _reset_and_rebind(c, b):
    b.status("board_unbound", boot="unbound")
    return bind(c, b, boot=BOOT_B, rev=1, seq=3, state="CHECKING")


def test_auto_restore_after_reset_carries_the_logged_state():
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        _lent_session(c, b, local_hold=False)
        logged_at = hub_of(c).campus.snapshot["logged_at"]
        _reset_and_rebind(c, b)
        f = down_action(b, "sync_policy")
        assert f["boot"] == BOOT_B and f["role"] == "director"
        assert f["restore"] == {"claimed": True, "lease": {"id": "L3", "session": "s-mira", "until": "14:45"},
                                "local_hold": False, "notice_until": None, "last_key_window": 59_860_248}
        # to the second (v1.2 review): an HH:MM floor rewound the new board by up to 59 policy s
        assert f["booking"]["id"] == 7 and re.match(r"^14:\d\d:\d\d$", f["policy_time"]) and f["clock_scale"] == 20
        req = next(r for r in c.get("/api/requests?limit=500").json() if r["cmd_id"] == f["id"] and r["boot"] == BOOT_B)
        assert req["origin"] == "auto:restore" and req["internal"] is True
        assert c.get(f"/api/rooms/{ROOM}").json()["restored_from_log_at"] is None  # not before the ack
        b.frame(ack_frame(BOOT_B, f["id"], 4, 2))
        wait_for(lambda: c.get(f"/api/rooms/{ROOM}").json()["restored_from_log_at"] == logged_at)
        assert re.match(r"^\d\d:\d\d:\d\d$", logged_at)
        room = c.get(f"/api/rooms/{ROOM}").json()
        assert room["restore"]["status"] == "acked"
        d = c.get(f"/api/rooms/{ROOM}/diagnostics").json()
        assert d["restored_from_log_at"] == logged_at
        assert any(n["kind"] == "restored" for n in c.get("/api/notices").json())
        # once per session: more CHECKING frames do not trigger a second restore
        b.frame(state12(BOOT_B, 5, 2, "CHECKING", booking=None))
        b.no_down(0.4)


def test_notice_and_hold_are_restored():
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="OFFERED", policy_time="14:20")
        b.frame(state12(BOOT_A, 151, 22, "RETURN_NOTICE", lease=dict(LEASE), claimed=True, local_hold=True,
                        notice_remaining_s=300, policy_time="14:27"))
        wait_for(lambda: hub_of(c).campus.snapshot and hub_of(c).campus.snapshot["seq"] == 151)
        _reset_and_rebind(c, b)
        f = down_action(b, "sync_policy")
        r = f["restore"]
        assert r["local_hold"] is True and r["claimed"] is True
        # 14:27 + 300 policy s, to the second (the estimate is within a heartbeat x clock_scale)
        assert re.match(r"^14:3[12]:\d\d$", r["notice_until"]), r["notice_until"]


def test_refused_restore_is_not_resent_but_director_can_retry():
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        _lent_session(c, b)
        _reset_and_rebind(c, b)
        f = down_action(b, "sync_policy")
        b.frame(ack_frame(BOOT_B, f["id"], 4, 1, ok=False, reason="rev_mismatch"))
        wait_for(lambda: any(n["kind"] == "restore_failed" for n in c.get("/api/notices").json()))
        b.frame(state12(BOOT_B, 5, 1, "CHECKING", booking=None))
        b.no_down(0.5)  # never re-sent automatically under a new id
        assert c.post("/api/demo/restore", json={"token": TOK["owner"]}).status_code == 403
        r = c.post("/api/demo/restore", json={"token": TOK["director"]})
        assert r.status_code == 202 and r.json()["restore"]["lease"]["id"] == "L3"
        g = down_action(b, "sync_policy")
        assert g["id"] > f["id"] and g["restore"]["lease"]["id"] == "L3"
        req = next(x for x in c.get("/api/requests?limit=500").json() if x["cmd_id"] == g["id"] and x["boot"] == BOOT_B)
        assert req["origin"] == "demo:restore" and req["internal"] is False


def test_no_restore_for_a_session_without_state():
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")      # never synced: nothing to restore
        _reset_and_rebind(c, b)
        b.no_down(0.5)
        r = c.post("/api/demo/restore", json={"token": TOK["director"]})
        assert r.status_code == 409 and r.json()["error"] == "nothing_to_restore"


def test_no_auto_restore_after_the_60_s_window(monkeypatch):
    import backend.campus as campus_mod
    monkeypatch.setattr(campus_mod, "RESTORE_WINDOW_S", -1.0)  # (Windows monotonic() ticks ~15 ms)
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        _lent_session(c, b)
        _reset_and_rebind(c, b)
        b.no_down(0.5)


def test_restore_without_lease_when_the_booking_is_over():
    """The booking ended during the outage: plain sync for the store's current booking, no restore block."""
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        _lent_session(c, b)
        hub_of(c).campus.clock.set("15:05", 20)  # the policy clock moved past 15:00 meanwhile
        _reset_and_rebind(c, b)
        f = down_action(b, "sync_policy")
        assert "restore" not in f and f["booking"]["id"] == 8


def test_snapshot_survives_a_backend_restart(tmp_path):
    log = tmp_path / "events.db"
    s1 = Settings.for_tests(event_log_path=log, auto_restore=True)
    with TestClient(create_app(s1)) as c1, _bridge(c1) as ws:
        b = FakeBridge(ws)
        _lent_session(c1, b)
    s2 = Settings.for_tests(event_log_path=log, auto_restore=True)
    with TestClient(create_app(s2)) as c2, _bridge(c2) as ws:
        b = FakeBridge(ws)
        assert hub_of(c2).campus.snapshot["boot"] == BOOT_A
        b.status("connected")
        b.status("board_unbound", boot="unbound")
        b.status("bound", boot=BOOT_B)
        b.frame(state12(BOOT_B, 3, 1, "CHECKING", booking=None))
        probe = b.down()
        assert probe["action"] == "query_state"
        b.frame(ack_frame(BOOT_B, probe["id"], 4, 1))
        f = down_action(b, "sync_policy")
        assert f["restore"]["lease"] == {"id": "L3", "session": "s-mira", "until": "14:45"}


def test_reset_scenario_clears_the_snapshot():
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        _lent_session(c, b)
        r = c.post(f"/api/rooms/{ROOM}/actions", json={"action": "reset_scenario", "params": {},
                                                         "token": TOK["director"]})
        f = b.down()
        b.frame(ack_frame(BOOT_A, f["id"], 160, 30))
        wait_for(lambda: hub_of(c).campus.snapshot is None)
        assert r.status_code == 202
