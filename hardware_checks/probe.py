"""HANDOVER board probe (CONTRACTS v1.2). The ONLY program on COM4 while it runs (close Tera Term and the
bridge first). Every line is logged to hardware_checks/runs/<stamp>.ndjson with a UTC host timestamp.

  python hardware_checks/probe.py --port COM4 --seconds 60          # read-only monitor (sends nothing)
  python hardware_checks/probe.py --port COM4 --policy              # ACTIVE demo-policy test, unbound board only
  python hardware_checks/probe.py --port COM4 --policy --test-key   # + on-board Sound Key verify via inject_key
  python hardware_checks/probe.py --summary hardware_checks/runs/<file>.ndjson   # offline summary of a log
  python hardware_checks/probe.py --tcp 127.0.0.1:50008 --policy    # native C SIMULATOR (never board evidence)

Monitor mode prints state frames and, for a probe build (HO_PROBE=1), the "#P {...}" lines: frame_id,
mask_pct, 3 desk-zone values, global luma, tone energies (top tone + 9 energies), decoded payloads. The
summary scores decoded payloads against soundkey/py/labtest.py's 10 expected chimes (public TEST key).
--test-key only makes sense on an image built with the PUBLIC test key (gen_key_header.py
--allow-test-key): it is labelled injected_observation and proves on-board verify, not the acoustic path.
"""
import argparse
import json
import secrets
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
ROOM = 'Z.2.11b'


