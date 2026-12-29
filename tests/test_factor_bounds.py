# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent arithmetic and boundary checks for the scoring experiment."""

from itertools import product

import pytest

from research.factor_bounds import RunExperiment, Study


def test_BranchesAndSensitivity():
    """Check labels, contributions, a branch tie and a second control stage."""

    report = RunExperiment()
    assert report == RunExperiment()
    first, second = report["first"], report["second"]
    assert first["contributions"] == pytest.approx((0.32, 0.15, 0.10, 0.03))
    assert first["active"] == "critical" and first["terms"] == ("High",)
    assert first["weighted"] == pytest.approx(0.60)
    assert report["perturbed"]["score"] - first["score"] == pytest.approx(-0.05)
    assert second["active"] == "weighted" and second["terms"] == ("Med",)
    assert second["score"] == pytest.approx(0.46)
    assert Study((0.5,) * 4)["active"] == "tie"
    assert report["cooling"]["weighted"] == pytest.approx(0.72)
    assert report["fanFraction"] == pytest.approx(0.90)


def test_RationalGridAndMonotonicity():
    """Compare 625 scores with an integer oracle and check every adjacent pair."""

    scores = {}
    for coordinates in product(range(5), repeat=4):
        a, b, c, d = coordinates
        weighted = (8 * a + 5 * b + 4 * c + 3 * d) / 80
        critical = min(4 * a, 16 - (4 - b) * (4 - c)) / 16
        score = Study(tuple(x / 4 for x in coordinates))["score"]
        assert score == pytest.approx(max(weighted, critical), rel=0, abs=1e-14)
        scores[coordinates] = score
        for axis, value in enumerate(coordinates):
            if value:
                neighbor = (*coordinates[:axis], value - 1, *coordinates[axis + 1:])
                assert scores[neighbor] <= score


def test_UnknownIsNotAnObservedZero():
    """Compare explicit rejection, partial mean, abstention and attained endpoints."""

    values = (0.8, None, 0.5, 0.2)
    report = Study(values)
    assert report["coverage"] == pytest.approx(0.75)
    assert report["bounds"]["weighted"] == pytest.approx((0.45, 0.70))
    assert report["bounds"]["critical"] == pytest.approx((0.5, 0.8))
    assert report["bounds"]["score"] == pytest.approx((0.5, 0.8))
    for step in range(101):
        complete = Study((0.8, step / 100, 0.5, 0.2))
        assert complete["coverage"] == 1 and 0.50 <= complete["score"] <= 0.80
    with pytest.raises(ValueError, match="Missing"):
        Study(values, missing="reject")
    assert "score" not in Study(values, missing="abstain")
    assert Study(values, missing="observed")["observedMean"] == pytest.approx(0.6)
    assert Study((None,) * 4)["bounds"]["score"] == (0, 1)
    assert Study((None,) * 4, missing="observed")["observedMean"] is None
    assert Study(values, (1, 0, 0, 0))["coverage"] == 1
    assert Study((0, 0, 0, 0))["score"] == 0


@pytest.mark.parametrize("bad", (-1, 1.01, float("inf"), float("nan"), True, "missing"))
def test_RejectInvalidInputs(bad):
    """Prevent invalid grades or weights from entering the model."""

    with pytest.raises(ValueError):
        Study((0, bad, 0, 0))
    for weights in ((0,) * 4, (-1, 0, 1, 1), (1, 1, None, 0)):
        with pytest.raises(ValueError):
            Study((0,) * 4, weights)


def test_NormalizationPreservesTheClosedUnitInterval():
    """Rounding individual weights cannot turn an attainable endpoint into an error."""

    complete = Study((1, 1, 1, 1), (1, 1, 2, 14))
    assert complete["weighted"] == complete["coverage"] == complete["score"] == 1
    sparse = Study((0.25, None, None, None), (1e-300, 1e300, 0, 0), missing="observed")
    assert sparse["observedMean"] == 0.25


def test_EndpointShortcutFailsForAnInteriorMaximum():
    """A non-monotone response can exceed both endpoint values."""

    responses = [4 * x * (1 - x) for x in (0, 0.5, 1)]
    assert responses == [0, 1, 0]
