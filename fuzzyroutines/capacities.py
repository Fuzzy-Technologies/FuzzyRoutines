# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bounded explicit and sparse two-additive capacities on named criteria."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import combinations
from types import MappingProxyType

from .exceptions import InvalidParameterError, InvalidParameterTypeError
from .membership import MembershipScalar
from .numeric import _CheckedRealRatio, _RequireFiniteReal

__all__ = ["ExplicitCapacity", "TwoAdditiveCapacity"]

_MAX_EXPLICIT_CRITERIA = 12
_MAX_SPARSE_CRITERIA = 10000
_MAX_PAIRS = 100000


def _Positions(criteria: tuple[str, ...], limit: int) -> dict[str, int]:
    """Validate named criteria and enforce the representation's size bound."""

    if not isinstance(criteria, tuple):
        raise InvalidParameterTypeError("criteria must be a tuple of strings")

    if not 1 <= len(criteria) <= limit:
        raise InvalidParameterError(f"capacity requires between 1 and {limit} criteria")

    positions: dict[str, int] = {}

    for index, name in enumerate(criteria):
        if not isinstance(name, str):
            raise InvalidParameterTypeError("criterion IDs must be strings")

        if not name.strip() or name in positions:
            raise InvalidParameterError("criterion IDs must be nonempty and unique")

        positions[name] = index

    return positions


def _Subset(subset: tuple[str, ...], positions: Mapping[str, int]) -> set[str]:
    """Resolve a named subset, preserving the ability to reject repetitions."""

    if not isinstance(subset, tuple):
        raise InvalidParameterTypeError("subset must be a tuple of criterion IDs")

    if len(subset) > len(positions):
        raise InvalidParameterError("subset contains a repeated or unknown criterion")

    if any(not isinstance(name, str) for name in subset):
        raise InvalidParameterTypeError("subset must be a tuple of criterion IDs")

    names = set(subset)

    if len(names) != len(subset) or not names <= positions.keys():
        raise InvalidParameterError("subset contains a repeated or unknown criterion")

    return names


def _Mask(subset: tuple[str, ...], positions: Mapping[str, int]) -> int:
    """Index a bounded explicit table by the bits of a validated named subset."""

    return sum(1 << positions[name] for name in _Subset(subset, positions))


def _Ratio(value: object, label: str) -> Fraction:
    """Keep the exact ratio of a finite scalar in the public number contract."""

    try:
        exact = _CheckedRealRatio(value, label)
        _RequireFiniteReal(exact, label)
        return exact

    except OverflowError as error:
        raise InvalidParameterError(f"{label} must be a finite real number") from error


@dataclass(frozen=True, slots=True, init=False)
class ExplicitCapacity:
    """A complete normalized table on up to 12 named criteria.

    Attributes:
        criteria: Nonempty tuple of unique, case-sensitive criterion IDs.
    """

    criteria: tuple[str, ...]
    _positions: Mapping[str, int] = field(compare=False, repr=False)
    _values: tuple[Fraction, ...] = field(repr=False)

    def __init__(self, criteria: tuple[str, ...], values: Mapping[tuple[str, ...], MembershipScalar]) -> None:
        r"""Snapshot one value per subset and verify all monotone cover relations.

        Args:
            criteria: Nonempty tuple of at most 12 unique criterion IDs.
            values: Mapping from each named subset to a finite grade in
                $[0,1]$. Each subset key is a tuple of distinct criterion IDs
                in any order. The empty and full values equal 0 and 1 exactly.

        Raises:
            InvalidParameterTypeError: An argument has the wrong type.
            InvalidParameterError: A size bound, identity, subset, endpoint,
                grade, or monotone cover violates the explicit table contract.
        """

        positions = _Positions(criteria, _MAX_EXPLICIT_CRITERIA)
        size = 1 << len(criteria)

        if not isinstance(values, Mapping):
            raise InvalidParameterTypeError("values must map subset tuples to grades")

        if len(values) != size:
            raise InvalidParameterError(f"explicit capacity requires exactly {size} subset values")

        byMask: dict[int, Fraction] = {}

        for subset, value in values.items():
            mask = _Mask(subset, positions)

            if mask in byMask:
                raise InvalidParameterError("explicit capacity repeats a subset")

            ratio = _Ratio(value, "subset value")

            if not 0 <= ratio <= 1:
                raise InvalidParameterError("subset value must lie in [0, 1]")

            byMask[mask] = ratio

        if byMask[0] != 0 or byMask[size - 1] != 1:
            raise InvalidParameterError("capacity requires empty value 0 and full value 1")

        ordered = tuple(byMask[mask] for mask in range(size))

        for index, name in enumerate(criteria):
            bit = 1 << index

            for mask, value in enumerate(ordered):
                if mask & bit == 0 and value > ordered[mask | bit]:
                    raise InvalidParameterError(f"capacity decreases on a cover adding {name!r}")

        object.__setattr__(self, "criteria", criteria)
        object.__setattr__(self, "_positions", MappingProxyType(positions))
        object.__setattr__(self, "_values", ordered)

    def Value(self, subset: tuple[str, ...]) -> Fraction:
        """Return the exact capacity value of any subset of the named criteria.

        Args:
            subset: Distinct declared criterion IDs in any order.

        Returns:
            Normalized capacity grade in the closed interval from zero to one.

        Raises:
            InvalidParameterTypeError: The subset or an ID has the wrong type.
            InvalidParameterError: The subset contains a repeated or unknown ID.
        """

        return self._values[_Mask(subset, self._positions)]


