from __future__ import print_function

import os
import platform
import unittest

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
