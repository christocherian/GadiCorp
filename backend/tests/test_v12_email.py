"""Email (CONTRACTS §11.5 + §12.3 + R11/R12): the demo inbox, SSE summaries, magic links
(GET confirms, POST acts; single-use, owner-scoped, expire at the booking end), SMTP only when
fully configured (STARTTLS)."""
from __future__ import annotations

import re
import smtplib

import pytest

from backend.config import Settings

from .conftest import (
    BOOT_A, BRIDGE_TOKEN, ROOM, TOK, FakeBridge, ack_frame, bind, evt_frame, hero_synced, hub_of,
    make_client, state12, wait_for,
)


def inbox(client, role="owner"):
    r = client.get("/api/demo/inbox", headers={"Authorization": f"Bearer {TOK[role]}"})
    assert r.status_code == 200, r.text
    return r.json()["emails"]


def setup_room(client, bridge, state="BOOKED_HELD", **kw):
    bind(client, bridge, state="CHECKING")
    hero_synced(client, bridge, state=state, policy_time=kw.pop("policy_time", "14:10"), **kw)


def no_show(client, bridge, seq=200):
    bridge.frame(evt_frame(BOOT_A, seq, "no_show_suspected", rev=21, booking=7))
    wait_for(lambda: len(inbox(client)) >= 1)
    return inbox(client)[0]


def link(email, action):
    return next(lk for lk in email["links"] if lk["action"] == action)


# ---------------------------------------------------------------- inbox + R12
def test_no_show_creates_one_email_with_magic_links(client, bridge):
    setup_room(client, bridge)
    with client.stream("GET", "/api/events") as sse:
        em = no_show(client, bridge)
        assert em["type"] == "no_show_suspected" and em["booking_id"] == 7 and em["room"] == ROOM
        assert "Nobody has checked in" in em["subject"] and "14:00-15:00" in em["subject"]
        assert [lk["action"] for lk in em["links"]] == ["owner_on_way", "release"]
        assert em["delivery"] == {"inbox": True, "smtp": "not_configured"}
        for lk in em["links"]:
            assert lk["url"] == "http://testserver" + lk["path"] and lk["path"] in em["text"]
        # the SSE email event is a summary: no link tokens on the unauthenticated stream
        found = None
        for line in sse.iter_lines():
            if line.startswith("event: email"):
                found = True
            elif found and line.startswith("data:"):
                assert "/api/magic/" not in line and '"subject"' in line
                break
    # R12: a second no_show evt for the same booking -> no second email
    bridge.frame(evt_frame(BOOT_A, 201, "no_show_suspected", rev=21, booking=7))
    bridge.frame(evt_frame(BOOT_A, 202, "early_leave_suspected", rev=21, booking=7))
    wait_for(lambda: len(inbox(client)) == 2)
    types = [e["type"] for e in inbox(client)]
    assert sorted(types) == ["early_leave_suspected", "no_show_suspected"]
    el = inbox(client)[0]
    assert [lk["action"] for lk in el["links"]] == ["release", "keep"] and "Release the remaining" in el["subject"]


def test_inbox_needs_owner_or_director(client):
    assert client.get("/api/demo/inbox").status_code == 401
    for role in ("borrower", "staff"):
        assert client.get("/api/demo/inbox", headers={"Authorization": f"Bearer {TOK[role]}"}).status_code == 403
    assert client.get("/api/demo/inbox", headers={"Authorization": f"Bearer {TOK['director']}"}).status_code == 200


def test_unknown_booking_evt_makes_no_email(client, bridge):
    setup_room(client, bridge)
    bridge.frame(evt_frame(BOOT_A, 200, "no_show_suspected", rev=21, booking=99))
    wait_for(lambda: any(n["kind"] == "email_skipped" for n in client.get("/api/notices").json()))
    assert inbox(client) == []


