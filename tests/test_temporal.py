# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Analytical and boundary contracts for scalar temporal relative quantification."""

import sys
from collections import UserString
from fractions import Fraction
from numbers import Real

import pytest

from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from fuzzyroutines.temporal import (
    EvaluateRelativeQuantifier,
    GradeObservation,
    RelativeQuantifier,
)

IDENTITY = RelativeQuantifier(((0, 0), (1, 1)))
MOST = RelativeQuantifier(((0, 0), (Fraction(1, 2), 0), (Fraction(3, 4), 1), (1, 1)))
READINGS = (
    GradeObservation("c", 1), GradeObservation("a", Fraction(1, 2)), GradeObservation("a", 0),
)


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


def test_LossyRealConversionCannotCrossAStepOrHideAnInvalidGrade():
    """Keep binary64 rounding from changing a threshold decision or validating an outlier."""

    half = Fraction(1, 2)
    gap = Fraction(1, 2 ** 80)
    step = RelativeQuantifier(((0, 0), (half, 1), (1, 1)), interpolation="step")
    below = _FloatOnlyReal(half - gap)

    assert step(half - gap) == 0 and step(_FloatOnlyReal(half)) == 1, "The jump belongs to its exact knot"

    with pytest.raises(InvalidParameterError, match="share.*exact"):
        step(below)

    with pytest.raises(InvalidParameterError, match="grade.*exact"):
        GradeObservation("masked", _FloatOnlyReal(1 + gap), False)

    with pytest.raises(InvalidParameterError, match="knots.*exact"):
        RelativeQuantifier(((0, 0), (below, 1), (1, 1)))

    with pytest.raises(InvalidParameterError, match="durationWeights.*exact"):
        EvaluateRelativeQuantifier(READINGS, step, durationWeights=(1, 1, below))


def test_ExactSampleAndDurationQuantification():
    """Use fuzzy membership contributions and the declared curve."""

    samples = EvaluateRelativeQuantifier(READINGS, MOST)
    duration = EvaluateRelativeQuantifier(READINGS, MOST, durationWeights=(2, 1, 1))

    assert (samples.numerator, samples.denominator, samples.share) == (Fraction(3, 2), 3, Fraction(1, 2))
    assert samples.satisfaction == 0
    assert samples.sampleCoverage == samples.eligibleFraction == 1
    assert samples.durationCoverage is None
    assert (duration.numerator, duration.denominator, duration.share) == (Fraction(5, 2), 4, Fraction(5, 8))
    assert duration.satisfaction == Fraction(1, 2)
    assert duration.totalWeight == 4
    assert duration.durationCoverage == duration.eligibleFraction == 1
    assert duration.quantifier is MOST


def test_MissingAndMaskedRowsReduceCoverageAndRetainSeparateCounts():
    """Distinguish unknown, excluded and known zero grades on the same timeline."""

    missing = GradeObservation("gap", None)
    maskedMissing = GradeObservation("warmup-gap", None, False)
    maskedKnown = GradeObservation("warmup", 1, False)
    observations = (*READINGS, missing, maskedMissing, maskedKnown)
    sample = EvaluateRelativeQuantifier((*READINGS, missing), MOST)
    duration = EvaluateRelativeQuantifier(observations, MOST, durationWeights=(2, 1, 1, 2, 1, 1))

    assert sample.share == Fraction(1, 2)
    assert (sample.eligibleCount, sample.missingCount, sample.sampleCoverage) == (3, 1, Fraction(3, 4))
    assert duration.share == Fraction(5, 8)
    assert duration.sampleCoverage == Fraction(1, 2)
    assert duration.durationCoverage == duration.eligibleFraction == Fraction(1, 2)
    assert (duration.eligibleCount, duration.missingCount, duration.maskedCount) == (3, 1, 2)
    assert duration.totalWeight == 8
    assert (duration.numerator, duration.denominator) == (Fraction(5, 2), 4)
    assert duration.observations == observations
    assert tuple(row.sampleId for row in duration.observations) == ("c", "a", "a", "gap", "warmup-gap", "warmup")
    assert all(original is saved for original, saved in zip(observations, duration.observations, strict=True))


