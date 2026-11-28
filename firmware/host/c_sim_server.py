r"""HOST ONLY: sim/server.py (the simulated board over TCP: NDJSON port + room/hardware control port)
with the C policy core (firmware/app/proj_cm55/source/handover/ho_core.c, via host/out/ho_host.dll)
inside instead of sim/policy.py. Same flags as `python -m sim.server`. Labelled source=simulator.
    .venv\Scripts\python firmware\host\c_sim_server.py --port 7001 --ctl-port 7002
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "firmware" / "tests")]

import cpolicy  # noqa: E402

cpolicy.install()
import sim.server  # noqa: E402

assert sim.server.BoardPolicy is cpolicy.CBoardPolicy
print("# c-core: sim/server.py hosts the C policy core (ho_core.c via firmware/host/out/ho_host.dll)", flush=True)
sys.exit(sim.server.main())