class Probe:
    def __init__(self, args):
        if args.tcp:
            host, port = args.tcp.rsplit(':', 1)
            self.link = socket.create_connection((host, int(port)), timeout=5)
            self.link.settimeout(0.2)
            self.serial = False
        else:
            try:
                import serial
            except ImportError as e:
                raise SystemExit('Install pyserial: python -m pip install pyserial') from e
            try:
                self.link = serial.Serial(args.port, 115200, timeout=0.2)
            except serial.SerialException as e:
                raise SystemExit(f'{args.port} is busy or missing ({e}). Close Tera Term / the bridge (one COM4 owner).')
            self.serial = True
        directory = HERE / 'runs' / ('host_simulator' if args.tcp else '')   # simulator logs never mix with board logs
        directory.mkdir(parents=True, exist_ok=True)
        self.log = (directory / (datetime.now().strftime('%Y%m%d_%H%M%S') + '.ndjson')).open('w', encoding='utf-8')
        self.buffer = bytearray()
        self.state = None
        self.next_id = 2
        self.last_seq = 0
        self.frames = []
        self.live = not args.policy   # monitor mode: echo the #P lines (frames/tones max 1/s, every key)
        self.live_at = {}

    def record(self, direction, frame):
        self.log.write(json.dumps({'host_ts': datetime.now(timezone.utc).isoformat(), 'dir': direction, 'frame': frame}) + '\n')
        self.log.flush()

    def read(self, seconds=2.0):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if b'\n' in self.buffer:
                raw, _, rest = self.buffer.partition(b'\n')
                self.buffer = bytearray(rest)
                raw = raw.rstrip(b'\r')
                text = raw.decode('utf-8', errors='replace')
                if raw.startswith(b'#P '):
                    try:
                        p = json.loads(text[3:])
                    except ValueError:
                        self.record('diagnostic', text)
                        continue
                    self.record('probe', p)
                    if self.live and isinstance(p, dict):
                        self.echo(p)
                    continue
                if not raw.startswith(b'{'):
                    self.record('diagnostic', text)
                    if raw.startswith(b'# HANDOVER'):
                        print(text, flush=True)
                    continue
                if len(raw) > 768:
                    self.record('diagnostic', f'OVERLONG FRAME {len(raw)} bytes')
                    print(f'WARNING: overlong frame ({len(raw)} bytes)', flush=True)
                    continue
                try:
                    frame = json.loads(raw)
                except ValueError:
                    self.record('diagnostic', 'BAD JSON ' + text)
                    continue
                if frame.get('seq', 0) <= self.last_seq and not (frame.get('kind') == 'evt' and frame.get('type') == 'boot'):
                    print(f'WARNING: non-increasing seq {frame.get("seq")} after {self.last_seq}', flush=True)
                self.last_seq = frame.get('seq', self.last_seq)
                if frame.get('kind') == 'state':
                    self.state = frame
                self.record('up', frame)
                self.frames.append(frame)
                return frame
            try:
                data = self.link.read(1024) if self.serial else self.link.recv(1024)
            except socket.timeout:
                continue
            if data:
                self.buffer.extend(data)
                if len(self.buffer) > 65536:
                    raise RuntimeError('Unterminated serial stream (no newline in 64 KB)')
            elif not self.serial:
                raise EOFError('Link closed')
        return None

    def echo(self, p):
        kind, now = p.get('p'), time.monotonic()
        if kind != 'key' and now - self.live_at.get(kind, 0.0) < 1.0:
            return
        self.live_at[kind] = now
        if kind == 'frame':
            print(f'  #P frame {p.get("frame_id")} infer_ms={p.get("infer_ms")} mask_ok={p.get("mask_ok")} '
                  f'mask_pct={p.get("mask_pct")} desk={p.get("desk")} luma={p.get("luma")} global={p.get("global")}', flush=True)
        elif kind == 'tone':
            print(f'  #P tone top={p.get("top")} e={p.get("e")} rms_l={p.get("rms_l")} rms_r={p.get("rms_r")} '
                  f'ovr={p.get("ovr")}', flush=True)
        elif kind == 'key':
            print(f'  #P key {p.get("payload")} pad={p.get("pad")}', flush=True)

    def until(self, predicate, seconds=6.0, what='expected frame'):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            f = self.read(min(0.5, max(0.01, until - time.monotonic())))
            if f is not None and predicate(f):
                return f
        raise TimeoutError(f'{what} not received within {seconds} s; see {self.log.name}')

    def send(self, frame):
        raw = (json.dumps(frame, separators=(',', ':')) + '\n').encode()
        assert len(raw) <= 769
        self.record('down', frame)
        if self.serial:
            self.link.write(raw)
        else:
            self.link.sendall(raw)
        ack = self.until(lambda f: f['kind'] == 'ack' and f['id'] == frame['id'], what=f'ack {frame["id"]}')
        self.read(0.15)
        return ack

    def cmd(self, action, role='director', reason='accepted', expect_rev='auto', **params):
        frame = dict(v=1, kind='cmd', room=ROOM, boot=self.state['boot'], id=self.next_id, action=action, role=role, **params)
        if expect_rev == 'auto':
            frame['expect_rev'] = self.state['rev']
        self.next_id += 1
        ack = self.send(frame)
        if self.state and ack['rev'] > self.state['rev']:
            self.state = dict(self.state, rev=ack['rev'])
        ok = ack['reason'] == reason
        print(f'  {"ok  " if ok else "FAIL"} {action} as {role}: {ack["reason"]} (expected {reason}) rev={ack["rev"]}', flush=True)
        if not ok:
            raise AssertionError((action, ack))
        return frame, ack

    def wait_state(self, pred, seconds, what):
        if self.state and pred(self.state):
            return self.state
        return self.until(lambda f: f['kind'] == 'state' and pred(f), seconds, what)

    def policy(self, test_key=False):
        self.until(lambda f: f['kind'] == 'state', what='a state frame')
        if self.state['boot'] != 'unbound':
            raise SystemExit('Board already bound. Close the bridge/Tera Term and RESET the board before --policy. No rebind sent.')
        print('T1  unbound: an ordinary command must be refused', flush=True)
        self.cmd('query_state', reason='unbound', expect_rev=None)
        self.next_id = 2
        nonce = secrets.token_hex(16)
        ack = self.send(dict(v=1, kind='cmd', action='bind_session', boot='unbound', nonce=nonce, id=1))
        assert ack['ok'], ack
        self.wait_state(lambda f: f['boot'] == nonce, 3, 'bound state frame')
        print(f'T1b bound boot={nonce[:8]}...; a second bind must be already_bound', flush=True)
        ack = self.send(dict(v=1, kind='cmd', action='bind_session', boot='unbound', nonce=secrets.token_hex(16), id=1))
        assert ack['reason'] in ('already_bound', 'wrong_boot'), ack
        epoch = int(time.time())
        self.cmd('sync_policy', booking=dict(id=7, start='14:00', end='15:00', lend_ok=True),
                 policy=dict(grace_s=600, max_loan_s=1800, notice_s=300, obs_window_s=3, sensor_ttl_ms=5000, vacancy_s=0),
                 policy_time='14:15', clock_scale=1, epoch_s=epoch)
        self.cmd('set_source_mode', source='injected_observation', scene='na')
        print('T3  labelled injection: fresh absence (>=5 frames over >=3 s) -> OFFERED', flush=True)
        self.cmd('inject_observation', presence='none', ttl_ms=20000)
        self.wait_state(lambda f: f['state'] == 'OFFERED', 8, 'OFFERED')
        print('T5/T6/T7 one loan, duplicate id = same ack, rival = already_lent', flush=True)
        borrowed, ack = self.cmd('borrow', role='borrower', session='s-probe', duration_s=1200)
        duplicate = self.send(borrowed)
        assert duplicate['ok'] and duplicate.get('lease_id') == ack.get('lease_id') and duplicate['rev'] == ack['rev'], duplicate
        print('  ok   duplicate id -> cached ack (same lease_id/rev, new seq)', flush=True)
        self.cmd('borrow', role='borrower', session='s-rival', reason='already_lent')
        print('T8/T8b wrong boot and stale expect_rev are refused without effect', flush=True)
        f = dict(v=1, kind='cmd', room=ROOM, boot='0' * 32, id=self.next_id, expect_rev=self.state['rev'], action='checkout', role='staff')
        self.next_id += 1
        assert self.send(f)['reason'] == 'wrong_boot'
        self.cmd('owner_arrived', role='owner', reason='rev_mismatch', expect_rev=self.state['rev'] - 1)
        print('T9  owner_arrived -> RETURN_NOTICE (R5: min(notice, loan left))', flush=True)
        self.cmd('owner_arrived', role='owner')
        st = self.wait_state(lambda f: f['state'] == 'RETURN_NOTICE', 3, 'RETURN_NOTICE')
        print(f'  ok   notice_remaining_s={st["notice_remaining_s"]}', flush=True)
        if test_key:
            self._keys()
        print('T13b hold + every deadline passed -> HANDOVER_CHECK, never FREE', flush=True)
        self.cmd('still_here', role='borrower')
        self.cmd('set_clock', policy_time='14:40', clock_scale=20)
        self.wait_state(lambda f: f['state'] == 'HANDOVER_CHECK' and f['local_hold'], 5, 'HANDOVER_CHECK with hold')
        self.cmd('resolve_handover', role='owner', outcome='owner_takes_over')
        self.wait_state(lambda f: f['state'] == 'OWNER_READY', 3, 'OWNER_READY')
        print('T14 sync_policy while the owner is protected -> busy; reset_scenario restarts', flush=True)
        self.cmd('sync_policy', reason='busy', booking=dict(id=7, start='14:00', end='15:00', lend_ok=True),
                 policy_time='14:41', clock_scale=1)
        self.cmd('checkout', role='staff')
        self.cmd('reset_scenario')
        self.wait_state(lambda f: f['state'] == 'CHECKING', 3, 'CHECKING after reset_scenario')
        print('PASS: on-device policy path (labelled injected_observation): bind, offer, one loan, duplicate, rival, '
              'wrong boot, stale rev, notice, hold -> HANDOVER_CHECK, owner protection, reset. Camera/mic are separate gates.')

    def key_result(self, code):
        mark = len(self.frames)
        self.cmd('inject_key', code32=f'0x{code:08x}')
        pick = lambda f: f['kind'] == 'evt' and f['type'] in ('key_ok', 'key_bad')
        ev = next((f for f in self.frames[mark:] if pick(f)), None) or self.until(pick, 3, 'key evt')
        return 'ok' if ev['type'] == 'key_ok' else ev['reason']

    def _keys(self):
        from soundkey.py import codec
        key = bytes.fromhex(codec.TEST_KEY_HEX)
        print('SK  on-board verify with the PUBLIC test key (image must be built with it; labelled injected)', flush=True)
        self.cmd('time_sync', expect_rev=None, epoch_s=int(time.time()))
        code = codec.make_payload(key, ROOM, 7, time.time())
        old = codec.make_payload(key, ROOM, 7, time.time() - 70)
        for code, expect in ((code, 'ok'), (code, 'replay'), (old, 'expired'), (code ^ 0x1, 'crc')):
            got = self.key_result(code)
            print(f'  {"ok  " if got == expect else "FAIL"} key 0x{code:08x} -> {got} (expected {expect})', flush=True)
            if got != expect:
                raise AssertionError((code, got, expect))

    def close(self):
        self.link.close()
        self.log.close()


