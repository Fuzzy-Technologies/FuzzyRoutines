# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict typed consumer of level sets and signed Choquet terms."""

from fractions import Fraction
from typing import assert_type as AssertType

from fuzzyroutines.capacities import TwoAdditiveCapacity
from fuzzyroutines.choquet import (
    ChoquetInteraction,
    ChoquetLevel,
    ChoquetResult,
    ChoquetSingleton,
    EvaluateChoquet,
    EvaluateTwoAdditiveChoquet,
    TwoAdditiveChoquetResult,
)
from fuzzyroutines.membership import MembershipScalar


def CheckChoquetConsumer(grade: MembershipScalar) -> None:
    """Check both representations and immutable exact evidence annotations."""

    capacity = TwoAdditiveCapacity(("a", "b"), {"a": Fraction(2, 5), "b": Fraction(3, 10)}, (("a", "b", Fraction(3, 10)),))
    grades = {"a": grade, "b": Fraction(1, 5)}
    result = EvaluateChoquet(capacity.ToExplicit(), grades)
    pairTerms = EvaluateTwoAdditiveChoquet(capacity, grades)

    AssertType(result, ChoquetResult)
    AssertType(result.value, Fraction)
    AssertType(result.levels, tuple[ChoquetLevel, ...])
    AssertType(result.levels[0].addedCriteria, tuple[str, ...])
    AssertType(pairTerms, TwoAdditiveChoquetResult)
    AssertType(pairTerms.interactions, tuple[ChoquetInteraction, ...])
    AssertType(pairTerms.singletons, tuple[ChoquetSingleton, ...])
    AssertType(pairTerms.interactions[0].contribution, Fraction)

    EvaluateChoquet(capacity, {"a": None})  # type: ignore[dict-item]
    EvaluateTwoAdditiveChoquet(capacity.ToExplicit(), grades)  # type: ignore[arg-type]
    result.levels[0].width = Fraction(1)  # type: ignore[misc]
