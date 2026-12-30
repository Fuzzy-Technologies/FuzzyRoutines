# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exact endpoint evidence for declared monotone combinations of scalar grades."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from numbers import Real
from typing import Literal

from .exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from .factor_evidence import FactorEvidence, FactorSummary, SummarizeFactors
from .membership import MembershipScalar
from .numeric import _ExactRealRatio

__all__ = [
    "EvaluateGradeBounds", "GradeBoundTrace", "GradeBoundWitness", "GradeBounds", "GradeCombination",
    "GradeInterval", "GradeReference", "WeightedGradeMean",
]

_MAX_EXPRESSION_DEPTH = 64
_MAX_EXPANDED_NODES = 4095

type _FactorId = str | int
type _Operation = Literal["min", "max", "product", "probabilistic-sum"]
type _Expression = GradeReference | WeightedGradeMean | GradeCombination
type _Policy = Literal["bounds", "abstain"]
type _Dependence = Literal["independent", "constrained"]
type _Reason = Literal["ok", "inapplicable-reference", "no-applicable-weight", "abstained"]
type _ThresholdStatus = Literal["at-or-above", "below", "undecided", "unavailable"]


def _CheckFactorId(value: object) -> None:
    """Use the factor evidence identity contract for references and interval keys."""

    if type(value) not in (str, int):
        raise InvalidParameterTypeError("factorId must be a string or integer")

    if isinstance(value, str) and not value.strip():
        raise InvalidParameterError("factorId must not be blank")


def _UnitRatio(value: object, label: str) -> Fraction:
    """Validate a finite unit value without rounding an exact interval endpoint."""

    if isinstance(value, bool) or not isinstance(value, Real):
        raise InvalidParameterTypeError(f"{label} must be a non-boolean real number")

    try:
        ratio = _ExactRealRatio(value)

    except (OverflowError, ValueError, ZeroDivisionError) as error:
        raise InvalidParameterError(f"{label} must be finite") from error

    if not 0 <= ratio <= 1:
        raise InvalidDomainError(f"{label} must lie in the closed interval [0, 1]")

    return ratio


@dataclass(frozen=True, slots=True, init=False)
class GradeInterval:
    """A closed interval of admissible grades.

    Attributes:
        lower: Exact lower endpoint in $[0, 1]$.
        upper: Exact upper endpoint, greater than or equal to `lower`.
    """

    lower: Fraction
    upper: Fraction

    def __init__(self, lower: MembershipScalar, upper: MembershipScalar) -> None:
        """Validate and snapshot finite ordered unit endpoints.

        Args:
            lower: Inclusive minimum grade.
            upper: Inclusive maximum grade.

        Raises:
            InvalidParameterTypeError: An endpoint is not a non-boolean real.
            InvalidParameterError: An endpoint is nonfinite.
            InvalidDomainError: Endpoints are reversed or outside the unit interval.
        """

        exactLower = _UnitRatio(lower, "lower")
        exactUpper = _UnitRatio(upper, "upper")

        if exactLower > exactUpper:
            raise InvalidDomainError("interval lower endpoint must not exceed its upper endpoint")

        object.__setattr__(self, "lower", exactLower)
        object.__setattr__(self, "upper", exactUpper)


@dataclass(frozen=True, slots=True)
class GradeReference:
    """The grade of one applicable factor, including one with zero mean weight.

    Attributes:
        factorId: Exact source factor ID as an integer or nonblank string.
    """

    factorId: _FactorId

    def __post_init__(self) -> None:
        """Validate the reference identifier without interpreting its value."""

        _CheckFactorId(self.factorId)


@dataclass(frozen=True, slots=True)
class WeightedGradeMean:
    """The complete weighted mean over the original applicable weight mass."""


@dataclass(frozen=True, slots=True)
class GradeCombination:
    """A binary combination of grade expressions from the supported monotone set.

    Attributes:
        operation: `min`, `max`, `product` or `probabilistic-sum`.
        left: First supported expression.
        right: Second supported expression.
    """

    operation: _Operation
    left: _Expression
    right: _Expression

    def __post_init__(self) -> None:
        """Reject operators and expression kinds outside the closed vocabulary."""

        if type(self.operation) is not str or self.operation not in ("min", "max", "product", "probabilistic-sum"):
            raise InvalidParameterError("unsupported monotone grade operation")

        _CheckExpression(self.left)
        _CheckExpression(self.right)


def _CheckExpression(expression: object) -> None:
    """Require an authored expression node instead of an executable callback."""

    if type(expression) not in (GradeReference, WeightedGradeMean, GradeCombination):
        raise InvalidParameterTypeError("expression must be a supported grade expression node")


