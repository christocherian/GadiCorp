"""v1.0.2 fixes, the web app at "/", the v1.2 sync_policy shape, time_sync + the periodic refresh,
the role-table additions, ownership / own-session scoping, diagnostics."""
from __future__ import annotations

import re
import time
from pathlib import Path

from backend.bookings import BookingStore
from backend.campus import PolicyClock, derive_color
from backend.protocol import MAX_LINE_BYTES, encode_line

from .conftest import (
    BOOKING8, BOOT_A, BOOT_B, BRIDGE_TOKEN, ROOM, TOK, FakeBridge, ack_frame, act, bind, down_action, downs,
    evt_frame, get_req, hero_synced, hub_of, make_client, state12, state_frame, wait_for,
)

REPO = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- v1.0.2 fixes
def test_evt_boot_resets_frame_tracking_unconditionally(client, bridge):
    """CONTRACT_REVIEW #6: a startup that was never bound, then RESET -> the new startup's unbound
    frames (seq from 0 again) must not be dropped as duplicates."""
    bridge.status("connected")
    bridge.frame(evt_frame("unbound", 0, "boot"))
    for seq in range(1, 301):
        bridge.frame(state_frame("unbound", seq, 0, "CHECKING"))
    wait_for(lambda: client.get("/api/health").json()["link"]["seq"] == 300)
    bridge.frame(evt_frame("unbound", 0, "boot"))          # RESET pressed: a new startup
    bridge.frame(state_frame("unbound", 2, 0, "CHECKING", frame_id=42))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["state"]["seq"] == 2)
    room = client.get(f"/api/rooms/{ROOM}").json()
    assert room["state"]["frame_id"] == 42 and room["link"]["bound"] is False


def test_refused_intent_is_never_resent_automatically(client, bridge):
    bind(client, bridge, rev=18)
    rid = act(client, "still_here", "borrower").json()["request_id"]
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_A, f["id"], 90, 19, ok=False, reason="rev_mismatch"))
    wait_for(lambda: get_req(client, rid)["status"] == "refused")
    assert get_req(client, rid)["reason"] == "rev_mismatch"
    bridge.no_down(0.6)  # no new id for the same intent


# ---------------------------------------------------------------- web app at "/"
def test_web_dir_is_served_at_root_and_api_ws_still_work():
    with make_client(web_dir=REPO / "web") as c:
        r = c.get("/")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
        assert "<html" in r.text.lower()
        assert r.headers["cache-control"] == "no-cache"      # revalidate: never a stale PWA after an update
        js = c.get("/app.js")
        assert js.status_code == 200 and js.headers["cache-control"] == "no-cache"
        assert c.get("/api/rooms").status_code == 200 and c.get("/api/rooms").json()[0]["room"] == ROOM
        r = c.get("/api/does-not-exist")
        assert r.status_code == 404 and r.json()["error"] == "not_found"  # JSON, not the web app
        with c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}"):
            assert c.get("/api/health").json()["link"]["bridge_ws"] is True


def test_default_settings_serve_repo_web(monkeypatch):
    from backend.config import Settings
    s = Settings.from_env({"BRIDGE_TOKEN": "x" * 24})
    assert s.web_dir is not None and Path(s.web_dir).resolve() == (REPO / "web").resolve()
    assert Settings.from_env({"WEB_DIR": "off"}).web_dir is None


# ---------------------------------------------------------------- sync_policy v1.2
def test_hero_sync_has_v12_shape_and_fits_the_uart(client, bridge):
    bind(client, bridge, state="CHECKING")
    f = hero_synced(client, bridge)
    assert f["booking"] == {"id": 7, "start": "14:00", "end": "15:00", "lend_ok": True}
    assert f["next_booking"] == {"id": 8, "start": "15:00", "end": "16:00"}
    assert isinstance(f["epoch_s"], int) and abs(f["epoch_s"] - time.time()) < 5
    assert f["policy"]["soon_s"] == 900 and f["policy"]["on_way_s"] == 600 and f["policy"]["early_leave_s"] == 600
    assert len(encode_line(f)) + 1 <= MAX_LINE_BYTES
    # worst case: with a restore block and a long session id it still fits 768 bytes
    big = {**f, "id": 4_000_000_000, "restore": {"claimed": True, "lease": {"id": "L9999", "session": "s" * 32,
           "until": "14:45"}, "local_hold": True, "notice_until": "14:50", "last_key_window": 4_000_000_000}}
    assert len(encode_line(big)) + 1 <= MAX_LINE_BYTES
    room = client.get(f"/api/rooms/{ROOM}").json()
    assert room["sync"]["synced_in_session"] is True and room["sync"]["booking"]["id"] == 7
    assert room["store_booking"]["id"] == 7 and room["next_booking"]["id"] == 8


