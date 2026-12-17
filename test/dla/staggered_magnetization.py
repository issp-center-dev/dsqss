"""The "staggered" magnetizations at k = 0 are the uniform ones.

Both are measured on the same configurations, and hence this holds within the
rounding error of the output file, not only within the statistical error.
"""

import sys

from common import cleanup, geninp, read_result, run

if len(sys.argv) < 2:
    print("usage: python staggered_magnetization.py <path/to/bin>")
    sys.exit(1)

BINDIR = sys.argv[1]

SEED = 19937
TOLERANCE = 1.0e-7
NAME = "staggered_magnetization"

cleanup(NAME)
param = {
    "lattice": {"lattice": "hypercubic", "dim": 1, "L": [6]},
    # the field makes the magnetization differ from its square and from zero
    "hamiltonian": {"model": "spin", "M": 1, "Jxy": -1.0, "Jz": -1.0, "h": 1.0},
    "parameter": {
        "beta": 1.0,
        "nset": 2,
        "npre": 100,
        "ntherm": 100,
        "ndecor": 10,
        "nmcs": 500,
    },
    # the first wave vector is k = 0
    "kpoints": {"ksteps": 1},
}
geninp(param, SEED, name=NAME)
run("dla", BINDIR=BINDIR, name=NAME)

res = read_result("res_{0}.dat".format(NAME))
succ = True
for uniform, staggered in [
    ("amzu", "amzs0"),
    ("bmzu", "bmzs0"),
    ("smzu", "smzs0"),
    ("xmzu", "xmzs0"),
]:
    ok = abs(res[uniform][0] - res[staggered][0]) < TOLERANCE
    print(uniform, res[uniform][0], staggered, res[staggered][0], ok)
    succ = succ and ok
sys.exit(0 if succ else 1)
