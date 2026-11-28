"""Bridge token, role tokens, the CONTRACTS §4b role-per-action table, param shapes."""
from __future__ import annotations

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.app import create_app
from backend.config import Settings
from backend.protocol import ACTIONS

from .conftest import BRIDGE_TOKEN, ROOM, TOK, act, bind

ALL = {"borrower", "owner", "staff", "director"}

# CONTRACTS §4b "allowed role" column, copied by hand so a code change cannot silently drift.
CONTRACT_ROLES = {
    "sync_policy": {"director"},
    "borrow": {"borrower"},
    "still_here": ALL,
    "checkout": {"borrower", "staff", "director"},
    "owner_arrived": {"owner"},
    "borrower_left": {"borrower"},
    "release": {"owner"},
    "capture_baseline": {"director", "staff"},  # v1.2 §12.7: director/staff
    "resolve_desk": ALL,
    "resolve_handover": {"owner", "director"},
    "set_source_mode": {"director"},
    "inject_observation": {"director"},
    "set_clock": {"director"},
    "say": {"director"},
    "query_state": ALL,
    # v1.1 §11.3 / v1.0.2 / v1.2 §12.2 additions
    "owner_on_way": {"owner"},
    "inject_key": {"director"},
    "reset_scenario": {"director"},
    "time_sync": {"director"},
}

VALID_PARAMS = {
    "sync_policy": {
        "booking": {"id": 7, "start": "14:00", "end": "15:00", "lend_ok": True},  # v1.1: id required
        "policy": {"grace_s": 600, "max_loan_s": 1800, "notice_s": 300, "obs_window_s": 3, "sensor_ttl_ms": 5000},
        "policy_time": "14:00", "clock_scale": 20,
    },
    "borrow": {"session": "s-tab1", "duration_s": 1200},
    "still_here": {},
    "checkout": {"session": "s-tab1"},
    "owner_arrived": {},
    "borrower_left": {"session": "s-tab1"},
    "release": {},
    "capture_baseline": {"confirmed_clean": True},
    "resolve_desk": {},
    "resolve_handover": {"outcome": "owner_takes_over"},
    "set_source_mode": {"source": "injected_observation", "scene": "live_webcam"},
    "inject_observation": {"presence": "none", "ttl_ms": 2000},
    "set_clock": {"policy_time": "14:13", "clock_scale": 20},
    "say": {"clip": "chime"},
    "query_state": {},
    "owner_on_way": {},
    "inject_key": {"code32": "0x12345678"},
    "reset_scenario": {},
    "time_sync": {},
}


def test_role_table_matches_contract():
    assert set(ACTIONS) == set(CONTRACT_ROLES)
    for action, roles in CONTRACT_ROLES.items():
        assert set(ACTIONS[action]["roles"]) == roles, action


def test_bridge_rejects_wrong_or_missing_token(client):
    for url in ("/ws/bridge?token=nope-nope-nope-nope", "/ws/bridge", f"/ws/bridge?token={TOK['director']}"):
        with pytest.raises(WebSocketDisconnect) as e:
            with client.websocket_connect(url):
                pass
        assert e.value.code == 1008
    assert client.get("/api/health").json()["link"]["bridge_ws"] is False


def test_bridge_accepts_right_token(client):
    with client.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}"):
        assert client.get("/api/health").json()["link"]["bridge_ws"] is True


def test_action_rejects_missing_or_unknown_token(client):
    r = client.post(f"/api/rooms/{ROOM}/actions", json={"action": "query_state", "params": {}})
    assert r.status_code == 401 and r.json()["error"] == "bad_token"
    r = client.post(f"/api/rooms/{ROOM}/actions", json={"action": "query_state", "params": {}, "token": "x" * 24})
    assert r.status_code == 401
    # the bridge token is not a role token
    r = client.post(f"/api/rooms/{ROOM}/actions", json={"action": "query_state", "params": {}, "token": BRIDGE_TOKEN})
    assert r.status_code == 401


def test_bearer_header_is_accepted_as_token(client):
    r = client.post("/api/whoami", json={}, headers={"Authorization": f"Bearer {TOK['staff']}"})
    assert r.status_code == 200 and r.json() == {"role": "staff"}