@dataclass(frozen=True, slots=True)
class GradeBoundTrace:
    """Exact expression evidence at one endpoint assignment.

    Attributes:
        expression: Declared node evaluated by this trace.
        value: Exact resulting grade at this node.
        branches: Child traces in declared order, empty at a leaf.
        denominator: Original applicable weight for a mean, or `None`.
        contributions: Normalized contributions to a mean in factor order,
            including zeros. Other nodes have an empty tuple.
    """

    expression: _Expression
    value: Fraction
    branches: tuple[GradeBoundTrace, ...] = ()
    denominator: Fraction | None = None
    contributions: tuple[tuple[_FactorId, Fraction], ...] = ()


@dataclass(frozen=True, slots=True)
class GradeBoundWitness:
    """One box corner assignment and its complete evaluation trace.

    Attributes:
        assignments: Applicable factor IDs and corner grades in source order.
        trace: Evaluation of the full expression at that assignment. For a
            constrained domain, this corner may be outside the feasible set.
    """

    assignments: tuple[tuple[_FactorId, Fraction], ...]
    trace: GradeBoundTrace


@dataclass(frozen=True, slots=True)
class GradeBounds:
    """Coverage, range and threshold evidence for the declared expression.

    Attributes:
        expression: Exact expression requested by the caller.
        observedEvidence: Coverage uses the original weight of all applicable
            factors. The mean and its contributions use observed applicable factors.
        intervals: Intervals for applicable factors in original factor order.
        policy: Requested observation policy.
        dependence: Requested domain interpretation.
        bounds: Endpoint enclosure or `None` when the result is unavailable.
        boundKind: `attainable` for independent intervals, `outer` for a
            constrained domain, or `None` when the result is unavailable.
        lowerWitness: Evidence at the all-lower corner, when available.
        upperWitness: Evidence at the all-upper corner, when available.
        threshold: Exact requested threshold, or `None`.
        thresholdStatus: Whether the range certifies `at-or-above` or `below`,
            leaves the test `undecided`, or is `unavailable`. `None` means
            no threshold was requested.
        reason: `ok`, `inapplicable-reference`, `no-applicable-weight` or `abstained`.
    """

    expression: _Expression
    observedEvidence: FactorSummary
    intervals: tuple[tuple[_FactorId, GradeInterval], ...]
    policy: _Policy
    dependence: _Dependence
    bounds: GradeInterval | None
    boundKind: Literal["attainable", "outer"] | None
    lowerWitness: GradeBoundWitness | None
    upperWitness: GradeBoundWitness | None
    threshold: Fraction | None
    thresholdStatus: _ThresholdStatus | None
    reason: _Reason


def _Requirements(expression: _Expression) -> tuple[frozenset[_FactorId], bool]:
    """Validate expanded tree limits and collect the inputs needed for evaluation."""

    pending = [(expression, 1)]
    references: set[_FactorId] = set()
    usesMean = False
    nodeCount = 0

    while pending:
        node, depth = pending.pop()
        nodeCount += 1

        if depth > _MAX_EXPRESSION_DEPTH:
            raise InvalidParameterError(f"expression depth may not exceed {_MAX_EXPRESSION_DEPTH}")

        if nodeCount > _MAX_EXPANDED_NODES:
            raise InvalidParameterError(f"expression may not exceed {_MAX_EXPANDED_NODES} expanded nodes")

        if isinstance(node, GradeReference):
            references.add(node.factorId)

        elif isinstance(node, WeightedGradeMean):
            usesMean = True

        else:
            pending.extend(((node.right, depth + 1), (node.left, depth + 1)))

    return frozenset(references), usesMean


def _ResolveIntervals(
    factors: tuple[FactorEvidence, ...], declared: Mapping[_FactorId, GradeInterval],
) -> tuple[tuple[_FactorId, GradeInterval], ...]:
    """Bind declared ranges to applicable factors and anchor observations."""

    applicable = {factor.factorId: factor for factor in factors if factor.applicable}

    for factorId, declaredInterval in declared.items():
        _CheckFactorId(factorId)

        if factorId not in applicable:
            raise InvalidParameterError(f"interval references an unknown or inapplicable factor: {factorId!r}")

        if type(declaredInterval) is not GradeInterval:
            raise InvalidParameterTypeError(f"interval for {factorId!r} must be a GradeInterval")

    result = []
    unknown = GradeInterval(0, 1)

    for factorId, factor in applicable.items():
        interval = declared.get(factorId)

        if factor.state == "observed" and factor.grade is not None:
            measured = GradeInterval(factor.grade, factor.grade)

            if interval is not None and interval != measured:
                raise InvalidParameterError(f"interval for observed factor {factorId!r} must match its grade")

            interval = measured

        result.append((factorId, interval if interval is not None else unknown))

    return tuple(result)


def _Combine(operation: _Operation, left: Fraction, right: Fraction) -> Fraction:
    """Apply one of the four supported increasing or flat grade operations."""

    if operation == "min":
        return min(left, right)

    if operation == "max":
        return max(left, right)

    if operation == "product":
        return left * right

    return left + right - left * right


