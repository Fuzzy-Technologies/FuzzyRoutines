# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Deterministic analytic and round-trip evidence for quantile scale fitting."""

from dataclasses import FrozenInstanceError
from fractions import Fraction
from itertools import repeat
from random import Random
from sys import float_info as FLOAT_INFO

import pytest

from fuzzyroutines.configuration import (
    AssembleModel,
    DumpModel,
    LoadModel,
    ScaleDefinition,
)
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from fuzzyroutines.linguistic import LinguisticScale
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.scale_fitting import FitQuantileScale

LABELS = ("low", "mid", "high")
QUANTILES = (0.25, 0.5, 0.75)


def _Grades(scale: LinguisticScale, point: MembershipScalar) -> tuple[MembershipScalar, ...]:
    """Evaluate every declared term in order through the normal scale interface."""

    return tuple(item.grade for item in scale.Fuzzify(point).memberships)


def test_QuantileFitMatchesHandComputedKnotsGradesAndEndpoints() -> None:
    """Check both shoulders, the hand-computed peaks and a complementary ramp."""

    scale = FitQuantileScale((0, 2, 4, 8), LABELS, QUANTILES, -2, 10)
    expected = (
        (-2, (1, 0, 0)), (1.5, (1, 0, 0)), (3, (0, 1, 0)), (4, (0, 0.5, 0.5)), (5, (0, 0, 1)), (10, (0, 0, 1)),
    )

    for coordinate, grades in expected:
        assert _Grades(scale, coordinate) == grades, "The fitted geometry must match the analytic witness"

    for index in range(-16, 81):
        grades = _Grades(scale, index / 8)
        assert sum(grades) == pytest.approx(1, abs=FLOAT_INFO.epsilon, rel=0), (
            "At most two independently rounded ramps must sum to one within binary64 precision"
        )

    for coordinate in (-3, 11):
        with pytest.raises(InvalidDomainError, match="every term universe"):
            scale.Fuzzify(coordinate)

    memberships = tuple(term.fuzzySet.membershipFunction for term in scale.terms)
    assert memberships == (
        PiecewiseLinearMembership(((1.5, 1.0), (3.0, 0.0)), "clamp"),
        PiecewiseLinearMembership(((1.5, 0.0), (3.0, 1.0), (5.0, 0.0)), "clamp"),
        PiecewiseLinearMembership(((3.0, 0.0), (5.0, 1.0)), "clamp"),
    ), "The fitted scale must expose the exact peak and ramp knots used to evaluate"


def test_RepeatedReadingsKeepTheirFrequency() -> None:
    """Use repeated observations in the rank without moving or deduplicating them."""

    scale = FitQuantileScale((0, 0, 10, 20), ("low", "high"), (0.5, 1), 0, 20)
    assert _Grades(scale, 12.5) == (0.5, 0.5), "The median of the full sample is 5, not 10"
    assert _Grades(scale, 20) == (0, 1), "The last training value may be the upper-bound peak"


def test_ConstantDataSupportsOneTermOnly() -> None:
    """Permit a one-term scale on a constant sample with enough observations."""

    scale = FitQuantileScale((2, 2), ("all",), (0.5,), 0, 4)
    assert tuple(_Grades(scale, value) for value in (0, 1, 2, 4)) == ((1,),) * 4, (
        "The sole term must have full membership everywhere in its universe"
    )

    with pytest.raises(InvalidParameterError, match="at least one distinct observation per label"):
        FitQuantileScale((2, 2), ("low", "high"), (0, 1), 0, 4)


@pytest.mark.parametrize(
    ("training", "message"),
    (
        ((), "below minimumSupport"),
        ((4,), "below minimumSupport"),
        ((0, 0, 2, 2), "at least one distinct observation per label"),
        ((0, 0, 0, 2, 4), "fitted quantile peaks must be distinct"),
    ),
)
def test_RejectInsufficientSupportAndCoincidentPeaks(training, message) -> None:
    """Distinguish inadequate sample counts from observations that collapse quantile levels."""

    with pytest.raises(InvalidParameterError, match=message):
        FitQuantileScale(training, LABELS, QUANTILES, 0, 10)


