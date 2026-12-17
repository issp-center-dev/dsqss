"""Failures and interruptions of dla must be noticeable and recoverable."""

import os
import shutil
import subprocess as sub
import sys

from common import cleanup, geninp

if len(sys.argv) < 2:
    print("usage: python failures.py <path/to/bin>")
    sys.exit(1)

EXE = os.path.join(sys.argv[1], "dla")
SEED = 19937
STARTED = "Start main calculation."


def prepare(name, simtime=0.0, **parameter):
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
    param["parameter"].update(parameter)
    geninp(param, SEED, simtime=simtime, name=name)
    return "qmc_{0}.inp".format(name)


def replace_parameter(filename, key, value):
    with open(filename) as f:
        lines = [line for line in f if line.split("=")[0].strip().lower() != key]
    with open(filename, "w") as f:
        f.writelines(lines)
        f.write("{0} = {1}\n".format(key, value))


def run(inpfile):
    p = sub.Popen(
        [EXE, inpfile], stdout=sub.PIPE, stderr=sub.STDOUT, universal_newlines=True
    )
    out, _ = p.communicate(timeout=60)
    return p.returncode, out


def test_broken_input_file_is_reported_by_exit_status():
    inp = prepare("broken_input")
    with open("algorithm_broken_input.xml", "w") as f:
        f.write("<Algorithm>\n<General>\n</Algorithm>\n")
    status, _ = run(inp)
    assert status != 0


def test_unwritable_output_file_is_reported_before_simulation():
    for key in ("outfile", "sfoutfile", "cfoutfile", "ckoutfile"):
        inp = prepare("unwritable")
        with open("res_unwritable.dat", "w") as f:
            f.write("previous result\n")
        replace_parameter(inp, key, "no_such_directory/out.dat")
        status, out = run(inp)
        assert status == 1, (key, status)
        assert "no_such_directory/out.dat" in out, key
        assert STARTED not in out, key
        # the results of the previous run are kept
        with open("res_unwritable.dat") as f:
            assert f.read() == "previous result\n", key


def test_write_only_output_file_is_kept_when_run_stops_early():
    inp = prepare("write_only")
    with open("res_write_only.dat", "w") as f:
        f.write("previous result\n")
    os.chmod("res_write_only.dat", 0o200)
    # checked after outfile
    replace_parameter(inp, "ckoutfile", "no_such_directory/out.dat")
    status, _ = run(inp)
    assert status == 1
    assert os.path.exists("res_write_only.dat")
    os.chmod("res_write_only.dat", 0o600)
    with open("res_write_only.dat") as f:
        assert f.read() == "previous result\n"


def test_dangling_link_of_output_file_is_kept_when_run_stops_early():
    inp = prepare("link")
    target = "target_of_link.dat"
    if os.path.lexists(target):
        os.remove(target)
    os.symlink(target, "res_link.dat")
    # checked after outfile
    replace_parameter(inp, "ckoutfile", "no_such_directory/out.dat")
    status, _ = run(inp)
    assert status == 1
    assert os.path.islink("res_link.dat")


def test_run_killed_before_first_checkpoint_can_be_rerun():
    name = "killed"
    inp = prepare(name, simtime=1000.0, nset=1000000)
    p = sub.Popen([EXE, inp], stdout=sub.PIPE, universal_newlines=True)
    for line in p.stdout:
        if STARTED in line:
            break
    p.kill()
    p.communicate()

    # do not clean up here: the files left by the killed run matter
    replace_parameter(inp, "nset", 2)
    status, _ = run(inp)
    assert status == 0
    assert os.path.exists("res_killed.dat")


def test_finished_run_is_not_repeated():
    inp = prepare("finished", simtime=1000.0)
    assert run(inp)[0] == 0
    status, out = run(inp)
    assert status == 0
    assert STARTED not in out


def test_broken_checkpoint_is_reported_by_exit_status():
    inp = prepare("broken_checkpoint", simtime=1000.0)
    # "not finished", followed by nothing
    with open("res_broken_checkpoint.dat.0.cjob", "wb") as f:
        f.write(b"\0")
    status, _ = run(inp)
    assert status != 0


def test_failure_in_writing_checkpoint_is_reported_by_exit_status():
    name = "unwritable_checkpoint"
    inp = prepare(name, simtime=0.5, nset=1000000)
    # a directory in the way of the temporary file of the checkpoint
    obstacle = "res_{0}.dat.0.cjob.tmp".format(name)
    shutil.rmtree(obstacle, ignore_errors=True)
    os.makedirs(os.path.join(obstacle, "not_empty"))
    try:
        status, _ = run(inp)
    finally:
        shutil.rmtree(obstacle)
    assert status != 0


failed = False
for testname, test in sorted(globals().items()):
    if not testname.startswith("test_"):
        continue
    try:
        test()
        print("PASSED", testname)
    except AssertionError as e:
        print("FAILED", testname, e)
        failed = True
sys.exit(1 if failed else 0)
