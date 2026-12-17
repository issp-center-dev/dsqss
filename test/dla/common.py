import glob
import os
import re
import subprocess as sub
import sys
import xml.etree.ElementTree as ET

import dsqss
import dsqss.dla_pre
import numpy as np
import scipy.stats as stats


def p_value(X, E, N, Y):
    if E == 0.0:
        if X == Y:
            t = 0.0
        else:
            t = float("inf")
    else:
        t = (X - Y) / E
    return 2 * stats.t.cdf(-np.abs(t), N - 1)


def cleanup(name=""):
    if name != "":
        name = "_{0}".format(name)
    for prefix, suffix in [
        ("hamiltonian", ".xml"),
        ("algorithm", ".xml"),
        ("lattice", ".xml"),
        ("wavevector", ".xml"),
        ("displacement", ".xml"),
        ("wv", ".xml"),
        ("dp", ".xml"),
        ("res", ".dat"),
        ("sf", ".dat"),
        ("cf", ".dat"),
        ("ck", ".dat"),
    ]:
        fname = "{0}{1}{2}".format(prefix, name, suffix)
        if os.path.exists(fname):
            os.remove(fname)
    # Checkpoint files (res<name>.dat.<rank>.cjob and their .tmp): a stale
    # one left by an interrupted run would be loaded by the next dla run,
    # which then skips the simulation instead of starting fresh.
    for fname in glob.glob("res{0}.dat.*.cjob".format(name)) + glob.glob(
        "res{0}.dat.*.cjob.tmp".format(name)
    ):
        os.remove(fname)


def geninp(param, seed, simtime=0.0, name=""):
    if name != "":
        name = "_{0}".format(name)
    p = param["parameter"]
    p["latfile"] = "lattice{0}.xml".format(name)
    p["algfile"] = "algorithm{0}.xml".format(name)
    p["outfile"] = "res{0}.dat".format(name)
    p["wvfile"] = "wv{0}.xml".format(name)
    p["dispfile"] = "dp{0}.xml".format(name)
    p["sfoutfile"] = "sf{0}.dat".format(name)
    p["cfoutfile"] = "cf{0}.dat".format(name)
    p["ckoutfile"] = "ck{0}.dat".format(name)
    p["seed"] = seed
    p["simulationtime"] = simtime

    dsqss.dla_pre.dla_pre(param, "qmc{0}.inp".format(name))


def run(exename, BINDIR=".", name=""):
    if name != "":
        name = "_{0}".format(name)

    retval = sub.call(["{0}/{1}".format(BINDIR, exename), "qmc{0}.inp".format(name)])
    if retval != 0:
        sys.exit(retval)


def read_result(filename):
    res = {}
    with open(filename) as f:
        for line in f:
            if not line.startswith("R"):
                continue
            words = line.split()
            res[words[1]] = tuple(map(float, words[3:5]))
    return res


def load_phases(filename):
    """exp(i k r) in the wavevector file as an array of [site, k]"""
    root = ET.parse(filename).getroot()
    nsites = int(root.find("NumberOfSites").text)
    nk = int(root.find("NumberOfWaveVectors").text)
    phases = np.full((nsites, nk), np.nan, dtype=complex)
    for rk in root.iter("RK"):
        c, s, site, k = rk.text.split()
        phases[int(site), int(k)] = complex(float(c), float(s))
    if np.isnan(phases).any():
        raise RuntimeError(
            "{0} lacks the phases of some sites or wave vectors".format(filename)
        )
    return phases


def load_kinds(filename):
    """index of the displacement in the displacement file as an array of [site, site]"""
    root = ET.parse(filename).getroot()
    nsites = int(root.find("NumberOfSites").text)
    kinds = np.full((nsites, nsites), -1, dtype=int)
    for r in root.iter("R"):
        kind, i, j = map(int, r.text.split())
        kinds[i, j] = kind
    if (kinds < 0).any():
        raise RuntimeError("{0} lacks some pairs of sites".format(filename))
    return kinds


def load_greens_function(filename):
    """C<i>t<t> of cfoutfile or ckoutfile as an array of [i, t]"""
    values = {}
    for key, (mean, _) in read_result(filename).items():
        m = re.fullmatch(r"C(\d+)t(\d+)", key)
        if m:
            values[int(m.group(1)), int(m.group(2))] = mean
    if not values:
        raise RuntimeError("{0} has no Green's function".format(filename))
    n = max(i for i, _ in values) + 1
    ntau = max(t for _, t in values) + 1
    if len(values) != n * ntau:
        raise RuntimeError("{0} lacks some of C<i>t<t>".format(filename))
    G = np.empty((n, ntau))
    for (i, t), mean in values.items():
        G[i, t] = mean
    return G


def greens_function_mismatch(name=""):
    """max |ck - FT[cf]| of the run `name` over the wave vectors and tau, where

        FT[cf](k, tau) = 1/N sum_ij cos(k (r_i - r_j)) cf(r_ij, tau),

    and the name (C<k>t<t>) of the entry of ckoutfile where it is the largest.

    cf and ck are measured on the same configurations, and hence the mismatch
    vanishes within the rounding error of the output files.  The displacement
    file has to have all the pairs of sites: cf counts only the pairs in it,
    while ck counts all of them.
    """
    if name != "":
        name = "_{0}".format(name)
    phases = load_phases("wv{0}.xml".format(name))
    kinds = load_kinds("dp{0}.xml".format(name))
    nsites, nk = phases.shape
    cf = load_greens_function("cf{0}.dat".format(name))
    ck = load_greens_function("ck{0}.dat".format(name))
    if cf.shape != (kinds.max() + 1, ck.shape[1]) or ck.shape[0] != nk:
        raise RuntimeError(
            "cf{0}.dat and ck{0}.dat do not match the displacements, "
            "the wave vectors, or each other".format(name)
        )
    expected = (
        np.einsum("ik,jk,ijt->kt", phases.conj(), phases, cf[kinds]).real / nsites
    )
    mismatch = np.abs(ck - expected)
    k, t = np.unravel_index(mismatch.argmax(), mismatch.shape)
    return float(mismatch[k, t]), "C{0}t{1}".format(k, t)
