"""The on-site Green's function at tau = 0 of S=1/2 models is 1/2,

    G(r=0, tau=0) = [<S^+ S^-> + <S^- S^+>] / 2 = 1/2.

tau = 0 on the site of the tail is where the head of the worm starts and
ends, so that the count of this bin depends on comparisons of times which
are equal up to rounding.  It was wrong by 0.1 % in general and almost
vanished for some pairs of beta and ntau (beta / (beta / ntau) < ntau).

The momentum space Green's function (ck) counts the bins by its own code,
and this bin contributes to tau = 0 of all the wave vectors.  ck is hence
compared with the Fourier transform of the real space one (cf).
"""

import sys

from common import cleanup, geninp, greens_function_mismatch, read_result, run

if len(sys.argv) < 2:
    print("usage: python onsite_greens_function.py <path/to/bin>")
    sys.exit(1)

BINDIR = sys.argv[1]

SEED = 19937
BETA = 3.0
# with 59, int(BETA / (BETA / ntau)) is 58
NTAUS = [12, 59]
# every worm contributes exactly once in the Heisenberg model without field
TOLERANCE = 1.0e-7
# cf and ck are written with 8 digits, while one miscounted step of the worm
# changes ck by 2 WDIAG / (NCYC nmcs nset), about 6e-6 in these runs
TOLERANCE_CK = 1.0e-7


def check(ntau):
    name = "onsite_greens_function_{0}".format(ntau)
    cleanup(name)
    param = {
        "lattice": {"lattice": "hypercubic", "dim": 1, "L": [8]},
        "hamiltonian": {"model": "spin", "M": 1, "Jxy": -1.0, "Jz": -1.0, "h": 0.0},
        "parameter": {
            "beta": BETA,
            "ntau": ntau,
            "nset": 4,
            "npre": 1000,
            "ntherm": 1000,
            "ndecor": 1000,
            "nmcs": 5000,
        },
        "kpoints": {"ksteps": 1},
    }
    geninp(param, SEED, name=name)
    run("dla", BINDIR=BINDIR, name=name)

    value, error = read_result("cf_{0}.dat".format(name))["C0t0"]
    succ = abs(value - 0.5) <= max(5 * error, TOLERANCE)
    print("ntau = {0}: G(r=0, tau=0) = {1} +- {2} {3}".format(ntau, value, error, succ))

    mismatch, where = greens_function_mismatch(name)
    succ_ck = mismatch < TOLERANCE_CK
    print("ntau = {0}: max|ck - FT[cf]| = {1:.3e} {2}".format(ntau, mismatch, succ_ck))
    if not succ_ck:
        print("  the largest mismatch is at {0} of ck_{1}.dat".format(where, name))
    return succ and succ_ck


results = [check(ntau) for ntau in NTAUS]
sys.exit(0 if all(results) else 1)