def test_Binary64RoundingDoesNotInventSeparatePeaks() -> None:
    """Reject distinct fitted values that become the same portable number."""

    edge = 2**53

    with pytest.raises(InvalidParameterError, match="fitted quantile peaks must be distinct"):
        FitQuantileScale((edge, edge + 1), ("low", "high"), (0, 1), edge, edge + 2)

    with pytest.raises(InvalidParameterError, match="upper must be exactly representable"):
        FitQuantileScale((edge,), ("all",), (0,), edge, edge + 1, minimumSupport=1)


def test_InterpolationDoesNotOverflowAtExtremeFiniteCoordinates() -> None:
    """Interpolate across a span that would overflow binary64 if subtracted directly."""

    upper = FLOAT_INFO.max
    scale = FitQuantileScale((-upper, upper), ("low", "high"), (0.5, 1), -upper, upper)
    assert _Grades(scale, 0) == (1, 0), "The exact midpoint from opposite endpoints is zero"
    assert _Grades(scale, upper / 2) == (0.5, 0.5), "The fitted extreme interval must interpolate"


def test_OutlierPolicyKeepsFixedBoundsAndRechecksSupport() -> None:
    """Discard only explicitly out-of-domain training values before fitting."""

    training = (-99, 0, 2, 4, 8, 99)

    with pytest.raises(InvalidDomainError, match=r"trainingValues\[0\] is outside"):
        FitQuantileScale(training, LABELS, QUANTILES, 0, 10)

    scale = FitQuantileScale(training, LABELS, QUANTILES, 0, 10, minimumSupport=4, outlierPolicy="discard")
    reference = FitQuantileScale(training[1:-1], LABELS, QUANTILES, 0, 10)

    for value in (0, 1.5, 3, 4, 5, 10):
        assert _Grades(scale, value) == _Grades(reference, value), "Discard must preserve every retained observation"

    with pytest.raises(InvalidParameterError, match="below minimumSupport"):
        FitQuantileScale(training, LABELS, QUANTILES, 0, 10, minimumSupport=5, outlierPolicy="discard")

    with pytest.raises(InvalidDomainError, match="every term universe"):
        scale.Fuzzify(99)


def test_UsesExactTrainingCoordinatesWhenTestingClosedBounds() -> None:
    """Reject an observation beyond the upper bound even if binary64 would round it back in."""

    with pytest.raises(InvalidDomainError, match=r"trainingValues\[1\] is outside"):
        FitQuantileScale((0, Fraction(2**54 + 1, 2**54)), ("all",), (0,), 0, 1)


def test_FitDoesNotDependOnObservationOrderOrKeepTrainingState() -> None:
    """Permute a training split and check stable held-out grades after changing the source."""

    training = [0, 2, 4, 8]
    heldOut = (1, 4, 9)
    fitted = FitQuantileScale(iter(training), LABELS, QUANTILES, 0, 10)
    Random(420).shuffle(training)
    permuted = FitQuantileScale(training, LABELS, QUANTILES, 0, 10)
    training[:] = heldOut
    expected = ((1, 0, 0), (0, 0.5, 0.5), (0, 0, 1))

    for scale in (fitted, permuted):
        assert tuple(_Grades(scale, point) for point in heldOut) == expected, (
            "Only the training split may determine the frozen memberships"
        )

    with pytest.raises(FrozenInstanceError):
        fitted.terms = ()


def test_ExportsADataOnlyFrozenV1Scale() -> None:
    """Round-trip the existing v1 codec and evaluate without access to the sample."""

    pytest.importorskip("jsonschema")
    scale = FitQuantileScale((0, 2, 4, 8), LABELS, QUANTILES, 0, 10)
    memberships = {}

    for term in scale.terms:
        membership = term.fuzzySet.membershipFunction
        assert isinstance(membership, PiecewiseLinearMembership), "V1 must recognize the fitted family directly"
        memberships[term.name] = membership

    universe = scale.terms[0].fuzzySet.universe
    model = AssembleModel({"loadRange": universe}, memberships, {"load": ScaleDefinition(scale, "loadRange", LABELS, LABELS)})
    encoded = DumpModel(model)
    restored = LoadModel(encoded)
    restoredScale = restored.scales["load"].scale
    assert DumpModel(restored) == encoded, "The frozen v1 model must round-trip byte for byte"
    assert tuple(term.name for term in restoredScale.terms) == LABELS, "The codec must retain term order"

    for coordinate in (0, 1.5, 3, 4, 5, 9, 10):
        assert _Grades(restoredScale, coordinate) == _Grades(scale, coordinate), (
            "Loaded coordinates, knots and boundaries must preserve fitted evaluation"
        )


