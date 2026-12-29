# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Fit frozen, bounded linguistic partitions from scalar training data."""

from collections.abc import Iterable
from fractions import Fraction
from itertools import pairwise
from typing import Literal

from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from fuzzyroutines.fuzzysets import ScalarFuzzySet
from fuzzyroutines.linguistic import LinguisticScale, LinguisticTerm
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.numeric import _ExactRealRatio, _RequireFiniteReal
from fuzzyroutines.point_membership import PiecewiseLinearMembership

__all__ = ["FitQuantileScale"]

_MAX_OBSERVATIONS = 100_000
_MAX_TERMS = 64

type _OutlierPolicy = Literal["error", "discard"]


def _FitRatio(value: object, label: str) -> Fraction:
    """Use the shared scalar contract and preserve the validated value exactly."""

    try:
        return _ExactRealRatio(_RequireFiniteReal(value, label))

    except OverflowError as error:
        raise InvalidParameterError(f"{label} must be a finite real number") from error


def _FitBound(value: MembershipScalar, label: str) -> float:
    """Require exact binary64 bounds for the same fitting and application domain."""

    ratio = _FitRatio(value, label)
    coordinate = float(value)

    if Fraction(coordinate) != ratio:
        raise InvalidParameterError(f"{label} must be exactly representable in binary64")

    return coordinate


def _TrainingSample(
    trainingValues: Iterable[MembershipScalar], lower: float, upper: float, outlierPolicy: _OutlierPolicy,
) -> list[Fraction]:
    """Read a bounded sample once and preserve frequency inside the universe."""

    try:
        observations = iter(trainingValues)

    except TypeError as error:
        raise InvalidParameterTypeError("trainingValues must be an iterable of scalar observations") from error

    lowerRatio = Fraction(lower)
    upperRatio = Fraction(upper)
    sample = []

    for index, value in enumerate(observations):
        if index == _MAX_OBSERVATIONS:
            raise InvalidParameterError(f"trainingValues must contain at most {_MAX_OBSERVATIONS} observations")

        position = _FitRatio(value, f"trainingValues[{index}]")

        if lowerRatio <= position <= upperRatio:
            sample.append(position)

        elif outlierPolicy == "error":
            raise InvalidDomainError(f"trainingValues[{index}] is outside the closed scale universe")

    return sample


def _QuantilePeak(sample: list[Fraction], probability: Fraction) -> float:
    """Interpolate at the exact fractional rank and round the result once."""

    rank = (len(sample) - 1) * probability
    index = int(rank)
    weight = rank - index

    if not weight:
        return float(sample[index])

    return float((1 - weight) * sample[index] + weight * sample[index + 1])


def _FittedMemberships(
    peaks: tuple[float, ...], lower: float, upper: float,
) -> tuple[PiecewiseLinearMembership, ...]:
    """Store each local ramp as v1-compatible knots with flat extension."""

    if len(peaks) == 1:
        return (PiecewiseLinearMembership(((lower, 1.0), (upper, 1.0))),)

    memberships = []

    for index, peak in enumerate(peaks):
        knots = [(peak, 1.0)]

        if index > 0:
            knots.insert(0, (peaks[index - 1], 0.0))

        if index + 1 < len(peaks):
            knots.append((peaks[index + 1], 0.0))

        memberships.append(PiecewiseLinearMembership(tuple(knots), boundary="clamp"))

    return tuple(memberships)


