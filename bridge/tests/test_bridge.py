"""Bridge tests: fake board (TCP, like sim/) + fake backend (WebSocket). CONTRACTS 1, 4a, 6."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import sys
from pathlib import Path

import pytest

import serial_bridge as sb
from fakes import FakeBackend, FakeBoard, evt_boot, poll, state

BOOT = "9f2c" + "ab" * 14      # 32 hex: a board that is already bound
BRIDGE_PY = Path(__file__).resolve().parent.parent / "serial_bridge.py"


def run(coro, timeout: float = 40):
    return asyncio.run(asyncio.wait_for(coro, timeout))


@contextlib.asynccontextmanager
async def bridge_env(tmp_path, *, mode="tcp", target=None, backend=True, token=None, forward_diag=False):
    board = await FakeBoard().start()
    be = await FakeBackend().start() if backend else None
    url = sb.apply_token(be.url, token) if be else None
    if target is None:
        target = f"127.0.0.1:{board.port}" if mode == "tcp" else f"socket://127.0.0.1:{board.port}"
    cfg = sb.Config(board_mode=mode, board_target=target, backend_url=url, log_dir=tmp_path / "logs",
                    token=token, retry_s=0.2, ws_backoff_initial=0.05, ws_backoff_max=0.2,
                    forward_diag=forward_diag, echo=False)
    bridge = sb.Bridge(cfg)
    task = asyncio.create_task(bridge.run())
    try:
        yield bridge, board, be
    finally:
        task.cancel()
        with contextlib.suppress(BaseException):
            await task
        await board.close()
        if be:
            await be.close()


def is_status(status, **kw):
    return lambda m: m.get("bridge") == status and all(m.get(k) == v for k, v in kw.items())


async def bind_board(board, be):
    """Board boots unbound -> bridge binds -> board reports the nonce. Returns the nonce."""
    await board.send(evt_boot(0))
    await board.send(state("unbound", seq=1, rev=0))
    bind = (await board.wait_cmd("bind_session"))[0]
    await board.send(state(bind["nonce"], seq=2))
    await be.wait_for(is_status("bound", boot=bind["nonce"]))
    return bind["nonce"]


def read_log(bridge) -> str:
    return Path(bridge.log.path).read_text(encoding="utf-8")


# --------------------------------------------------------------------------- binding (4a)
def test_unbound_boot_binds_exactly_once(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await be.wait_for(is_status("connected"))
            await board.send(evt_boot(0))
            for i in range(1, 4):
                await board.send(state("unbound", seq=i, rev=0))
            bind = (await board.wait_cmd("bind_session"))[0]
            assert bind == {"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound",
                            "nonce": bind["nonce"], "id": 1}
            assert re.fullmatch(r"[0-9a-f]{32}", bind["nonce"])
            await be.wait_for(is_status("board_unbound"))
            # more unbound heartbeats while waiting: still exactly one bind_session
            for i in range(4, 9):
                await board.send(state("unbound", seq=i, rev=0))
            await asyncio.sleep(0.5)
            assert len(board.rx) == 1 and board.cmds("bind_session") == [bind]
            assert be.bridge_msgs("bound") == []
            # board accepted: its heartbeat now carries the nonce
            await board.send(state(bind["nonce"], seq=9))
            i_bound, bound = await be.wait_for(is_status("bound"))
            assert bound == {"dir": "up", "bridge": "bound", "boot": bind["nonce"]}
            i_unbound, _ = be.find(is_status("board_unbound"))
            assert i_unbound < i_bound
            # bound heartbeats never trigger another bind
            for i in range(10, 13):
                await board.send(state(bind["nonce"], seq=i))
            await poll(lambda: len(be.frames()) == 1 + 3 + 5 + 1 + 3)
            await asyncio.sleep(0.2)
            assert len(board.rx) == 1
            # every board frame went up, including the evt boot
            kinds = [(f["kind"], f.get("type")) for f in be.frames()]
            assert kinds[0] == ("evt", "boot") and len(be.frames()) == 1 + 3 + 5 + 1 + 3
            assert bridge.binds_sent == 1
    run(body())


def test_new_startup_starts_a_new_binding_cycle(tmp_path):
    """Board resets again (evt boot) before/after binding, or a bound board falls back to unbound."""
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(evt_boot(0))
            b1 = (await board.wait_cmd("bind_session"))[0]
            await board.send(evt_boot(0))                 # second startup while binding
            b2 = (await board.wait_cmd("bind_session", count=2))[1]
            assert b1["nonce"] != b2["nonce"]
            await board.send(state(b2["nonce"], seq=1))
            await be.wait_for(is_status("bound", boot=b2["nonce"]))
            # reset without an evt boot line reaching us: heartbeat says unbound again
            await board.send(state("unbound", seq=1, rev=0))
            b3 = (await board.wait_cmd("bind_session", count=3))[2]
            assert len({b1["nonce"], b2["nonce"], b3["nonce"]}) == 3
            assert len(be.bridge_msgs("board_unbound")) == 3
    run(body())


def test_downlink_queue_dropped_on_unbound_T16(tmp_path):
    """A command queued before the reset can never reach the rebound board."""
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await be.wait_for(is_status("connected"))
            # link up, no frame seen yet: the bridge holds commands until it knows the session
            old = {"v": 1, "kind": "cmd", "room": "Z.2.11b", "boot": BOOT, "id": 42, "expect_rev": 18,
                   "action": "borrow", "role": "borrower", "session": "s-mira", "duration_s": 1200}
            await be.send_down(old)
            await poll(lambda: len(bridge._down) == 1)
            assert board.rx == []
            await board.send(evt_boot(0))
            bind = (await board.wait_cmd("bind_session"))[0]
            assert len(bridge._down) == 0
            # commands arriving while unbound/binding are discarded too
            await be.send_down(dict(old, id=43))
            await asyncio.sleep(0.3)
            assert [f["action"] for f in board.cmds()] == ["bind_session"]
            # once bound, new commands (for the new boot) flow
            await board.send(state(bind["nonce"], seq=1))
            await be.wait_for(is_status("bound", boot=bind["nonce"]))
            new = {"v": 1, "kind": "cmd", "room": "Z.2.11b", "boot": bind["nonce"], "id": 2,
                   "action": "query_state", "role": "director"}
            await be.send_down(new)
            got = await board.wait_cmd("query_state")
            assert got == [new]
            assert [f.get("id") for f in board.cmds()] == [1, 2]     # 42 / 43 never written
            assert bridge.stats["down_dropped"] == 1 and bridge.stats["down_rejected"] >= 1
    run(body())


def test_queue_drop_unit_when_board_resets_with_pending_commands(tmp_path):
    async def body():
        cfg = sb.Config(board_mode="tcp", board_target="127.0.0.1:1", backend_url=None,
                        log_dir=tmp_path / "logs", echo=False)
        bridge = sb.Bridge(cfg)
        bridge.bind_state, bridge.boot = sb.S_BOUND, BOOT
        bridge._down.extend(['{"id":5}', '{"id":6}'])          # pending, not yet written
        await bridge._on_board_frame(evt_boot(0), json.dumps(evt_boot(0)), sb.now_ms())
        assert len(bridge._down) == 0 and bridge.bind_state == sb.S_BINDING
        assert bridge.stats["down_dropped"] == 2
        bridge.log.close()
    run(body())


def test_adopt_already_bound_board_on_reconnect(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            nonce = await bind_board(board, be)
            assert len(board.rx) == 1
            # serial/TCP link drops; the board keeps running with its session
            rx_before = len(board.rx)
            await board.drop()
            i_lost, _ = await be.wait_for(is_status("serial_lost", boot=nonce))
            await board.accept()                               # bridge retries every retry_s
            start = i_lost + 1
            await be.wait_for(is_status("connected"), start=start)
            await board.send(state(nonce, seq=50, rev=7, st="LENT"))
            _, b = await be.wait_for(is_status("bound"), start=start)
            assert b == {"dir": "up", "bridge": "bound", "boot": nonce, "adopted": True}
            await asyncio.sleep(0.4)
            assert len(board.rx) == rx_before                  # no bind_session, nothing invented
            assert bridge.binds_sent == 1
            # commands for the adopted session pass through
            cmd = {"v": 1, "kind": "cmd", "boot": nonce, "id": 7, "expect_rev": 7, "action": "owner_arrived",
                   "role": "owner"}
            await be.send_down(cmd)
            assert (await board.wait_cmd("owner_arrived")) == [cmd]
    run(body())


def test_adopt_on_first_connect_to_bound_board(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(state(BOOT, seq=300, rev=40, st="FREE"))
            _, b = await be.wait_for(is_status("bound"))
            assert b == {"dir": "up", "bridge": "bound", "boot": BOOT, "adopted": True}
            await board.send(state(BOOT, seq=301, rev=40, st="FREE"))
            await asyncio.sleep(0.4)
            assert board.rx == [] and bridge.binds_sent == 0
    run(body())


def test_bound_to_other_boot_after_reconnect_drops_stale_queue(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(state(BOOT, seq=1))
            await be.wait_for(is_status("bound", boot=BOOT))
            await board.drop()
            i_lost, _ = await be.wait_for(is_status("serial_lost"))
            await board.accept()
            await be.wait_for(is_status("connected"), start=i_lost + 1)
            await be.send_down({"v": 1, "kind": "cmd", "boot": BOOT, "id": 9, "action": "query_state"})
            await poll(lambda: len(bridge._down) == 1)
            other = "cd" * 16          # board was reset + bound elsewhere while we were away
            await board.send(state(other, seq=1))
            await be.wait_for(is_status("bound", boot=other, adopted=True))
            await asyncio.sleep(0.3)
            assert board.rx == [] and len(bridge._down) == 0
    run(body())


# --------------------------------------------------------------------------- pass-through (6)
def test_pass_through_unchanged_both_directions(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(state(BOOT, seq=1))
            await be.wait_for(is_status("bound", boot=BOOT))
            down = {"v": 1, "kind": "cmd", "room": "Z.2.11b", "boot": BOOT, "id": 42, "expect_rev": 18,
                    "action": "borrow", "role": "borrower", "session": "s-mira", "duration_s": 1200,
                    "zz_note": "Grüße ✓", "nested": {"b": 2, "a": [1, 2.5, None, True]}}
            await be.send_down(down)
            await board.wait_cmd("borrow")
            raw = board.rx[-1]
            assert raw.endswith(b"\n") and raw.count(b"\n") == 1
            got = json.loads(raw)
            assert got == down and list(got) == list(down) and list(got["nested"]) == ["b", "a"]
            # up: the board's exact text is embedded unchanged (e.g. 0.0 stays 0.0, key order kept)
            line = ('{"v":1,"kind":"ack","boot":"%s","id":42,"ok":true,"reason":"accepted",'
                    '"seq":82,"rev":19,"lease_id":"L3","zeta":0.0,"alpha":1}' % BOOT)
            await board.send(line)
            idx, msg = await be.wait_for(lambda m: m.get("frame", {}).get("kind") == "ack")
            assert set(msg) == {"dir", "rx_ts", "frame"} and msg["dir"] == "up"
            assert isinstance(msg["rx_ts"], int) and abs(msg["rx_ts"] - sb.now_ms()) < 10_000
            assert msg["frame"] == json.loads(line)
            assert ('"frame":' + line) in be.raw[idx]
    run(body())


def test_invalid_downlink_frames_never_written(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(state(BOOT, seq=1))
            await be.wait_for(is_status("bound", boot=BOOT))
            # the bridge owns binding: a backend bind_session is never relayed
            await be.send_down({"v": 1, "kind": "cmd", "action": "bind_session", "boot": "unbound",
                                "nonce": "ff" * 16, "id": 1})
            await be.send_down({"v": 1, "kind": "state", "boot": BOOT})          # host sends cmd only
            await be.send_down({"v": 1, "kind": "cmd", "boot": BOOT, "id": 3, "action": "say",
                                "clip": "x" * 800})                             # > 768 bytes
            await be.ws.send("not json")
            await be.ws.send(json.dumps({"dir": "up", "frame": {"kind": "cmd"}}))
            ok = {"v": 1, "kind": "cmd", "boot": BOOT, "id": 4, "action": "query_state"}
            await be.send_down(ok)
            await board.wait_cmd("query_state")
            await asyncio.sleep(0.2)
            assert board.cmds() == [ok]
    run(body())


# --------------------------------------------------------------------------- diagnostics (1)
def test_diagnostics_and_junk_not_forwarded_as_frames(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await be.wait_for(is_status("connected"))
            await board.send("# cm55 up, u55 ready, frame period 92 ms")
            await board.send("random boot banner")
            await board.send("{not json")
            await board.send("[1,2,3]")
            await board.send_raw(b"\r\n\x00\n")
            await board.send(state(BOOT, seq=1))
            await be.wait_for(lambda m: "frame" in m)
            await asyncio.sleep(0.2)
            assert be.frames() == [state(BOOT, seq=1)]
            assert not any("diag" in m for m in be.msgs)
            log = read_log(bridge)
            assert "RX# # cm55 up, u55 ready, frame period 92 ms" in log
            assert "RX? random boot banner" in log and "RX? {not json" in log and "RX? [1,2,3]" in log
            assert " RX " + json.dumps(state(BOOT, seq=1)) + "\n" in log     # raw board line, verbatim
    run(body())


def test_forward_diag_option(tmp_path):
    async def body():
        async with bridge_env(tmp_path, forward_diag=True) as (bridge, board, be):
            await board.accept()
            await board.send("# hello from CM55")
            _, m = await be.wait_for(lambda m: "diag" in m)
            assert m["dir"] == "up" and m["diag"] == "# hello from CM55" and isinstance(m["rx_ts"], int)
            assert "frame" not in m
    run(body())


# --------------------------------------------------------------------------- backend link (6)
def test_ws_reconnect_buffers_and_snapshot_token_masked(tmp_path):
    token = "s3cr3t-token-value-123"

    async def body():
        async with bridge_env(tmp_path, token=token) as (bridge, board, be):
            await board.accept()
            await board.send(state(BOOT, seq=1))
            await be.wait_for(is_status("bound", boot=BOOT))
            await be.wait_for(lambda m: m.get("frame", {}).get("seq") == 1)
            # the token rides in the Authorization header, never in the URL (access logs print URLs)
            assert be.auth[0] == f"Bearer {token}" and "token=" not in be.paths[0]
            # backend goes away and refuses reconnects for a while
            be.reject_status = 503
            await be.kick()
            await poll(lambda: be.rejected >= 2, timeout=5)    # retried with backoff
            await poll(lambda: not bridge.ws_connected)
            start = len(be.msgs)
            for i in range(2, 5):
                await board.send(state(BOOT, seq=i))           # buffered while the backend is down
            await asyncio.sleep(0.2)
            be.reject_status = None
            await poll(lambda: len(be.paths) >= 2, timeout=5)
            _, snap = await be.wait_for(is_status("bound", boot=BOOT), start=start)
            seqs = [m["frame"]["seq"] for m in be.msgs[start:] if "frame" in m]
            assert seqs[:3] == [2, 3, 4]                       # buffered frames delivered in order
            # downlink works on the new connection
            cmd = {"v": 1, "kind": "cmd", "boot": BOOT, "id": 11, "action": "query_state"}
            await be.send_down(cmd)
            assert (await board.wait_cmd("query_state")) == [cmd]
            log = read_log(bridge)
            assert token not in log and be.auth[-1] == f"Bearer {token}"
    run(body())


def test_ws_http_401_is_reported_and_retried(tmp_path):
    async def body():
        async with bridge_env(tmp_path, token="wrong") as (bridge, board, be):
            be.reject_status = 401
            await poll(lambda: be.rejected >= 2, timeout=5)
            await asyncio.sleep(0.1)
            assert "HTTP 401 (check BRIDGE_TOKEN)" in read_log(bridge)
    run(body())


# --------------------------------------------------------------------------- serial path
def test_serial_path_via_pyserial_socket_url(tmp_path):
    """Same flow through SerialBoardLink (pyserial + reader thread), using pyserial's socket:// URL."""
    async def body():
        async with bridge_env(tmp_path, mode="serial") as (bridge, board, be):
            await board.accept()
            await be.wait_for(is_status("connected"))
            # a frame split across writes must be reassembled
            line = json.dumps(evt_boot(0)).encode()
            await board.send_raw(line[:10])
            await asyncio.sleep(0.15)
            await board.send_raw(line[10:] + b"\n")
            bind = (await board.wait_cmd("bind_session"))[0]
            await board.send(state(bind["nonce"], seq=1))
            await be.wait_for(is_status("bound", boot=bind["nonce"]))
            await board.drop()
            await be.wait_for(is_status("serial_lost"))
    run(body())