def test_sync_policy_shape_validation(client, bridge):
    bind(client, bridge, state="CHECKING")
    pol = {"grace_s": 600, "max_loan_s": 1800, "notice_s": 300, "obs_window_s": 3, "sensor_ttl_ms": 5000}
    bad = [
        {"booking": {"start": "14:00", "end": "15:00", "lend_ok": True}, "policy": pol, "policy_time": "14:00",
         "clock_scale": 20},                                                       # no id (v1.1)
        {"booking": None, "policy": pol, "policy_time": "14:00"},                  # time without scale
        {"booking": None, "policy": pol},                                           # no policy clock
        {"booking": None, "policy": {**pol, "eco_after_s": 1}, "policy_time": "14:00", "clock_scale": 20},
        {"booking": None, "policy": pol, "policy_time": "14:00", "clock_scale": 20,
         "restore": {"claimed": True}},                                             # partial restore
        {"booking": None, "policy": pol, "policy_time": "14:00", "clock_scale": 20,
         "next_booking": {"id": 8, "start": "16:00", "end": "15:00"}},
        {"booking": None, "policy": pol, "policy_time": "14:00", "clock_scale": 20, "epoch_s": 12},
    ]
    for params in bad:
        r = act(client, "sync_policy", "director", params)
        assert r.status_code == 400 and r.json()["error"] == "bad_params", params
    bridge.no_down(0.1)
    ok = act(client, "sync_policy", "director", {"booking": None, "next_booking": None, "policy": pol,
                                                  "policy_time": "16:30", "clock_scale": 1})
    assert ok.status_code == 202
    f = bridge.down()
    assert f["booking"] is None and f["policy_time"] == "16:30" and isinstance(f["epoch_s"], int)


def test_booking_store_current_and_next():
    st = BookingStore(ROOM, "booker-a", "a@demo.invalid")
    pick = lambda t: tuple(e.id if e else None for e in st.current_and_next(ROOM, t))  # noqa: E731
    assert pick("13:50") == (None, 7)
    assert pick("14:00") == (7, 8) and pick("14:59") == (7, 8)
    assert pick("15:00") == (8, None)
    assert pick("16:30") == (None, None)
    st.release(7, "14:30", None, cancel=False)
    assert st.get(7).end == "14:30" and st.get(7).status == "released"
    assert pick("14:31") == (None, 8)


def test_policy_clock_estimate():
    c = PolicyClock()
    assert c.now_hhmm() is None
    c.set("14:00", 20)
    time.sleep(0.2)
    s = c.now_s()
    assert 14 * 3600 + 3 <= s <= 14 * 3600 + 6  # 0.2 real s x 20
    c.on_frame("14:10", 20)                        # the board's minute moved: re-anchor
    assert c.now_hhmm() == "14:10"


def test_color_fallback_derivation():
    assert derive_color({"state": "OFFERED"}, None, "14:20", 900) == "purple"
    assert derive_color({"state": "BOOKED_HELD", "presence": "none"}, None, "14:01", 900) == "yellow"
    assert derive_color({"state": "BOOKED_HELD", "presence": "person"}, None, "14:01", 900) == "red"
    assert derive_color({"state": "FREE"}, {"id": 8, "start": "15:00", "end": "16:00"}, "14:50", 900) == "yellow"
    assert derive_color({"state": "FREE"}, {"id": 8, "start": "15:00", "end": "16:00"}, "14:30", 900) == "green"
    assert derive_color({"state": "HANDOVER_CHECK"}, None, None, 900) == "amber"
    assert derive_color({"state": "LENT", "desk": {"status": "changed"}}, None, None, 900) == "coral"
    assert derive_color({"state": "CHECKING"}, None, None, 900) == "grey"


