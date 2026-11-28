"""Fixes from the v1.2 contract + security reviews (Sat 28 Nov, overnight):
R5 across a restore (policy_time / notice_until to the second), the restore scope (claimed_by,
hold_session, on_way_used), R11 across a reset, the R14 sync-stale view (time_sync counts), the
post-reset sync when nothing was restored, the lost desk baseline notice, single-use magic links
under concurrency, the early-leave wording (§12.1), inbox masking, anti-framing headers, the
redacted inject_key code and the OWNER_READY fallback colour."""
from __future__ import annotations

import asyncio
import re
import time

from backend.campus import PolicyClock, derive_color
from backend.protocol import hms_to_s

from .conftest import (
    BOOT_A, BOOT_B, BRIDGE_TOKEN, ROOM, TOK, FakeBridge, ack_frame, act, bind, down_action, evt_frame,
    hero_synced, hub_of, make_client, state12, wait_for,
)


def _bridge(c):
    return c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}")


def _reset_and_rebind(c, b):
    b.status("board_unbound", boot="unbound")
    return bind(c, b, boot=BOOT_B, rev=1, seq=3, state="CHECKING")


def _notices(c, kind):
    return [n for n in c.get("/api/notices").json() if n["kind"] == kind]


def _inbox(c, role="owner"):
    r = c.get("/api/demo/inbox", headers={"Authorization": f"Bearer {TOK[role]}"})
    assert r.status_code == 200, r.text
    return r.json()["emails"]


def _drain(b, seconds):
    out, deadline = [], time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            out.append(b.down(max(0.01, deadline - time.monotonic())))
        except TimeoutError:
            break
    return out


# ---------------------------------------------------------------- defect 1: R5 across a restore
def test_policy_clock_keeps_seconds_and_only_corrects_a_wrong_minute():
    c = PolicyClock()
    c.set("14:05:50", 20)
    assert c.now_hms().startswith("14:05:5")
    time.sleep(0.7)                                  # ~14 policy s later: past 14:06:00
    before = c.now_s()
    assert before > 14 * 3600 + 6 * 60
    c.on_frame("14:06", 20)                          # the board's minute changed: the seconds are kept
    assert c.now_s() >= before                       # (the old code re-anchored to 14:06:00)
    c.on_frame("14:05", 20)                          # a frame from the old minute still in transit: kept
    assert c.now_s() >= before
    c.set("14:10:00", 20)
    c.on_frame("14:05", 20)                          # really ahead (beyond a heartbeat in transit): clamp
    assert 14 * 3600 + 5 * 60 + 59 <= c.now_s() < 14 * 3600 + 6 * 60 + 1
    c.on_frame("14:20", 20)                          # behind: the board's minute wins
    assert c.now_hhmm() == "14:20"


def test_restore_sends_policy_time_to_the_second_and_never_a_longer_notice():
    lease = {"id": "L3", "session": "s-mira", "until": "14:40", "remaining_s": 1200}
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="OFFERED", policy_time="14:20")
        b.frame(state12(BOOT_A, 151, 22, "RETURN_NOTICE", lease=dict(lease), claimed=True,
                        notice_remaining_s=300, policy_time="14:20"))
        wait_for(lambda: hub_of(c).campus.snapshot and hub_of(c).campus.snapshot["seq"] == 151)
        _reset_and_rebind(c, b)
        f = down_action(b, "sync_policy")
        pt, nu = f["policy_time"], f["restore"]["notice_until"]
        assert re.match(r"^\d\d:\d\d:\d\d$", pt) and re.match(r"^\d\d:\d\d:\d\d$", nu)
        left = hms_to_s(nu) - hms_to_s(pt)
        # the logged hand-back had 300 s (a ceil) left; the new board gets that minus the elapsed policy
        # time, never more (the HH:MM floor gave up to 359 s in the review's probe)
        assert 270 <= left <= 299, (pt, nu)
        assert f["restore"]["lease"]["until"] == "14:40"          # consistent with remaining_s: kept