def test_EmptyAndUnobservedWindowsDifferFromEligibleZero():
    """Report undefined shares with a reason and keep observed zero assessable."""

    empty = EvaluateRelativeQuantifier((), IDENTITY)
    emptyDuration = EvaluateRelativeQuantifier((), IDENTITY, durationWeights=())
    unavailable = EvaluateRelativeQuantifier((GradeObservation(1, None),), IDENTITY, durationWeights=(9,))
    masked = EvaluateRelativeQuantifier((GradeObservation(1, 1, False),), IDENTITY)
    zero = EvaluateRelativeQuantifier((GradeObservation(1, 0),), IDENTITY)

    assert empty.numerator == empty.denominator == empty.totalWeight == 0
    assert empty.share is empty.satisfaction is empty.sampleCoverage is empty.eligibleFraction is None
    assert empty.reason == emptyDuration.reason == "empty-window" and emptyDuration.durationCoverage is None
    assert unavailable.share is unavailable.satisfaction is None
    assert unavailable.reason == masked.reason == "no-eligible-observations"
    assert unavailable.numerator == unavailable.denominator == 0 and unavailable.totalWeight == 9
    assert unavailable.sampleCoverage == unavailable.durationCoverage == unavailable.eligibleFraction == 0
    assert masked.maskedCount == 1 and masked.missingCount == 0
    assert zero.share == zero.satisfaction == zero.numerator == 0
    assert zero.denominator == zero.totalWeight == zero.eligibleCount == 1 and zero.reason is None


def test_WindowsPreserveOrderAndExactPrefixResults():
    """Close prefixes with aligned durations and preserve ordering independently of prevalence."""

    original = list(READINGS)
    weights = [2, 1, 1]
    expectedShares = (Fraction(1), Fraction(5, 6), Fraction(5, 8))
    prefixes = tuple(
        EvaluateRelativeQuantifier(original[:size], MOST, durationWeights=weights[:size])
        for size in range(1, len(original) + 1)
    )
    reverse = EvaluateRelativeQuantifier(original[::-1], MOST, durationWeights=weights[::-1])
    original.append(GradeObservation("future", 1))
    weights.append(4)
    future = EvaluateRelativeQuantifier(original, MOST, durationWeights=weights)

    assert tuple(report.share for report in prefixes) == expectedShares
    assert tuple(report.satisfaction for report in prefixes) == (1, 1, Fraction(1, 2))
    assert future.share == Fraction(13, 16)
    assert reverse.share == prefixes[-1].share and reverse.observations == READINGS[::-1]
    assert EvaluateRelativeQuantifier(original[:3], MOST, durationWeights=weights[:3]) == prefixes[-1]
    assert prefixes[-1].observations == READINGS and prefixes[-1].durationWeights == (2, 1, 1)


def test_ExactArithmeticPreservesLargeAndTinyWeights():
    """Keep sums past binary64 and adjacent extreme rational shares exact."""

    largest = sys.float_info.max
    enormous = 10 ** 400
    tiny = Fraction(1, enormous)
    largestResult = EvaluateRelativeQuantifier(READINGS, IDENTITY, durationWeights=(largest,) * 3)
    uneven = EvaluateRelativeQuantifier(READINGS, IDENTITY, durationWeights=(enormous, tiny, tiny))

    assert largestResult.denominator == 3 * Fraction(largest)
    assert largestResult.share == Fraction(1, 2)
    assert uneven.denominator == enormous + 2 * tiny
    assert uneven.numerator == enormous + tiny / 2
    assert uneven.share is not None and 0 < uneven.share < 1 and uneven.share == uneven.satisfaction


def test_NormalizedLinearAndStepQuantifiersYieldNonnegativeExactRankIncrements():
    """Use the same bounded quantifier contract for exact rank differences."""

    knots = [(0, 0), (Fraction(1, 2), 1), (1, 1)]
    step = RelativeQuantifier(knots, interpolation="step")
    knots[1] = (Fraction(1, 4), 1)
    coordinates = tuple(Fraction(index, 4) for index in range(5))
    stepValues = tuple(step(share) for share in coordinates)
    linearValues = tuple(MOST(share) for share in coordinates)
    weights = tuple(MOST(Fraction(index, 8)) - MOST(Fraction(index - 1, 8)) for index in range(1, 9))

    assert stepValues == (0, 0, 1, 1, 1)
    assert linearValues == (0, 0, 0, 1, 1)
    assert MOST(Fraction(5, 8)) == Fraction(1, 2)
    assert sum(weights) == 1 and all(weight >= 0 for weight in weights)


@pytest.mark.parametrize("knots", [
    (), ((0, 0),), ((0, 1), (1, 1)), ((0, 0), (1, 0)), ((Fraction(1, 4), 0), (1, 1)),
    ((0, 0), (Fraction(1, 2), 0), (Fraction(1, 2), 1), (1, 1)),
    ((0, 0), (Fraction(3, 4), 0), (Fraction(1, 2), 1), (1, 1)),
    ((0, 0), (Fraction(1, 4), 1), (Fraction(1, 2), 0), (1, 1)),
    ((0, 0), (Fraction(1, 2), 2), (1, 1)),
])
def test_InvalidQuantifierDomainsFailClosed(knots):
    """Reject absent, repeated, reversed and unnormalized curve knots."""

    with pytest.raises(InvalidDomainError):
        RelativeQuantifier(knots)


