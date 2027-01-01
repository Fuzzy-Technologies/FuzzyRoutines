# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent arithmetic and provenance checks for scalar OWA."""

from fractions import Fraction
from itertools import permutations, product
from numbers import Real

import pytest

from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError
from fuzzyroutines.owa import EvaluateOwa

GRADES = (("a", Fraction(1, 10)), ("peak", Fraction(19, 20)), ("b", Fraction(1, 10)), ("c", Fraction(1, 10)))
WEIGHTS = (Fraction(3, 5), Fraction(1, 4), Fraction(1, 10), Fraction(1, 20))


def ReferenceOwa(grades: tuple[Fraction, ...], weights: tuple[Fraction, ...]) -> Fraction:
    """Independently recover ranks by counting grade comparisons."""

    terms = []

    for index, grade in enumerate(grades):
        rankIndex = sum(other > grade or (other == grade and otherIndex < index) for otherIndex, other in enumerate(grades))
        terms.append(grade * weights[rankIndex])

    return sum(terms, Fraction())


def test_ExpectedCompensationAndTraceForOneExtremeGrade():
    """Reproduce the exact peaked, uniform and groupwise contributions."""

    peaked = EvaluateOwa(GRADES, WEIGHTS)
    uniform = EvaluateOwa(GRADES, (Fraction(1, 4),) * 4)

    assert peaked.value == Fraction(61, 100)
    assert uniform.value == Fraction(5, 16)
    assert peaked.suppliedRankWeights == WEIGHTS and peaked.suppliedWeightMass == 1
    assert tuple(row.factorId for row in peaked.ranks) == ("peak", "a", "b", "c")
    assert tuple(row.inputIndex for row in peaked.ranks) == (1, 0, 2, 3)
    assert tuple(row.rank for row in peaked.ranks) == (1, 2, 3, 4)
    assert tuple(row.tieGroup for row in peaked.ranks) == (1, 2, 2, 2)
    assert tuple(row.effectiveWeight for row in peaked.ranks) == WEIGHTS
    assert tuple(row.contribution for row in peaked.ranks) == (Fraction(57, 100), Fraction(1, 40), Fraction(1, 100), Fraction(1, 200))
    assert len(peaked.tieGroups) == 2
    group = peaked.tieGroups[1]
    assert (group.tieGroup, group.grade, group.firstRank, group.lastRank) == (2, Fraction(1, 10), 2, 4)
    assert group.effectiveWeight == Fraction(2, 5) and group.contribution == Fraction(1, 25)


def test_EveryPermutationPreservesValueAndGroupEvidence():
    """Allow stable per-factor rank assignment while testing invariant group mass."""

    reference = EvaluateOwa(GRADES, WEIGHTS)

    for permuted in permutations(GRADES):
        evidence = EvaluateOwa(permuted, WEIGHTS)
        gradeValues = tuple(grade for _, grade in permuted)

        assert evidence.value == reference.value == ReferenceOwa(gradeValues, WEIGHTS)
        assert evidence.tieGroups == reference.tieGroups
        assert tuple(row.factorId for row in evidence.ranks[1:]) == tuple(
            factorId for factorId, grade in permuted if grade == Fraction(1, 10)
        )
        assert all(permuted[row.inputIndex] == (row.factorId, row.grade) for row in evidence.ranks)

    changed = EvaluateOwa(GRADES[::-1], WEIGHTS)
    originalA = next(row for row in reference.ranks if row.factorId == "a")
    reversedA = next(row for row in changed.ranks if row.factorId == "a")

    assert originalA.effectiveWeight != reversedA.effectiveWeight
    assert originalA.contribution != reversedA.contribution


def test_ExtremaMedianSingletonAndIdempotence():
    """Recover order statistics and exact grade preservation under any accepted weights."""

    points = ((0, Fraction(1, 4)), (1, Fraction(7, 8)), (2, Fraction(1, 2)))
    exactGrade = Fraction(2, 7)
    identical = tuple((index, exactGrade) for index in range(4))

    assert EvaluateOwa(points, (1, 0, 0)).value == Fraction(7, 8)
    assert EvaluateOwa(points, (0, 1, 0)).value == Fraction(1, 2)
    assert EvaluateOwa(points, (0, 0, 1)).value == Fraction(1, 4)
    assert EvaluateOwa((("only", exactGrade),), (1,)).value == exactGrade
    assert EvaluateOwa(identical, WEIGHTS).value == exactGrade


def test_IndependentReferenceMonotonicityAndBoundednessAcrossGrid():
    """Check variable rank changes over all small vectors and upward coordinate steps."""

    weights = (Fraction(2, 7), Fraction(4, 7), Fraction(1, 7))
    levels = (Fraction(0), Fraction(1, 3), Fraction(2, 3), Fraction(1))
    values = {grades: EvaluateOwa(tuple(enumerate(grades)), weights).value for grades in product(levels, repeat=3)}

    for grades, value in values.items():
        assert value == ReferenceOwa(grades, weights)
        assert min(grades) <= value <= max(grades)

        for index, grade in enumerate(grades):
            for higher in levels[levels.index(grade) + 1:]:
                replaced = (*grades[:index], higher, *grades[index + 1:])
                assert values[replaced] >= value


def test_FloatingMassToleranceIsInclusiveAndNormalizationIsExact():
    """Correct only documented floating mass error and retain the supplied exact mass."""

    epsilon = Fraction(1, 2 ** 52)
    report = EvaluateOwa((('first', 1), ('last', 0)), (1.0, epsilon))
    decimals = EvaluateOwa((('peak', .95), ('a', .10), ('b', .10), ('c', .10)), (.60, .25, .10, .05))

    assert report.suppliedWeightMass == 1 + epsilon
    assert report.value == 1 / (1 + epsilon)
    assert sum(row.effectiveWeight for row in report.ranks) == 1
    assert sum(row.contribution for row in report.ranks) == report.value
    assert float(decimals.value) == 0.61

    with pytest.raises(InvalidParameterError, match="unit mass"):
        EvaluateOwa(((0, 1), (1, 0)), (1.0, epsilon * 2))

    with pytest.raises(InvalidParameterError, match="unit mass"):
        EvaluateOwa(((0, 1), (1, 0)), (1, epsilon))


