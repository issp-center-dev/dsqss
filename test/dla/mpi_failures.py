"""A failure of some of the MPI processes must stop all of them.

After exit() of a process alone, the other processes wait for it forever
unless the launcher stops them, which not all the launchers do.  dla calls
MPI_Abort() at the errors which only some of the processes may reach, and,
as a safety net, when a process exits without MPI_Finalize().

The processes also wait for each other forever, or fail at the end, when
their checkpoint files do not agree with each other (in the state: none,
suspended, or finished; or in the point where the run was suspended), e.g.,
when the number of processes is not that of the previous run.  dla compares
them among the processes and stops with a message.
"""

import os
import subprocess
import sys

from common import cleanup, geninp
from mpi_launcher import (
    ABORT_REPORT,
    check_failure,
    describe,
    run,
    tail,
    tolerant_options,
)

if len(sys.argv) < 2:
    print("usage: python mpi_failures.py <path/to/bin> [mpiexec]")
    sys.exit(1)

EXE = os.path.join(sys.argv[1], "dla")
MPIEXEC = sys.argv[2] if len(sys.argv) > 2 else "mpiexec"
SEED = 19937
NPROC = 2


def prepare(name, simtime=0.0, nset=2):
    cleanup(name)
    param = {
        "lattice": {"lattice": "hypercubic", "dim": 1, "L": [4]},
        "hamiltonian": {"model": "spin", "M": 1, "Jxy": 1.0, "Jz": 1.0},
        "parameter": {
            "beta": 1.0,
            "nset": nset,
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


class Unprepared(Exception):
    """a run to prepare the files for a test did not end as expected"""


def run_until_suspended(name, nproc=NPROC):
    """leave the checkpoint files of a run suspended by simulationtime"""
    inp = prepare(name, simtime=0.5, nset=1000000)
    status, out = run(MPIEXEC, nproc, [EXE, inp])
    if status != 0:
        raise Unprepared("status {0}\n{1}".format(status, tail(out)))
    return inp


def run_until_finished(name):
    """leave the checkpoint files of a finished run"""
    inp = prepare(name, simtime=1000.0)
    status, out = run(MPIEXEC, NPROC, [EXE, inp])
    if status != 0:
        raise Unprepared("status {0}\n{1}".format(status, tail(out)))
    return inp


def test_failure_of_rank_1():
    # each process has its own checkpoint file
    inp = run_until_suspended("mpi_rank1")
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


def check_stopped_by_all(inp, message, timeout=60):
    """the run stops with `message`; all the processes end by themselves"""
    problems = []
    status, out = run(MPIEXEC, NPROC, [EXE, inp], timeout=timeout)
    if status is None:
        problems.append("did not end in {0} s".format(timeout))
    elif status == 0:
        problems.append("ended with the status 0")
    if message not in out:
        problems.append("'{0}' was not reported".format(message))
    if ABORT_REPORT.search(out):
        problems.append("MPI_Abort was called, by which the message may be lost")
    if problems:
        problems.append("output:\n" + tail(out))

    # Not only rank 0, which the launcher would notice: nobody stops the
    # other processes for them.  The exit status is that of the launcher.
    options = tolerant_options(MPIEXEC)
    if options is not None:
        status, out = run(MPIEXEC, NPROC, [EXE, inp], options=options, timeout=timeout)
        if status is None:
            problems.append(
                "did not end in {0} s with a launcher which does not stop the "
                "others".format(timeout)
            )
    return problems


DIFFERENT_STATES = "not in the same state"
DIFFERENT_POINTS = "not of the same point"


def test_finished_run_with_more_processes():
    inp = run_until_finished("mpi_finished")
    os.remove("res_mpi_finished.dat.1.cjob")
    return check_stopped_by_all(inp, DIFFERENT_STATES)


def test_suspended_run_with_more_processes():
    inp = run_until_suspended("mpi_suspended")
    os.remove("res_mpi_suspended.dat.1.cjob")
    return check_stopped_by_all(inp, DIFFERENT_STATES)


def test_finished_and_suspended_runs():
    inp = run_until_suspended("mpi_mixed")
    # "finished"
    with open("res_mpi_mixed.dat.0.cjob", "wb") as f:
        f.write(b"\1")
    return check_stopped_by_all(inp, DIFFERENT_STATES)


def test_suspended_runs_of_different_points():
    # a run suspended, continued with fewer processes, and suspended again
    # leaves the files of the other processes behind
    name = "mpi_points"
    inp = run_until_suspended(name)
    status, out = run(MPIEXEC, 1, [EXE, inp])
    if status != 0:
        raise Unprepared("status {0}\n{1}".format(status, tail(out)))
    return check_stopped_by_all(inp, DIFFERENT_POINTS)


def test_same_states_are_accepted():
    problems = []
    for prepare_run in (run_until_finished, run_until_suspended):
        inp = prepare_run("mpi_same")
        status, out = run(MPIEXEC, NPROC, [EXE, inp])
        if status != 0 or DIFFERENT_STATES in out or DIFFERENT_POINTS in out:
            problems.append("{0}: status {1}".format(prepare_run.__name__, status))
            problems.append("output:\n" + tail(out))
    return problems


print(describe(MPIEXEC))
failed = False
for testname, test in sorted(globals().items()):
    if not testname.startswith("test_"):
        continue
    try:
        problems = test()
    except Unprepared as e:
        problems = ["could not be prepared: {0}".format(e)]
    if problems:
        print("FAILED", testname, "\n  ".join(problems))
        failed = True
    else:
        print("PASSED", testname)
sys.exit(1 if failed else 0)
