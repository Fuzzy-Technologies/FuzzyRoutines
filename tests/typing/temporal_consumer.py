# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict typed consumer of relative temporal quantification and its evidence."""

from fractions import Fraction
from typing import assert_type as AssertType

from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.temporal import (
    EvaluateRelativeQuantifier,
    GradeObservation,
    RelativeQuantifier,
    TemporalQuantifierResult,
)


def CheckTemporalConsumer(grade: MembershipScalar) -> None:
    """Check scalar interoperation, callable outputs and immutable window evidence."""

    quantifier = RelativeQuantifier(((0, 0), (1, 1)))
    observations = (GradeObservation("sensor", grade), GradeObservation(1, None))
    report = EvaluateRelativeQuantifier(observations, quantifier, durationWeights=(1, 2))

    AssertType(quantifier(Fraction(1, 2)), Fraction)
    AssertType(report, TemporalQuantifierResult)
    AssertType(report.observations, tuple[GradeObservation, ...])
    AssertType(report.observations[0].grade, Fraction | None)
    AssertType(report.durationWeights, tuple[Fraction, ...] | None)
    AssertType(report.share, Fraction | None)
    AssertType(report.satisfaction, Fraction | None)
    AssertType(report.sampleCoverage, Fraction | None)
    AssertType(report.durationCoverage, Fraction | None)
    AssertType(report.eligibleFraction, Fraction | None)

    RelativeQuantifier(((0, 0), (1, 1)), interpolation="nearest")  # type: ignore[arg-type]
    GradeObservation("sensor", "high")  # type: ignore[arg-type]
    EvaluateRelativeQuantifier((0.5, 1), quantifier)  # type: ignore[arg-type]
    report.numerator = Fraction(0)  # type: ignore[misc]