def FitQuantileScale(
    trainingValues: Iterable[MembershipScalar],
    labels: tuple[str, ...],
    quantiles: tuple[MembershipScalar, ...],
    lower: MembershipScalar,
    upper: MembershipScalar,
    *,
    minimumSupport: int = 2,
    outlierPolicy: _OutlierPolicy = "error",
) -> LinguisticScale:
    """Fit an immutable linear partition of an explicitly bounded universe.

    Sort the retained observations, keeping repeated readings at their full
    frequency. For $n$ readings, a quantile $q$ is interpolated at the
    zero-based rank $(n-1)q$ and rounded once to binary64. Each label owns its
    fitted peak. Adjacent peaks share complementary linear ramps, and the
    first and last terms have flat shoulders up to the universe endpoints.
    A one-term scale has grade one throughout the universe.

    Args:
        trainingValues: Up to 100,000 finite, non-boolean real training observations.
            The observation cap includes discarded values. Supply the training split only.
        labels: Ordered tuple of 1–64 nonblank names, unique under Unicode case folding.
        quantiles: Strictly increasing finite fractions in $[0, 1]$, one per label.
        lower: Included lower endpoint exactly representable in binary64.
        upper: Included upper endpoint exactly representable in binary64 and greater than `lower`.
        minimumSupport: Required retained observation count, from 1 to 100,000.
            There must also be at least one distinct retained observation per label.
        outlierPolicy: `"error"` rejects any observation outside `[lower, upper]`.
            `"discard"` omits those observations before checking support or computing quantiles.
            Both policies reject invalid scalars.

    Returns:
        An ordinary linguistic scale with inspectable `PiecewiseLinearMembership`
        terms, retaining neither observations nor a fitting policy. Evaluation outside
        its declared universe raises the usual domain error.

    Raises:
        InvalidParameterTypeError: An argument or observation has an invalid type.
        InvalidParameterError: A policy, label, count or number is invalid, retained
            support is insufficient, or fitted peaks coincide after rounding.
        InvalidDomainError: The universe bounds are out of order or a training
            observation lies outside the universe under the error policy.
    """

    if not isinstance(labels, tuple) or not isinstance(quantiles, tuple):
        raise InvalidParameterTypeError("labels and quantiles must be tuples")

    if not 1 <= len(labels) <= _MAX_TERMS or len(quantiles) != len(labels):
        raise InvalidParameterError(f"provide 1 to {_MAX_TERMS} labels and one quantile per label")

    if isinstance(minimumSupport, bool) or not isinstance(minimumSupport, int):
        raise InvalidParameterTypeError("minimumSupport must be an integer")

    if not 1 <= minimumSupport <= _MAX_OBSERVATIONS:
        raise InvalidParameterError(f"minimumSupport must lie between 1 and {_MAX_OBSERVATIONS}")

    if not isinstance(outlierPolicy, str):
        raise InvalidParameterTypeError("outlierPolicy must be a string")

    if outlierPolicy not in ("error", "discard"):
        raise InvalidParameterError("outlierPolicy must be 'error' or 'discard'")

    probabilities = tuple(_FitRatio(value, "quantile") for value in quantiles)

    if probabilities[0] < 0 or probabilities[-1] > 1 or any(left >= right for left, right in pairwise(probabilities)):
        raise InvalidParameterError("quantiles must be strictly increasing in [0, 1]")

    lowerBound = _FitBound(lower, "lower")
    upperBound = _FitBound(upper, "upper")
    universe = ContinuousUniverse(lowerBound, upperBound, leftClosed=True, rightClosed=True)
    sample = _TrainingSample(trainingValues, lowerBound, upperBound, outlierPolicy)

    if len(sample) < minimumSupport:
        raise InvalidParameterError("retained training observation count is below minimumSupport")

    if len(set(sample)) < len(labels):
        raise InvalidParameterError("retained training data must contain at least one distinct observation per label")

    sample.sort()
    peaks = tuple(_QuantilePeak(sample, probability) for probability in probabilities)

    if any(left >= right for left, right in pairwise(peaks)):
        raise InvalidParameterError("fitted quantile peaks must be distinct in binary64")

    memberships = _FittedMemberships(peaks, lowerBound, upperBound)

    return LinguisticScale(tuple(
        LinguisticTerm(label, ScalarFuzzySet(universe, membership))
        for label, membership in zip(labels, memberships, strict=True)
    ))