@pytest.mark.parametrize(
    ("training", "errorClass"),
    ((None, InvalidParameterTypeError), ((True,), InvalidParameterTypeError), (("0",), InvalidParameterTypeError),
     ((float("nan"),), InvalidParameterError), ((float("inf"),), InvalidParameterError), ((10**400,), InvalidParameterError)),
)
def test_RejectInvalidObservationsEvenWhenDiscardingOutliers(training, errorClass) -> None:
    """Never interpret an invalid scalar as an observation eligible for discarding."""

    with pytest.raises(errorClass, match="trainingValues"):
        FitQuantileScale(training, LABELS, QUANTILES, 0, 10, outlierPolicy="discard")


@pytest.mark.parametrize(
    ("labels", "quantiles", "errorClass", "message"),
    (
        (["low"], (0,), InvalidParameterTypeError, "must be tuples"),
        (("low",), [], InvalidParameterTypeError, "must be tuples"),
        ((), (), InvalidParameterError, "one quantile per label"),
        (("low",), (0, 1), InvalidParameterError, "one quantile per label"),
        (("low",) * 65, (0,) * 65, InvalidParameterError, "1 to 64 labels"),
        (("low",), (-0.25,), InvalidParameterError, "strictly increasing"),
        (("low",), (1.25,), InvalidParameterError, "strictly increasing"),
        (("low", "high"), (1, 0), InvalidParameterError, "strictly increasing"),
        (("low", "high"), (0.5, 0.5), InvalidParameterError, "strictly increasing"),
        (("low",), (True,), InvalidParameterTypeError, "quantile must be a real number"),
        ((" ",), (0,), InvalidParameterError, "non-whitespace"),
        (("low", "Low"), (0, 1), InvalidParameterError, "unique ignoring case"),
    ),
)
def test_RejectInvalidLabelsAndQuantiles(labels, quantiles, errorClass, message) -> None:
    """Reject ambiguity in label order and empirical quantile assignments."""

    with pytest.raises(errorClass, match=message):
        FitQuantileScale((0, 2), labels, quantiles, 0, 10)


@pytest.mark.parametrize(
    ("options", "errorClass", "message"),
    (
        ({"minimumSupport": False}, InvalidParameterTypeError, "minimumSupport must be an integer"),
        ({"minimumSupport": 0}, InvalidParameterError, "minimumSupport must lie between"),
        ({"minimumSupport": 100_001}, InvalidParameterError, "minimumSupport must lie between"),
        ({"outlierPolicy": None}, InvalidParameterTypeError, "outlierPolicy must be a string"),
        ({"outlierPolicy": "clip"}, InvalidParameterError, "outlierPolicy must be"),
    ),
)
def test_RejectUnsupportedFittingOptions(options, errorClass, message) -> None:
    """Reject implicit support settings and unknown outlier policies at the fit boundary."""

    with pytest.raises(errorClass, match=message):
        FitQuantileScale((0, 2, 4), LABELS, QUANTILES, 0, 10, **options)


def test_RejectUnorderedFittingBounds() -> None:
    """Require a non-empty closed universe independent of training support."""

    with pytest.raises(InvalidDomainError, match="endpoints must satisfy"):
        FitQuantileScale((0, 2, 4), LABELS, QUANTILES, 10, 10)


def test_ObservationLimitAlsoBoundsAnUnendingDiscardedStream() -> None:
    """Count discarded observations toward the cap instead of reading an unbounded stream."""

    with pytest.raises(InvalidParameterError, match="at most 100000 observations"):
        FitQuantileScale(repeat(99), LABELS, QUANTILES, 0, 10, outlierPolicy="discard")
