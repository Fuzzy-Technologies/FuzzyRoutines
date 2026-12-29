# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent controls for the bounded interval type-2 research prototype."""

from fractions import Fraction
from random import Random

import pytest

from fuzzyroutines.exceptions import UndefinedResultError
from research.interval_type2 import KNEE, Reduce, Scenario, TypeOne, VertexOracle


def test_UncertainCoolingThresholdCrossesTheReviewLevel():
    """Recover the analytical two-rule interval and its degenerate scalar control."""

    center = Fraction(1, 2)
    rules = Scenario(center)
    assert [rule[1:] for rule in rules] == [(Fraction(1, 4), Fraction(3, 4))] * 2
    assert Reduce(rules) == (Fraction(3, 8), Fraction(5, 8))
    assert Reduce(Scenario(center, (KNEE, KNEE))) == (center, center)
    assert TypeOne().Evaluate({"heat": 0.5}).value == 0.5


def test_SwitchEndpointsMatchAllVerticesOnDeterministicSmallBoxes():
    """Check arbitrary rule order, duplicate consequents and exact rational corners."""

    rng = Random(429)

    for _ in range(80):
        rules = []

        for _ in range(rng.randrange(1, 7)):
            lower, upper = sorted(rng.randrange(9) for _ in range(2))
            rules.append((Fraction(rng.randrange(5), 4), Fraction(lower, 8), Fraction(upper, 8)))

        values = tuple(rules)

        if any(upper > 0 for _, _, upper in values):
            assert Reduce(values[::-1]) == VertexOracle(values), "the endpoint scan must find both exhaustive bounds"

        else:
            with pytest.raises(UndefinedResultError):
                Reduce(values)


def test_NoFiringDiffersFromABoxWithAnOptionalPositiveRule():
    """Reject no positive firing without conflating it with a zero lower bound."""

    for rules in ((), ((0, 0, 0), (1, 0, 0))):
        with pytest.raises(UndefinedResultError):
            Reduce(rules)

    assert Reduce(((0, 0, 1), (1, 0, 1))) == (0, 1)
    assert Reduce(((0.5, 0, 0), (0.25, 0, 1))) == (Fraction(1, 4), Fraction(1, 4))


@pytest.mark.parametrize("rules", [
    ((0, 0.75, 0.25),), ((0, -0.5, 1),), ((0, 0, 1.25),), ((1.25, 0, 1),),
])
def test_InvalidMembershipBoundsFailExplicitly(rules):
    """Reject endpoints outside the closed unit interval and reversed bounds."""

    with pytest.raises(ValueError, match="ordered firing endpoints"):
        Reduce(rules)