@dataclass(frozen=True, slots=True, init=False)
class TwoAdditiveCapacity:
    """Normalized capacity stored as exact singleton and pair coefficients.

    Attributes:
        criteria: Nonempty tuple of unique, case-sensitive criterion IDs.
        singletons: Named normalized coefficients in criterion order.
        pairs: Nonzero normalized pair coefficients, ordered by endpoint
            criterion positions. Each unordered interaction appears once.
    """

    criteria: tuple[str, ...]
    singletons: tuple[tuple[str, Fraction], ...]
    pairs: tuple[tuple[str, str, Fraction], ...]
    _positions: Mapping[str, int] = field(compare=False, repr=False)

    def __init__(
        self,
        criteria: tuple[str, ...],
        singletons: Mapping[str, MembershipScalar],
        pairs: tuple[tuple[str, str, MembershipScalar], ...] = (),
        *,
        normalizationTolerance: MembershipScalar = 0,
    ) -> None:
        r"""Validate the worst marginal per criterion and exact total mass.

        Args:
            criteria: Nonempty tuple of at most 10,000 unique criterion IDs.
            singletons: One finite singleton coefficient for each criterion.
            pairs: Up to 100,000 rows of two distinct criterion IDs and a
                finite signed coefficient. Unordered pairs are unique.
                Omitted pairs have coefficient zero.
            normalizationTolerance: Finite absolute mass tolerance in $[0,1)$.
                Accepted mass is divided out exactly from all coefficients.
                Zero tolerance requires exact unit mass. Marginal checks are
                always exact.

        Raises:
            InvalidParameterTypeError: An argument has the wrong type.
            InvalidParameterError: A size bound, identity, coefficient, mass,
                tolerance, or marginal violates the sparse capacity contract.
        """

        positions = _Positions(criteria, _MAX_SPARSE_CRITERIA)

        if not isinstance(singletons, Mapping):
            raise InvalidParameterTypeError("singletons must map criterion IDs to coefficients")

        if singletons.keys() != positions.keys():
            raise InvalidParameterError("singletons must match the declared criteria exactly")

        if not isinstance(pairs, tuple):
            raise InvalidParameterTypeError("pairs must be a tuple of coefficient rows")

        if len(pairs) > _MAX_PAIRS:
            raise InvalidParameterError(f"sparse capacity permits at most {_MAX_PAIRS} pair rows")

        tolerance = _Ratio(normalizationTolerance, "normalizationTolerance")

        if not 0 <= tolerance < 1:
            raise InvalidParameterError("normalizationTolerance must lie in [0, 1)")

        singletonValues = [_Ratio(singletons[name], "singleton coefficient") for name in criteria]
        lowerMarginals = singletonValues.copy()
        pairValues: dict[tuple[int, int], Fraction] = {}

        for row in pairs:
            if not isinstance(row, tuple) or len(row) != 3:
                raise InvalidParameterTypeError("each pair row must contain two criterion IDs and a coefficient")

            first, second, value = row
            names = _Subset((first, second), positions)
            left, right = sorted(positions[name] for name in names)
            key = left, right

            if key in pairValues:
                raise InvalidParameterError("sparse capacity repeats an unordered pair")

            coefficient = _Ratio(value, "pair coefficient")
            pairValues[key] = coefficient

            if coefficient < 0:
                lowerMarginals[left] += coefficient
                lowerMarginals[right] += coefficient

        for name, marginal in zip(criteria, lowerMarginals, strict=True):
            if marginal < 0:
                raise InvalidParameterError(f"capacity has a negative minimum marginal for {name!r}")

        mass = sum(singletonValues, Fraction()) + sum(pairValues.values(), Fraction())

        if abs(mass - 1) > tolerance:
            raise InvalidParameterError("capacity total mass must equal 1 within normalizationTolerance")

        object.__setattr__(self, "criteria", criteria)
        object.__setattr__(self, "singletons", tuple(
            (name, value / mass) for name, value in zip(criteria, singletonValues, strict=True)
        ))
        object.__setattr__(self, "pairs", tuple(
            (criteria[left], criteria[right], value / mass)
            for (left, right), value in sorted(pairValues.items()) if value
        ))
        object.__setattr__(self, "_positions", MappingProxyType(positions))

    def Value(self, subset: tuple[str, ...]) -> Fraction:
        """Sum singleton and internal pair coefficients for a named subset.

        Args:
            subset: Distinct declared criterion IDs in any order.

        Returns:
            Exact normalized capacity grade without power-set expansion.

        Raises:
            InvalidParameterTypeError: The subset or an ID has the wrong type.
            InvalidParameterError: The subset contains a repeated or unknown ID.
        """

        selected = _Subset(subset, self._positions)
        singletonTotal = sum((self.singletons[self._positions[name]][1] for name in selected), Fraction())
        interactionTotal = sum((value for first, second, value in self.pairs if first in selected and second in selected), Fraction())

        return singletonTotal + interactionTotal

    def ToExplicit(self) -> ExplicitCapacity:
        """Expand a capacity within the explicit representation's size bound.

        Returns:
            An equivalent explicit capacity in the same criterion order.

        Raises:
            InvalidParameterError: More than 12 criteria would exceed the
                explicit allocation bound. The bound is checked before any
                subset expansion.
        """

        if len(self.criteria) > _MAX_EXPLICIT_CRITERIA:
            raise InvalidParameterError(f"explicit expansion permits at most {_MAX_EXPLICIT_CRITERIA} criteria")

        values = {
            subset: self.Value(subset)
            for size in range(len(self.criteria) + 1)
            for subset in combinations(self.criteria, size)
        }

        return ExplicitCapacity(self.criteria, values)
