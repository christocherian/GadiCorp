"""HOST compile check of the BOARD-ONLY sources (ho_board.c, ho_pdm.c) with TinyCC against the stub
headers in tests/target_stubs (NOT the vendor APIs), for every build switch combination we ship.
It catches our own syntax/type errors before the Live Lab build; the real check is ModusToolbox."""
import itertools
import subprocess
import sys
from pathlib import Path

FW = Path(__file__).resolve().parents[1]
CORE = FW / 'app/proj_cm55/source/handover'
TCC = FW / 'tools/tcc/tcc.exe'
STUBS = FW / 'tests/target_stubs'
OUT = FW / 'host/out/target_check'
OUT.mkdir(parents=True, exist_ok=True)
SWITCHES = ['HO_PROBE', 'HO_AUDIO_PDM', 'HO_DESK_ENABLED', 'HO_MASK_VALIDATED', 'HO_HAVE_ROOM_KEY']
fails = 0
runs = 0
for combo in itertools.product((0, 1), repeat=len(SWITCHES)):
    defs = [f'-D{n}={v}' for n, v in zip(SWITCHES, combo)]
    for src in ('ho_board.c', 'ho_pdm.c', 'ho_probe.c'):
        r = subprocess.run([str(TCC), '-std=c99', '-Wall', '-Werror', '-c', f'-I{STUBS}', f'-I{CORE}', *defs,
                            str(CORE / src), '-o', str(OUT / (src + '.o'))], capture_output=True, text=True)
        runs += 1
        if r.returncode:
            fails += 1
            print('FAIL', src, ' '.join(defs), r.stdout + r.stderr)
print(f'{"PASS" if not fails else "FAIL"}: {runs - fails}/{runs} board-source compiles (32 switch combinations x 3 files) '
      'against STUB headers; not a vendor-API or target build')
sys.exit(1 if fails else 0)
