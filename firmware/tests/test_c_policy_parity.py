"""The reference simulator's OWN test-suite (sim/tests/test_contract.py = T1-T25 and
sim/tests/test_rules.py = R1-R14, buttons/holds, sensing, Sound Key limits, precedence, v1.0.2 fixes,
frames) run against the C policy core (ho_core.c, the CM55 source) instead of sim/policy.py.

Run it on its own (it swaps sim.policy.BoardPolicy for the C core in this process):
    .venv\\Scripts\\python -m pytest firmware\\tests\\test_c_policy_parity.py -q
Host evidence only (TinyCC x86-64 build of the portable core); no board claim.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import cpolicy  # noqa: E402

cpolicy.install()

from sim.tests.test_contract import *  # noqa: E402,F401,F403
from sim.tests.test_rules import *  # noqa: E402,F401,F403
import sim.tests.rig as _rig  # noqa: E402

assert _rig.BoardPolicy is cpolicy.CBoardPolicy, "the rig must drive the C core"
from sim.tests.test_tcp import *  # noqa: E402,F401,F403  (sim/server.py with the C core inside)
import sim.server as _server  # noqa: E402

assert _server.BoardPolicy is cpolicy.CBoardPolicy, "sim/server.py must host the C core"
