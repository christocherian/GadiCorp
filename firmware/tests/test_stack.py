r"""HOST: the C policy core through Claude's REAL bridge and REAL backend (and the PWA they serve):
sim/run_e2e.py's 17 steps with the board process replaced by host/c_sim_server.py. See run_e2e_c.py.
    .venv\Scripts\python firmware\tests\test_stack.py [--sim-port 7561 --ctl-port 7562 --api-port 8971]
"""
import runpy
import sys
from pathlib import Path

if __name__ == '__main__':
    args = sys.argv[1:] or ['--sim-port', '7561', '--ctl-port', '7562', '--api-port', '8971']
    sys.argv = [str(Path(__file__).with_name('run_e2e_c.py'))] + args
    runpy.run_path(sys.argv[0], run_name='__main__')
