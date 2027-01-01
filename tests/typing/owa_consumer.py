# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict typed consumer of scalar OWA results and rank evidence."""

from fractions import Fraction
from typing import assert_type as AssertType

from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.owa import EvaluateOwa, OwaRank, OwaResult, OwaTieGroup


def CheckOwaConsumer(grade: MembershipScalar) -> None:
    """Apply explicit rank weights and inspect immutable evidence types."""

    result = EvaluateOwa((("sensor", grade), (0, Fraction(1, 3))), (Fraction(2, 3), Fraction(1, 3)))

    AssertType(result, OwaResult)
    AssertType(result.value, Fraction)
    AssertType(result.ranks, tuple[OwaRank, ...])
    AssertType(result.ranks[0].factorId, str | int)
    AssertType(result.ranks[0].effectiveWeight, Fraction)
    AssertType(result.ranks[0].contribution, Fraction)
    AssertType(result.tieGroups, tuple[OwaTieGroup, ...])
    AssertType(result.tieGroups[0].grade, Fraction)
    AssertType(result.suppliedRankWeights, tuple[Fraction, ...])
    AssertType(result.suppliedWeightMass, Fraction)

    EvaluateOwa((("sensor", None),), (1,))  # type: ignore[arg-type]
    EvaluateOwa((("sensor", grade),), ("1",))  # type: ignore[arg-type]
    result.ranks[0].effectiveWeight = Fraction(0)  # type: ignore[misc]