def test_restore_never_gives_a_loan_more_than_the_board_reported_left():
    lease = {"id": "L3", "session": "s-mira", "until": "14:45", "remaining_s": 600}   # 10 min left at 14:20
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="OFFERED", policy_time="14:20")
        b.frame(state12(BOOT_A, 151, 22, "LENT", lease=dict(lease), policy_time="14:20"))
        wait_for(lambda: hub_of(c).campus.snapshot and hub_of(c).campus.snapshot["seq"] == 151)
        _reset_and_rebind(c, b)
        f = down_action(b, "sync_policy")
        until = f["restore"]["lease"]["until"]
        assert until in ("14:29", "14:30") and hms_to_s(until) <= hms_to_s(f["policy_time"]) + 600, f


# ---------------------------------------------------------------- defect 5: restore scope
def test_restore_carries_claim_kind_on_way_and_hold_owner():
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:05")
        b.frame(evt_frame(BOOT_A, 140, "claimed", rev=21, booking=7, by="presence"))
        b.frame(evt_frame(BOOT_A, 141, "grace_extended", rev=21, booking=7, until="14:20"))
        b.frame(state12(BOOT_A, 142, 21, "BOOKED_HELD", claimed=True, color="red", policy_time="14:06"))
        wait_for(lambda: hub_of(c).campus.snapshot and hub_of(c).campus.snapshot["seq"] == 142)
        _reset_and_rebind(c, b)
        r = down_action(b, "sync_policy")["restore"]
        assert r["claimed"] is True and r["claimed_by"] == "presence" and r["on_way_used"] is True
        assert "hold_session" not in r and r["lease"] is None


def test_restore_gives_a_hold_pressed_during_the_loan_back_to_that_loan():
    lease = {"id": "L3", "session": "s-mira", "until": "14:45", "remaining_s": 1200}
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="OFFERED", policy_time="14:25")
        b.frame(state12(BOOT_A, 151, 22, "LENT", lease=dict(lease), local_hold=True, policy_time="14:25"))
        wait_for(lambda: hub_of(c).campus.snapshot and hub_of(c).campus.snapshot["seq"] == 151)
        _reset_and_rebind(c, b)
        r = down_action(b, "sync_policy")["restore"]
        assert r["local_hold"] is True and r["hold_session"] == "s-mira" and r["lease"]["session"] == "s-mira"
        assert "on_way_used" not in r and "claimed_by" not in r


def test_owner_on_way_ack_is_remembered_for_the_restore():
    with make_client(auto_restore=True) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:05")
        assert act(c, "owner_on_way", "owner").status_code == 202
        f = down_action(b, "owner_on_way")
        b.frame(ack_frame(BOOT_A, f["id"], 150, 22))
        wait_for(lambda: 7 in hub_of(c).campus.on_way_used)


# ---------------------------------------------------------------- defect 4: R11 across a reset
def test_r11_old_cancel_link_after_check_in_and_reset_is_refused_without_reaching_the_board():
    with make_client(auto_restore=False) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:10")
        b.frame(evt_frame(BOOT_A, 200, "no_show_suspected", rev=21, booking=7))
        wait_for(lambda: len(_inbox(c)) >= 1)
        lk = next(x for x in _inbox(c)[0]["links"] if x["action"] == "release")
        time.sleep(0.02)
        b.frame(evt_frame(BOOT_A, 201, "key_ok", rev=22, booking=7, window=1))   # the booker checks in
        wait_for(lambda: hub_of(c).campus.strong_claim_ms.get(7))
        _reset_and_rebind(c, b)                                                   # the board forgets it
        r = c.post(lk["path"])
        assert r.status_code == 200 and "checked in" in r.text
        b.no_down(0.4)                                                            # nothing sent
        assert c.post(lk["path"]).status_code == 409                              # single-use


