"""Running a program on several MPI processes, for the tests of failures."""

import os
import re
import signal
import subprocess

_versions = {}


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


def _openmpi_major(mpiexec):
    """major version of Open MPI, or None for the other launchers"""
    # "mpiexec (OpenRTE) 4.1.6" or "mpiexec (Open MPI) 5.0.9"
    m = re.search(r"\((?:OpenRTE|Open MPI)\) (\d+)\.", _version(mpiexec))
    return int(m.group(1)) if m else None


def reports_abort(mpiexec):
    """whether the launcher is known to mention MPI_Abort when it is called"""
    return _openmpi_major(mpiexec) is not None or "HYDRA" in _version(mpiexec)


def tolerant_options(mpiexec):
    """options with which the launcher lets the other processes go on when one
    of them exits with a non-zero status, as srun does by default.

    None if such options are not known for this launcher.
    """
    major = _openmpi_major(mpiexec)
    if major is not None and major >= 5:
        return ["--runtime-options", "error-nonzero-status=0"]
    return None


def run(mpiexec, nproc, command, options=(), timeout=60):
    """run `command` on `nproc` processes.

    Returns the exit status (None if it did not end in `timeout` seconds and
    was stopped) and the output.
    """
    # Open MPI refuses more processes than cores unless it is told to accept
    # them.  Open MPI 5 is told so by the environment, which needs no knowledge
    # of the launcher: its version cannot be read from "mpiexec --version"
    # where its help texts are not installed (Ubuntu 26.04), and the other
    # launchers ignore the variable.
    env = dict(os.environ)
    env.setdefault("PRTE_MCA_rmaps_default_mapping_policy", ":oversubscribe")
    cmd = [mpiexec]
    major = _openmpi_major(mpiexec)
    if major is not None and major < 5:
        cmd.append("--oversubscribe")
    cmd.extend(options)
    cmd.extend(["-np", str(nproc)])
    cmd.extend(command)
    p = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        start_new_session=True,
        env=env,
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
        if reports_abort(mpiexec) and "mpi_abort" not in out.lower():
            found.append("MPI_Abort was not called")
        if found:
            problems.extend(f + where for f in found)
            problems.append("output{0}:\n{1}".format(where, tail(out)))
    return problems
