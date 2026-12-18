"""Running a program on several MPI processes, for the tests of failures."""

import os
import re
import signal
import subprocess

_versions = {}
_accepted = {}

TOLERANT = ["--runtime-options", "error-nonzero-status=0"]
OVERSUBSCRIBE = ["--oversubscribe"]

# "MPI_ABORT was invoked" (Open MPI), "application called MPI_Abort" (MPICH),
# or the name "mpi-abort" of the help text which Open MPI could not open
ABORT_REPORT = re.compile(r"mpi[_-]abort", re.IGNORECASE)


def _environment():
    # Open MPI 5 is told by the environment to accept more processes than
    # cores; the other launchers ignore the variable.
    env = dict(os.environ)
    env.setdefault("PRTE_MCA_rmaps_default_mapping_policy", ":oversubscribe")
    return env


def _version(mpiexec):
    if mpiexec not in _versions:
        try:
            _versions[mpiexec] = subprocess.run(
                [mpiexec, "--version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=60,
            ).stdout
        except (OSError, subprocess.SubprocessError):
            _versions[mpiexec] = ""
    return _versions[mpiexec]


def _accepts(mpiexec, options):
    """whether the launcher starts a process with `options`.

    What the launcher can do is found by trying it, not by its name or
    version: "mpiexec --version" of Open MPI 5 tells neither where its help
    texts are not installed (Ubuntu 26.04).
    """
    key = (mpiexec, tuple(options))
    if key not in _accepted:
        try:
            p = subprocess.run(
                [mpiexec] + list(options) + ["-np", "1", "true"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                timeout=60,
                env=_environment(),
            )
            _accepted[key] = p.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _accepted[key] = False
    return _accepted[key]


def _is_openmpi(mpiexec):
    # an option of Open MPI, and not a launcher which accepts anything
    return _accepts(mpiexec, OVERSUBSCRIBE) and not _accepts(
        mpiexec, ["--no-such-option-of-any-launcher"]
    )


def reports_abort(mpiexec):
    """whether the launcher is known to mention MPI_Abort when it is called"""
    return _is_openmpi(mpiexec) or "HYDRA" in _version(mpiexec)


def tolerant_options(mpiexec):
    """options with which the launcher lets the other processes go on when one
    of them exits with a non-zero status, as srun does by default.

    None if such options are not known for this launcher.
    """
    return TOLERANT if _accepts(mpiexec, TOLERANT) else None


def describe(mpiexec):
    """what was found about the launcher, for the log of a test"""
    return (
        "launcher {0}: Open MPI: {1}; reports MPI_Abort: {2}; "
        "tolerant options: {3}".format(
            mpiexec,
            _is_openmpi(mpiexec),
            reports_abort(mpiexec),
            tolerant_options(mpiexec),
        )
    )


def run(mpiexec, nproc, command, options=(), timeout=60):
    """run `command` on `nproc` processes.

    Returns the exit status (None if it did not end in `timeout` seconds and
    was stopped) and the output.
    """
    cmd = [mpiexec]
    if _accepts(mpiexec, OVERSUBSCRIBE):
        # for Open MPI 4, which does not read the variable of _environment()
        cmd.extend(OVERSUBSCRIBE)
    cmd.extend(options)
    cmd.extend(["-np", str(nproc)])
    cmd.extend(command)
    p = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        start_new_session=True,
        env=_environment(),
    )
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        pass
    # Let the launcher stop the processes: they may not be in its process
    # group, so that killing the group alone would leave them.
    p.terminate()
    try:
        out, _ = p.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
    return None, out


def tail(out, nlines=15):
    """the last lines of an output, to be shown with the problems"""
    return "\n".join("    | " + line for line in out.splitlines()[-nlines:])


def check_failure(mpiexec, nproc, command, timeout=60):
    """check that a failure of some of the processes stops all of them.

    Returns a list of the problems found (empty if none), followed by the
    end of the output if there are any.
    """
    cases = [("", ())]
    options = tolerant_options(mpiexec)
    if options is not None:
        cases.append((" with a launcher which does not stop the others", options))

    problems = []
    for where, opts in cases:
        found = []
        status, out = run(mpiexec, nproc, command, options=opts, timeout=timeout)
        if status is None:
            found.append("did not end in {0} s".format(timeout))
        elif status == 0:
            found.append("ended with the status 0")
        # also tells that the program was started at all
        if reports_abort(mpiexec) and not ABORT_REPORT.search(out):
            found.append("MPI_Abort was not called")
        if found:
            problems.extend(f + where for f in found)
            problems.append("output{0}:\n{1}".format(where, tail(out)))
    return problems
