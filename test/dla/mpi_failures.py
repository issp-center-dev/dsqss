"""A failure of some of the MPI processes must stop all of them.

After exit() of a process alone, the other processes wait for it forever
unless the launcher stops them, which not all the launchers do.  dla calls
MPI_Abort() at the errors which only some of the processes may reach, and,
as a safety net, when a process exits without MPI_Finalize().
"""

import os
import subprocess
import sys

from common import cleanup, geninp
from mpi_launcher import ABORT_REPORT, check_failure, describe

if len(sys.argv) < 2:
    print("usage: python mpi_failures.py <path/to/bin> [mpiexec]")
    sys.exit(1)

EXE = os.path.join(sys.argv[1], "dla")
MPIEXEC = sys.argv[2] if len(sys.argv) > 2 else "mpiexec"
SEED = 19937
NPROC = 2


def prepare(name, simtime=0.0):
    cleanup(name)
    param = {
        "lattice": {"lattice": "hypercubic", "dim": 1, "L": [4]},
        "hamiltonian": {"model": "spin", "M": 1, "Jxy": 1.0, "Jz": 1.0},
        "parameter": {
            "beta": 1.0,
            "nset": 2,
            "npre": 100,
            "ntherm": 100,
            "ndecor": 100,
            "nmcs": 100,
        },
        "kpoints": {},
    }
    geninp(param, SEED, simtime=simtime, name=name)
    return "qmc_{0}.inp".format(name)


def test_failure_of_rank_0():
    # only the process of rank 0 checks the output files
    inp = prepare("mpi_rank0")
    with open(inp) as f:
        lines = [line for line in f if line.split("=")[0].strip().lower() != "outfile"]
    with open(inp, "w") as f:
        f.writelines(lines)
        f.write("outfile = no_such_directory/out.dat\n")
    return check_failure(MPIEXEC, NPROC, [EXE, inp])


def test_failure_of_rank_1():
    # each process has its own checkpoint file
    inp = prepare("mpi_rank1", simtime=1000.0)
    # "not finished", followed by nothing
    with open("res_mpi_rank1.dat.1.cjob", "wb") as f:
        f.write(b"\0")
    return check_failure(MPIEXEC, NPROC, [EXE, inp])


def test_failure_of_all_ranks():
    # an error of the input which all the processes read, where they call
    # exit(1) themselves: the safety net
    inp = prepare("mpi_all")
    with open("algorithm_mpi_all.xml", "w") as f:
        f.write("<Algorithm>\n<General>\n</Algorithm>\n")
    return check_failure(MPIEXEC, NPROC, [EXE, inp])


def test_uncaught_exception():
    # a value of the input which is not a number throws an exception, which
    # does not end the process by exit()
    inp = prepare("mpi_exception")
    with open(inp) as f:
        lines = [line for line in f if line.split("=")[0].strip().lower() != "beta"]
    with open(inp, "w") as f:
        f.writelines(lines)
        f.write("beta = not_a_number\n")
    return check_failure(MPIEXEC, NPROC, [EXE, inp])


def test_single_process_does_not_call_mpi_abort():
    # there is nobody to stop, and the report of MPI_Abort would hide the
    # error message
    inp = prepare("mpi_single")
    with open("algorithm_mpi_single.xml", "w") as f:
        f.write("<Algorithm>\n<General>\n</Algorithm>\n")
    p = subprocess.run(
        [EXE, inp],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        timeout=60,
    )
    problems = []
    if p.returncode != 1:
        problems.append("ended with the status {0}".format(p.returncode))
    if ABORT_REPORT.search(p.stdout):
        problems.append("MPI_Abort was called")
    return problems


print(describe(MPIEXEC))
failed = False
for testname, test in sorted(globals().items()):
    if not testname.startswith("test_"):
        continue
    problems = test()
    if problems:
        print("FAILED", testname, "\n  ".join(problems))
        failed = True
    else:
        print("PASSED", testname)
sys.exit(1 if failed else 0)
