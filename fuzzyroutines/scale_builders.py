# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Construct explicit linear and interval partitions of a bounded universe."""

from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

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

__all__ = ["BuildIntervalScale", "BuildLinearScale", "BuildTrapezoidalScale"]


def _ValidateCoordinate(value: object, label: str) -> float:
    """Validate a finite real without converting the original value."""

    try:
        return _RequireFiniteReal(value, label)

    except OverflowError as error:
        raise InvalidParameterError(f"{label} must be finite") from error


@dataclass(frozen=True, slots=True)
class _LinearTerm:
    """A peak with neighboring ramps or constant boundary shoulders."""

    peak: Fraction
    previous: Fraction | None
    following: Fraction | None

    def __call__(self, coordinate: MembershipScalar, /) -> MembershipScalar:
        """Evaluate this term at a validated universe coordinate."""

        point = _ExactRealRatio(coordinate)

        if point == self.peak:
            return 1

        if point < self.peak:
            if self.previous is None:
                return 1

            if point <= self.previous:
                return 0

            return (point - self.previous) / (self.peak - self.previous)

        if self.following is None:
            return 1

        if point >= self.following:
            return 0

        return (self.following - point) / (self.following - self.peak)


@dataclass(frozen=True, slots=True)
class _IntervalTerm:
    """A crisp bin with a closed left edge and explicit right ownership."""

    left: Fraction
    right: Fraction
    includeRight: bool

    def __call__(self, coordinate: MembershipScalar, /) -> MembershipScalar:
        """Return grade one exactly for coordinates owned by this bin."""

        point = _ExactRealRatio(_RequireFiniteReal(coordinate, "coordinate"))

        return int(self.left <= point and (point < self.right or (self.includeRight and point == self.right)))


def BuildLinearScale(
    terms: tuple[tuple[str, MembershipScalar], ...],
    lower: MembershipScalar,
    upper: MembershipScalar,
) -> LinguisticScale:
    """Build a linear partition on the closed interval from lower to upper.

    Each ordered term supplies its name and peak. Neighboring peaks share
    complementary ramps. The first and last terms extend at grade one from
    their peaks to the corresponding endpoints. A sole term has grade one
    throughout the universe. Grades sum to one across the declared universe.

    Args:
        terms: Nonempty ordered tuple of distinct labels and increasing peaks.
        lower: Included finite lower endpoint.
        upper: Included finite upper endpoint greater than `lower`.

    Returns:
        A linguistic scale with complementary ramps and flat boundary shoulders.

    Raises:
        InvalidParameterTypeError: If the input shape or a label or coordinate type is invalid.
        InvalidParameterError: If labels are blank or repeated, coordinates are not finite,
            or `terms` is empty.
        InvalidDomainError: If the endpoints or peaks are out of order, or a peak is
            outside the universe.
    """

    universe = ContinuousUniverse(
        _ValidateCoordinate(lower, "lower"),
        _ValidateCoordinate(upper, "upper"),
        leftClosed=True,
        rightClosed=True,
    )

    if not isinstance(terms, tuple):
        raise InvalidParameterTypeError("terms must be a tuple of (name, peak) pairs")

    if not terms:
        raise InvalidParameterError("terms must contain at least one (name, peak) pair")

    names: list[str] = []
    peaks: list[Fraction] = []

    for item in terms:
        if not isinstance(item, tuple) or len(item) != 2:
            raise InvalidParameterTypeError("each term must be a (name, peak) tuple")

        name, value = item
        coordinate = _ValidateCoordinate(value, "peak")

        if not universe.Contains(coordinate):
            raise InvalidDomainError("every peak must belong to the closed scale universe")

        names.append(name)
        peaks.append(_ExactRealRatio(coordinate))

    if any(left >= right for left, right in pairwise(peaks)):
        raise InvalidDomainError("peaks must be strictly increasing")

    return LinguisticScale(tuple(
        LinguisticTerm(name, ScalarFuzzySet(universe, _LinearTerm(
            peak,
            peaks[index - 1] if index > 0 else None,
            peaks[index + 1] if index + 1 < len(peaks) else None,
        )))
        for index, (name, peak) in enumerate(zip(names, peaks, strict=True))
    ))


