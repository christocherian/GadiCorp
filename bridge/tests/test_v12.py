"""Bridge v1.2 tests: the v1.0.2 review fixes (binding kept across a link reconnect for the same
startup, no second bind, >768-byte frames dropped, COM4-busy guidance, version strings) and --probe."""
from __future__ import annotations

import asyncio
import contextlib
import http.server
import json
import os
import sys
import threading
from pathlib import Path

import pytest

import serial_bridge as sb
from fakes import FakeBackend, FakeBoard, evt_boot, poll, state

BOOT = "9f2c" + "ab" * 14
BRIDGE_PY = Path(__file__).resolve().parent.parent / "serial_bridge.py"


def run(coro, timeout: float = 40):
    return asyncio.run(asyncio.wait_for(coro, timeout))


def is_status(status, **kw):
    return lambda m: m.get("bridge") == status and all(m.get(k) == v for k, v in kw.items())


def read_log(bridge) -> str:
    return Path(bridge.log.path).read_text(encoding="utf-8")


@contextlib.asynccontextmanager
async def bridge_env(tmp_path, backend=True):
    board = await FakeBoard().start()
    be = await FakeBackend().start() if backend else None
    cfg = sb.Config(board_mode="tcp", board_target=f"127.0.0.1:{board.port}", backend_url=be.url if be else None,
                    log_dir=tmp_path / "logs", retry_s=0.2, ws_backoff_initial=0.05, ws_backoff_max=0.2, echo=False)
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


async def reconnect(board, be):
    """Drop the board link (USB blip / socket reset) and wait for the bridge to come back."""
    await board.drop()
    i_lost, _ = await be.wait_for(is_status("serial_lost"))
    await board.accept()
    await be.wait_for(is_status("connected"), start=i_lost + 1)
    return i_lost + 1


