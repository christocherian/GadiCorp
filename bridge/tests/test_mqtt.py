"""--mqtt (Velxio ESP32-S3 second target) tests against an in-process fake MQTT 3.1.1 broker.

Topics: <prefix>/up = board -> host NDJSON frames, <prefix>/down = host -> board cmds.
Same binding/relay semantics as the serial/TCP links (CONTRACTS 1, 4a, 6 + the v1.0.2 bridge rules).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import secrets
import sys
import threading
from pathlib import Path

import pytest

import serial_bridge as sb
from fake_mqtt import FakeMqttBroker, topic_matches
from fakes import FakeBackend, evt_boot, poll, state

BOOT = "9f2c" + "ab" * 14
BRIDGE_PY = Path(__file__).resolve().parent.parent / "serial_bridge.py"


def run(coro, timeout: float = 45):
    return asyncio.run(asyncio.wait_for(coro, timeout))


def is_status(status, **kw):
    return lambda m: m.get("bridge") == status and all(m.get(k) == v for k, v in kw.items())


def read_log(bridge) -> str:
    return Path(bridge.log.path).read_text(encoding="utf-8")


class InjectBoard:
    """The board side, driven through the fake broker (publish <p>/up, read <p>/down)."""

    def __init__(self, broker: FakeMqttBroker, prefix: str):
        self.broker, self.prefix = broker, prefix
        self.up, self.down = sb.mqtt_topics(prefix)

    async def send(self, obj, retain: bool = False):
        text = obj if isinstance(obj, (str, bytes)) else json.dumps(obj)
        await self.broker.inject(self.up, text, qos=0, retain=retain)

    def published(self):
        return self.broker.on_topic(self.down)

    def cmds(self, action=None):
        out = []
        for p in self.published():
            f = json.loads(p.payload)
            if action is None or f.get("action") == action:
                out.append(f)
        return out

    async def wait_cmd(self, action=None, count=1, timeout=5.0):
        return await poll(lambda: (c := self.cmds(action)) and len(c) >= count and c, timeout)


@contextlib.asynccontextmanager
async def mqtt_env(tmp_path, *, backend=True, prefix=None, broker=None, wait_sub=True):
    broker = broker or await FakeMqttBroker().start()
    prefix = prefix or secrets.token_hex(8)
    be = await FakeBackend().start() if backend else None
    cfg = sb.Config(board_mode="mqtt", board_target=broker.target, topic_prefix=prefix,
                    backend_url=be.url if be else None, log_dir=tmp_path / "logs", retry_s=0.2,
                    ws_backoff_initial=0.05, ws_backoff_max=0.2, echo=False)
    bridge = sb.Bridge(cfg)
    task = asyncio.create_task(bridge.run())
    board = InjectBoard(broker, prefix)
    try:
        if wait_sub:
            await poll(lambda: broker.subscribed(board.up), timeout=10)
        yield bridge, board, be, broker
    finally:
        task.cancel()
        with contextlib.suppress(BaseException):
            await task
        await broker.close()
        if be:
            await be.close()


async def broker_blip(broker, board, be):
    """The broker drops the bridge (network blip / broker restart); wait for the resubscribe."""
    n_lost = len(be.bridge_msgs("serial_lost"))
    await broker.kick()
    await poll(lambda: len(be.bridge_msgs("serial_lost")) > n_lost, timeout=10)
    i_lost = max(i for i, m in enumerate(be.msgs) if m.get("bridge") == "serial_lost")
    await be.wait_for(is_status("connected"), start=i_lost + 1, timeout=10)
    await poll(lambda: broker.subscribed(board.up), timeout=10)
    return i_lost + 1


# --------------------------------------------------------------------------- binding + relay
def test_mqtt_binds_once_and_relays_both_ways(tmp_path):
    async def body():
        async with mqtt_env(tmp_path) as (bridge, board, be, broker):
            _, c = await be.wait_for(is_status("connected"))
            assert c["link"] == "mqtt" and c["bridge_version"] == sb.BRIDGE_VERSION
            con = broker.connects[0]
            assert con["clean_session"] is True and con["level"] == 4          # MQTT 3.1.1, clean session
            assert re.fullmatch(r"br-[0-9a-f]{16}", con["client_id"]) and board.prefix not in con["client_id"]
            assert [c for c in broker.conns if c.client_id == con["client_id"]][0].subs == {board.up: 1}

            await board.send(evt_boot(1))
            for s in range(2, 6):
                await board.send(state("unbound", seq=s, rev=0))
            bind = (await board.wait_cmd("bind_session"))[0]
            assert bind == {"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound",
                            "nonce": bind["nonce"], "id": 1}
            pub = board.published()[0]
            assert pub.qos == 1 and pub.retain is False and pub.payload.endswith(b"\n")
            assert pub.payload.count(b"\n") == 1                               # the same bytes as the UART
            await be.wait_for(is_status("board_unbound"))
            await asyncio.sleep(0.3)
            assert len(board.cmds("bind_session")) == 1

            await board.send(state(bind["nonce"], seq=6))
            _, b = await be.wait_for(is_status("bound"))
            assert b == {"dir": "up", "bridge": "bound", "boot": bind["nonce"]}

            # down: unchanged keys/values/order
            down = {"v": 1, "kind": "cmd", "room": "Z.2.11b", "boot": bind["nonce"], "id": 2, "expect_rev": 1,
                    "action": "borrow", "role": "borrower", "session": "s-mira", "duration_s": 1200,
                    "note": "Grüße ✓"}
            await be.send_down(down)
            got = (await board.wait_cmd("borrow"))[0]
            assert got == down and list(got) == list(down)
            # up: the board's exact text is embedded
            line = ('{"v":1,"kind":"ack","boot":"%s","id":2,"ok":true,"reason":"accepted","seq":7,'
                    '"rev":2,"lease_id":"L3","zeta":0.0}' % bind["nonce"])
            await board.send(line)
            idx, msg = await be.wait_for(lambda m: m.get("frame", {}).get("kind") == "ack")
            assert ('"frame":' + line) in be.raw[idx]
            # several lines in one MQTT message, '#' diagnostics logged only
            await board.send(json.dumps(state(bind["nonce"], seq=8)) + "\n# diag from esp32\n"
                             + json.dumps(state(bind["nonce"], seq=9)) + "\n")
            await be.wait_for(lambda m: m.get("frame", {}).get("seq") == 9)
            assert [f["seq"] for f in be.frames()][-2:] == [8, 9]
            assert not any("diag" in m for m in be.msgs)
            log = read_log(bridge)
            assert "RX# # diag from esp32" in log and ' TX {"v":1,"kind":"cmd","room"' in log
            assert bridge.binds_sent == 1
    run(body())


def test_mqtt_binding_kept_across_broker_reconnect(tmp_path):
    async def body():
        async with mqtt_env(tmp_path) as (bridge, board, be, broker):
            await board.send(evt_boot(1))
            await board.send(state("unbound", seq=2, rev=0))
            bind = (await board.wait_cmd("bind_session"))[0]
            start = await broker_blip(broker, board, be)
            _, lost = next((i, m) for i, m in enumerate(be.msgs) if m.get("bridge") == "serial_lost")
            assert lost["link"] == "mqtt"
            for s in (3, 4, 5):                                  # same startup, seq still increasing
                await board.send(state("unbound", seq=s, rev=0))
            await be.wait_for(is_status("board_unbound"), start=start)
            await asyncio.sleep(0.4)
            assert len(board.cmds("bind_session")) == 1 and bridge.binds_sent == 1
            assert "same board startup after the link reconnect" in read_log(bridge)
            await board.send(state(bind["nonce"], seq=6))
            _, b = await be.wait_for(is_status("bound"), start=start)
            assert b == {"dir": "up", "bridge": "bound", "boot": bind["nonce"]}      # ours, not adopted
            # a blip while bound: adopt from the heartbeat, still no bind
            start = await broker_blip(broker, board, be)
            await board.send(state(bind["nonce"], seq=20, rev=3, st="LENT"))
            _, b = await be.wait_for(is_status("bound"), start=start)
            assert b.get("adopted") is True and len(board.cmds("bind_session")) == 1
            # the new broker session is clean: the old session's subscription/queue was not reused
            assert all(c["clean_session"] for c in broker.connects) and len(broker.connects) >= 3
    run(body())


def test_mqtt_new_startup_after_reconnect_rebinds(tmp_path):
    async def body():
        async with mqtt_env(tmp_path) as (bridge, board, be, broker):
            await board.send(evt_boot(1))
            for s in (2, 3, 4):
                await board.send(state("unbound", seq=s, rev=0))
            b1 = (await board.wait_cmd("bind_session"))[0]
            await broker_blip(broker, board, be)
            await board.send(state("unbound", seq=1, rev=0))     # Velxio simulation restarted
            b2 = (await board.wait_cmd("bind_session", count=2))[1]
            assert b1["nonce"] != b2["nonce"]
    run(body())


def test_mqtt_downlink_gating_and_rejects(tmp_path):
    async def body():
        async with mqtt_env(tmp_path) as (bridge, board, be, broker):
            await be.wait_for(is_status("connected"))
            old = {"v": 1, "kind": "cmd", "boot": BOOT, "id": 42, "action": "query_state"}
            await be.send_down(old)                                  # link up, session unknown: held
            await poll(lambda: len(bridge._down) == 1)
            await board.send(evt_boot(1))                            # reset: held cmd dropped (T16)
            bind = (await board.wait_cmd("bind_session"))[0]
            await be.send_down(dict(old, id=43))                     # while binding: rejected
            await be.send_down({"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound",
                                "nonce": "ff" * 16, "id": 1})        # never relayed
            await board.send(state(bind["nonce"], seq=2))
            await be.wait_for(is_status("bound", boot=bind["nonce"]))
            await be.send_down({"v": 1, "kind": "cmd", "boot": bind["nonce"], "id": 3, "action": "say",
                                "clip": "x" * 800})                  # > 768 bytes: never written
            ok = {"v": 1, "kind": "cmd", "boot": bind["nonce"], "id": 2, "action": "query_state"}
            await be.send_down(ok)
            await board.wait_cmd("query_state")
            await asyncio.sleep(0.3)
            assert [f.get("id") for f in board.cmds()] == [1, 2]
            assert bridge.stats["down_dropped"] == 1 and bridge.stats["down_rejected"] >= 3
    run(body())


def test_mqtt_retained_and_oversize_are_ignored(tmp_path):
    async def body():
        broker = await FakeMqttBroker().start()
        prefix = secrets.token_hex(8)
        up, _ = sb.mqtt_topics(prefix)
        # an old retained frame is waiting on the broker before the bridge subscribes
        await broker.inject(up, json.dumps(state("unbound", seq=1, rev=0)), retain=True)
        async with mqtt_env(tmp_path, broker=broker, prefix=prefix) as (bridge, board, be, _b):
            await poll(lambda: bridge.stats["rx_ignored"] >= 1)
            await asyncio.sleep(0.3)
            assert board.cmds("bind_session") == [] and be.frames() == []
            await board.send(state(BOOT, seq=2))
            await be.wait_for(is_status("bound", boot=BOOT))
            big = json.dumps(dict(state(BOOT, seq=3), pad="x" * 800))
            await board.send(big)
            await board.send("z" * 9000)                              # > 8 KB: discarded without the text
            await board.send(state(BOOT, seq=4))
            await be.wait_for(lambda m: m.get("frame", {}).get("seq") == 4)
            assert [f["seq"] for f in be.frames()] == [2, 4]
            log = read_log(bridge)
            assert "ignored a retained MQTT message" in log
            assert "dropped a board frame of" in log and "<discarded line longer than 8192 bytes>" in log
    run(body())


def test_mqtt_broker_refusal_and_unreachable_are_reported_and_retried(tmp_path):
    async def body():
        broker = await FakeMqttBroker().start()
        broker.refuse_rc = 5                                         # not authorised
        async with mqtt_env(tmp_path, broker=broker, backend=False, wait_sub=False) as (bridge, board, be, _b):
            await poll(lambda: len(broker.connects) >= 2, timeout=10)
            await poll(lambda: "refused the connection" in read_log(bridge), timeout=5)
            assert "cannot connect to the MQTT broker" in read_log(bridge)
        cfg = sb.Config(board_mode="mqtt", board_target="127.0.0.1:1", topic_prefix="ab" * 8, backend_url=None,
                        log_dir=tmp_path / "logs2", retry_s=0.1, echo=False)
        bridge = sb.Bridge(cfg)
        task = asyncio.create_task(bridge.run())
        try:
            await poll(lambda: bridge.stats["board_open_fail"] >= 2, timeout=20)
            assert "cannot connect to the MQTT broker 127.0.0.1:1" in read_log(bridge)
        finally:
            task.cancel()
            with contextlib.suppress(BaseException):
                await task
    run(body(), timeout=60)


def test_mqtt_with_a_real_paho_board_client(tmp_path):
    """The board side as a real MQTT client (QoS 0 publish, like an ESP32 PubSubClient)."""
    import paho.mqtt.client as mqtt

    async def body():
        async with mqtt_env(tmp_path) as (bridge, board, be, broker):
            got: list[bytes] = []
            subscribed = threading.Event()
            c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="esp32-test-board", clean_session=True)
            c.on_message = lambda cl, ud, m: got.append(bytes(m.payload))
            c.on_subscribe = lambda *a: subscribed.set()
            c.connect("127.0.0.1", broker.port, 20)
            c.loop_start()
            try:
                c.subscribe(board.down, qos=0)       # subscribe to <p>/down BEFORE publishing evt boot
                await asyncio.get_running_loop().run_in_executor(None, subscribed.wait, 5)

                def pub(obj):
                    c.publish(board.up, json.dumps(obj), qos=0, retain=False)

                pub(evt_boot(1))
                pub(state("unbound", seq=2, rev=0))
                await poll(lambda: any(b'"bind_session"' in p for p in got), timeout=5)
                bind = json.loads([p for p in got if b'"bind_session"' in p][0])
                pub(state(bind["nonce"], seq=3))
                await be.wait_for(is_status("bound", boot=bind["nonce"]))
                cmd = {"v": 1, "kind": "cmd", "boot": bind["nonce"], "id": 2, "action": "query_state"}
                await be.send_down(cmd)
                await poll(lambda: any(b'"query_state"' in p for p in got), timeout=5)
                assert json.loads([p for p in got if b'"query_state"' in p][0]) == cmd
                assert len([p for p in got if b'"bind_session"' in p]) == 1
            finally:
                c.disconnect()
                c.loop_stop()
    run(body())


def test_mqtt_cli_subprocess(tmp_path):
    async def body():
        broker = await FakeMqttBroker().start()
        prefix = secrets.token_hex(8)
        board = InjectBoard(broker, prefix)
        env = {k: v for k, v in os.environ.items() if k not in ("BRIDGE_TOKEN", "BRIDGE_BACKEND",
                                                                "MQTT_USERNAME", "MQTT_PASSWORD")}
        env["PYTHONIOENCODING"] = "utf-8"
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(BRIDGE_PY), "--mqtt", broker.target, "--topic-prefix", prefix, "--no-backend",
            "--env-file", str(tmp_path / "none.env"), "--log-dir", str(tmp_path / "logs"), "--retry-s", "0.3",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env)
        try:
            await poll(lambda: broker.subscribed(board.up), timeout=20)
            await board.send(evt_boot(1))
            bind = (await board.wait_cmd("bind_session"))[0]
            await board.send(state(bind["nonce"], seq=2))
            await asyncio.sleep(0.5)
        finally:
            proc.terminate()
            out, _ = await proc.communicate()
            await broker.close()
        text = out.decode("utf-8", errors="replace")
        assert "board BOUND boot=" + bind["nonce"] in text and "HB  seq=2" in text
        assert f"bridge {sb.BRIDGE_VERSION} (CONTRACTS v1.2) | board: mqtt {broker.target} topic prefix {prefix}" in text
        assert "public broker" not in text                            # loopback broker: no public notice
    run(body(), timeout=60)


def test_mqtt_probe_reports_broker_round_trip_and_never_publishes(tmp_path, monkeypatch, capsys):
    import http.server

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(204)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(sb, "load_dotenv", lambda paths: [])

    async def body():
        broker = await FakeMqttBroker().start()
        prefix = secrets.token_hex(8)
        board = InjectBoard(broker, prefix)
        try:
            cfg = sb.build_config(sb.parse_args([
                "--probe", f"http://127.0.0.1:{srv.server_port}/", "--no-backend", "--mqtt", broker.target,
                "--topic-prefix", prefix, "--probe-listen-s", "1.5", "--log-dir", str(tmp_path / "logs")]))
            task = asyncio.create_task(sb.run_probe(cfg))
            await poll(lambda: broker.subscribed(board.up), timeout=10)
            await board.send(evt_boot(1))
            await board.send(state("unbound", seq=2, rev=0))
            rc = await task
            ids = [c["client_id"] for c in broker.connects]
            return rc, ids, board.published()
        finally:
            await broker.close()

    try:
        rc, ids, down = run(body())
    finally:
        srv.shutdown()
        srv.server_close()
    out = capsys.readouterr().out
    assert rc == 0, out
    assert down == []                                                 # the probe never publishes / binds
    assert ids and all(i.startswith("pr-") for i in ids)              # does not take over a bridge's id
    assert "broker connect+subscribe" in out and "2 line(s)" in out and "PROBE OK" in out


# --------------------------------------------------------------------------- config / units
def test_mqtt_config_validation_and_public_broker_notice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sb, "load_dotenv", lambda paths: [])
    for k in ("BRIDGE_TOKEN", "BRIDGE_BACKEND", "MQTT_USERNAME", "MQTT_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    cfg_of = lambda *a: sb.build_config(sb.parse_args(list(a) + ["--log-dir", str(tmp_path)]))   # noqa: E731
    pub = "--allow-public-broker"
    with pytest.raises(SystemExit):
        cfg_of("--mqtt", "broker.hivemq.com:1883", pub, "--no-backend")                    # no prefix
    for bad in ("a/#", "a/+/b", "/lead", "trail/", "$SYS", "a//b"):
        with pytest.raises(SystemExit):
            cfg_of("--mqtt", "broker.hivemq.com", pub, "--topic-prefix", bad, "--no-backend")
    with pytest.raises(SystemExit):
        cfg_of("--serial", "COM4", "--topic-prefix", "abc", "--no-backend")                # prefix without --mqtt
    with pytest.raises(SystemExit):
        cfg_of("--serial", "COM4", pub, "--no-backend")                                    # flag without --mqtt
    rnd = secrets.token_hex(8)
    # security review: a public broker is outside the CONTRACTS 12.3 trust model -> refused without the flag
    with pytest.raises(SystemExit) as ex:
        cfg_of("--mqtt", "broker.hivemq.com:1883", "--topic-prefix", rnd, "--local")
    assert "--allow-public-broker" in str(ex.value) and "trust model" in str(ex.value)
    cfg = cfg_of("--mqtt", "broker.hivemq.com:1883", pub, "--topic-prefix", rnd, "--local")
    assert cfg.board_mode == "mqtt" and cfg.board_target == "broker.hivemq.com:1883" and cfg.topic_prefix == rnd
    assert sb.PUBLIC_BROKER_NOTICE in cfg.notes and any("inject commands" in n for n in cfg.notes)
    assert "no personal data is sent" in sb.PUBLIC_BROKER_NOTICE
    with pytest.raises(SystemExit) as ex:                                                  # guessable prefix
        cfg_of("--mqtt", "broker.hivemq.com", pub, "--topic-prefix", "room", "--no-backend")
    assert "16 random hex" in str(ex.value)
    cfg = cfg_of("--mqtt", "broker.hivemq.com", pub, "--mqtt-tls", "--topic-prefix", rnd, "--no-backend")
    assert cfg.board_target == "broker.hivemq.com:8883" and cfg.mqtt_tls
    cfg = cfg_of("--mqtt", "127.0.0.1:1884", "--topic-prefix", "x", "--no-backend")
    assert cfg.notes == []                                                                 # local broker
    monkeypatch.setenv("MQTT_USERNAME", "u1")
    monkeypatch.setenv("MQTT_PASSWORD", "p@ss")
    cfg = cfg_of("--mqtt", "h.example:1883", pub, "--topic-prefix", rnd, "--no-backend")
    assert cfg.mqtt_username == "u1" and cfg.mqtt_password == "p@ss"
    assert sb.main(["--new-topic-prefix"]) == 0
    assert re.fullmatch(r"[0-9a-f]{16}\n", capsys.readouterr().out)


def test_mqtt_units():
    assert sb.parse_mqtt_target("broker.hivemq.com") == ("broker.hivemq.com", 1883)
    assert sb.parse_mqtt_target("broker.hivemq.com", tls=True) == ("broker.hivemq.com", 8883)
    assert sb.parse_mqtt_target("mqtt://h:1884") == ("h", 1884)
    assert sb.parse_mqtt_target("[::1]:1885") == ("::1", 1885)
    with pytest.raises(ValueError):
        sb.parse_mqtt_target("h:abc")
    assert sb.mqtt_topics("p1") == ("p1/up", "p1/down")
    a, b = sb.mqtt_client_id("p1"), sb.mqtt_client_id("p2")
    assert a != b and a == sb.mqtt_client_id("p1") and a.startswith("br-") and "p1" not in a
    assert sb.mqtt_client_id("p1", "pr").startswith("pr-")
    assert sb.prefix_looks_random(secrets.token_hex(8)) and not sb.prefix_looks_random("demo-room")
    assert sb.is_private_host("127.0.0.1") and sb.is_private_host("192.168.1.5") and not sb.is_private_host(
        "broker.hivemq.com")
    assert topic_matches("a/+/c", "a/b/c") and topic_matches("a/#", "a/b/c") and not topic_matches("a/b", "a/b/c")


def test_mqtt_password_is_masked_in_logs(tmp_path):
    async def body():
        broker = await FakeMqttBroker().start()
        prefix = secrets.token_hex(8)
        cfg = sb.Config(board_mode="mqtt", board_target=broker.target, topic_prefix=prefix, backend_url=None,
                        log_dir=tmp_path / "logs", retry_s=0.2, echo=False, mqtt_username="demo-user",
                        mqtt_password="very-secret-pw-77")
        bridge = sb.Bridge(cfg)
        task = asyncio.create_task(bridge.run())
        try:
            await poll(lambda: broker.subscribed(f"{prefix}/up"), timeout=10)
            assert broker.connects[0]["username"] == "demo-user"
            assert broker.connects[0]["password"] == "very-secret-pw-77"
            bridge.log.write("BR", "echo very-secret-pw-77")
            assert "very-secret-pw-77" not in read_log(bridge)
        finally:
            task.cancel()
            with contextlib.suppress(BaseException):
                await task
            await broker.close()
    run(body())