def test_whoami(client):
    for role, tok in TOK.items():
        assert client.post("/api/whoami", json={"token": tok}).json() == {"role": role}
    assert client.post("/api/whoami", json={"token": "nope"}).status_code == 401


def test_role_table_enforced_end_to_end(client, bridge):
    """Every (action, role): forbidden -> 403 and nothing sent; allowed -> 202 and the cmd carries that role."""
    bind(client, bridge)
    for action, allowed in CONTRACT_ROLES.items():
        for role in sorted(ALL):
            r = act(client, action, role, VALID_PARAMS[action])
            if role in allowed:
                assert r.status_code == 202, (action, role, r.text)
                f = bridge.down()
                assert (f["action"], f["role"]) == (action, role)
            else:
                assert r.status_code == 403, (action, role, r.text)
                assert r.json()["error"] == "role_not_allowed"
    bridge.no_down()


def test_bind_session_is_bridge_only(client, bridge):
    bind(client, bridge)
    r = act(client, "bind_session", "director", {})
    assert r.status_code == 403 and r.json()["error"] == "bridge_only"
    bridge.no_down()


def test_unknown_action(client):
    r = act(client, "teleport", "director", {})
    assert r.status_code == 400 and r.json()["error"] == "unknown_action"


@pytest.mark.parametrize("action,role,params", [
    ("borrow", "borrower", {}),                                   # session missing
    ("borrow", "borrower", {"session": "s 1"}),                   # bad session chars
    ("borrow", "borrower", {"session": "s1", "duration_s": "20"}),
    ("borrow", "borrower", {"session": "s1", "boot": "x"}),       # reserved field
    ("borrow", "borrower", {"session": "s1", "expect_rev": 3}),
    ("borrow", "borrower", {"session": "s1", "extra": 1}),        # unknown param
    ("checkout", "borrower", {}),                                 # borrower must name their session
    ("capture_baseline", "director", {"confirmed_clean": False}),
    ("capture_baseline", "director", {}),
    ("resolve_handover", "owner", {"outcome": "coin_flip"}),
    # v1.0.2: a board image's native camera path is allowed (the board refuses non-native ones)
    ("set_source_mode", "director", {"source": "webcam_magic", "scene": "na"}),
    ("inject_observation", "director", {"presence": "maybe", "ttl_ms": 100}),
    ("set_clock", "director", {"policy_time": "25:00", "clock_scale": 20}),
    ("set_clock", "director", {"policy_time": "14:00", "clock_scale": True}),
    ("say", "director", {"clip": "not_a_clip"}),
    ("sync_policy", "director", {"booking": {"start": "15:00", "end": "14:00", "lend_ok": True},
                                 "policy": VALID_PARAMS["sync_policy"]["policy"],
                                 "policy_time": "14:00", "clock_scale": 20}),
])
def test_bad_params_rejected_before_sending(client, bridge, action, role, params):
    bind(client, bridge)
    r = act(client, action, role, params)
    assert r.status_code == 400 and r.json()["error"] == "bad_params", r.text
    bridge.no_down(0.1)


def test_checkout_by_staff_needs_no_session(client, bridge):
    bind(client, bridge)
    assert act(client, "checkout", "staff", {}).status_code == 202
    assert bridge.down()["action"] == "checkout"


def test_fixture_rooms_are_read_only_and_unknown_room_404(client):
    r = act(client, "query_state", "director", {}, room="Smart Box 1")
    assert r.status_code == 409 and r.json()["error"] == "fixture_room"
    r = act(client, "query_state", "director", {}, room="Z.9.99")
    assert r.status_code == 404


def test_demo_tokens_only_from_localhost(settings):
    app = create_app(settings)
    with TestClient(app) as remote:  # client host "testclient" = not loopback
        assert remote.get("/api/demo/tokens").status_code == 403
    with TestClient(app, client=("127.0.0.1", 50123), base_url="http://127.0.0.1:8000") as local:
        r = local.get("/api/demo/tokens")
        assert r.status_code == 200
        assert r.json()["tokens"] == TOK
        # behind a proxy the peer may look local: refuse
        assert local.get("/api/demo/tokens", headers={"X-Forwarded-For": "8.8.8.8"}).status_code == 403
        # the web app's own same-origin fetch (browsers send these) is fine
        ok = {"Origin": "http://127.0.0.1:8000", "Sec-Fetch-Site": "same-origin"}
        assert local.get("/api/demo/tokens", headers=ok).status_code == 200
    with TestClient(app, client=("::1", 50124), base_url="http://[::1]:8000") as local6:
        assert local6.get("/api/demo/tokens").status_code == 200
    with TestClient(app, client=("127.0.0.1", 50125), base_url="http://localhost:8000") as local_name:
        assert local_name.get("/api/demo/tokens").status_code == 200


