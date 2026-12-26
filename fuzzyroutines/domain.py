# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Explicit scalar universe and numerical integration-domain contracts.

The types in this module implement ADR-0002 without deriving mathematical
support from samples or numerical integration bounds.  They deliberately model
only one-dimensional scalar coordinates; multidimensional universes require a
separate architecture decision.
"""

import bisect
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from typing import cast

from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterTypeError,
)
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.numeric import _ExactRealRatio, _RequireFiniteReal


@dataclass(frozen=True, slots=True)
class ContinuousUniverse:
    """One-dimensional real interval that forms a fuzzy set's universe.

    `None` represents an unbounded endpoint. Endpoint closure is explicit;
    an unbounded endpoint cannot be closed because it is not a member of the
    real line.

    Attributes:
        left: Finite left endpoint, or `None` for negative infinity.
        right: Finite right endpoint, or `None` for positive infinity.
        leftClosed: Whether a finite left endpoint belongs to the universe.
        rightClosed: Whether a finite right endpoint belongs to the universe.
    """

    left: MembershipScalar | None = None
    right: MembershipScalar | None = None
    leftClosed: bool = False
    rightClosed: bool = False

    def __post_init__(self) -> None:
        """Validate interval endpoints without changing caller-supplied values."""

        if not isinstance(self.leftClosed, bool) or not isinstance(self.rightClosed, bool):
            raise InvalidParameterTypeError("endpoint closure flags must be boolean values")

        if self.left is None:
            if self.leftClosed:
                raise InvalidDomainError("an unbounded left endpoint cannot be closed")

        else:
            object.__setattr__(self, "left", _RequireFiniteReal(self.left, "left"))

        if self.right is None:
            if self.rightClosed:
                raise InvalidDomainError("an unbounded right endpoint cannot be closed")

        else:
            object.__setattr__(self, "right", _RequireFiniteReal(self.right, "right"))

        if self.left is not None and self.right is not None and _ExactRealRatio(self.left) >= _ExactRealRatio(self.right):
            raise InvalidDomainError("continuous universe endpoints must satisfy left < right")

    @property
    def isBounded(self) -> bool:
        """Return whether both real endpoints are finite and declared."""

        return self.left is not None and self.right is not None

    def __eq__(self, other: object) -> bool:
        """Compare both exact endpoints and their closure flags."""

        if self is other:
            return True

        if type(self) is not type(other):
            return NotImplemented

        return self._ComparisonKey() == cast(ContinuousUniverse, other)._ComparisonKey()

    def __hash__(self) -> int:
        """Hash the interval using the same representation as equality."""

        return hash(self._ComparisonKey())

    def _ComparisonKey(self) -> tuple[Fraction | None, Fraction | None, bool, bool]:
        """Represent finite endpoints exactly and retain unboundedness and closure."""

        left = _ExactRealRatio(self.left) if self.left is not None else None
        right = _ExactRealRatio(self.right) if self.right is not None else None

        return left, right, self.leftClosed, self.rightClosed

    def Contains(self, coordinate: MembershipScalar) -> bool:
        """Return whether a finite scalar coordinate belongs to the universe.

        Args:
            coordinate: Finite real coordinate to test.

        Returns:
            `True` exactly when the coordinate satisfies both endpoint rules.

        Raises:
            TypeError: If the coordinate is not a real scalar.
            ValueError: If the coordinate is not finite.
        """

        coordinate = _RequireFiniteReal(coordinate, "coordinate")

        if self.left is None and self.right is None:
            return True

        position = _ExactRealRatio(coordinate)

        if self.left is not None:
            left = _ExactRealRatio(self.left)

            if position < left or (position == left and not self.leftClosed):
                return False

        if self.right is not None:
            right = _ExactRealRatio(self.right)

            if position > right or (position == right and not self.rightClosed):
                return False

        return True


@dataclass(frozen=True, slots=True)
class DiscreteUniverse:
    """Finite ordered universe of distinct scalar coordinates.

    Attributes:
        points: Non-empty, strictly increasing tuple of finite coordinates.
    """

    points: tuple[MembershipScalar, ...]

    def __post_init__(self) -> None:
        """Require an explicit, non-empty, strictly increasing coordinate tuple."""

        if not isinstance(self.points, tuple):
            raise InvalidParameterTypeError("discrete universe points must be an explicit tuple")

        if not self.points:
            raise InvalidDomainError("discrete universe must contain at least one coordinate")

        validatedPoints = tuple(
            _RequireFiniteReal(point, f"points[{pointIndex}]")
            for pointIndex, point in enumerate(self.points)
        )

        orderedPoints = map(_ExactRealRatio, validatedPoints)

        if any(leftPoint >= rightPoint for leftPoint, rightPoint in pairwise(orderedPoints)):
            raise InvalidDomainError("discrete universe points must be strictly increasing and distinct")

        object.__setattr__(self, "points", validatedPoints)

    def __eq__(self, other: object) -> bool:
        """Compare the exact coordinate sequence of two discrete universes."""

        if self is other:
            return True

        if type(self) is not type(other):
            return NotImplemented

        return self._ComparisonKey() == cast(DiscreteUniverse, other)._ComparisonKey()

    def __hash__(self) -> int:
        """Hash the coordinates using the same representation as equality."""

        return hash(self._ComparisonKey())

    def _ComparisonKey(self) -> tuple[Fraction, ...]:
        """Represent ordered coordinates independently of their scalar types."""

        return tuple(map(_ExactRealRatio, self.points))

    def Contains(self, coordinate: MembershipScalar) -> bool:
        """Return whether a finite scalar coordinate is declared in the universe.

        Args:
            coordinate: Finite real coordinate to test.

        Returns:
            `True` when `coordinate` is one of the declared points.

        Raises:
            TypeError: If the coordinate is not a real scalar.
            ValueError: If the coordinate is not finite.
        """

        coordinate = _RequireFiniteReal(coordinate, "coordinate")

        return self._PointIndex(coordinate) is not None

    def _PointIndex(self, coordinate: MembershipScalar) -> int | None:
        """Find the exact index of a validated coordinate in the ordered points."""

        position = _ExactRealRatio(coordinate)
        index = bisect.bisect_left(self.points, position, key=_ExactRealRatio)

        if index < len(self.points) and _ExactRealRatio(self.points[index]) == position:
            return index

        return None


@dataclass(frozen=True, slots=True)
class IntegrationDomain:
    """Finite closed interval used by a continuous numerical operation.

    Attributes:
        left: Finite included lower bound.
        right: Finite included upper bound, strictly greater than `left`.
    """

    left: MembershipScalar
    right: MembershipScalar

    def __post_init__(self) -> None:
        """Require finite ordered endpoints without changing their scalar type."""

        object.__setattr__(self, "left", _RequireFiniteReal(self.left, "left"))
        object.__setattr__(self, "right", _RequireFiniteReal(self.right, "right"))

        if _ExactRealRatio(self.left) >= _ExactRealRatio(self.right):
            raise InvalidDomainError("integration-domain endpoints must satisfy left < right")

    @classmethod
    def FromLegacyInterval(cls, interval: tuple[MembershipScalar, MembershipScalar]) -> "IntegrationDomain":
        """Map the historical two-item `supportSet` tuple without reinterpretation.

        Args:
            interval: Exact two-item tuple of numerical endpoints.

        Returns:
            A validated closed integration domain.

        Raises:
            TypeError: If `interval` is not a tuple or an endpoint is not a
                real scalar.
            ValueError: If its shape, endpoint finiteness, or ordering is
                invalid.
        """

        if not isinstance(interval, tuple):
            raise InvalidParameterTypeError("legacy integration interval must be a two-item tuple")

        if len(interval) != 2:
            raise InvalidDomainError("legacy integration interval must be a two-item tuple")

        return cls(interval[0], interval[1])

    def ToLegacyInterval(self) -> tuple[MembershipScalar, MembershipScalar]:
        """Return the exact tuple shape required by the historical facade."""

        return (self.left, self.right)

    def Contains(self, coordinate: MembershipScalar) -> bool:
        """Return whether a finite scalar coordinate lies in this closed interval.

        Args:
            coordinate: Finite real coordinate to test.

        Returns:
            `True` when `left <= coordinate <= right`.

        Raises:
            TypeError: If the coordinate is not a real scalar.
            ValueError: If the coordinate is not finite.
        """

        coordinate = _RequireFiniteReal(coordinate, "coordinate")
        position = _ExactRealRatio(coordinate)

        return _ExactRealRatio(self.left) <= position <= _ExactRealRatio(self.right)

    def ValidateWithin(self, universe: ContinuousUniverse) -> "IntegrationDomain":
        """Return this domain after proving it is contained in a continuous universe.

        Args:
            universe: Continuous universe expected to contain both endpoints.

        Returns:
            This unchanged domain after successful validation.

        Raises:
            TypeError: If `universe` is not continuous.
            ValueError: If either endpoint lies outside the universe.
        """

        if not isinstance(universe, ContinuousUniverse):
            raise InvalidParameterTypeError("continuous integration requires a ContinuousUniverse")

        if not universe.Contains(self.left) or not universe.Contains(self.right):
            raise InvalidDomainError("integration domain must lie entirely within the continuous universe")

        return self