def test_TiesCompareExactSuppliedValuesWithoutTolerance():
    """Separate distinct sub-binary64 grades and retain exact ties."""

    half = Fraction(1, 2)
    delta = Fraction(1, 10 ** 400)
    evidence = EvaluateOwa((("middle", half), ("slight", half + delta), ("same", .5)), (1, 0, 0))

    assert evidence.value == half + delta
    assert tuple(row.factorId for row in evidence.ranks) == ("slight", "middle", "same")
    assert tuple(row.tieGroup for row in evidence.ranks) == (1, 2, 2)
    assert evidence.tieGroups[1].effectiveWeight == 0


@pytest.mark.parametrize("weights,error,reason", [
    ((), InvalidParameterError, "one rank weight per grade"),
    ((1, 0, 0), InvalidParameterError, "one rank weight per grade"),
    ((0, 0), InvalidParameterError, "unit mass"),
    ((1, 1), InvalidParameterError, "unit mass"),
    ((2, -1), InvalidParameterError, "nonnegative"),
    ((float("nan"), 0), InvalidParameterError, "finite"),
    ((float("inf"), 0), InvalidParameterError, "finite"),
    ((float("-inf"), 0), InvalidParameterError, "finite"),
    ((True, 0), InvalidParameterTypeError, "non-boolean"),
    (("1", 0), InvalidParameterTypeError, "non-boolean"),
    ((None, 0), InvalidParameterTypeError, "non-boolean"),
    ({1, 0}, InvalidParameterTypeError, "ordered sequence"),
])
def test_InvalidWeightVectorsFailClosed(weights, error, reason):
    """Reject incorrect length, mass, order, type and nonfinite weights."""

    with pytest.raises(error, match=reason):
        EvaluateOwa((("one", 1), ("zero", 0)), weights)


@pytest.mark.parametrize("grades,weights,error,reason", [
    ((), (), InvalidParameterError, "nonempty"),
    ({"name": 1}, (1,), InvalidParameterTypeError, "ordered sequence"),
    ((("name",),), (1,), InvalidParameterTypeError, "tuple"),
    ((("name", None),), (1,), InvalidParameterError, "missing a grade"),
    ((("low", 0), ("missing", None)), (1, 0), InvalidParameterError, "missing a grade"),
    ((("bad", True),), (1,), InvalidParameterTypeError, "non-boolean"),
    ((("bad", -1),), (1,), InvalidParameterError, "closed interval"),
    ((("bad", 1 + Fraction(1, 10 ** 400)),), (1,), InvalidParameterError, "closed interval"),
    ((("bad", float("nan")),), (1,), InvalidParameterError, "finite"),
    ((("bad", float("inf")),), (1,), InvalidParameterError, "finite"),
    (((True, 1),), (1,), InvalidParameterTypeError, "factorId"),
    (((" ", 1),), (1,), InvalidParameterError, "nonblank and unique"),
    ((("same", 0), ("same", 1)), (1, 0), InvalidParameterError, "nonblank and unique"),
])
def test_InvalidOrIncompleteNamedGradesRemainUnrankable(grades, weights, error, reason):
    """Require unambiguous ID and grade evidence for every rank."""

    with pytest.raises(error, match=reason):
        EvaluateOwa(grades, weights)


def test_PortableReplayDistinguishesEffectiveWeightsFromSuppliedFloatRatios():
    """Recover the value from exact rank weights and the trace from typed inputs."""

    grades = ((1, 0), ("1", 1))
    result = EvaluateOwa(grades, (0.1, 0.9))
    assert result.suppliedWeightMass == 1 + Fraction(1, 2 ** 55)

    with pytest.raises(InvalidParameterError, match="unit mass"):
        EvaluateOwa(grades, result.suppliedRankWeights)

    effective = tuple(row.effectiveWeight for row in result.ranks)
    replay = EvaluateOwa(grades, effective)
    assert replay.value == result.value and replay.suppliedWeightMass == 1
    assert tuple(row.factorId for row in replay.ranks) == ("1", 1)
    restored = tuple(float(weight) for weight in result.suppliedRankWeights)
    assert EvaluateOwa(grades, restored) == result


@Real.register
class _FloatOnlyReal:
    """Expose an exact magnitude through comparison but a rounded float conversion."""

    def __init__(self, magnitude: Fraction) -> None:
        """Retain the value before conversion."""

        self.magnitude = magnitude

    def __float__(self) -> float:
        """Round as required by the float protocol."""

        return float(self.magnitude)

    def __eq__(self, other: object) -> bool:
        """Compare the original magnitude with the converted number."""

        return self.magnitude == other


def test_RoundingCannotHideAnInvalidGradeOrCreateATie():
    """Do not move a grade across a boundary to form an exact tie."""

    gap = Fraction(1, 2 ** 80)
    assert EvaluateOwa((("a", _FloatOnlyReal(1)),), (1,)).value == 1

    for grade in (1 + gap, 1 - gap):
        with pytest.raises(InvalidParameterError, match="exactly"):
            EvaluateOwa((("a", _FloatOnlyReal(grade)), ("b", 1)), (1, 0))

    with pytest.raises(InvalidParameterError, match="exactly"):
        EvaluateOwa((("a", 1),), (_FloatOnlyReal(1 - gap),))
