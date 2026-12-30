# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict typed consumer of monotone grade expressions and endpoint evidence."""

from fractions import Fraction
from typing import assert_type as AssertType

from fuzzyroutines.factor_evidence import FactorEvidence, FactorSummary
from fuzzyroutines.grade_bounds import (
    EvaluateGradeBounds,
    GradeBounds,
    GradeBoundTrace,
    GradeBoundWitness,
    GradeCombination,
    GradeInterval,
    GradeReference,
    WeightedGradeMean,
)


def CheckGradeBoundsConsumer() -> None:
    """Keep exact, optional and immutable evidence usable through public typing."""

    factors = (FactorEvidence("flow", Fraction(2, 3), 2, "observed"), FactorEvidence("load", None, 1, "missing"))
    expression = GradeCombination("max", WeightedGradeMean(), GradeReference("load"))
    result = EvaluateGradeBounds(
        factors, expression, policy="bounds", dependence="independent", intervals={"load": GradeInterval(0, 1)},
    )

    AssertType(result, GradeBounds)
    AssertType(result.observedEvidence, FactorSummary)
    AssertType(result.bounds, GradeInterval | None)
    AssertType(result.lowerWitness, GradeBoundWitness | None)

    if result.lowerWitness is not None:
        AssertType(result.lowerWitness.trace, GradeBoundTrace)
        AssertType(result.lowerWitness.trace.value, Fraction)
        AssertType(result.lowerWitness.trace.branches, tuple[GradeBoundTrace, ...])
        AssertType(result.lowerWitness.trace.denominator, Fraction | None)

    GradeCombination("subtract", GradeReference("load"), WeightedGradeMean())  # type: ignore[arg-type]
    EvaluateGradeBounds(factors, lambda: 0, policy="bounds", dependence="independent")  # type: ignore[arg-type]
    result.bounds = GradeInterval(0, 0)  # type: ignore[misc]
