from __future__ import print_function

import glob
import os
import platform
import unittest

from mpi_launcher import check_failure, describe, run

is_python3 = int(platform.python_version_tuple()[0]) == 3


class Test_PMWA_RESTART(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.path_to_exe = "../../../../src/pmwa/pmwa_H"
        self.path_to_test = "/data/pmwa_restart"

    def test_pmwa_restart_success(self):
        os.chdir(self.cwd + self.path_to_test)
        self.assertIs(0, os.system(self.path_to_exe + " param.in"))
        self.assertIs(0, os.system(self.path_to_exe + " param.restart.in"))
        os.chdir(self.cwd)

    def test_pmwa_restart_fail(self):
        os.chdir(self.cwd + self.path_to_test)
        self.assertIs(0, os.system(self.path_to_exe + " param.in"))
        self.assertIsNot(0, os.system(self.path_to_exe + " param.restart.fail.in"))
        os.chdir(self.cwd)

    def write_param(self, filename, **params):
        with open("param.in") as f:
            dict_param = dict(line.split(" = ") for line in f.read().splitlines())
        dict_param.update(npre=100, ntherm=100, ndcorr=100, nmcs=100)
        dict_param.update(params)
        with open(filename, "w") as f:
            for key, value in dict_param.items():
                f.write("{0} = {1}\n".format(key, value))

    def test_pmwa_restart_with_many_digits_of_beta(self):
        os.chdir(self.cwd + self.path_to_test)
        try:
            for runtype in (0, 1):
                self.write_param(
                    "param.digits.in",
                    beta="3.3333333333333335",
                    outfile="digits.log",
                    runtype=runtype,
                )
                self.assertEqual(0, os.system(self.path_to_exe + " param.digits.in"))
        finally:
            os.chdir(self.cwd)

    def test_pmwa_broken_lattice_file_is_reported_by_exit_status(self):
        os.chdir(self.cwd + self.path_to_test)
        try:
            with open("lattice.broken.xml", "w") as f:
                f.write("<LATTICE>\n<Dimension> 1 </Dimension>\n</LATTICE>\n")
            self.write_param(
                "param.broken.in", latfile="lattice.broken.xml", outfile="broken.log"
            )
            self.assertNotEqual(0, os.system(self.path_to_exe + " param.broken.in"))
        finally:
            os.chdir(self.cwd)

    def test_pmwa_failure_of_one_process_stops_the_others(self):
        # Each process has its own event file.  Without that of rank 1, only
        # the process of rank 1 fails, and the other one must not wait for it
        # forever, whether the launcher stops it or not.
        os.chdir(self.cwd + self.path_to_test)
        try:
            exe = os.path.abspath(self.path_to_exe)
            for f in glob.glob("*evout_mpi.log.*"):
                os.remove(f)
            self.write_param("param.mpi.in", outfile="mpi.log", runtype=0)
            status, out = run("mpiexec", 2, [exe, "param.mpi.in"])
            self.assertEqual(0, status, out)
            os.remove("evout_mpi.log.1_rank1.dat")
            self.write_param("param.mpi.in", outfile="mpi.log", runtype=1)
            print(describe("mpiexec"))
            problems = check_failure("mpiexec", 2, [exe, "param.mpi.in"])
            self.assertEqual([], problems, "\n".join(problems))
        finally:
            os.chdir(self.cwd)

    # Errors which all the processes reach: they end by themselves with
    # MPI_Finalize(), and the message of rank 0 must not be lost by the other
    # processes stopping the job first.

    def test_pmwa_usage_is_reported(self):
        os.chdir(self.cwd + self.path_to_test)
        try:
            exe = os.path.abspath(self.path_to_exe)
            status, out = run("mpiexec", 2, [exe])
            self.assertEqual(1, status, out)
            self.assertIn("usage:", out)
        finally:
            os.chdir(self.cwd)

    def test_pmwa_wrong_number_of_processes_is_reported(self):
        os.chdir(self.cwd + self.path_to_test)
        try:
            exe = os.path.abspath(self.path_to_exe)
            # 2 domains along the imaginary time: the number of processes has
            # to be a multiple of 2
            with open("lattice.xml") as f:
                lattice = f.read()
            decomposition = "<NumberOfBDecomposition> {0} </NumberOfBDecomposition>"
            self.assertIn(decomposition.format(1), lattice)
            with open("lattice.domains.xml", "w") as f:
                f.write(
                    lattice.replace(decomposition.format(1), decomposition.format(2))
                )
            self.write_param(
                "param.domains.in", latfile="lattice.domains.xml", outfile="domains.log"
            )
            status, out = run("mpiexec", 3, [exe, "param.domains.in"])
            self.assertEqual(1, status, out)
            self.assertIn("the number of MPI processes (3)", out)
        finally:
            os.chdir(self.cwd)


class Test_PMWA_ANNEAL(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.path_to_exe = "../../../../src/pmwa/pmwa_H"
        self.path_to_test = "/data/pmwa_annealing"

    def test_pmwa_anneal_success(self):
        cwd = os.getcwd()
        os.chdir(self.cwd + self.path_to_test)
        self.assertIs(0, os.system(self.path_to_exe + " param.in"))
        self.assertIs(0, os.system(self.path_to_exe + " param.anneal.in"))
        os.chdir(self.cwd)

    def test_pmwa_anneal_fail(self):
        cwd = os.getcwd()
        os.chdir(self.cwd + self.path_to_test)
        self.assertIs(0, os.system(self.path_to_exe + " param.in"))
        self.assertIsNot(0, os.system(self.path_to_exe + " param.anneal.fail.in"))
        os.chdir(self.cwd)


if __name__ == "__main__":
    unittest.main()
