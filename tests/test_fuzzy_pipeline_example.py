# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check the reproducible fold-local pipeline through its JSON shell boundary."""

import json
from fractions import Fraction
from math import sqrt
from pathlib import Path
from subprocess import run
from sys import executable

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMAND = (executable, "-m", "examples.fuzzy_pipeline")


def _IndependentQuantiles(values: list[int]) -> list[float]:
    """Find the five expected peaks with integer quartile ranks and rational interpolation."""

    ordered = sorted(values)
    results = []

    for numerator in range(5):
        left, part = divmod(numerator * (len(ordered) - 1), 4)
        position = ordered[left] if part == 0 else Fraction((4 - part) * ordered[left] + part * ordered[left + 1], 4)
        results.append(float(position))

    return results


def _IndependentErrors(residuals: list[float]) -> dict[str, float]:
    """Recalculate MAE and RMSE directly from the published residuals."""

    count = len(residuals)

    return {"mae": sum(map(abs, residuals)) / count, "rmse": sqrt(sum(error * error for error in residuals) / count)}


def test_ExampleHelpWorksWithoutAnyOptionalDependency() -> None:
    """Expose the command purpose before loading scikit-learn or NumPy."""

    result = run((executable, "-S", "-m", "examples.fuzzy_pipeline", "--help"), cwd=ROOT, capture_output=True, check=True, timeout=30)
    assert b"usage:" in result.stdout and b"fold-fitted" in result.stdout, "The example must expose its help in a core-only environment."


def test_ExampleMeasuresHeldOutFoldsAndVerifiesIsolation(tmpPath) -> None:
    """Check split ownership, an altered held-out probe and error aggregates independently."""

    pytest.importorskip("sklearn")
    reportPath = tmpPath / "fuzzy-pipeline.json"

    with reportPath.open("wb") as stream:
        run(COMMAND, cwd=ROOT, stdout=stream, check=True, timeout=30)

    serialized = reportPath.read_bytes()
    second = run(COMMAND, cwd=ROOT, capture_output=True, check=True, timeout=30)
    assert serialized == second.stdout, "Repeated runs must retain the same splits, coefficients and report values."
    report = json.loads(serialized)
    rows = {row["id"]: row for row in report["rows"]}
    testRows = set()
    pooled = {"raw": [], "fuzzy": []}
    fullQuantiles = _IndependentQuantiles([row["load"] for row in rows.values()])
    assert fullQuantiles == report["allRowsQuantileContrast"], "All-row reference quantiles must match the declared inputs."
    assert report["settings"]["seed"] == 423, "The report must record the fixed split seed."

    for fold in report["folds"]:
        train, test = fold["trainIds"], fold["testIds"]
        assert len(train) == 18 and len(test) == 6, "Four equal folds need 18 training and six test rows."
        assert set(train).isdisjoint(test) and set(train) | set(test) == rows.keys(), "A fold must partition the source data."
        assert testRows.isdisjoint(test), "Each prediction must be made out of fold exactly once."
        testRows.update(test)
        expected = _IndependentQuantiles([rows[rowId]["load"] for rowId in train])
        assert fold["fittedPeaks"] == expected != fullQuantiles, "Learning from all rows would move at least one fitted peak."
        probe = fold["isolation"]
        assert probe["refittedPeaks"] == expected and probe["sameGeometry"], "Perturbing held-out rows cannot move the fitted knots."
        assert probe["samePredictionsOnOriginalInputs"], "The same training rows must retain the fitted readout."
        assert all(load != rows[rowId]["load"] for rowId, load in zip(test, probe["perturbedLoads"], strict=True)), (
            "The perturbation must change every held-out observation."
        )
        assert probe["maxPredictionChangeOnPerturbedInputs"] > 0.6, "The predictor must respond to the changed test inputs."

        for name, result in fold["heldOut"].items():
            errors = [rows[rowId]["target"] - prediction for rowId, prediction in zip(test, result["predictions"], strict=True)]
            assert result["metrics"] == pytest.approx(_IndependentErrors(errors), abs=1e-14, rel=0), (
                "Each fold's errors must use only its held-out predictions."
            )
            pooled[name].extend(errors)

    assert testRows == rows.keys(), "The pooled statistics must include every source row once."

    for name, errors in pooled.items():
        assert report["outOfFoldMetrics"][name] == pytest.approx(_IndependentErrors(errors), abs=1e-14, rel=0), (
            "Pooling must recalculate metrics over individual held-out residuals."
        )

    assert report["outOfFoldMetrics"]["raw"]["mae"] == pytest.approx(0.0476861545930, abs=1e-12, rel=0)
    assert report["outOfFoldMetrics"]["fuzzy"]["mae"] == pytest.approx(0.0077156483851, abs=1e-12, rel=0)