@pytest.mark.parametrize("value,error", [
    (True, InvalidParameterTypeError), ("0.5", InvalidParameterTypeError), (0.5j, InvalidParameterTypeError),
    (float("nan"), InvalidParameterError), (float("inf"), InvalidParameterError),
    (float("-inf"), InvalidParameterError), (-1, InvalidDomainError),
    (1 + Fraction(1, 10 ** 400), InvalidDomainError),
])
def test_InvalidScalarsAreRejectedForGradesSharesAndKnots(value, error):
    """Reject invalid scalars even when a supplied grade is masked."""

    with pytest.raises(error):
        GradeObservation("masked", value, False)

    with pytest.raises(error):
        IDENTITY(value)

    with pytest.raises(error):
        RelativeQuantifier(((0, 0), (value, Fraction(1, 2)), (1, 1)))


@pytest.mark.parametrize("weights,error", [
    ((2, 1), InvalidParameterError), ((2, 1, 1, 1), InvalidParameterError),
    ((1, 1, 0), InvalidParameterError), ((1, 1, -1), InvalidParameterError),
    ((1, 1, float("inf")), InvalidParameterError), ((1, 1, float("nan")), InvalidParameterError),
    ((1, 1, None), InvalidParameterTypeError), ((1, 1, True), InvalidParameterTypeError),
])
def test_InvalidDurationWeightsRejectEvenExcludedRows(weights, error):
    """Require one strictly positive finite duration per original row."""

    with pytest.raises(error):
        EvaluateRelativeQuantifier((*READINGS[:2], GradeObservation("masked", None, False)), MOST, durationWeights=weights)


@pytest.mark.parametrize("knots", [{(0, 0): 1, (1, 1): 2}, {(0, 0), (1, 1)}, "01", b"01", bytearray(b"01")])
def test_QuantifierKnotsRequireAnOrderedSequence(knots):
    """Reject containers whose iteration cannot specify an ordered curve contract."""

    with pytest.raises(InvalidParameterTypeError, match="knots must be an ordered sequence"):
        RelativeQuantifier(knots)


@pytest.mark.parametrize("observations", [dict.fromkeys(READINGS), set(READINGS), "01", b"01", bytearray(b"01")])
def test_ObservationsRequireAnOrderedSequence(observations):
    """Reject unordered observations, mapping keys and encoded text."""

    with pytest.raises(InvalidParameterTypeError, match="observations must be an ordered sequence"):
        EvaluateRelativeQuantifier(observations, MOST)


@pytest.mark.parametrize("weights", [{1: 5, 2: 1}, {5, 1}, "51", b"51", bytearray((5, 1))])
def test_DurationWeightsRequireAnOrderedSequence(weights):
    """Keep mapping keys and encoded text from silently becoming durations."""

    observations = (READINGS[0], READINGS[2])

    with pytest.raises(InvalidParameterTypeError, match="durationWeights must be an ordered sequence"):
        EvaluateRelativeQuantifier(observations, MOST, durationWeights=weights)


def test_OrderedDurationsFollowTheSuppliedObservationOrder():
    """Pair each duration with its observation before evaluating the share."""

    observations = [READINGS[0], READINGS[2]]
    report = EvaluateRelativeQuantifier(observations, MOST, durationWeights=[5, 1])
    reversedReport = EvaluateRelativeQuantifier(observations[::-1], MOST, durationWeights=(5, 1))

    assert report.observations == tuple(observations)
    assert reversedReport.observations == tuple(reversed(observations))
    assert report.durationWeights == reversedReport.durationWeights == (5, 1)
    assert report.share == Fraction(5, 6) and reversedReport.share == Fraction(1, 6)


def test_InvalidStructuredInputsAreRejected():
    """Keep malformed records, IDs, masks and interpolation outside the contract."""

    with pytest.raises(InvalidParameterTypeError, match="sampleId"):
        GradeObservation(False, 1)

    with pytest.raises(InvalidParameterTypeError, match="eligible"):
        GradeObservation(1, 1, 1)

    with pytest.raises(InvalidParameterTypeError, match="observations"):
        EvaluateRelativeQuantifier((1,), MOST)

    with pytest.raises(InvalidParameterTypeError, match="quantifier"):
        EvaluateRelativeQuantifier(READINGS, None)

    with pytest.raises(InvalidParameterTypeError, match="knots"):
        RelativeQuantifier(((0, 0), (1,)))

    with pytest.raises(InvalidParameterError, match="interpolation"):
        RelativeQuantifier(((0, 0), (1, 1)), interpolation="nearest")

    with pytest.raises(InvalidParameterError, match="interpolation"):
        RelativeQuantifier(((0, 0), (1, 1)), interpolation=UserString("linear"))