# --------------------------------------------------------------------------- binding across a reconnect
def test_binding_kept_across_link_reconnect_same_startup(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(evt_boot(1))
            await board.send(state("unbound", seq=2, rev=0))
            bind = (await board.wait_cmd("bind_session"))[0]
            start = await reconnect(board, be)          # link lost before the board's bound heartbeat
            assert bridge.bind_state == sb.S_BINDING and bridge.nonce == bind["nonce"]
            for s in (3, 4, 5):                          # the same startup: unbound seq still increasing
                await board.send(state("unbound", seq=s, rev=0))
            await be.wait_for(is_status("board_unbound"), start=start)
            await asyncio.sleep(0.4)
            assert len(board.cmds("bind_session")) == 1 and bridge.binds_sent == 1
            await board.send(state(bind["nonce"], seq=6))   # the one bind did arrive
            _, b = await be.wait_for(is_status("bound"), start=start)
            assert b == {"dir": "up", "bridge": "bound", "boot": bind["nonce"]}     # ours, not "adopted"
            assert "same board startup after the link reconnect" in read_log(bridge)
            assert bridge.stats["bind_resumed"] == 1
    run(body())


@pytest.mark.parametrize("first", ["lower_seq", "evt_boot"])
def test_new_startup_while_link_was_down_gets_a_new_bind(tmp_path, first):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(evt_boot(1))
            for s in (2, 3, 4):
                await board.send(state("unbound", seq=s, rev=0))
            b1 = (await board.wait_cmd("bind_session"))[0]
            await reconnect(board, be)
            # the board was reset while the link was down: its seq starts again
            await board.send(state("unbound", seq=1, rev=0) if first == "lower_seq" else evt_boot(1))
            b2 = (await board.wait_cmd("bind_session", count=2))[1]
            assert b2["nonce"] != b1["nonce"] and bridge.binds_sent == 2
            await board.send(state(b2["nonce"], seq=3))
            await be.wait_for(is_status("bound", boot=b2["nonce"]))
    run(body())


def test_unbound_seq_back_without_evt_boot_rebinds_equal_seq_does_not(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(evt_boot(1))
            await board.send(state("unbound", seq=2, rev=0))
            await board.send(state("unbound", seq=3, rev=0))
            await board.wait_cmd("bind_session")
            await board.send(state("unbound", seq=3, rev=0))      # not lower: same startup, no bind
            await asyncio.sleep(0.3)
            assert len(board.cmds("bind_session")) == 1
            await board.send(state("unbound", seq=1, rev=0))      # lower: the board restarted
            bs = await board.wait_cmd("bind_session", count=2)
            assert bs[0]["nonce"] != bs[1]["nonce"]
    run(body())


def test_bind_never_written_is_written_once_when_the_link_is_back(tmp_path):
    class RecLink:
        kind, name = "tcp", "rec"

        def __init__(self):
            self.lines = []

        async def write(self, data):
            self.lines.append(data)

    async def body():
        cfg = sb.Config(board_mode="tcp", board_target="127.0.0.1:1", backend_url=None,
                        log_dir=tmp_path / "logs", echo=False)
        bridge = sb.Bridge(cfg)
        # the startup is seen, but the link is already gone: the write fails
        await bridge._on_board_frame(evt_boot(1), json.dumps(evt_boot(1)), sb.now_ms())
        assert bridge.bind_state == sb.S_BINDING and bridge.binds_sent == 0 and not bridge.bind_written
        nonce = bridge.nonce
        link = RecLink()
        bridge.link, bridge.link_up, bridge._resync = link, True, True      # link back (as _link_session)
        await bridge._on_board_frame(state("unbound", seq=2, rev=0), "{}", sb.now_ms())
        assert len(link.lines) == 1 and json.loads(link.lines[0])["nonce"] == nonce
        await bridge._on_board_frame(state("unbound", seq=3, rev=0), "{}", sb.now_ms())
        assert len(link.lines) == 1 and bridge.binds_sent == 1
        bridge.log.close()
    run(body())


def test_adopt_after_reconnect_still_works_and_no_bind(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(evt_boot(1))
            bind = (await board.wait_cmd("bind_session"))[0]
            await board.send(state(bind["nonce"], seq=2))
            await be.wait_for(is_status("bound", boot=bind["nonce"]))
            start = await reconnect(board, be)
            await board.send(state(bind["nonce"], seq=9))
            _, b = await be.wait_for(is_status("bound"), start=start)
            assert b.get("adopted") is True and bridge.binds_sent == 1
    run(body())


# --------------------------------------------------------------------------- 768-byte rule
def _padded(frame: dict, total_with_newline: int) -> str:
    base = json.dumps(dict(frame, pad=""))
    s = json.dumps(dict(frame, pad="x" * (total_with_newline - 1 - len(base))))
    assert len(s) + 1 == total_with_newline
    return s


def test_frames_over_768_bytes_are_dropped_and_logged(tmp_path):
    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            await board.send(state(BOOT, seq=1))
            await be.wait_for(is_status("bound", boot=BOOT))
            ok = _padded(state(BOOT, seq=2), 768)             # exactly 768 incl. "\n": forwarded
            big = _padded(state(BOOT, seq=3), 769)            # one byte over: dropped
            big_boot = _padded(evt_boot(1), 900)              # over-long unbound evt: dropped, no bind
            await board.send(ok)
            await board.send(big)
            await board.send(big_boot)
            await board.send(state(BOOT, seq=4))
            await be.wait_for(lambda m: m.get("frame", {}).get("seq") == 4)
            seqs = [f.get("seq") for f in be.frames()]
            assert seqs == [1, 2, 4]
            assert board.cmds("bind_session") == [] and bridge.bind_state == sb.S_BOUND
            log = read_log(bridge)
            assert "dropped a board frame of 769 bytes incl. newline" in log
            assert "dropped a board frame of 900 bytes incl. newline" in log
            assert " RX? " + big + "\n" in log                # the raw line is kept as evidence
            assert bridge.stats["rx_over_768_dropped"] == 2
    run(body())


# --------------------------------------------------------------------------- versions + busy guidance
def test_version_strings(tmp_path, capsys):
    assert sb.BRIDGE_VERSION == "1.2.1" and sb.CONTRACT_VERSION == "CONTRACTS v1.2"
    with pytest.raises(SystemExit) as e:
        sb.parse_args(["--version"])
    assert e.value.code == 0
    assert "serial_bridge.py 1.2.1 (CONTRACTS v1.2)" in capsys.readouterr().out
    assert "v1.0-rc" not in BRIDGE_PY.read_text(encoding="utf-8")

    async def body():
        async with bridge_env(tmp_path) as (bridge, board, be):
            await board.accept()
            _, c = await be.wait_for(is_status("connected"))
            assert c["bridge_version"] == "1.2.1" and c["link"] == "tcp"
            first = read_log(bridge).splitlines()[0]
            assert "HANDOVER bridge 1.2.1 (CONTRACTS v1.2)" in first and "websockets" in first
    run(body())


def test_com4_busy_guidance_once_with_tera_term_detection(tmp_path, monkeypatch, capsys):
    import serial

    class Busy:
        def __init__(self):
            for a in ("baudrate", "bytesize", "parity", "stopbits", "xonxoff", "rtscts", "dsrdtr",
                      "timeout", "write_timeout"):
                setattr(self, a, None)

        def open(self):
            raise serial.SerialException("could not open port 'COM4': PermissionError(13, 'Access is denied.', None, 5)")

    calls = []
    monkeypatch.setattr(serial, "serial_for_url", lambda url, *a, **k: (calls.append(url), Busy())[1])
    monkeypatch.setattr(sb, "tera_term_running", lambda: True)

    async def body():
        cfg = sb.Config(board_mode="serial", board_target="COM4", backend_url=None,
                        log_dir=tmp_path / "logs", retry_s=0.05, echo=True)
        bridge = sb.Bridge(cfg)
        task = asyncio.create_task(bridge.run())
        await poll(lambda: len(calls) >= 4, timeout=5)
        task.cancel()
        with contextlib.suppress(BaseException):
            await task

    run(body())
    out = capsys.readouterr().out
    assert out.count("COM4 is busy (access denied). Close Tera Term / any app using COM4, then retry.") >= 3
    assert out.count("Tera Term (ttermpro.exe) IS running on this PC right now.") == 1   # full guidance once
    assert "The bridge never closes other programs." in out


def test_tera_term_check_is_read_only_and_safe():
    r = sb.tera_term_running()
    assert r in (True, False, None)
    if sys.platform == "win32":
        assert r in (True, False)


# --------------------------------------------------------------------------- --probe
class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"ok": True, "path": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.server.seen.append((self.path, self.headers.get("User-Agent")))

    def log_message(self, *a):
        pass


@contextlib.contextmanager
def http_server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.seen = []
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()


def probe_cfg(monkeypatch, tmp_path, *argv, token=None):
    monkeypatch.setattr(sb, "load_dotenv", lambda paths: [])
    monkeypatch.delenv("BRIDGE_TOKEN", raising=False)
    monkeypatch.delenv("BRIDGE_BACKEND", raising=False)
    if token:
        monkeypatch.setenv("BRIDGE_TOKEN", token)
    return sb.build_config(sb.parse_args(list(argv) + ["--log-dir", str(tmp_path / "logs")]))


def test_probe_http_and_wss_ok(tmp_path, monkeypatch, capsys):
    with http_server() as srv:
        async def main():
            be = await FakeBackend().start()
            try:
                cfg = probe_cfg(monkeypatch, tmp_path, "--probe", f"http://127.0.0.1:{srv.server_port}/api/health",
                                "--backend", be.url, token="probe-secret-xyz")
                rc = await sb.run_probe(cfg)
                await asyncio.sleep(0.1)
                return rc, be.msgs, be.paths, be.auth
            finally:
                await be.close()

        rc, msgs, paths, auth = run(main())
        assert srv.seen[0][0] == "/api/health" and srv.seen[0][1].startswith("bridge-probe/1.2.1")
    out = capsys.readouterr().out
    assert rc == 0
    assert "[HTTPS] HTTP 200" in out and "TCP+TLS connect" in out and "first byte" in out
    assert "reachable from this PC: YES" in out
    assert "[WSS] handshake" in out and "ping round trips" in out and "PROBE OK" in out
    assert msgs == []                                  # the probe sends nothing to the backend
    assert auth[0] == "Bearer probe-secret-xyz" and "token=" not in paths[0]
    assert "probe-secret-xyz" not in out               # masked on the console
    logs = list((tmp_path / "logs").glob("probe-*.log"))
    assert logs and "probe-secret-xyz" not in logs[0].read_text(encoding="utf-8")


def test_probe_failures_exit_1(tmp_path, monkeypatch, capsys):
    cfg = probe_cfg(monkeypatch, tmp_path, "--probe", "http://127.0.0.1:1/x", "--backend", "ws://127.0.0.1:1/ws/bridge")
    rc = run(sb.run_probe(cfg))
    out = capsys.readouterr().out
    assert rc == 1
    assert "[HTTPS] FAILED" in out and "reachable from this PC: NO" in out
    assert "[WSS] FAILED" in out and "PROBE FAILED" in out


def test_probe_wss_403_means_reachable(tmp_path, monkeypatch, capsys):
    async def main():
        be = await FakeBackend().start()
        be.reject_status = 403
        try:
            cfg = probe_cfg(monkeypatch, tmp_path, "--probe", "http://127.0.0.1:1/", "--backend", be.url)
            return await sb.run_probe(cfg)
        finally:
            await be.close()

    rc = run(main())
    out = capsys.readouterr().out
    assert rc == 1
    assert "handshake rejected: HTTP 403 (BRIDGE_TOKEN missing or wrong)" in out and "the host IS reachable" in out


def test_probe_derives_wss_from_url_and_token_optional(tmp_path, monkeypatch):
    cfg = probe_cfg(monkeypatch, tmp_path, "--probe", "https://example.org/api/health")
    assert cfg.backend_url == "wss://example.org/ws/bridge" and cfg.backend_derived and cfg.board_mode is None
    assert any("BRIDGE_TOKEN is not set" in n for n in cfg.notes)
    monkeypatch.setenv("BRIDGE_TOKEN", "t0k")
    cfg = sb.build_config(sb.parse_args(["--probe", "http://h.example:8080/", "--log-dir", str(tmp_path)]))
    assert cfg.backend_url == "ws://h.example:8080/ws/bridge" and cfg.token == "t0k"
    cfg = sb.build_config(sb.parse_args(["--probe", "https://a.example/", "--backend", "wss://b.example/ws/bridge",
                                         "--log-dir", str(tmp_path)]))
    assert cfg.backend_url == "wss://b.example/ws/bridge" and cfg.token == "t0k" and not cfg.backend_derived
    cfg = sb.build_config(sb.parse_args(["--probe", "https://a.example/", "--no-backend", "--log-dir", str(tmp_path)]))
    assert cfg.backend_url is None
    with pytest.raises(SystemExit):
        sb.build_config(sb.parse_args(["--probe", "ftp://a.example/", "--log-dir", str(tmp_path)]))
    with pytest.raises(SystemExit):                     # no board link and no probe
        sb.build_config(sb.parse_args(["--local", "--log-dir", str(tmp_path)]))


def test_probe_listens_on_the_board_link_read_only(tmp_path, monkeypatch, capsys):
    with http_server() as srv:
        async def main():
            board = await FakeBoard().start()
            try:
                cfg = probe_cfg(monkeypatch, tmp_path, "--probe", f"http://127.0.0.1:{srv.server_port}/",
                                "--no-backend", "--tcp", f"127.0.0.1:{board.port}", "--probe-listen-s", "1.5")
                task = asyncio.create_task(sb.run_probe(cfg))
                await board.accept(timeout=10)
                await board.send(evt_boot(1))                  # an unbound board: the probe must NOT bind
                await board.send(state("unbound", seq=2, rev=0))
                await board.send("# diag")
                rc = await task
                await asyncio.sleep(0.1)
                return rc, list(board.rx)
            finally:
                await board.close()

        rc, rx = run(main())
    out = capsys.readouterr().out
    assert rc == 0 and rx == []                                # nothing written to the board
    assert "[BOARD]" in out and "3 line(s)" in out and "2 frames, 1 '#' diagnostics" in out
    assert "first frame kind=evt" in out


def test_probe_cli_subprocess(tmp_path):
    with http_server() as srv:
        async def main():
            be = await FakeBackend().start()
            env = {k: v for k, v in os.environ.items() if k not in ("BRIDGE_TOKEN", "BRIDGE_BACKEND")}
            env["PYTHONIOENCODING"] = "utf-8"
            try:
                proc = await asyncio.create_subprocess_exec(
                    sys.executable, str(BRIDGE_PY), "--probe", f"http://127.0.0.1:{srv.server_port}/api/health",
                    "--backend", be.url, "--env-file", str(tmp_path / "none.env"), "--log-dir", str(tmp_path / "logs"),
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env)
                out, _ = await asyncio.wait_for(proc.communicate(), 30)
                return proc.returncode, out.decode("utf-8", errors="replace")
            finally:
                await be.close()

        rc, out = run(main(), timeout=60)
    assert rc == 0, out
    assert "PROBE OK" in out and "[HTTPS] HTTP 200" in out and "ping round trips" in out
