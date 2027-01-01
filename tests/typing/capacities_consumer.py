# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict named-capacity consumer contract for the installed package."""

from fractions import Fraction
from typing import assert_type as assertType

from fuzzyroutines.capacities import ExplicitCapacity, TwoAdditiveCapacity


def CheckCapacityConsumer() -> None:
    """Use named scalar subsets and the exact coefficient rows for integration."""

    criteria = ("air", "heat")
    explicit = ExplicitCapacity(criteria, {(): 0, ("air",): Fraction(2, 5), ("heat",): 0.3, criteria: 1})
    sparse = TwoAdditiveCapacity(criteria, {"air": Fraction(2, 5), "heat": Fraction(3, 10)}, (("air", "heat", Fraction(3, 10)),))
    assertType(sparse.criteria, tuple[str, ...])
    assertType(sparse.singletons, tuple[tuple[str, Fraction], ...])
    assertType(sparse.pairs, tuple[tuple[str, str, Fraction], ...])
    assertType(sparse.Value(("air",)), Fraction)
    assertType(sparse.ToExplicit(), ExplicitCapacity)
    assertType(explicit.Value(criteria), Fraction)
    sparse.Value(["air"])  # type: ignore[arg-type]
    sparse.pairs = ()  # type: ignore[misc]