# ---------------------------------------------------------------- periodic time_sync + refresh
def test_time_sync_and_refresh_every_interval():
    with make_client(time_sync_s=0.3, resync_s=0.3) as c, c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        b.no_down(0.8)  # nothing periodic before the board was synced in this session
        hero_synced(c, b)
        got = downs(b, 1.2)
        acts = [f["action"] for f in got]
        # time_sync = the R14 freshness keep-alive; the board already has the store's bookings
        assert "time_sync" in acts and "sync_policy" not in acts, acts
        ts = next(f for f in got if f["action"] == "time_sync")
        assert set(ts) - {"v", "kind", "room", "boot", "id", "expect_rev", "action", "role"} == {"epoch_s"}
        assert abs(ts["epoch_s"] - time.time()) < 5 and ts["role"] == "director"
        reqs = c.get("/api/requests?limit=500").json()
        assert any(r["origin"] == "periodic:time_sync" and r["internal"] for r in reqs)
        # the booking system changes -> the next check re-syncs, keeping the board's clock
        r = c.post("/api/demo/bookings/8/external_edit",
                   json={"token": TOK["director"], "op": "move", "start": "15:30", "end": "16:30"})
        assert r.status_code == 200
        rs = down_action(b, "sync_policy")
        assert rs["next_booking"] == {"id": 8, "start": "15:30", "end": "16:30"} and rs["booking"]["id"] == 7
        assert re.match(r"^14:0[0-3]:\d\d$", rs["policy_time"]) and rs["clock_scale"] == 20  # to the second
        b.frame(ack_frame(BOOT_A, rs["id"], 200, 21))
        b.frame(state12(BOOT_A, 201, 21, "BOOKED_HELD", next_booking={"id": 8, "start": "15:30", "end": "16:30"}))
        wait_for(lambda: hub_of(c).state_seq == 201)
        downs(b, 0.4)
        assert "sync_policy" not in [f["action"] for f in downs(b, 1.0)]  # the board reports it now
        # in a busy state (LENT) no re-sync even if the store differs (the board would say busy)
        c.post("/api/demo/bookings/8/external_edit",
               json={"token": TOK["director"], "op": "move", "start": "15:40", "end": "16:40"})
        b.frame(state12(BOOT_A, 300, 30, "LENT", lease={"id": "L1", "session": "s-mira", "until": "14:40",
                                                         "remaining_s": 1200}))
        wait_for(lambda: hub_of(c).state_seq == 300)
        downs(b, 0.4)  # drain what was in flight
        later = [f["action"] for f in downs(b, 1.2)]
        assert "sync_policy" not in later and "time_sync" in later, later


def test_reset_scenario_stops_the_periodic_refresh():
    with make_client(time_sync_s=0.25, resync_s=0.25) as c, c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b)
        r = act(c, "reset_scenario", "director")
        assert r.status_code == 202
        f = down_action(b, "reset_scenario")
        b.frame(ack_frame(BOOT_A, f["id"], 400, 40))
        b.frame(state12(BOOT_A, 401, 40, "CHECKING", booking=None))
        wait_for(lambda: hub_of(c).campus.session_synced is False)
        downs(b, 0.4)
        assert downs(b, 0.8) == []


def test_hero_with_reset_sends_reset_first_then_sync():
    with make_client() as c, c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
        b = FakeBridge(ws)
        bind(c, b, state="OWNER_READY")
        import threading
        res = {}
        t = threading.Thread(target=lambda: res.update(r=c.post("/api/demo/scenario", json={
            "name": "hero", "reset": True, "token": TOK["director"]})))
        t.start()
        f = b.down()
        assert f["action"] == "reset_scenario"
        b.frame(ack_frame(BOOT_A, f["id"], 90, 19))
        b.frame(state_frame(BOOT_A, 91, 19, "CHECKING", booking=None))
        s = b.down()
        assert s["action"] == "sync_policy" and s["expect_rev"] == 19 and s["booking"]["id"] == 7
        t.join(5)
        assert res["r"].status_code == 202


