"""Expose the native C engine (host/out/handover_host.exe = the CM55 policy core) as localhost NDJSON
TCP. SIMULATOR, no board. One connection = one fresh simulated power-on (unbound). A simulated camera
reports one completed inference every 200 ms (scene 'none' by default) so presence becomes fresh; the
policy can also be driven by labelled injection (set_source_mode injected_observation).
    python firmware/host/serve.py --port 50008 [--scene none|person|invalid]
For the full room/hardware control port (BTN1/BTN2, desk, Sound Key WAVs) use host/c_sim_server.py.
"""
import argparse
import socket
import subprocess
import threading
import time
from pathlib import Path


def serve(connection, executable, scene):
    proc = subprocess.Popen([str(executable)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, bufsize=1, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    stop = threading.Event()
    write_lock = threading.Lock()

    def write(line):
        with write_lock:
            if not stop.is_set():
                proc.stdin.write(line + '\n')
                proc.stdin.flush()

    def up():
        try:
            for line in proc.stdout:
                connection.sendall(line.encode('utf-8'))
        except (OSError, ValueError):
            pass
        finally:
            stop.set()

    def tick():
        began = time.monotonic()
        last_frame = -1
        try:
            while not stop.wait(0.05):
                now = int((time.monotonic() - began) * 1000)
                write(f'@t {now}')
                if now // 200 != last_frame:
                    last_frame = now // 200
                    write(f'@obs {scene}')
        except (OSError, ValueError):
            stop.set()

    threading.Thread(target=up, daemon=True).start()
    threading.Thread(target=tick, daemon=True).start()
    try:
        with connection.makefile('rb') as incoming:
            for raw in incoming:
                if raw.startswith(b'@'):
                    continue                     # host controls never come from the link
                if len(raw) <= 769 and raw.startswith(b'{'):
                    write(raw.decode('utf-8', errors='replace').rstrip('\r\n'))
    finally:
        stop.set()
        proc.terminate()
        proc.wait(timeout=5)
        connection.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--port', type=int, default=50008)
    p.add_argument('--once', action='store_true')
    p.add_argument('--scene', choices=('none', 'person', 'invalid'), default='none')
    a = p.parse_args()
    executable = Path(__file__).parent / 'out/handover_host.exe'
    if not executable.exists():
        p.error('Run firmware/host/build.ps1 first')
    with socket.create_server(('127.0.0.1', a.port)) as listener:
        print(f'Native C SIMULATOR listening on 127.0.0.1:{a.port}', flush=True)
        while True:
            connection, _ = listener.accept()
            serve(connection, executable, a.scene)
            if a.once:
                break


if __name__ == '__main__':
    main()
