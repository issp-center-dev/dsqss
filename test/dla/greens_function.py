"""The momentum space Green's function (ck) is the Fourier transform of the
real space one (cf),

    ck(k, tau) = 1/N sum_ij cos(k (r_i - r_j)) cf(r_ij, tau).

Both are measured on the same configurations, and hence this holds within the
rounding error of the output files, not only within the statistical error.
"""

import sys

from common import cleanup, geninp, greens_function_mismatch, run

if len(sys.argv) < 2:
    print("usage: python greens_function.py <path/to/bin>")
    sys.exit(1)

BINDIR = sys.argv[1]

SEED = 19937
NTAU = 4
TOLERANCE = 1.0e-6

LATTICES = {
    "chain": {"lattice": "hypercubic", "dim": 1, "L": [6]},
    "open_chain": {"lattice": "hypercubic", "dim": 1, "L": [6], "bc": False},
    "square": {"lattice": "hypercubic", "dim": 2, "L": [4, 4]},
    "rectangle": {"lattice": "hypercubic", "dim": 2, "L": [4, 3]},
    "cubic": {"lattice": "hypercubic", "dim": 3, "L": [3, 3, 3]},
    "honeycomb": {"lattice": "honeycomb", "L": [3, 3]},
}


def check(latname):
    name = "greens_function_{0}".format(latname)
    cleanup(name)
    param = {
        "lattice": dict(LATTICES[latname]),
        "hamiltonian": {"model": "spin", "M": 1, "Jxy": 1.0, "Jz": 1.0, "h": 0.0},
        "parameter": {
            "beta": 1.0,
            "ntau": NTAU,
            "nset": 2,
            "npre": 100,
            "ntherm": 100,
            "ndecor": 10,
            "nmcs": 500,
        },
        "kpoints": {"ksteps": 1},
    }
    geninp(param, SEED, name=name)
    run("dla", BINDIR=BINDIR, name=name)

    error, where = greens_function_mismatch(name)
    succ = error < TOLERANCE
    print("{0}: max|ck - FT[cf]| = {1:.3e} {2}".format(latname, error, succ))
    if not succ:
        print("  the largest mismatch is at {0} of ck_{1}.dat".format(where, name))
    return succ


results = [check(latname) for latname in LATTICES]
sys.exit(0 if all(results) else 1)
