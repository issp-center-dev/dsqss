"""The momentum space Green's function (ck) is the Fourier transform of the
real space one (cf),

    ck(k, tau) = 1/N sum_ij cos(k (r_i - r_j)) cf(r_ij, tau).

Both are measured on the same configurations, and hence this holds within the
rounding error of the output files, not only within the statistical error.
"""

import sys
import xml.etree.ElementTree as ET

import numpy as np

from common import cleanup, geninp, read_result, run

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


def load_phases(filename):
    """exp(i k r) as an array of [site, k]"""
    root = ET.parse(filename).getroot()
    nsites = int(root.find("NumberOfSites").text)
    nk = int(root.find("NumberOfWaveVectors").text)
    phases = np.zeros((nsites, nk), dtype=complex)
    for rk in root.iter("RK"):
        c, s, site, k = rk.text.split()
        phases[int(site), int(k)] = complex(float(c), float(s))
    return phases


def load_kinds(filename):
    """index of the displacement as an array of [site, site]"""
    root = ET.parse(filename).getroot()
    nsites = int(root.find("NumberOfSites").text)
    kinds = np.zeros((nsites, nsites), dtype=int)
    for r in root.iter("R"):
        kind, i, j = map(int, r.text.split())
        kinds[i, j] = kind
    return kinds


def load_greens_function(filename, n):
    res = read_result(filename)
    return np.array(
        [[res["C{0}t{1}".format(i, t)][0] for t in range(NTAU)] for i in range(n)]
    )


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

    phases = load_phases("wv_{0}.xml".format(name))
    kinds = load_kinds("dp_{0}.xml".format(name))
    nsites, nk = phases.shape
    cf = load_greens_function("cf_{0}.dat".format(name), kinds.max() + 1)
    ck = load_greens_function("ck_{0}.dat".format(name), nk)

    expected = (
        np.einsum("ik,jk,ijt->kt", phases.conj(), phases, cf[kinds]).real / nsites
    )
    error = np.abs(ck - expected).max()
    succ = error < TOLERANCE
    print("{0}: max|ck - FT[cf]| = {1:.3e} {2}".format(latname, error, succ))
    return succ


results = [check(latname) for latname in LATTICES]
sys.exit(0 if all(results) else 1)
