# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Scalar ordered weighted averaging with stable ranks and tie-group evidence.

Weights select sorted positions. Factor IDs preserve provenance, while the
sum of each tie group's weights determines its joint contribution.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import groupby
from numbers import Rational, Real

from .exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
)
from .membership import MembershipScalar
from .numeric import _ExactRealRatio

__all__ = ["EvaluateOwa", "OwaRank", "OwaResult", "OwaTieGroup"]

_FLOAT_MASS_TOLERANCE = Fraction(1, 2 ** 52)

type _NamedGrade = tuple[str | int, MembershipScalar]


def _Ratio(value: object, label: str) -> Fraction:
    """Convert a finite real to a ratio before comparisons or aggregation."""

    if isinstance(value, bool) or not isinstance(value, Real):
        raise InvalidParameterTypeError(f"{label} must be a non-boolean real number")

    try:
        return _ExactRealRatio(value)

    except (OverflowError, ValueError, ZeroDivisionError) as error:
        raise InvalidParameterError(f"{label} must be finite") from error


@dataclass(frozen=True, slots=True)
class OwaRank:
    """Stable provenance for one ranked grade.

    Attributes:
        factorId: Original input identifier.
        inputIndex: Zero-based position in the input sequence.
        rank: One-based rank in descending grade order.
        tieGroup: One-based index of the group for this exact grade.
        grade: Exact value of the supplied membership grade.
        effectiveWeight: Normalized weight assigned to the rank.
        contribution: Grade times effective weight at this rank. Assignment
            to a particular factor inside a tie follows input order.
    """

    factorId: str | int
    inputIndex: int
    rank: int
    tieGroup: int
    grade: Fraction
    effectiveWeight: Fraction
    contribution: Fraction


@dataclass(frozen=True, slots=True)
class OwaTieGroup:
    """Joint rank contribution of all factors with one exact grade.

    Attributes:
        tieGroup: One-based group number in descending grade order.
        grade: Grade shared by all ranks in the group.
        firstRank: First one-based rank occupied by the group.
        lastRank: Last one-based rank occupied by the group, inclusive.
        effectiveWeight: Sum of normalized weights across the group's ranks.
        contribution: Shared grade times the group's total effective weight.
    """

    tieGroup: int
    grade: Fraction
    firstRank: int
    lastRank: int
    effectiveWeight: Fraction
    contribution: Fraction


@dataclass(frozen=True, slots=True)
class OwaResult:
    """An exact OWA result and its complete ordered evidence.

    Attributes:
        value: Weighted average of the descending grades.
        ranks: Ranked records, retaining source order among exact ties.
        tieGroups: One group per distinct grade, including singleton groups.
        suppliedRankWeights: Original rank weights represented as exact ratios.
        suppliedWeightMass: Sum of the original rank weights before normalization.
    """

    value: Fraction
    ranks: tuple[OwaRank, ...]
    tieGroups: tuple[OwaTieGroup, ...]
    suppliedRankWeights: tuple[Fraction, ...]
    suppliedWeightMass: Fraction


def EvaluateOwa(namedGrades: Sequence[_NamedGrade], rankWeights: Sequence[MembershipScalar]) -> OwaResult:
    r"""Average complete named grades by descending rank with exact arithmetic.

    Sorting costs $O(n\log n)$ comparisons and keeps the original order of
    exact ties. The result is a sum of grade times normalized rank weight.
    Every factor in a tie group has the same grade, so the group's joint
    weight and contribution remain invariant under input permutations.

    Args:
        namedGrades: Nonempty ordered sequence of `(factorId, grade)` pairs.
            IDs are unique nonblank strings or integers. Grades are finite
            real values in $[0, 1]$; missing grades and booleans are invalid.
        rankWeights: Nonnegative finite weights, one per grade, given from
            highest to lowest rank. Rational inputs require exact unit mass.
            If a floating real is supplied, the mass may differ from one by
            at most $2^{-52}$. Accepted weights are divided by their exact mass.

    Returns:
        A rational scalar average and immutable provenance for ranks and ties.

    Raises:
        InvalidParameterTypeError: An input sequence, pair, ID or scalar has the wrong type.
        InvalidParameterError: A grade is missing or out of range, an ID is blank
            or repeated, or the weights or support are invalid.
    """

    if not isinstance(namedGrades, Sequence) or isinstance(namedGrades, (str, bytes)):
        raise InvalidParameterTypeError("namedGrades must be an ordered sequence of (factorId, grade) tuples")

    if not isinstance(rankWeights, Sequence) or isinstance(rankWeights, (str, bytes)):
        raise InvalidParameterTypeError("rankWeights must be an ordered sequence of real numbers")

    suppliedGrades = tuple(namedGrades)
    suppliedWeights = tuple(rankWeights)

    if not suppliedGrades or len(suppliedGrades) != len(suppliedWeights):
        raise InvalidParameterError("OWA requires nonempty support and one rank weight per grade")

    weights = tuple(_Ratio(weight, f"rankWeights[{index}]") for index, weight in enumerate(suppliedWeights))

    if any(weight < 0 for weight in weights):
        raise InvalidParameterError("rankWeights must be nonnegative")

    mass = sum(weights, Fraction())
    tolerance = _FLOAT_MASS_TOLERANCE if any(not isinstance(weight, Rational) for weight in suppliedWeights) else 0

    if abs(mass - 1) > tolerance:
        raise InvalidParameterError("rankWeights must have unit mass within the documented tolerance")

    unranked: list[tuple[int, str | int, Fraction]] = []
    seenIds: set[str | int] = set()

    for inputIndex, item in enumerate(suppliedGrades):
        if not isinstance(item, tuple) or len(item) != 2:
            raise InvalidParameterTypeError(f"namedGrades[{inputIndex}] must be a (factorId, grade) tuple")

        factorId, grade = item

        if type(factorId) not in (str, int):
            raise InvalidParameterTypeError(f"namedGrades[{inputIndex}] factorId must be a string or integer")

        if (isinstance(factorId, str) and not factorId.strip()) or factorId in seenIds:
            raise InvalidParameterError(f"namedGrades[{inputIndex}] factorId must be nonblank and unique")

        if grade is None:
            raise InvalidParameterError(f"namedGrades[{inputIndex}] is missing a grade")

        exactGrade = _Ratio(grade, f"namedGrades[{inputIndex}] grade")

        if not 0 <= exactGrade <= 1:
            raise InvalidParameterError(f"namedGrades[{inputIndex}] grade must lie in the closed interval [0, 1]")

        seenIds.add(factorId)
        unranked.append((inputIndex, factorId, exactGrade))

    ranked = sorted(unranked, key=lambda row: row[2], reverse=True)
    ranks: list[OwaRank] = []
    groups: list[OwaTieGroup] = []

    for tieGroup, (grade, group) in enumerate(groupby(ranked, key=lambda row: row[2]), start=1):
        firstRank = len(ranks) + 1
        groupWeight = Fraction()

        for inputIndex, factorId, _ in group:
            rank = len(ranks) + 1
            weight = weights[rank - 1] / mass
            groupWeight += weight
            ranks.append(OwaRank(factorId, inputIndex, rank, tieGroup, grade, weight, grade * weight))

        groups.append(OwaTieGroup(tieGroup, grade, firstRank, len(ranks), groupWeight, grade * groupWeight))

    value = sum((group.contribution for group in groups), Fraction())

    return OwaResult(value, tuple(ranks), tuple(groups), weights, mass)