def summarize(path):
    """Offline summary of a probe log: frames, mask, desk zones, tones, decoded payloads vs labtest."""
    rows = [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()]
    probe = [r['frame'] for r in rows if r['dir'] == 'probe' and isinstance(r['frame'], dict)]
    diags = [r['frame'] for r in rows if r['dir'] == 'diagnostic']
    states = [r['frame'] for r in rows if r['dir'] == 'up' and r['frame'].get('kind') == 'state']
    frames = [p for p in probe if p.get('p') == 'frame']
    tones = [p for p in probe if p.get('p') == 'tone']
    keys = [p for p in probe if p.get('p') == 'key']
    builds = [d for d in diags if isinstance(d, str) and d.startswith('# HANDOVER')]
    print(f'log: {path}')
    print(f'build line(s): {builds[:2] or "NONE (no boot captured: press RESET with the probe running)"}')
    print(f'state frames: {len(states)}; last: ' + (f'{states[-1]["state"]} presence={states[-1]["presence"]} '
          f'source={states[-1]["source"]} frame_id={states[-1]["frame_id"]}' if states else 'none'))
    if frames:
        ts = [datetime.fromisoformat(r['host_ts']) for r in rows if r['dir'] == 'probe' and r['frame'].get('p') == 'frame']
        span = (ts[-1] - ts[0]).total_seconds() if len(ts) > 1 else 0
        ids = [f['frame_id'] for f in frames]
        print(f'probe frames: {len(frames)} over {span:.1f} s = {len(frames) / span if span else 0:.1f} fps; '
              f'frame_id {ids[0]}..{ids[-1]} (monotonic: {all(b > a for a, b in zip(ids, ids[1:]))})')
        m = [f['mask_pct'] for f in frames if f.get('mask_ok')]
        print(f'mask_pct (mask_ok frames {len(m)}): min {min(m) if m else "-"} max {max(m) if m else "-"}; '
              f'validated flag {sorted(set(f.get("validated") for f in frames))}')
        infer = [f['infer_ms'] for f in frames]
        print(f'infer_ms: min {min(infer)} median {sorted(infer)[len(infer) // 2]} max {max(infer)}')
        for z, name in enumerate(('window', 'center', 'door')):
            v = [f['desk'][z] for f in frames if f.get('desk') and f['desk'][z] >= 0]
            if v:
                print(f'desk {name:6s}: min {min(v)} max {max(v)} (luma x16; an umbrella should move ONE zone clearly)')
        g = [f['luma'] for f in frames]
        print(f'global luma x16: min {min(g)} max {max(g)}; global_change frames: {sum(1 for f in frames if f.get("global"))}')
    else:
        print('probe frames: none (not a probe build, or the camera pipeline is not completing)')
    if tones:
        tops = [t['top'] for t in tones if max(t['e']) >= 50]
        runs = [k for i, k in enumerate(tops) if i == 0 or tops[i - 1] != k]   # one entry per symbol
        ladders = sum(1 for i in range(len(runs) - 2) if runs[i:i + 3] == [0, 4, 8])
        print(f'tone lines: {len(tones)}; strong-tone lines: {len(tops)}; 0->4->8 preamble ladders seen: {ladders} '
              f'(each clean chime playback shows 2: one per copy)')
        rl = [t.get('rms_l', 0) for t in tones]
        rr = [t.get('rms_r', 0) for t in tones]
        print(f'mic level rms: left(ch2) max {max(rl)}  right(ch3) max {max(rr)}  overruns {tones[-1].get("ovr")}')
    else:
        print('tone lines: none (HO_AUDIO_PDM=0, or the PDM did not start)')
    try:
        from soundkey.py import labtest
        expected = {f'0x{p:08x}' for p in labtest.expected_payloads(10)}
    except Exception:
        expected = set()
    got = [k['payload'] for k in keys if k.get('pad') == 0]
    hits = sorted(set(got) & expected)
    print(f'decoded payloads (pad 0): {len(got)}; distinct labtest chimes matched: {len(hits)}/10 '
          f'-> {"AUDIO PATH GO (>= 9/10)" if len(hits) >= 9 else "not GO"}; unexpected: {sorted(set(got) - expected)[:5]}')
    kev = [r['frame'] for r in rows if r['dir'] == 'up' and r['frame'].get('kind') == 'evt' and r['frame'].get('type') in ('key_ok', 'key_bad')]
    if kev:
        print('key evts: ' + ', '.join(('ok' if e['type'] == 'key_ok' else e['reason']) + f'({e.get("source")})' for e in kev[:12]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--port', default='COM4')
    p.add_argument('--tcp', help='host:port of the native C SIMULATOR; never hardware evidence')
    p.add_argument('--policy', action='store_true', help='ACTIVE demo-policy test (unbound board only)')
    p.add_argument('--test-key', action='store_true', help='with --policy: on-board verify via inject_key (TEST-key image only)')
    p.add_argument('--seconds', type=float, default=30)
    p.add_argument('--summary', metavar='NDJSON', help='summarise an existing log and exit (no link opened)')
    a = p.parse_args()
    if a.summary:
        summarize(a.summary)
        return
    probe = Probe(a)
    try:
        if a.policy:
            probe.policy(test_key=a.test_key)
        else:
            until = time.monotonic() + a.seconds
            last = 0.0
            while time.monotonic() < until:
                f = probe.read(0.5)
                if f and f['kind'] == 'state' and time.monotonic() - last >= 1.0:
                    last = time.monotonic()
                    print(f'{f["state"]:14s} color={f.get("color")} presence={f["presence"]} frame={f["frame_id"]} '
                          f'age={f["sensor_age_ms"]} mask={f.get("mask_pct")} source={f["source"]} rev={f["rev"]} seq={f["seq"]}', flush=True)
                elif f and f['kind'] == 'evt':
                    print(f'  evt {f["type"]} {json.dumps({k: v for k, v in f.items() if k not in ("v", "kind", "boot", "seq", "type", "rev")})}', flush=True)
    finally:
        print('Log:', probe.log.name)
        probe.close()
    if not a.policy:
        summarize(probe.log.name)


if __name__ == '__main__':
    main()
