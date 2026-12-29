# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Compare raw and fold-fitted fuzzy regression on a synthetic load response."""

from __future__ import annotations

import argparse
import json
from math import sqrt
from statistics import fmean
from typing import TYPE_CHECKING

from fuzzyroutines.point_membership import PiecewiseLinearMembership

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray
    from sklearn.pipeline import Pipeline

LOADS = (8, 11, 14, 17, 20, 24, 28, 31, 34, 37, 40, 44, 47, 51, 55, 59, 63, 67, 71, 75, 79, 84, 89, 94)
ROW_IDS = tuple(f"R{index:02d}" for index in range(1, len(LOADS) + 1))
LABELS = ("very-low", "low", "middle", "high", "very-high")
QUANTILES = (0, 0.25, 0.5, 0.75, 1)
BOUNDS = (0, 100)
FOLDS = 4
SEED = 423


def Metrics(observed: NDArray[np.float64], predicted: NDArray[np.float64]) -> dict[str, float]:
    """Compute mean absolute error and root mean squared error in response units."""

    residuals = [float(actual - estimate) for actual, estimate in zip(observed, predicted, strict=True)]

    return {"mae": fmean(abs(error) for error in residuals), "rmse": sqrt(fmean(error**2 for error in residuals))}


def Geometry(fitted: Pipeline) -> tuple[PiecewiseLinearMembership, ...]:
    """Read the fitted term geometry from the pipeline's preprocessing step."""

    result = []

    for term in fitted.named_steps["fuzzy"].scale_.terms:
        membership = term.fuzzySet.membershipFunction
        assert isinstance(membership, PiecewiseLinearMembership), "The fitted pipeline must use inspectable knots."
        result.append(membership)

    return tuple(result)


def Peaks(geometry: tuple[PiecewiseLinearMembership, ...]) -> tuple[float, ...]:
    """Extract the grade-one peak of each fitted term in column order."""

    return tuple(float(next(point for point, grade in item.knots if grade == 1)) for item in geometry)


def CheckFoldIsolation(
    template: Pipeline,
    fitted: Pipeline,
    samples: NDArray[np.float64],
    targets: NDArray[np.float64],
    train: NDArray[np.intp],
    test: NDArray[np.intp],
    originalPredictions: NDArray[np.float64],
) -> dict:
    """Refit after changing only held-out inputs and targets, and compare the learned state."""

    import numpy as np
    from sklearn.base import clone

    changedSamples = samples.copy()
    changedTargets = targets.copy()
    changedSamples[test, 0] = np.where(samples[test, 0] < 50, BOUNDS[1], BOUNDS[0])
    changedTargets[test] = 1 - targets[test]
    refitted = clone(template).fit(changedSamples[train], changedTargets[train])
    changedGeometry = Geometry(refitted)
    changedPredictions = refitted.predict(changedSamples[test])
    sameGeometry = changedGeometry == Geometry(fitted)
    sameReadout = np.array_equal(refitted.predict(samples[test]), originalPredictions)
    assert sameGeometry and sameReadout, "Changing held-out rows must leave the learned partition and readout unchanged."
    maxPredictionChange = float(np.max(np.abs(changedPredictions - originalPredictions)))
    assert maxPredictionChange > 0, "The counterfactual must exercise a different held-out response."

    return {
        "perturbedLoads": changedSamples[test, 0].tolist(),
        "perturbedTargets": changedTargets[test].tolist(),
        "refittedPeaks": Peaks(changedGeometry),
        "sameGeometry": sameGeometry,
        "samePredictionsOnOriginalInputs": sameReadout,
        "maxPredictionChangeOnPerturbedInputs": maxPredictionChange,
    }


def Compare() -> dict:
    """Evaluate both representations on identical held-out folds and pooling rules."""

    import numpy as np
    from sklearn.base import clone
    from sklearn.linear_model import LinearRegression
    from sklearn.model_selection import KFold
    from sklearn.pipeline import Pipeline

    from fuzzyroutines.sklearn_integration import FuzzyTransformer

    samples = np.asarray(LOADS, dtype=np.float64).reshape(-1, 1)
    targets = 0.1 + 0.8 * (samples[:, 0] / 100) ** 2
    raw = Pipeline([("regression", LinearRegression())])
    fuzzy = Pipeline([
        ("fuzzy", FuzzyTransformer(labels=LABELS, quantiles=QUANTILES, bounds=BOUNDS)),
        ("regression", LinearRegression()),
    ])
    outOfFold = {name: np.empty_like(targets) for name in ("raw", "fuzzy")}
    folds = []
    splitter = KFold(n_splits=FOLDS, shuffle=True, random_state=SEED)

    for index, (train, test) in enumerate(splitter.split(samples), 1):
        plain = clone(raw).fit(samples[train], targets[train])
        fitted = clone(fuzzy).fit(samples[train], targets[train])
        predictions = {"raw": plain.predict(samples[test]), "fuzzy": fitted.predict(samples[test])}

        for name, predicted in predictions.items():
            outOfFold[name][test] = predicted

        folds.append({
            "fold": index,
            "trainIds": [ROW_IDS[row] for row in train],
            "testIds": [ROW_IDS[row] for row in test],
            "fittedPeaks": Peaks(Geometry(fitted)),
            "trainingMetrics": {"raw": Metrics(targets[train], plain.predict(samples[train])),
                                "fuzzy": Metrics(targets[train], fitted.predict(samples[train]))},
            "heldOut": {name: {"predictions": values.tolist(), "metrics": Metrics(targets[test], values)}
                        for name, values in predictions.items()},
            "isolation": CheckFoldIsolation(fuzzy, fitted, samples, targets, train, test, predictions["fuzzy"]),
        })

    return {
        "settings": {"folds": FOLDS, "seed": SEED, "labels": LABELS, "quantiles": QUANTILES, "bounds": BOUNDS,
                     "target": "0.1 + 0.8 * (load / 100)**2", "readout": "LinearRegression with intercept"},
        "rows": [{"id": rowId, "load": load, "target": float(target)}
                 for rowId, load, target in zip(ROW_IDS, LOADS, targets, strict=True)],
        "allRowsQuantileContrast": np.quantile(samples[:, 0], QUANTILES, method="linear").tolist(),
        "folds": folds,
        "outOfFoldMetrics": {name: Metrics(targets, predicted) for name, predicted in outOfFold.items()},
    }


def Main(arguments: list[str] | None = None) -> int:
    """Print per-fold predictions, isolation evidence and pooled metrics as JSON."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(arguments)
    print(json.dumps(Compare(), indent=2, allow_nan=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
