# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Calibrate split-conformal intervals around a frozen two-rule Sugeno predictor."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from math import ceil, fsum, inf, isfinite
from pathlib import Path
from random import Random

from experiments.benchmark_vectorized_membership import GetEnvironment
from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.fuzzysets import ScalarFuzzySet
from fuzzyroutines.inference import (
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.linguistic import LinguisticTerm
from fuzzyroutines.membership import Triangle
from fuzzyroutines.operators import NegationPolicy, SNormPolicy, TNormPolicy

ALPHA = Fraction(1, 10)
SPLITS = {"train": (43001, 160), "calibration": (43002, 199), "test": (43003, 512)}
SHIFT = 0.12
UNIT = ContinuousUniverse(0, 1, True, True)


@dataclass(frozen=True, slots=True)
class Observation:
    """One synthetic normalized heat reading and observed demand."""

    heat: float
    demand: float


def Generate(seed: int, count: int) -> tuple[Observation, ...]:
    """Draw independent rows with the same bounded, heteroscedastic law."""

    rng = Random(seed)
    rows = []

    for _ in range(count):
        heat = rng.random()
        noise = (0.03 + 0.13 * heat) * (2 * rng.random() - 1)
        rows.append(Observation(heat, 0.25 + 0.45 * heat + noise))

    return tuple(rows)


def Fit(train: tuple[Observation, ...]) -> tuple[SugenoModel, tuple[float, float]]:
    """Learn two singleton consequents by training-only least squares."""

    if len(train) < 2:
        raise ValueError("the training split requires at least two observations")

    meanHeat = fsum(row.heat for row in train) / len(train)
    meanDemand = fsum(row.demand for row in train) / len(train)
    heatVariance = fsum((row.heat - meanHeat)**2 for row in train)

    if heatVariance <= 0:
        raise ValueError("training heat values must vary")

    slope = fsum((row.heat - meanHeat) * (row.demand - meanDemand) for row in train) / heatVariance
    intercept = meanDemand - slope * meanHeat
    consequents = intercept, intercept + slope
    low = LinguisticTerm("low", ScalarFuzzySet(UNIT, Triangle(-1, 0, 1)))
    high = LinguisticTerm("high", ScalarFuzzySet(UNIT, Triangle(0, 1, 2)))
    variable = FuzzyVariable("heat", (low, high))
    rules = tuple(
        SugenoRule(term.name, TermCondition("heat", term.name), ConstantConsequent(value))
        for term, value in zip(variable.terms, consequents, strict=True)
    )
    policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))

    return SugenoModel((variable,), rules, policy, UNIT), consequents


def Predict(model: SugenoModel, rows: tuple[Observation, ...]) -> tuple[float, ...]:
    """Read only input coordinates when evaluating the immutable predictor."""

    return tuple(float(model.Evaluate({"heat": row.heat}).value) for row in rows)


def Scores(rows: tuple[Observation, ...], predictions: tuple[float, ...]) -> tuple[float, ...]:
    """Return absolute residuals in supplied row order."""

    return tuple(abs(row.demand - prediction) for row, prediction in zip(rows, predictions, strict=True))


def Calibrate(scores: tuple[float, ...], alpha: Fraction) -> tuple[int, float]:
    """Select the finite-sample corrected one-based order statistic.

    Infinity denotes the unbounded set if the target coverage cannot use a
    finite calibration order statistic. Ties are retained without interpolation.
    """

    if not scores or not 0 < alpha < 1:
        raise ValueError("nonempty calibration scores and miscoverage strictly between zero and one are required")

    if any(not isfinite(score) or score < 0 for score in scores):
        raise ValueError("calibration scores must be finite and nonnegative")

    rank = ceil((len(scores) + 1) * (1 - alpha))

    return rank, sorted(scores)[rank - 1] if rank <= len(scores) else inf


def Coverage(rows: tuple[Observation, ...], predictions: tuple[float, ...], radius: float) -> dict:
    """Count inclusive prediction interval coverage overall and on two fixed slices."""

    residuals = Scores(rows, predictions)
    covered = tuple(score <= radius for score in residuals)
    slices = {}

    for name in ("below_0.5", "at_or_above_0.5"):
        outcomes = [ok for row, ok in zip(rows, covered, strict=True) if (row.heat < 0.5) == (name == "below_0.5")]
        slices[name] = {
            "count": len(outcomes), "covered": sum(outcomes), "coverage": sum(outcomes) / len(outcomes) if outcomes else None,
        }

    return {
        "count": len(rows), "covered": sum(covered), "coverage": sum(covered) / len(rows) if rows else None,
        "width": 2 * radius if isfinite(radius) else None,
        "unbounded": not isfinite(radius), "heat_slices": slices,
    }


def Identity(rows: tuple[Observation, ...]) -> str:
    """Identify ordered synthetic values independently of JSON float rendering."""

    encoded = "\n".join(f"{row.heat.hex()} {row.demand.hex()}" for row in rows).encode("ascii")

    return sha256(encoded).hexdigest()


def Experiment() -> dict:
    """Fit, freeze, calibrate, then evaluate held-out and shifted outcomes."""

    train = Generate(*SPLITS["train"])
    model, consequents = Fit(train)
    calibration = Generate(*SPLITS["calibration"])
    scores = Scores(calibration, Predict(model, calibration))
    rank, radius = Calibrate(scores, ALPHA)
    test = Generate(*SPLITS["test"])
    predictions = Predict(model, test)
    splits = {"train": train, "calibration": calibration, "test": test}
    shifted = tuple(Observation(row.heat, row.demand + SHIFT) for row in test)

    return {
        "split_identity": {
            name: {"seed": seed, "count": count, "sha256": Identity(splits[name])}
            for name, (seed, count) in SPLITS.items()
        },
        "predictor": {"fitted_on": "train", "singleton_consequents": consequents},
        "calibration": {
            "alpha": str(ALPHA), "rank": rank, "radius": radius if isfinite(radius) else None,
            "unbounded": not isfinite(radius), "scores_in_row_order": scores,
        },
        "test": Coverage(test, predictions, radius),
        "shifted_test": {"paired_target_shift": SHIFT, "sha256": Identity(shifted), **Coverage(shifted, predictions, radius)},
    }


def Main() -> None:
    """Write all calibration evidence as one JSON document."""

    environment = GetEnvironment()
    environment["source_sha256"]["research/conformal_sugeno.py"] = sha256(Path(__file__).read_bytes()).hexdigest()
    report = {"environment": environment, "invocation": [sys.executable, *sys.orig_argv[1:]], **Experiment()}
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    Main()
