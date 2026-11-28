"""HOST: the native C CLI (host/out/handover_host.exe = the CM55 policy core) fed 2,000+ malformed lines
(independent Python JSON decode of every output, strictly increasing seq, <= 768-byte frames), then the
C engine on localhost TCP driven by hardware_checks/probe.py --policy (+ --test-key with the PUBLIC test
key). Labelled simulator / injected_observation: never board evidence."""
import json
import os
import random
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FW = ROOT / 'firmware'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
sys.path.insert(0, str(ROOT))


def run():
    rng = random.Random(84184)
    malformed = ['{', '{"a":', '{"a":"\\u"}', '{"a":[[[[[[[[[[[[[[0]]]]]]]]]]]]]]}',
                 '{"v":01}', '{"v":1e}', '{"v":-}', '{"v":true,}', '{"v":1,"id":4294967296}',
                 '{"v":1,"v":1,"kind":"cmd"}', '{"action":"' + 'x' * 800 + '"}', 'hello', '# comment']
    for _ in range(2000):
        malformed.append('{' + ''.join(rng.choice('{}[]"\\: ,0123456789abcdef\t') for _ in range(rng.randrange(1, 200))))
    nonce = 'a' * 32
    bind = dict(v=1, kind='cmd', boot='unbound', id=1, action='bind_session', nonce=nonce)
    query = dict(v=1, kind='cmd', room='Z.2.11b', boot=nonce, id=2, action='query_state', role='director')
    payload = ('\n'.join([json.dumps(bind), *malformed, json.dumps(query)]) + '\n').encode('utf-8') + b'\xff\xfe{}\n'
    result = subprocess.run([str(FW / 'host/out/handover_host.exe')], input=payload, capture_output=True,
                            timeout=30, check=True, creationflags=FLAGS)
    lines = result.stdout.decode('utf-8', errors='replace').splitlines()
    frames = [json.loads(line) for line in lines if line.startswith('{')]
    assert all(len(line.encode()) <= 768 for line in lines if line.startswith('{'))
    assert [f['seq'] for f in frames] == list(range(1, len(frames) + 1))
    states = [f for f in frames if f['kind'] == 'state']
    assert states[-1]['state'] == 'CHECKING' and not states[-1]['local_hold'] and states[-1]['color'] == 'grey'
    assert states[-1]['presence'] == 'unknown' and states[-1]['source'] == 'simulator'
    assert any(f.get('id') == 2 and f.get('ok') for f in frames)
    assert any('not UTF-8' in line for line in lines)
    print(f'PASS: {len(malformed) + 1} malformed lines; independent JSON parsing, strictly increasing seq, frames <= 768 B', flush=True)
    from soundkey.py import codec
    for extra, env in (([], {}), (['--test-key'], {'SOUNDKEY_ROOM_KEY_HEX': codec.TEST_KEY_HEX})):
        with socket.socket() as reserve:
            reserve.bind(('127.0.0.1', 0))
            port = reserve.getsockname()[1]
        server = subprocess.Popen([sys.executable, str(FW / 'host/serve.py'), '--once', '--port', str(port)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=FLAGS,
                                  env={**os.environ, **env})
        try:
            ready = server.stdout.readline()
            assert 'listening' in ready, ready
            subprocess.run([sys.executable, str(ROOT / 'hardware_checks/probe.py'), '--tcp', f'127.0.0.1:{port}', '--policy', *extra],
                           check=True, timeout=60, creationflags=FLAGS)
            server.wait(timeout=5)
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=5)
        print(f'PASS: C engine -> localhost TCP -> probe.py --policy {" ".join(extra)} (SIMULATOR, no board claim)', flush=True)


if __name__ == '__main__':
    run()
