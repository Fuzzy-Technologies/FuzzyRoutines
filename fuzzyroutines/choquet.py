# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exact scalar Choquet integrals with level and Möbius contribution evidence."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import groupby

from .capacities import ExplicitCapacity, TwoAdditiveCapacity, _Ratio
from .exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
)
from .membership import MembershipScalar

__all__ = [
    "ChoquetInteraction", "ChoquetLevel", "ChoquetResult", "ChoquetSingleton",
    "EvaluateChoquet", "EvaluateTwoAdditiveChoquet", "TwoAdditiveChoquetResult",
]

type _Capacity = ExplicitCapacity | TwoAdditiveCapacity


@dataclass(frozen=True, slots=True)
class ChoquetLevel:
    """One exact grade level and its contribution to the Choquet integral.

    Attributes:
        grade: Current distinct grade threshold.
        addedCriteria: Criteria at this grade in capacity order. The union
            of entries through this level gives the full upper level set.
        capacityValue: Capacity of the full current upper level set.
        width: Difference from the next lower grade, or from zero at the last level.
        contribution: Product of the level-set capacity and the width.
    """

    grade: Fraction
    addedCriteria: tuple[str, ...]
    capacityValue: Fraction
    width: Fraction
    contribution: Fraction


@dataclass(frozen=True, slots=True)
class ChoquetResult:
    """A scalar Choquet result with a compact descending level trace.

    Attributes:
        value: Exact sum of the level contributions.
        grades: Named input grades in capacity order.
        levels: One record per distinct grade in descending order, including
            a final zero level when zero occurs among the inputs.
    """

    value: Fraction
    grades: tuple[tuple[str, Fraction], ...]
    levels: tuple[ChoquetLevel, ...]


@dataclass(frozen=True, slots=True)
class ChoquetSingleton:
    """The singleton Möbius term for one criterion.

    Attributes:
        criterion: Criterion ID from the capacity.
        grade: Exact supplied grade of the criterion.
        coefficient: Normalized singleton Möbius coefficient.
        contribution: Singleton coefficient times the grade.
    """

    criterion: str
    grade: Fraction
    coefficient: Fraction
    contribution: Fraction


@dataclass(frozen=True, slots=True)
class ChoquetInteraction:
    """The signed contribution from one declared pair coefficient.

    Attributes:
        first: First criterion in capacity order.
        second: Second criterion in capacity order.
        minimumGrade: Minimum of the two supplied grades.
        coefficient: Nonzero signed pair Möbius coefficient.
        contribution: Pair coefficient times the minimum grade.
    """

    first: str
    second: str
    minimumGrade: Fraction
    coefficient: Fraction
    contribution: Fraction


@dataclass(frozen=True, slots=True)
class TwoAdditiveChoquetResult:
    """Exact scalar result and separately inspectable singleton and pair terms.

    Attributes:
        value: Sum of the singleton and interaction totals.
        singletonTotal: Sum of the individual singleton contributions.
        interactionTotal: Sum of the signed pair contributions.
        singletons: Singleton terms in capacity criterion order.
        interactions: Nonzero-coefficient pair terms in capacity pair order.
    """

    value: Fraction
    singletonTotal: Fraction
    interactionTotal: Fraction
    singletons: tuple[ChoquetSingleton, ...]
    interactions: tuple[ChoquetInteraction, ...]


def _Grades(capacity: _Capacity, grades: Mapping[str, MembershipScalar]) -> dict[str, Fraction]:
    """Validate complete support and snapshot grades in capacity order."""

    if not isinstance(grades, Mapping):
        raise InvalidParameterTypeError("grades must map criterion IDs to finite unit grades")

    if len(grades) != len(capacity.criteria) or grades.keys() != set(capacity.criteria):
        raise InvalidParameterError("grades must match the declared criteria exactly")

    result = {}

    for criterion in capacity.criteria:
        grade = _Ratio(grades[criterion], f"grade for {criterion!r}")

        if not 0 <= grade <= 1:
            raise InvalidParameterError(f"grade for {criterion!r} must lie in the closed interval [0, 1]")

        result[criterion] = grade

    return result


