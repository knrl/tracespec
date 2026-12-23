"""Run the unittest classes of some modules in a project folder and print {"module.Class.test": passed} as JSON.

    python evaluate.py <folder> <module>...
"""
import importlib
import json
import sys
import unittest

folder, modules = sys.argv[1], sys.argv[2:]
sys.path.insert(0, folder)
out = {}


class Result(unittest.TestResult):
    def startTest(self, test):
        super().startTest(test)
        out[test.id()] = True

    def _bad(self, test):
        out[test.id()] = False

    def addError(self, test, err):
        self._bad(test)

    def addFailure(self, test, err):
        self._bad(test)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self._bad(test)


for name in modules:
    try:
        importlib.import_module(name)
    except Exception:
        out[f"{name}.load"] = False
        continue
    unittest.defaultTestLoader.loadTestsFromName(name).run(Result())
sys.__stdout__.write("\n" + json.dumps(out))