# ---------------------------------------------------------------- magic links: GET shows, POST acts
def test_get_only_confirms_post_acts_once(client, bridge):
    setup_room(client, bridge)
    lk = link(no_show(client, bridge), "owner_on_way")
    r = client.get(lk["path"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert re.search(r'<form method="post" action="/api/magic/[^"]+"', r.text) and "on my way" in r.text
    assert r.headers["cache-control"] == "no-store"
    bridge.no_down(0.3)                           # a GET (link preview / scanner) changes nothing
    # POST performs owner_on_way as the owner; the page waits for the board's ack
    import threading
    out = {}
    t = threading.Thread(target=lambda: out.update(r=client.post(lk["path"])))
    t.start()
    f = bridge.down()
    assert (f["action"], f["role"]) == ("owner_on_way", "owner")
    bridge.frame(ack_frame(BOOT_A, f["id"], 300, 22))
    t.join(5)
    assert out["r"].status_code == 200 and "10 more minutes" in out["r"].text
    # single use
    r2 = client.post(lk["path"])
    assert r2.status_code == 409 and "already used" in r2.text
    bridge.no_down(0.3)
    assert "10 more minutes" in client.get(lk["path"]).text  # a later GET shows the outcome
    req = client.get(f"/api/requests/{hub_of(client).campus.mail.link(lk['path'].rsplit('/', 1)[1]).request_id}").json()
    assert req["origin"].startswith("magic:") and req["internal"] is False


def _post_and_ack(client, bridge, path, ok=True, reason="accepted"):
    import threading
    out = {}
    t = threading.Thread(target=lambda: out.update(r=client.post(path)))
    t.start()
    f = bridge.down()
    bridge.frame(ack_frame(BOOT_A, f["id"], 310, 23, ok=ok, reason=reason))
    t.join(5)
    return f, out["r"]


def test_cancel_link_releases_and_writes_back(client, bridge):
    setup_room(client, bridge)
    lk = link(no_show(client, bridge), "release")
    f, r = _post_and_ack(client, bridge, lk["path"])
    assert f["action"] == "release" and r.status_code == 200 and "Booking cancelled" in r.text
    b7 = next(b for b in client.get(f"/api/rooms/{ROOM}/bookings").json()["bookings"] if b["id"] == 7)
    assert b7["status"] == "cancelled"


def test_r11_on_way_while_lent_is_an_info_page(client, bridge):
    setup_room(client, bridge)
    lk = link(no_show(client, bridge), "owner_on_way")
    f, r = _post_and_ack(client, bridge, lk["path"], ok=False, reason="already_lent")
    assert f["action"] == "owner_on_way" and r.status_code == 200
    assert "Your room is lent right now" in r.text and "still your booking" in r.text


def test_r11_release_after_reclaim_is_youre_checked_in(client, bridge):
    setup_room(client, bridge, state="OWNER_READY", claimed=True)
    bridge.frame(evt_frame(BOOT_A, 200, "early_leave_suspected", rev=21, booking=7))
    wait_for(lambda: len(inbox(client)) == 1)
    lk = link(inbox(client)[0], "release")
    f, r = _post_and_ack(client, bridge, lk["path"], ok=False, reason="busy")
    assert f["action"] == "release" and "checked in" in r.text
    b7 = next(b for b in client.get(f"/api/rooms/{ROOM}/bookings").json()["bookings"] if b["id"] == 7)
    assert b7["status"] == "booked"  # refused by the board -> no write-back


def test_keep_needs_no_board_and_stops_early_leave_mail(client, bridge):
    setup_room(client, bridge, claimed=True)
    bridge.frame(evt_frame(BOOT_A, 200, "early_leave_suspected", rev=21, booking=7))
    wait_for(lambda: len(inbox(client)) == 1)
    lk = link(inbox(client)[0], "keep")
    r = client.post(lk["path"])
    assert r.status_code == 200 and "Kept" in r.text
    bridge.no_down(0.3)
    assert hub_of(client).campus.store.get(7).keep_until_end is True
    hub_of(client).campus.mail.sent_types.clear()  # even if the per-type limit were lifted, Keep wins
    bridge.frame(evt_frame(BOOT_A, 201, "early_leave_suspected", rev=21, booking=7))
    bridge.frame(evt_frame(BOOT_A, 202, "no_show_suspected", rev=21, booking=7))
    wait_for(lambda: len(inbox(client)) == 2)
    assert sorted(e["type"] for e in inbox(client)) == ["early_leave_suspected", "no_show_suspected"]


def test_links_expire_at_the_booking_end(client, bridge):
    setup_room(client, bridge)
    lk = link(no_show(client, bridge), "release")
    bridge.frame(state12(BOOT_A, 400, 30, "FREE", booking=None, policy_time="15:00"))
    wait_for(lambda: hub_of(client).state_seq == 400)
    r = client.get(lk["path"])
    assert r.status_code == 410 and "expired" in r.text and "15:00" in r.text
    assert client.post(lk["path"]).status_code == 410
    bridge.no_down(0.3)


def test_unknown_token_and_reset_invalidate(client, bridge):
    assert client.get("/api/magic/" + "x" * 32).status_code == 404
    assert client.post("/api/magic/" + "x" * 32).status_code == 404
    setup_room(client, bridge)
    lk = link(no_show(client, bridge), "release")
    hero_synced(client, bridge, seq=500, rev=40)  # a new demo run resets the bookings + inbox
    assert client.get(lk["path"]).status_code in (404, 410)
    assert inbox(client) == []


def test_link_survives_when_the_room_is_unreachable():
    with make_client() as c:
        with c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
            b = FakeBridge(ws)
            setup_room(c, b)
            lk = link(no_show(c, b), "owner_on_way")
        wait_for(lambda: c.get("/api/health").json()["link"]["bridge_ws"] is False)
        r = c.post(lk["path"])
        assert r.status_code == 503 and "stays valid" in r.text
        assert c.get(lk["path"]).status_code == 200 and "<form" in c.get(lk["path"]).text  # not consumed


# ---------------------------------------------------------------- SMTP
def test_no_smtp_unless_fully_configured(client, bridge, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("SMTP must not be used")
    monkeypatch.setattr(smtplib, "SMTP", boom)
    setup_room(client, bridge)
    em = no_show(client, bridge)
    assert em["delivery"]["smtp"] == "not_configured"
    partial = Settings.from_env({"BRIDGE_TOKEN": "x" * 24, "SMTP_HOST": "smtp.example.org", "SMTP_PORT": "587",
                                 "SMTP_USER": "u"})
    assert partial.smtp_configured is False


def test_smtp_uses_starttls_when_configured(monkeypatch):
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            calls.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def ehlo(self):
            calls.append(("ehlo",))

        def starttls(self, context=None):
            calls.append(("starttls",))

        def login(self, user, pw):
            calls.append(("login", user))

        def send_message(self, msg):
            calls.append(("send", msg["To"], msg["Subject"]))

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    with make_client(smtp_host="smtp.example.org", smtp_port=587, smtp_user="demo", smtp_pass="pw-not-real",
                     smtp_from="handover@example.org", demo_owner_email="booker@example.org") as c:
        with c.websocket_connect(f"/ws/bridge?token={BRIDGE_TOKEN}") as ws:
            b = FakeBridge(ws)
            setup_room(c, b)
            no_show(c, b)
            wait_for(lambda: inbox(c)[0]["delivery"]["smtp"] == "sent")
    names = [x[0] for x in calls]
    assert names.index("starttls") < names.index("login") < names.index("send")
    assert ("connect", "smtp.example.org", 587) in calls
    assert any(x[0] == "send" and x[1] == "booker@example.org" for x in calls)


@pytest.mark.parametrize("missing", ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS", "SMTP_FROM"])
def test_each_smtp_setting_is_required(missing):
    env = {"BRIDGE_TOKEN": "x" * 24, "SMTP_HOST": "h", "SMTP_PORT": "587", "SMTP_USER": "u", "SMTP_PASS": "p",
           "SMTP_FROM": "f@example.org"}
    assert Settings.from_env(env).smtp_configured is True
    env.pop(missing)
    assert Settings.from_env(env).smtp_configured is False
