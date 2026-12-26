# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Versioned shared-input workload for offline Sugeno batch experiments."""

from __future__ import annotations

import math
import random
from dataclasses import fields
from fractions import Fraction
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.exceptions import InvalidDomainError, InvalidParameterError, NumericalError, UndefinedResultError
from fuzzyroutines.fuzzysets import ScalarFuzzySet
from fuzzyroutines.inference import (
    AffineConsequent,
    AllOf,
    AnyOf,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    SugenoModel,
    SugenoResult,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.linguistic import LinguisticTerm
from fuzzyroutines.membership import Triangle
from fuzzyroutines.operators import NegationPolicy, SNormPolicy, TNormPolicy
from fuzzyroutines.sugeno_batches import EvaluateSugenoBatch, SugenoBatchResult

type TraceMode = Literal["off", "summary", "full"]
type Observations = NDArray[np.float64] | list[list[float]]
type ScalarRow = tuple[float, int, int, float, SugenoResult | None]

WORKLOAD_ID = "correlated-three-feature-records-v1"
DEFAULT_SEED = 407494
MODEL_FEATURES = ("a", "b", "gate")
FEATURE_NAMES = ("gate", "b", "a")
VARIANT_IDS = tuple(
    f"{order}-{change}"
    for order in ("constant", "affine")
    for change in ("base", "consequent", "weight", "membership")
)
TRACE_MODES = ("off", "summary", "full")
ON_ERROR = "mask"
UNIT = ContinuousUniverse(0, 1, True, True)
GRADE_TOLERANCE = 1e-12
ROUNDING_ULPS = 8
RULE_FIELDS = {
    "antecedents": "antecedentGrade",
    "firings": "firingStrength",
    "consequents": "consequentValue",
    "normalized": "normalizedStrength",
    "contributions": "contribution",
}


def RequireUnoptimizedPython() -> None:
    """Fail closed when Python has disabled assertion-based parity checks."""

    if not __debug__:
        raise RuntimeError("benchmark parity requires unoptimized Python; remove -O and PYTHONOPTIMIZE")


def BuildObservations(size: int, seed: int = DEFAULT_SEED, layout: str = "array") -> Observations:
    """Generate correlated records in source order and inject deterministic witnesses.

    Prefixes are shared across sizes. Regular rows use bounded, correlated
    coordinates. Every 257 rows insert five fixed records: success, nonfinite,
    input-domain failure, no firing, and an affine output-domain failure.
    """

    if size < 1 or layout not in ("array", "list"):
        raise ValueError("use a positive row count and an array or list layout")

    rng = random.Random(seed)
    rows = []

    for index in range(size):
        a = 0.125 + 0.625 * rng.random()
        b = a * 0.75 + 0.25 * rng.random()
        gate = 0.125 + 0.75 * rng.random()
        witness = index % 257
        rows.append([
            [0.5, 0.25, 0.25], [0.5, 0.25, math.nan], [0.5, -0.25, 0.25],
            [0.0, 0.25, 0.25], [0.5, 1.0, 1.0],
        ][witness] if witness < 5 else [gate, b, a])

    if layout == "list":
        return rows

    matrix = np.asarray(rows, dtype=np.float64)
    matrix.setflags(write=False)

    return matrix


def BuildModel(variantId: str) -> SugenoModel:
    """Build a model with a fixed antecedent graph and one designated change."""

    if variantId not in VARIANT_IDS:
        raise ValueError(f"unknown Sugeno variant {variantId!r}")

    order, change = variantId.split("-")
    membershipPeak = 0.625 if change == "membership" else 0.5
    ruleWeight = 0.5 if change == "weight" else 0.75
    shift = 0.0625 if change == "consequent" else 0.0
    inputs = (
        FuzzyVariable("a", (
            LinguisticTerm("low", ScalarFuzzySet(UNIT, Triangle(-1, 0, 1))),
            LinguisticTerm("high", ScalarFuzzySet(UNIT, Triangle(0, 1, 1))),
        )),
        FuzzyVariable("b", (LinguisticTerm("mid", ScalarFuzzySet(UNIT, Triangle(0, membershipPeak, 1))),)),
        FuzzyVariable("gate", (LinguisticTerm("active", ScalarFuzzySet(UNIT, Triangle(0, 0.5, 1))),)),
    )
    gate = TermCondition("gate", "active")
    low = TermCondition("a", "low")
    high = TermCondition("a", "high")
    mid = TermCondition("b", "mid")
    conditions = (AllOf((gate, low)), AllOf((gate, high)), AllOf((gate, AnyOf((low, mid)))))

    if order == "constant":
        consequents = (ConstantConsequent(0.25 + shift), ConstantConsequent(0.625), ConstantConsequent(0.5))

    else:
        consequents = (
            AffineConsequent(0.125, (("a", 0.25 + shift), ("b", 0.125))),
            AffineConsequent(0.25, (("a", 0.875), ("b", 0.0625))),
            AffineConsequent(0.375, (("b", 0.25),)),
        )

    rules = tuple(
        SugenoRule(name, condition, consequent, weight)
        for name, condition, consequent, weight in zip(
            ("low", "high", "middle"), conditions, consequents, (ruleWeight, 1.0, 0.625), strict=True,
        )
    )
    policy = InferencePolicy(TNormPolicy("algebraic"), SNormPolicy("logic"), NegationPolicy("standard"))

    return SugenoModel(inputs, rules, policy, UNIT)


def EvaluateBatch(model: SugenoModel, source: Observations, trace: TraceMode, chunkSize: int) -> SugenoBatchResult:
    """Run exactly one published NumPy operation for a variant."""

    return EvaluateSugenoBatch(model, source, featureNames=FEATURE_NAMES, onError=ON_ERROR, trace=trace, chunkSize=chunkSize)


def EvaluateScalar(model: SugenoModel, source: Observations, trace: TraceMode) -> list[ScalarRow]:
    """Evaluate every row via the public scalar method with matching retention."""

    results = []

    for row in source:
        coordinates = dict(zip(FEATURE_NAMES, map(float, row), strict=True))

        try:
            result = model.Evaluate(coordinates)

        except InvalidDomainError:
            status = 2 if any(not UNIT.Contains(value) for value in coordinates.values()) else 4

        except InvalidParameterError:
            if all(math.isfinite(value) for value in coordinates.values()):
                raise

            status = 1

        except UndefinedResultError:
            status = 3

        except NumericalError:
            status = 5

        else:
            if trace == "off":
                results.append((float(result.value), 0, -1, math.nan, None))

            else:
                firings = [float(rule.firingStrength) for rule in result.rules]
                results.append((
                    float(result.value), 0, sum(value > 0.0 for value in firings), max(firings),
                    result if trace == "full" else None,
                ))

            continue

        results.append((math.nan, status, 0 if status == 3 else -1, 0.0 if status == 3 else math.nan, None))

    return results


def CheckNumeric(actual: NDArray[np.float64], expected: NDArray[np.float64], *, grade: bool) -> float:
    """Check finite values, ADR-0023 tolerance and exact grade branch endpoints."""

    np.testing.assert_array_equal(np.isnan(actual), np.isnan(expected), err_msg="failed rows must contain NaN")
    finite = ~np.isnan(expected)
    expected = expected[finite]
    actual = actual[finite]
    difference = np.abs(actual - expected)
    tolerance = GRADE_TOLERANCE if grade else np.maximum(GRADE_TOLERANCE, ROUNDING_ULPS * np.spacing(np.abs(expected)))
    assert np.all(difference <= tolerance), "batch must match the scalar reference within ADR-0023 tolerance"

    if grade:
        for endpoint in (0.0, 1.0):
            np.testing.assert_array_equal(actual == endpoint, expected == endpoint, err_msg="grade endpoint decisions changed")

    return float(difference.max(initial=0.0))


def CheckParity(model: SugenoModel, actual: SugenoBatchResult, scalar: list[ScalarRow], trace: TraceMode) -> dict:
    """Check every output position, mask, status, trace field and declaration order."""

    RequireUnoptimizedPython()
    values, status, counts, maxima, details = zip(*scalar, strict=True)
    typedStatus = np.asarray(status, dtype=np.uint8)
    np.testing.assert_array_equal(actual.status, typedStatus, strict=True, err_msg="row status or order changed")
    np.testing.assert_array_equal(actual.validMask, typedStatus == 0, strict=True, err_msg="validity or order changed")
    assert actual.featureNames == MODEL_FEATURES, "batch features must be in model declaration order"
    assert actual.termNames == tuple((item.name, term.name) for item in model.inputs for term in item.terms), "input term order changed"
    assert actual.ruleNames == tuple(rule.name for rule in model.rules), "rule order changed"
    errors = {"values": CheckNumeric(actual.values, np.asarray(values), grade=False)}

    if trace == "off":
        assert actual.trace is None, "trace-off cannot retain evidence"

    else:
        assert actual.trace is not None, "selected firing trace is missing"
        np.testing.assert_array_equal(
            actual.trace.firedRuleCount, np.asarray(counts, dtype=np.int64), strict=True, err_msg="fired rule count changed",
        )
        errors["max_firing"] = CheckNumeric(actual.trace.maxFiringStrength, np.asarray(maxima), grade=True)
        full = actual.trace.full

        if trace == "summary":
            assert full is None, "summary cannot retain per-rule evidence"

        else:
            assert full is not None, "full trace was requested"
            valid = actual.validMask
            successes = [detail for detail in details if detail is not None]
            errors["grades"] = CheckNumeric(
                full.inputGrades, np.asarray([
                    [float(item.grade) for item in detail.inputGrades] if detail else [math.nan] * len(actual.termNames)
                    for detail in details
                ]), grade=True,
            )

            for field, attr in RULE_FIELDS.items():
                target = getattr(full, field)
                expected = np.asarray([[float(getattr(rule, attr)) for rule in detail.rules] for detail in successes])
                expected = expected.reshape((-1, len(model.rules)))
                errors[field] = CheckNumeric(target[valid], expected, grade=field in ("antecedents", "firings", "normalized"))
                assert np.isnan(target[~valid]).all(), "failed rows must discard rule evidence"

            exact = np.asarray([[isinstance(rule.normalizedStrength, Fraction) for rule in detail.rules] for detail in successes], dtype=bool)
            np.testing.assert_array_equal(full.exactRatios[valid], exact.reshape((-1, len(model.rules))), strict=True)
            assert not full.exactRatios[~valid].any(), "failed rows must discard exact-ratio flags"
            np.testing.assert_array_equal(full.ruleWeights, [float(rule.weight) for rule in model.rules])

    return {
        "passed": True, "rows": len(scalar),
        "status_counts": {str(code): int(count) for code, count in zip(*np.unique(typedStatus, return_counts=True), strict=True)},
        "maximum_absolute_errors": errors,
    }


def ResultPayload(result: SugenoBatchResult) -> int:
    """Count only ndarray data retained by a public result."""

    payload = result.values.nbytes + result.status.nbytes + result.validMask.nbytes

    if result.trace is not None:
        payload += result.trace.firedRuleCount.nbytes + result.trace.maxFiringStrength.nbytes

        if result.trace.full is not None:
            payload += sum(getattr(result.trace.full, field.name).nbytes for field in fields(result.trace.full))

    return payload
