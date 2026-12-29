# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check interval calibration and separation using independent dyadic controls."""

from fractions import Fraction
from math import isinf

import pytest

from research.conformal_sugeno import Calibrate, Coverage, Experiment, Fit, Observation, Predict, Scores


def test_ExactTrainingCalibrationTestOracle():
    """Recover the analytical predictor, corrected rank and inclusive boundaries."""

    train = (Observation(0, 0.25), Observation(0.5, 0.5), Observation(1, 0.75))
    calibration = (Observation(0, 0.25), Observation(0.5, 0.625), Observation(1, 0.5), Observation(1, 0.375))
    test = (Observation(0, 0), Observation(1, 0.5), Observation(0.5, 0.125))
    predictor, endpoints = Fit(train)
    assert endpoints == (0.25, 0.75), "training points lie on y = 1/4 + x/2"
    assert Predict(predictor, test) == (0.25, 0.75, 0.5)
    scores = Scores(calibration, Predict(predictor, calibration))
    assert scores == (0, 0.125, 0.25, 0.375)
    assert Calibrate(scores, Fraction(2, 5)) == (3, 0.25), "the corrected rank uses all n+1 positions"
    assert Coverage(test, Predict(predictor, test), 0.25)["covered"] == 2, "both equal-radius outcomes must be retained"

    modified = tuple(Observation(row.heat, 1 - row.demand) for row in test)
    assert Predict(predictor, modified) == Predict(predictor, test), "withheld targets cannot affect point predictions"


def test_TiedScoresAndUnboundedCalibrationRetainTheirMeaning():
    """Use a discrete order statistic and represent insufficient calibration explicitly."""

    scores = (0.5, 0.25, 0.25)
    assert Calibrate(scores, Fraction(1, 2)) == (2, 0.25)
    rank, radius = Calibrate(scores, Fraction(1, 10))
    assert rank == 4 and isinf(radius)
    observed = Coverage((Observation(1, 1),), (0.0,), radius)
    assert observed["covered"] == 1 and observed["unbounded"] and observed["width"] is None

    for bad in ((), (-1,), (float("nan"),), (float("inf"),)):
        with pytest.raises(ValueError):
            Calibrate(bad, Fraction(1, 2))


def test_SeededSplitsReplayAndExposeCoverageLimits():
    """Verify deterministic split identities and report the fixed-width stress case."""

    first = Experiment()
    assert first == Experiment()
    splits = first["split_identity"]
    assert tuple(row["count"] for row in splits.values()) == (160, 199, 512)
    assert len({row["sha256"] for row in splits.values()}) == 3
    assert first["calibration"]["rank"] == 180
    assert first["calibration"]["radius"] == sorted(first["calibration"]["scores_in_row_order"])[179]
    original, shifted = first["test"], first["shifted_test"]
    assert original["width"] == shifted["width"] == 2 * first["calibration"]["radius"]
    assert (original["covered"], shifted["covered"]) == (445, 198)
    assert sum(case["covered"] for case in original["heat_slices"].values()) == original["covered"]