def test_r11_cancel_link_without_a_check_in_still_reaches_the_board_after_a_reset():
    with make_client(auto_restore=False) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:10")
        b.frame(evt_frame(BOOT_A, 200, "no_show_suspected", rev=21, booking=7))
        wait_for(lambda: len(_inbox(c)) >= 1)
        lk = next(x for x in _inbox(c)[0]["links"] if x["action"] == "release")
        _reset_and_rebind(c, b)
        import threading
        out = {}
        t = threading.Thread(target=lambda: out.update(r=c.post(lk["path"])))
        t.start()
        f = down_action(b, "release")
        assert f["boot"] == BOOT_B and f["role"] == "owner"
        b.frame(ack_frame(BOOT_B, f["id"], 10, 2))
        t.join(5)
        assert out["r"].status_code == 200 and "Booking cancelled" in out["r"].text


# ---------------------------------------------------------------- security 3: magic links under concurrency
def test_magic_link_is_single_use_under_concurrent_posts():
    with make_client(magic_wait_s=0.4) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:10")
        b.frame(evt_frame(BOOT_A, 200, "no_show_suspected", rev=21, booking=7))
        wait_for(lambda: len(_inbox(c)) >= 1)
        token = next(x for x in _inbox(c)[0]["links"] if x["action"] == "release")["path"].rsplit("/", 1)[1]
        campus = hub_of(c).campus

        async def two_posts():
            return await asyncio.gather(campus.magic_post(token), campus.magic_post(token))

        fut = c.portal.start_task_soon(two_posts)
        f = down_action(b, "release")
        b.no_down(0.3)                               # exactly ONE release frame for one single-use link
        b.frame(ack_frame(BOOT_A, f["id"], 300, 23))
        codes = sorted(code for code, _html in fut.result(5))
        assert codes == [200, 409]
        lk = campus.mail.link(token)
        assert lk.outcome["status"] == "acked" and lk.outcome["request_id"] is not None


def test_magic_link_stays_valid_when_nothing_reached_the_room():
    with make_client() as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:10")
        b.frame(evt_frame(BOOT_A, 200, "no_show_suspected", rev=21, booking=7))
        wait_for(lambda: len(_inbox(c)) >= 1)
        path = next(x for x in _inbox(c)[0]["links"] if x["action"] == "release")["path"]
        b.status("serial_lost")
        wait_for(lambda: hub_of(c).bridge_status == "serial_lost")
        assert c.post(path).status_code == 503
        lk = hub_of(c).campus.mail.link(path.rsplit("/", 1)[1])
        assert lk.used_ms is None and lk.outcome is None     # rolled back: the link still works later


# ---------------------------------------------------------------- defect 2: sync stale (R14)
def test_sync_stale_counts_time_sync_like_the_board():
    with make_client(time_sync_s=0.2) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="LENT", policy_time="14:20")
        ts = down_action(b, "time_sync")
        b.frame(ack_frame(BOOT_A, ts["id"], 160, 20))
        campus = hub_of(c).campus
        wait_for(lambda: campus.last_time_sync_ok_mono is not None)
        campus.last_sync_ok_mono = time.monotonic() - 301     # last sync_policy 301 s ago (busy in LENT)
        sync = c.get(f"/api/rooms/{ROOM}").json()["sync"]
        assert sync["sync_stale"] is False and sync["last_any_sync_age_s"] < 5 and sync["last_sync_age_s"] > 300
        campus.last_time_sync_ok_mono = time.monotonic() - 302
        assert c.get(f"/api/rooms/{ROOM}").json()["sync"]["sync_stale"] is True


# ---------------------------------------------------------------- defects 6 + 7: after a reset with no restore
def test_reset_without_restore_resyncs_after_the_window_and_tells_staff():
    with make_client(auto_restore=False, time_sync_s=0.2, resync_s=0.2, unsynced_sync_s=0.4) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:10", desk={"zone": "none", "status": "clear"})
        wait_for(lambda: hub_of(c).campus.snapshot and hub_of(c).campus.snapshot["desk_status"] == "clear")
        _reset_and_rebind(c, b)
        f = down_action(b, "sync_policy", timeout=4)
        assert "restore" not in f and f["booking"]["id"] == 7 and f["clock_scale"] == 20
        assert re.match(r"^14:\d\d:\d\d$", f["policy_time"])
        req = next(r for r in c.get("/api/requests?limit=500").json() if r["cmd_id"] == f["id"] and r["boot"] == BOOT_B)
        assert req["origin"] == "auto:resync_after_reset" and req["internal"] is True
        b.frame(ack_frame(BOOT_B, f["id"], 4, 2))
        wait_for(lambda: _notices(c, "resynced_after_reset") and _notices(c, "desk_baseline_lost"))
        assert "auto-restore is off" in _notices(c, "resynced_after_reset")[0]["text_en"]
        assert c.get(f"/api/rooms/{ROOM}/diagnostics").json()["desk_baseline_lost_on_reset"] is True


