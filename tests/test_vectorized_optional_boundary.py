# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Dependency-isolation evidence that runs even when NumPy is not installed."""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_ScalarAndExperimentImportsWorkWithoutNumpy():
    """Block NumPy imports in a fresh process and exercise the optional failure path."""

    source = '''
import importlib.abc
import sys

class BlockNumpy(importlib.abc.MetaPathFinder):
    """Simulate an installation without the optional array dependency."""

    def find_spec(self, fullname, path=None, target=None):
        """Reject NumPy while delegating every other import to ordinary finders."""

        if fullname == "numpy" or fullname.startswith("numpy."):
            raise ModuleNotFoundError("NumPy intentionally unavailable", name="numpy")

        return None

sys.meta_path.insert(0, BlockNumpy())
import fuzzyroutines
from fuzzyroutines.FuzzyRoutines import MFunction
from experiments.vectorized_membership import EvaluateMembership
from fuzzyroutines.batches import EvaluateMembershipBatch, FuzzifyBatch
from fuzzyroutines import Gaussian, CreateUniversalFuzzyScale
from fuzzyroutines.point_membership import DiscreteMembershipTable, PiecewiseLinearMembership
assert "numpy" not in sys.modules, "Imports must not load optional NumPy."
assert MFunction("gaussian", a=0.0, b=1.0).mju(0.0) == 1.0
table = DiscreteMembershipTable(((0, 0.25),))
curve = PiecewiseLinearMembership(((0, 0), (1, 1)))
assert table(0) == 0.25 and curve(0.5) == 0.5

try:
    EvaluateMembership("gaussian", [0.0], a=0.0, b=1.0)

except ImportError as error:
    assert "requirements-vectorized.txt" in str(error)

else:
    raise AssertionError("Array evaluation must identify the missing optional dependency.")
assert "numpy" not in sys.modules, "Failure must not retain a partial optional dependency."

for operation in (
    lambda: EvaluateMembershipBatch(Gaussian(0.0, 1.0), [0.0]),
    lambda: EvaluateMembershipBatch(table, [0.0]),
    lambda: EvaluateMembershipBatch(curve, [0.5]),
    lambda: FuzzifyBatch(CreateUniversalFuzzyScale(), [0.5]),
):
    try:
        operation()

    except ImportError as error:
        assert "fuzzyroutines[numpy]" in str(error)

    else:
        raise AssertionError("Public batch calls must identify the missing installation extra.")

assert "numpy" not in sys.modules, "Optional calls must not retain a partial dependency."
'''
    completed = subprocess.run(
        [sys.executable, "-c", source], cwd=PROJECT_ROOT,
        capture_output=True, text=True, check=False,
    )
    assert completed.returncode == 0, (
        "Scalar/experiment dependency isolation failed: " + completed.stdout + completed.stderr
    )