# ---------------------------------------------------------------- roles, ownership, scoping
def test_new_actions_reach_the_board_with_their_params(client, bridge):
    bind(client, bridge)
    assert act(client, "owner_on_way", "owner").status_code == 202
    assert bridge.down()["action"] == "owner_on_way"
    assert act(client, "inject_key", "director", {"code32": "0x0123abcd"}).status_code == 202
    f = bridge.down()
    assert (f["action"], f["code32"]) == ("inject_key", "0x0123abcd")
    assert act(client, "inject_key", "director", {"code32": "123"}).status_code == 400
    assert act(client, "inject_key", "owner", {"code32": "0x0123abcd"}).status_code == 403
    assert act(client, "reset_scenario", "staff").status_code == 403
    for role in ("borrower", "owner", "staff", "director"):  # the phone's "desk checked" = resolve_desk
        assert act(client, "resolve_desk", role).status_code == 202
        assert bridge.down()["action"] == "resolve_desk"
    assert act(client, "say", "director", {"clip": "key_welcome"}).status_code == 202
    bridge.down()


def test_owner_actions_need_booking_ownership(client, bridge):
    bind(client, bridge)
    bridge.frame(state12(BOOT_A, 90, 18, "BOOKED_HELD", booking=dict(BOOKING8), policy_time="15:02"))
    wait_for(lambda: hub_of(client).state_seq == 90)
    for action in ("owner_arrived", "owner_on_way", "release"):
        r = act(client, action, "owner")
        assert r.status_code == 403 and r.json()["error"] == "not_owner", action
    assert act(client, "resolve_handover", "owner", {"outcome": "owner_takes_over"}).status_code == 403
    assert act(client, "resolve_handover", "director", {"outcome": "owner_takes_over"}).status_code == 202
    bridge.down()
    bridge.frame(state12(BOOT_A, 91, 18, "BOOKED_HELD"))  # booking 7 = the owner token's booking
    wait_for(lambda: hub_of(client).state_seq == 91)
    assert act(client, "owner_on_way", "owner").status_code == 202
    assert bridge.down()["action"] == "owner_on_way"


def test_borrower_checkout_is_scoped_to_their_own_session(client, bridge):
    bind(client, bridge)
    lease = {"id": "L1", "session": "s-mira", "until": "14:40", "remaining_s": 1200}
    bridge.frame(state12(BOOT_A, 90, 18, "LENT", lease=lease))
    wait_for(lambda: hub_of(client).state_seq == 90)
    r = act(client, "checkout", "borrower", {"session": "s-other"})
    assert r.status_code == 403 and r.json()["error"] == "not_holder"
    r = act(client, "borrower_left", "borrower", {"session": "s-other"})
    assert r.status_code == 403 and r.json()["error"] == "not_borrower"
    bridge.no_down(0.1)
    assert act(client, "checkout", "borrower", {"session": "s-mira"}).status_code == 202
    assert bridge.down()["session"] == "s-mira"
    assert act(client, "checkout", "staff", {}).status_code == 202  # staff/director clear any hold
    bridge.down()


