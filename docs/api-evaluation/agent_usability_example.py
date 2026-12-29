# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Classify a ceramic gloss reading and check the grade and decision independently."""

import json
from fractions import Fraction

from fuzzyroutines import ContinuousUniverse, FuzzificationPolicy, LinguisticScale, LinguisticTerm, ScalarFuzzySet
from fuzzyroutines.point_membership import PiecewiseLinearMembership


def Main() -> None:
    """Verify exact linear grades, threshold equality and zero coverage."""

    universe = ContinuousUniverse(0, 40, True, True)
    knots = (
        ("matte", ((0, 0), (10, 1), (26, 0), (40, 0))),
        ("satin", ((0, 0), (12, 0), (30, 1), (40, 0))),
    )
    scale = LinguisticScale(tuple(
        LinguisticTerm(name, ScalarFuzzySet(universe, PiecewiseLinearMembership(points))) for name, points in knots
    ))
    gloss = 18
    result = scale.Fuzzify(gloss)
    cautious = scale.Fuzzify(gloss, FuzzificationPolicy(minimumConfidence=Fraction(1, 2)))
    gap = scale.Fuzzify(0)
    grades = tuple(item.grade for item in result.memberships)
    expected = (Fraction(26 - gloss, 26 - 10), Fraction(gloss - 12, 30 - 12))
    selected = tuple(term.name for term in result.selectedTerms)

    if grades != expected or selected != ("matte",):
        raise ArithmeticError("Gloss classification disagrees with the independent linear ramps.")

    if cautious.isMatch or cautious.memberships != result.memberships or gap.isMatch or gap.confidence != 0:
        raise ArithmeticError("Threshold abstention or zero-coverage evidence changed.")

    print(json.dumps({
        "gloss": gloss, "grades": [str(grade) for grade in grades], "selected": selected,
        "threshold": "1/2", "abstained": not cautious.isMatch, "zeroCoverageAt": 0,
    }, sort_keys=True))


if __name__ == "__main__":
    Main()