def BuildIntervalScale(
    labels: tuple[str, ...],
    boundaries: tuple[MembershipScalar, ...],
) -> LinguisticScale:
    """Build a crisp partition of a closed universe from ordered boundaries.

    Every bin includes its left endpoint. Only the final bin includes its
    right endpoint. Boundaries are strictly increasing and there must be one
    more boundary than labels. Grades are exactly zero or one.

    Args:
        labels: Nonempty ordered tuple of distinct bin labels.
        boundaries: Finite increasing coordinates including both universe endpoints.

    Returns:
        A linguistic scale assigning each coordinate to one bin.

    Raises:
        InvalidParameterTypeError: If the input shape or a label or coordinate type is invalid.
        InvalidParameterError: If the label or boundary counts are invalid, a label is
            blank or repeated, or a boundary is not finite.
        InvalidDomainError: If boundaries are not strictly increasing.
    """

    if not isinstance(labels, tuple) or not isinstance(boundaries, tuple):
        raise InvalidParameterTypeError("labels and boundaries must be tuples")

    if not labels or len(boundaries) != len(labels) + 1:
        raise InvalidParameterError("provide at least one label and exactly one more boundary than labels")

    coordinates = tuple(_ValidateCoordinate(value, "boundary") for value in boundaries)
    positions = tuple(map(_ExactRealRatio, coordinates))

    if any(left >= right for left, right in pairwise(positions)):
        raise InvalidDomainError("boundaries must be strictly increasing")

    universe = ContinuousUniverse(coordinates[0], coordinates[-1], leftClosed=True, rightClosed=True)

    return LinguisticScale(tuple(
        LinguisticTerm(name, ScalarFuzzySet(universe, _IntervalTerm(left, right, index == len(labels) - 1)))
        for index, (name, (left, right)) in enumerate(zip(labels, pairwise(positions), strict=True))
    ))


def BuildTrapezoidalScale(
    labels: tuple[str, ...],
    lower: MembershipScalar,
    upper: MembershipScalar,
    *,
    plateauFraction: MembershipScalar,
) -> LinguisticScale:
    """Place equally spaced trapezoids on a finite closed interval.

    Centers include both endpoints. An interior plateau spans the specified
    fraction of the center spacing. Each endpoint shoulder has half that
    width. Complementary ramps fill the remaining space between plateaus.
    The grades sum to one throughout the universe. A zero fraction gives
    triangles and a single label has grade one on the whole interval.

    Args:
        labels: Nonempty tuple of nonblank names, unique under case folding.
        lower: Included lower endpoint.
        upper: Included upper endpoint strictly greater than the lower one.
        plateauFraction: Finite fraction at least zero and strictly below one.

    Returns:
        An ordered scale with exact rational knots and linear interpolation.

    Raises:
        InvalidParameterTypeError: Invalid label, collection or coordinate type.
        InvalidParameterError: Invalid names, nonfinite value or invalid fraction.
        InvalidDomainError: Reversed or equal endpoints.
    """

    if not isinstance(labels, tuple):
        raise InvalidParameterTypeError("labels must be an ordered tuple")

    if not labels:
        raise InvalidParameterError("labels must contain at least one name")

    left = _ValidateCoordinate(lower, "lower")
    right = _ValidateCoordinate(upper, "upper")
    universe = ContinuousUniverse(left, right, leftClosed=True, rightClosed=True)
    fraction = _ExactRealRatio(_ValidateCoordinate(plateauFraction, "plateauFraction"))

    if not 0 <= fraction < 1:
        raise InvalidParameterError("plateauFraction must be in [0, 1)")

    start, end = _ExactRealRatio(left), _ExactRealRatio(right)
    spacing = (end - start) / max(1, len(labels) - 1)
    radius = fraction * spacing / 2
    terms = []

    for index, name in enumerate(labels):
        center = start + index * spacing
        first = start if index == 0 else center - radius
        last = end if index == len(labels) - 1 else center + radius
        knots: list[tuple[MembershipScalar, MembershipScalar]] = []

        if index:
            knots.append((center - spacing + radius, 0))

        knots.append((first, 1))

        if last > first:
            knots.append((last, 1))

        if index + 1 < len(labels):
            knots.append((center + spacing - radius, 0))

        shape = PiecewiseLinearMembership(tuple(knots), boundary="clamp")
        terms.append(LinguisticTerm(name, ScalarFuzzySet(universe, shape)))

    return LinguisticScale(tuple(terms))