# ---------------------------------------------------------------- diagnostics
def test_diagnostics_from_board_frames_only(client, bridge):
    bind(client, bridge)
    bridge.frame(state12(BOOT_A, 90, 18, "BOOKED_HELD", infer_ms=71, mask_pct=2.5, sensor_age_ms=140,
                         frame_id=5555, key={"last": "replay", "at_ms": 1234}))
    bridge.frame(evt_frame(BOOT_A, 91, "key_bad", rev=18, reason="replay"))
    bridge.frame(evt_frame(BOOT_A, 92, "key_ok", rev=19, booking=7))
    bridge.frame(evt_frame(BOOT_A, 93, "claimed", rev=19, booking=7, by="sound_key"))
    wait_for(lambda: client.get("/api/metrics").json()["keys_ok"] == 1)
    d = client.get(f"/api/rooms/{ROOM}/diagnostics").json()
    assert (d["infer_ms"], d["mask_pct"], d["sensor_age_ms"], d["frame_id"]) == (71, 2.5, 140, 5555)
    assert (d["boot"], d["seq"], d["rev"], d["source"], d["scene"]) == (BOOT_A, 90, 18, "injected_observation", "na")
    assert d["key"] == {"last": "replay", "at_ms": 1234} and d["key_last_evt"]["type"] == "key_ok"
    assert d["computed_from"] == "board_frames" and d["metrics"]["keys_bad"] == {"replay": 1}
    assert d["metrics"]["claims"] == {"sound_key": 1}
    assert d["soundkey"]["dev_key"] is True and d["soundkey"]["codec"]
    # requests never move metrics
    act(client, "inject_key", "director", {"code32": "0x00000000"})
    bridge.down()
    assert client.get("/api/metrics").json()["keys_ok"] == 1
    assert client.get("/api/rooms/Smart%20Box%201/diagnostics").json()["fixture"] is True
    assert client.get("/api/rooms/nope/diagnostics").status_code == 404


def test_room_view_carries_color_and_v12_fields(client, bridge):
    bind(client, bridge)
    bridge.frame(state12(BOOT_A, 90, 18, "OFFERED", color="purple", claimed=False))
    wait_for(lambda: hub_of(client).state_seq == 90)
    room = client.get(f"/api/rooms/{ROOM}").json()
    assert room["color"] == "purple" and room["color_source"] == "board" and room["claimed"] is False
    bridge.frame({k: v for k, v in state12(BOOT_A, 91, 18, "OFFERED").items() if k != "color"})
    wait_for(lambda: hub_of(client).state_seq == 91)
    room = client.get(f"/api/rooms/{ROOM}").json()
    assert room["color"] == "purple" and room["color_source"] == "backend_derived"
    for fx in client.get("/api/rooms").json()[1:]:
        assert fx["fixture"] is True and fx["color"] in ("green", "yellow", "red", "purple", "grey")


def test_unknown_session_does_not_leak_into_new_session(client, bridge):
    """Per-session sync bookkeeping is cleared on a reset (no periodic refresh into a new board)."""
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge)
    assert hub_of(client).campus.session_synced is True
    bridge.status("board_unbound", boot="unbound")
    bind(client, bridge, boot=BOOT_B, rev=1, seq=3, state="CHECKING")
    assert hub_of(client).campus.session_synced is False


def test_board_link_survives_unbound_and_bound(client, bridge):
    """§12.9 item 8: only connected/serial_lost name the link; board_unbound and bound must not
    erase it, or the mqtt (Velxio) target is labelled +U55 in the normal bound state."""
    bridge.up({"dir": "up", "bridge": "connected", "link": "mqtt"})
    wait_for(lambda: client.get("/api/health").json()["link"]["board_link"] == "mqtt")
    bridge.status("board_unbound", boot="unbound")
    bridge.status("bound", boot=BOOT_A)
    bridge.frame(state_frame(BOOT_A, 80, 18))
    probe = bridge.down()
    assert probe["action"] == "query_state" and probe["boot"] == BOOT_A, probe
    bridge.frame(ack_frame(BOOT_A, probe["id"], 80, 18))
    wait_for(lambda: client.get(f"/api/rooms/{ROOM}").json()["link"]["boot"] == BOOT_A)
    assert client.get("/api/health").json()["link"]["board_link"] == "mqtt"
    assert client.get(f"/api/rooms/{ROOM}").json()["link"]["board_link"] == "mqtt"
    inst = [r for r in client.get("/api/rooms").json() if not r["fixture"]]
    assert len(inst) == 1 and inst[0]["link"]["board_link"] == "mqtt"
    bridge.up({"dir": "up", "bridge": "serial_lost", "link": "serial"})
    wait_for(lambda: client.get("/api/health").json()["link"]["board_link"] == "serial")