def test_no_post_reset_sync_after_a_deliberate_reset_scenario():
    with make_client(time_sync_s=0.2, resync_s=0.2, unsynced_sync_s=0.3) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b)
        r = act(c, "reset_scenario", "director")
        assert r.status_code == 202
        f = down_action(b, "reset_scenario")
        b.frame(ack_frame(BOOT_A, f["id"], 400, 40))
        b.frame(state12(BOOT_A, 401, 40, "CHECKING", booking=None))
        wait_for(lambda: hub_of(c).campus.session_synced is False)
        _drain(b, 0.3)
        assert "sync_policy" not in [x["action"] for x in _drain(b, 1.0)]


def test_post_reset_without_a_clock_reference_waits_for_the_director():
    with make_client(time_sync_s=0.2, resync_s=0.2, unsynced_sync_s=0.2) as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")                 # never synced by this backend: no policy clock
        wait_for(lambda: _notices(c, "board_unsynced"), timeout=3)
        assert "sync_policy" not in [x["action"] for x in _drain(b, 0.6)]


# ---------------------------------------------------------------- nits + security hardening
def test_early_leave_email_says_monitored_area_not_empty_room():
    with make_client() as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:30", claimed=True)
        b.frame(evt_frame(BOOT_A, 200, "early_leave_suspected", rev=21, booking=7))
        wait_for(lambda: len(_inbox(c)) >= 1)
        text = _inbox(c)[0]["text"]
        assert "No one has been detected in the monitored area" in text and "has been empty" not in text


def test_inbox_masks_the_address_for_the_projected_director_view():
    with make_client() as c, _bridge(c) as ws:
        b = FakeBridge(ws)
        bind(c, b, state="CHECKING")
        hero_synced(c, b, state="BOOKED_HELD", policy_time="14:10")
        b.frame(evt_frame(BOOT_A, 200, "no_show_suspected", rev=21, booking=7))
        wait_for(lambda: len(_inbox(c)) >= 1)
        assert _inbox(c, "owner")[0]["to"] == "booker-a@demo.invalid"
        assert _inbox(c, "director")[0]["to"] == "b***@demo.invalid"


def test_every_response_refuses_framing(client):
    for path in ("/api/health", "/api/rooms", "/"):
        r = client.get(path)
        assert r.headers.get("x-frame-options") == "DENY", path
        assert "frame-ancestors 'none'" in r.headers.get("content-security-policy", ""), path


def test_public_request_views_redact_the_inject_key_code(client, bridge):
    bind(client, bridge)
    r = act(client, "inject_key", "director", {"code32": "0x0123abcd"})
    assert r.status_code == 202
    assert bridge.down()["code32"] == "0x0123abcd"                     # the board gets the real code
    pub = client.get(f"/api/requests/{r.json()['request_id']}").json()
    assert pub["params"]["code32"] == "redacted"
    assert all("0123abcd" not in str(x["params"]) for x in client.get("/api/requests").json())


def test_owner_ready_fallback_colour_matches_the_board():
    assert derive_color({"state": "OWNER_READY", "presence": "none", "claimed": False}, None, "14:30", 900) == "yellow"
    assert derive_color({"state": "OWNER_READY", "presence": "none", "claimed": True}, None, "14:30", 900) == "red"
    assert derive_color({"state": "OWNER_READY", "presence": "person", "claimed": False}, None, "14:30", 900) == "red"