def _LevelMasses(capacity: TwoAdditiveCapacity, grades: dict[str, Fraction]) -> dict[Fraction, Fraction]:
    """Activate each singleton and pair exactly when its support enters the sweep."""

    masses: dict[Fraction, Fraction] = defaultdict(Fraction)

    for criterion, coefficient in capacity.singletons:
        masses[grades[criterion]] += coefficient

    for first, second, coefficient in capacity.pairs:
        masses[min(grades[first], grades[second])] += coefficient

    return masses


def EvaluateChoquet(capacity: _Capacity, grades: Mapping[str, MembershipScalar]) -> ChoquetResult:
    r"""Integrate complete nonnegative unit grades over their upper level sets.

    Each descending level contributes its capacity times the drop to the
    next lower threshold. Ties share one level. A sparse capacity activates
    each of its declared terms once and uses $O(n\log n+p)$ operations with
    $O(n)$ extra records for $n$ criteria and $p$ pair terms. Explicit lookup
    uses the existing bound of 12 criteria. The trace stores each criterion
    ID once across its levels.

    Args:
        capacity: Validated explicit or two-additive capacity.
        grades: Complete mapping from exact criterion IDs to finite unit grades.

    Returns:
        Exact value and provenance for each level-set contribution.

    Raises:
        InvalidParameterTypeError: The capacity, grade mapping or a grade has the wrong type.
        InvalidParameterError: A criterion is missing or alien, or a grade is nonfinite or out of range.
    """

    if type(capacity) not in (ExplicitCapacity, TwoAdditiveCapacity):
        raise InvalidParameterTypeError("capacity must be an ExplicitCapacity or TwoAdditiveCapacity")

    normalized = _Grades(capacity, grades)
    criteria = sorted(capacity.criteria, key=normalized.__getitem__, reverse=True)
    groups = tuple((grade, tuple(group)) for grade, group in groupby(criteria, key=normalized.__getitem__))
    masses = _LevelMasses(capacity, normalized) if isinstance(capacity, TwoAdditiveCapacity) else None
    levels: list[ChoquetLevel] = []
    active: list[str] = []
    value = Fraction()

    for index, (grade, added) in enumerate(groups):
        if masses is None:
            active.extend(added)
            value = capacity.Value(tuple(active))

        else:
            value += masses[grade]

        nextGrade = groups[index + 1][0] if index + 1 < len(groups) else Fraction()
        width = grade - nextGrade
        levels.append(ChoquetLevel(grade, added, value, width, value * width))

    return ChoquetResult(sum((level.contribution for level in levels), Fraction()), tuple(normalized.items()), tuple(levels))


def EvaluateTwoAdditiveChoquet(
    capacity: TwoAdditiveCapacity, grades: Mapping[str, MembershipScalar],
) -> TwoAdditiveChoquetResult:
    """Evaluate singleton grades and pair minima directly in capacity order.

    The validated sparse coefficients define all terms, so the calculation
    and its trace are linear in the counts of criteria and declared pairs.

    Args:
        capacity: Validated capacity with normalized singleton and pair coefficients.
        grades: Complete mapping from exact criterion IDs to finite unit grades.

    Returns:
        Exact value and signed pair contributions alongside the singleton terms.

    Raises:
        InvalidParameterTypeError: The capacity, grade mapping or a grade has the wrong type.
        InvalidParameterError: A criterion is missing or alien, or a grade is nonfinite or out of range.
    """

    if type(capacity) is not TwoAdditiveCapacity:
        raise InvalidParameterTypeError("capacity must be a TwoAdditiveCapacity")

    normalized = _Grades(capacity, grades)
    singletons = tuple(
        ChoquetSingleton(criterion, normalized[criterion], coefficient, coefficient * normalized[criterion])
        for criterion, coefficient in capacity.singletons
    )
    interactions = []

    for first, second, coefficient in capacity.pairs:
        minimum = min(normalized[first], normalized[second])
        interactions.append(ChoquetInteraction(first, second, minimum, coefficient, coefficient * minimum))

    singletonTotal = sum((term.contribution for term in singletons), Fraction())
    interactionTotal = sum((term.contribution for term in interactions), Fraction())

    return TwoAdditiveChoquetResult(singletonTotal + interactionTotal, singletonTotal, interactionTotal, singletons, tuple(interactions))