class _BusyPort:
    def __init__(self, exc):
        self._exc = exc
        for a in ("baudrate", "bytesize", "parity", "stopbits", "xonxoff", "rtscts", "dsrdtr",
                  "timeout", "write_timeout"):
            setattr(self, a, None)

    def open(self):
        raise self._exc


@pytest.mark.parametrize("err,expected", [
    ("could not open port 'COM4': PermissionError(13, 'Access is denied.', None, 5)",
     "COM4 is busy (access denied). Close Tera Term / any app using COM4, then retry."),
    ("could not open port 'COM4': FileNotFoundError(2, 'The system cannot find the file specified.', None, 2)",
     "COM4 not found."),
])
def test_serial_busy_or_missing_message_and_retry(tmp_path, monkeypatch, capsys, err, expected):
    import serial
    calls = []

    def fake_for_url(url, *a, **kw):
        calls.append(url)
        return _BusyPort(serial.SerialException(err))

    monkeypatch.setattr(serial, "serial_for_url", fake_for_url)

    async def body():
        cfg = sb.Config(board_mode="serial", board_target="COM4", backend_url=None,
                        log_dir=tmp_path / "logs", retry_s=0.1, echo=True)
        bridge = sb.Bridge(cfg)
        task = asyncio.create_task(bridge.run())
        await poll(lambda: len(calls) >= 3, timeout=5)
        task.cancel()
        with contextlib.suppress(BaseException):
            await task

    run(body())
    out = capsys.readouterr().out
    assert out.count(expected) >= 2
    assert calls[:3] == ["COM4"] * 3