def _Evaluate(
    expression: _Expression, assignment: dict[_FactorId, Fraction],
    applicableWeights: tuple[tuple[_FactorId, Fraction], ...], denominator: Fraction,
) -> GradeBoundTrace:
    """Evaluate one declared expression on exact corner grades."""

    if isinstance(expression, GradeReference):
        return GradeBoundTrace(expression, assignment[expression.factorId])

    if isinstance(expression, WeightedGradeMean):
        terms = tuple((factorId, weight * assignment[factorId] / denominator) for factorId, weight in applicableWeights)

        return GradeBoundTrace(
            expression, sum((term for _, term in terms), Fraction()), denominator=denominator, contributions=terms,
        )

    left = _Evaluate(expression.left, assignment, applicableWeights, denominator)
    right = _Evaluate(expression.right, assignment, applicableWeights, denominator)

    return GradeBoundTrace(expression, _Combine(expression.operation, left.value, right.value), (left, right))


def _Status(bounds: GradeInterval | None, threshold: Fraction | None) -> _ThresholdStatus | None:
    """Certify the inclusive threshold predicate only when the enclosure suffices."""

    if threshold is None:
        return None

    if bounds is None:
        return "unavailable"

    if bounds.lower >= threshold:
        return "at-or-above"

    if bounds.upper < threshold:
        return "below"

    return "undecided"


def EvaluateGradeBounds(
    factors: tuple[FactorEvidence, ...],
    expression: _Expression,
    *,
    policy: _Policy,
    dependence: _Dependence,
    intervals: Mapping[_FactorId, GradeInterval] | None = None,
    threshold: MembershipScalar | None = None,
) -> GradeBounds:
    """Evaluate monotone interval corners and qualify their attainability.

    Args:
        factors: Ordered unique factor evidence, including inapplicable rows.
        expression: A tree from the supported grade nodes, up to 64 levels
            and 4,095 node occurrences. Shared subtrees count at each position.
        policy: `bounds` evaluates allowed completions. `abstain` requires an
            observation for each referenced factor and each positive-weight
            applicable factor used by a mean.
        dependence: `independent` treats the interval box as the complete
            admissible set. `constrained` treats it as an enclosure of a
            potentially smaller admissible set.
        intervals: Declared ranges for applicable factors. Observed factors
            are fixed. Unobserved factors default to the full unit interval.
        threshold: Optional grade threshold for an inclusive comparison.

    Returns:
        Exact endpoint evidence, observed support and any threshold decision.
        An unavailable score keeps its reason and leaves the bounds unset.

    Raises:
        InvalidParameterTypeError: An input, expression node or range has the wrong type.
        InvalidParameterError: A selection, factor ID, range or threshold is invalid.
    """

    _CheckExpression(expression)

    if (
        type(policy) is not str or policy not in ("bounds", "abstain")
        or type(dependence) is not str or dependence not in ("independent", "constrained")
    ):
        raise InvalidParameterError("unknown grade bound policy or dependence")

    if intervals is not None and not isinstance(intervals, Mapping):
        raise InvalidParameterTypeError("intervals must map factor IDs to GradeInterval records")

    references, usesMean = _Requirements(expression)
    exactThreshold = _UnitRatio(threshold, "threshold") if threshold is not None else None
    evidence = SummarizeFactors(factors, policy="observed")
    domains = _ResolveIntervals(factors, intervals if intervals is not None else {})
    byId = {factor.factorId: factor for factor in factors}

    if references.difference(byId):
        raise InvalidParameterError("expression references an unknown factor ID")

    reason: _Reason = "ok"
    denominator = evidence.applicableWeight
    participating = tuple(
        factor for factor in factors if factor.factorId in references or (usesMean and factor.applicable and factor.weight)
    )

    if any(not factor.applicable for factor in participating):
        reason = "inapplicable-reference"

    elif usesMean and not denominator:
        reason = "no-applicable-weight"

    elif policy == "abstain" and any(factor.state != "observed" for factor in participating):
        reason = "abstained"

    if reason != "ok":
        return GradeBounds(
            expression, evidence, domains, policy, dependence, None, None,
            None, None, exactThreshold, _Status(None, exactThreshold), reason,
        )

    lower = tuple((factorId, domain.lower) for factorId, domain in domains)
    upper = tuple((factorId, domain.upper) for factorId, domain in domains)
    weights = tuple((factor.factorId, factor.weight) for factor in factors if factor.applicable)
    lowTrace = _Evaluate(expression, dict(lower), weights, denominator)
    highTrace = _Evaluate(expression, dict(upper), weights, denominator)
    bounds = GradeInterval(lowTrace.value, highTrace.value)

    return GradeBounds(
        expression, evidence, domains, policy, dependence, bounds,
        "attainable" if dependence == "independent" else "outer",
        GradeBoundWitness(lower, lowTrace), GradeBoundWitness(upper, highTrace),
        exactThreshold, _Status(bounds, exactThreshold), reason,
    )