def test_demo_tokens_refuse_dns_rebinding_and_other_local_pages(settings):
    """Security review (reproduced): a loopback peer alone is not enough. A page whose own name resolves to
    127.0.0.1 (DNS rebinding) sends its Host; a page on another local dev port sends its Origin."""
    app = create_app(settings)
    with TestClient(app, client=("127.0.0.1", 50126), base_url="http://127.0.0.1:8000") as c:
        assert c.get("/api/demo/tokens", headers={"Host": "rebind.attacker.example:8000"}).status_code == 403
        r = c.get("/api/demo/tokens", headers={"Origin": "http://localhost:3000"})
        assert r.status_code == 403 and r.json()["error"] == "local_only"
        assert c.get("/api/demo/tokens", headers={"Origin": "http://evil.example"}).status_code == 403
        assert c.get("/api/demo/tokens", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert c.get("/api/demo/tokens", headers={"Sec-Fetch-Site": "same-site"}).status_code == 403
        assert "tokens" not in c.get("/api/demo/tokens", headers={"Origin": "http://localhost:3000"}).json()


def test_demo_mode_off_refuses_demo_actions_and_endpoints():
    s = Settings.for_tests(demo_mode=False)
    app = create_app(s)
    with TestClient(app, client=("127.0.0.1", 50127), base_url="http://127.0.0.1:8000") as c, \
            c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
        from .conftest import FakeBridge
        b = FakeBridge(ws)
        bind(c, b)
        assert c.get("/api/demo/tokens").status_code == 403
        for path, body in (("/api/demo/scenario", {"name": "hero"}),
                           ("/api/demo/clock", {"policy_time": "14:13", "clock_scale": 20}),
                           ("/api/demo/source_mode", {"source": "injected_observation", "scene": "na"}),
                           ("/api/demo/inject_key", {})):
            r = c.post(path, json={**body, "token": TOK["director"]})
            assert r.status_code == 403 and r.json()["error"] == "demo_only", path
        for action, params in (("reset_scenario", {}), ("set_clock", {"policy_time": "14:13", "clock_scale": 20}),
                               ("inject_key", {"code32": "0x12345678"})):
            r = act(c, action, "director", params)
            assert r.status_code == 403 and r.json()["error"] == "demo_only", action
        assert act(c, "query_state", "director", {}).status_code == 202     # ordinary actions still work
        assert b.down()["action"] == "query_state"


def test_demo_endpoints_require_director(client, bridge):
    bind(client, bridge)
    for path, body in (
        ("/api/demo/scenario", {"name": "hero"}),
        ("/api/demo/clock", {"policy_time": "14:13", "clock_scale": 20}),
        ("/api/demo/source_mode", {"source": "injected_observation", "scene": "na"}),
    ):
        assert client.post(path, json=body).status_code == 401
        for role in ("borrower", "owner", "staff"):
            r = client.post(path, json={**body, "token": TOK[role]})
            assert r.status_code == 403, (path, role)
        r = client.post(path, json={**body, "token": TOK["director"]})
        assert r.status_code == 202, (path, r.text)
        bridge.down()
    bridge.no_down()


def test_malformed_body_is_400(client):
    r = client.post(f"/api/rooms/{ROOM}/actions", json={"params": {}, "token": TOK["owner"]})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    r = client.post(f"/api/rooms/{ROOM}/actions",
                    json={"action": "release", "params": {}, "token": TOK["owner"], "role": "director"})
    assert r.status_code == 400  # extra fields (e.g. a self-declared role) are refused


def test_bridge_token_in_authorization_header(client):
    with client.websocket_connect("/ws/bridge", headers={"Authorization": f"Bearer {BRIDGE_TOKEN}"}):
        assert client.get("/api/health").json()["link"]["bridge_ws"] is True
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/bridge", headers={"Authorization": "Bearer wrong-wrong-wrong-wrong"}):
            pass