# --------------------------------------------------------------------------- tcp-listen alternative
def test_tcp_listen_mode_one_board_at_a_time(tmp_path):
    async def body():
        be = await FakeBackend().start()
        cfg = sb.Config(board_mode="tcp-listen", board_target="127.0.0.1:0", backend_url=be.url,
                        log_dir=tmp_path / "logs", retry_s=0.2, ws_backoff_initial=0.05, echo=False)
        bridge = sb.Bridge(cfg)
        task = asyncio.create_task(bridge.run())
        try:
            await poll(lambda: bridge._listener is not None and bridge._listener._server is not None)
            port = bridge._listener.port
            r, w = await asyncio.open_connection("127.0.0.1", port)
            w.write((json.dumps(evt_boot(0)) + "\n").encode())
            await w.drain()
            bind = json.loads(await asyncio.wait_for(r.readline(), 3))
            assert bind["action"] == "bind_session"
            r2, w2 = await asyncio.open_connection("127.0.0.1", port)   # a second board is refused
            assert await asyncio.wait_for(r2.read(), 3) == b""
            w2.close()
            w.write((json.dumps(state(bind["nonce"])) + "\n").encode())
            await w.drain()
            await be.wait_for(is_status("bound", boot=bind["nonce"]))
            w.close()
            await be.wait_for(is_status("serial_lost"))
        finally:
            task.cancel()
            with contextlib.suppress(BaseException):
                await task
            await be.close()
    run(body())


