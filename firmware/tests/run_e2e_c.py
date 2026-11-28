r"""HOST ONLY: sim/run_e2e.py (real backend + real bridge + simulated board, 26 steps) with the board
process replaced by firmware/host/c_sim_server.py, i.e. the C policy core answers every command.
    .venv\Scripts\python firmware\tests\run_e2e_c.py --sim-port 7561 --ctl-port 7562 --api-port 8971 --trace c.json
C <-> Python parity: run `python -m sim.run_e2e ... --trace py.json` too, then
    .venv\Scripts\python -m sim.run_e2e --compare py.json c.json
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "firmware" / "tests")]

import cpolicy  # noqa: E402
import sim.run_e2e as e2e  # noqa: E402

cpolicy.build()                     # build the DLL once, before the board subprocess loads it


def start_sim(self):
    # same env as the Python run (the per-run random Sound Key room key, shared with the backend)
    self.procs.start("sim", [self.py, str(ROOT / "firmware" / "host" / "c_sim_server.py"), "--port", str(self.sim_port),
                             "--ctl-port", str(self.ctl_port), "--no-console", "--echo", "events"],
                     env=self.sim_env())
    self.wait(lambda: self.ctl({"query": "uart"}), 15, "C-core sim control port")


e2e.E2E.start_sim = start_sim
print("# run_e2e_c: the board process is firmware/host/c_sim_server.py (C policy core)", flush=True)
argv = sys.argv[1:]
if "--compare" not in argv and "--core" not in argv:
    argv += ["--core", "c"]
sys.exit(e2e.main(argv))