# --------------------------------------------------------------------------- framing + config units
def test_line_splitter_chunks_and_oversize():
    s = sb.LineSplitter(cap=16)
    assert s.feed(b'{"a":') == []
    assert s.feed(b'1}\n{"b":2}\npart') == [b'{"a":1}', b'{"b":2}']
    assert s.feed(b"ial\n") == [b"partial"]
    out = s.feed(b"x" * 40)
    assert out == [sb.OVERSIZE]
    assert s.feed(b"yyyy\nok\n") == [b"ok"]            # tail of the long line is discarded


def test_config_local_token_and_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(sb, "load_dotenv", lambda paths: [])
    monkeypatch.delenv("BRIDGE_TOKEN", raising=False)
    monkeypatch.delenv("BRIDGE_BACKEND", raising=False)
    cfg = sb.build_config(sb.parse_args(["--serial", "COM4", "--local"]))
    assert cfg.backend_url == "ws://127.0.0.1:8000/ws/bridge" and cfg.board_mode == "serial"
    with pytest.raises(SystemExit):
        sb.build_config(sb.parse_args(["--serial", "COM4", "--backend", "wss://example.org/ws/bridge"]))
    with pytest.raises(SystemExit):
        sb.build_config(sb.parse_args(["--tcp", "127.0.0.1:7001"]))
    with pytest.raises(SystemExit):
        sb.build_config(sb.parse_args(["--tcp", "127.0.0.1:7001", "--backend", "http://x/ws/bridge"]))
    monkeypatch.setenv("BRIDGE_TOKEN", "t0k")
    cfg = sb.build_config(sb.parse_args(["--tcp", "127.0.0.1:7001", "--backend", "wss://example.org/ws/bridge"]))
    assert cfg.backend_url == "wss://example.org/ws/bridge" and cfg.token == "t0k" and not cfg.token_in_url
    assert sb.ws_target(cfg.backend_url, cfg.token) == (
        "wss://example.org/ws/bridge", {"additional_headers": {"Authorization": "Bearer t0k"}})
    cfg = sb.build_config(sb.parse_args(["--tcp", "127.0.0.1:7001", "--local"]))
    assert cfg.backend_url == "ws://127.0.0.1:8000/ws/bridge" and cfg.token == "t0k"
    # a token typed into the URL moves to the header too; --token-in-url keeps the old form
    cfg = sb.build_config(sb.parse_args(["--tcp", "127.0.0.1:7001", "--backend", "ws://h.example/ws/bridge?token=u1"]))
    assert cfg.backend_url == "ws://h.example/ws/bridge" and cfg.token == "u1"
    cfg = sb.build_config(sb.parse_args(["--tcp", "127.0.0.1:7001", "--local", "--token-in-url"]))
    assert cfg.backend_url == "ws://127.0.0.1:8000/ws/bridge?token=t0k" and cfg.token_in_url
    assert sb.ws_target(cfg.backend_url, cfg.token, True) == (cfg.backend_url, {})
    cfg = sb.build_config(sb.parse_args(["--tcp", "127.0.0.1:7001", "--no-backend"]))
    assert cfg.backend_url is None


def test_dotenv_loader(tmp_path, monkeypatch):
    monkeypatch.delenv("BRIDGE_TOKEN", raising=False)
    p = tmp_path / ".env"
    p.write_text('# comment\nBRIDGE_TOKEN="abc def"\nexport OTHER_X=1\n', encoding="utf-8")
    assert sb.load_dotenv([p]) == [p]
    assert os.environ["BRIDGE_TOKEN"] == "abc def" and os.environ["OTHER_X"] == "1"
    monkeypatch.delenv("OTHER_X")


# --------------------------------------------------------------------------- the real CLI
def test_cli_end_to_end_subprocess(tmp_path):
    async def body():
        board = await FakeBoard().start()
        be = await FakeBackend().start()
        envf = tmp_path / "test.env"
        envf.write_text("BRIDGE_TOKEN=from-dotenv-file\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("BRIDGE_TOKEN", "BRIDGE_BACKEND")}
        env["PYTHONIOENCODING"] = "utf-8"
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(BRIDGE_PY), "--tcp", f"127.0.0.1:{board.port}", "--backend", be.url,
            "--env-file", str(envf), "--log-dir", str(tmp_path / "logs"), "--retry-s", "0.3",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env)
        try:
            await board.accept(timeout=15)
            await poll(lambda: be.paths, timeout=15)
            assert be.auth[0] == "Bearer from-dotenv-file" and "token=" not in be.paths[0]
            nonce = await bind_board(board, be)
            await board.send("# diag line")
        finally:
            proc.terminate()
            out, _ = await proc.communicate()
            await board.close()
            await be.close()
        text = out.decode("utf-8", errors="replace")
        assert "board BOUND boot=" + nonce in text and "HB  seq=2" in text
        logs = list((tmp_path / "logs").glob("bridge-*.log"))
        assert len(logs) == 1
        log = logs[0].read_text(encoding="utf-8")
        assert '"action":"bind_session"' in log and " TX " in log and " RX " in log
        assert "from-dotenv-file" not in log and "from-dotenv-file" not in text
    run(body(), timeout=60)
