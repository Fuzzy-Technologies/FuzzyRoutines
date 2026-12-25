# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Finite mass and exact affine partitions for explicit defuzzification."""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Literal, cast

from ._point_geometry import _PieceMoments, _PointPiece, _PointPieces
from .defuzzification import CentroidPolicy, Defuzzify, _RequireClosedDomain
from .domain import ContinuousUniverse, DiscreteUniverse, IntegrationDomain
from .exceptions import InvalidParameterError, NumericalError, UndefinedResultError
from .fuzzysets import ScalarFuzzySet, _ContinuousAnalyticalSource
from .inference import MamdaniModel, MamdaniResult, SugenoModel
from .membership import MembershipScalar
from .numeric import _ExactRealRatio, _RequireGrade
from .operators import SNormPolicy, TNormPolicy
from .point_membership import PiecewiseLinearMembership

type _Pieces = tuple[_PointPiece, ...]


@dataclass(frozen=True, slots=True)
class _MamdaniOutput:
    """Keep the original trace separate from an optional geometric selection."""

    trace: MamdaniResult
    value: MembershipScalar | None
    integrationDomain: IntegrationDomain | None
    method: str


def _CheckOutputMethod(
    model: MamdaniModel | SugenoModel, domain: IntegrationDomain | None,
    policy: CentroidPolicy | None, method: str | None,
) -> None:
    """Reject ambiguous plot options before sampling or opening a destination."""

    if method is None:
        return

    if not isinstance(model, MamdaniModel) or not isinstance(domain, IntegrationDomain):
        raise InvalidParameterError("defuzzificationMethod requires a Mamdani model and integrationDomain")

    if not isinstance(method, str) or method not in ("bisector", "som", "mom", "lom"):
        raise InvalidParameterError("unknown defuzzificationMethod")

    if policy is not None:
        raise InvalidParameterError("defuzzificationMethod and centroidPolicy are mutually exclusive")

    _RequireClosedDomain(domain)
    domain.ValidateWithin(cast(ContinuousUniverse, model.output.terms[0].fuzzySet.universe))

    if (
        type(model.aggregation) is not SNormPolicy or model.aggregation.family != "logic"
        or type(model.activation) is not TNormPolicy or model.activation.family not in ("logic", "algebraic")
    ):
        raise InvalidParameterError("geometric selection requires minimum or product activation and maximum aggregation")

    window = ContinuousUniverse(domain.left, domain.right, True, True)
    referenced = {rule.consequent for rule in model.rules}

    for term in model.output.terms:
        if term.name in referenced:
            _LinearPieces(term.fuzzySet, window)


def _EvaluateMamdani(
    model: MamdaniModel, inputs: Mapping[str, MembershipScalar], domain: IntegrationDomain | None,
    policy: CentroidPolicy | None, method: Literal["bisector", "som", "mom", "lom"] | None,
) -> _MamdaniOutput:
    """Select the same aggregate once for the calculator, rule trace and response grid."""

    if method is None:
        trace = model.Evaluate(inputs, domain, policy)
        return _MamdaniOutput(trace, trace.value, trace.integrationDomain, trace.method)

    trace = model.Evaluate(inputs)
    return _MamdaniOutput(trace, Defuzzify(trace.outputSet, method, domain), domain, method)


def _Maximum(points: set[Fraction], method: str, plateaus: list[tuple[Fraction, Fraction]]) -> Fraction:
    """Weight maximal intervals by union length, or isolated points by count."""

    if not points:
        raise UndefinedResultError("the positive maximum is not attained")

    if method == "som":
        return min(points)

    if method == "lom":
        return max(points)

    if not plateaus:
        return sum(points, Fraction(0)) / len(points)

    area = moment = Fraction(0)
    end = min(points)

    for left, right in sorted(plateaus):
        left = max(left, end)

        if left < right:
            area += right - left
            moment += (right - left) * (right + left) / 2
            end = right

    return moment / area


def _DiscreteValue(fuzzySet: ScalarFuzzySet, universe: DiscreteUniverse, method: str) -> Fraction:
    """Preserve atom positions and grades exactly throughout accumulation."""

    atoms = tuple(
        (_ExactRealRatio(point), _ExactRealRatio(_RequireGrade(fuzzySet.Membership(point), "membership grade")))
        for point in universe.points
    )
    mass = sum((grade for _, grade in atoms), Fraction(0))

    if not mass:
        raise UndefinedResultError("the discrete membership has zero mass")

    if method == "centroid":
        return sum((point * grade for point, grade in atoms), Fraction(0)) / mass

    if method == "bisector":
        cumulative = Fraction(0)

        for point, grade in atoms:
            cumulative += grade

            if 2 * cumulative >= mass:
                return point

        raise NumericalError("discrete cumulative mass never reached half")

    peak = max(grade for _, grade in atoms)

    return _Maximum({point for point, grade in atoms if grade == peak}, method, [])


def _RequireStandardSet(fuzzySet: ScalarFuzzySet) -> None:
    """Reject universe or evaluator overrides that invalidate the stored geometry."""

    universe = fuzzySet.universe
    contains = universe.Contains
    evaluator = fuzzySet.Membership

    if (
        not isinstance(universe, ContinuousUniverse)
        or getattr(contains, "__func__", None) is not ContinuousUniverse.Contains
        or getattr(contains, "__self__", None) is not universe
        or getattr(evaluator, "__func__", None) is not ScalarFuzzySet.Membership
        or getattr(evaluator, "__self__", None) is not fuzzySet
    ):
        raise InvalidParameterError("defuzzification requires the standard scalar evaluator")


def _LinearPieces(fuzzySet: ScalarFuzzySet, window: ContinuousUniverse) -> _Pieces:
    """Recognize only built-in linear families with complete trusted geometry."""

    _RequireStandardSet(fuzzySet)
    membership = fuzzySet.membershipFunction

    if type(membership) is PiecewiseLinearMembership:
        return _PointPieces(membership, window)

    source = _ContinuousAnalyticalSource(fuzzySet)

    if source is None or source.name not in ("Triangle", "Trapezium"):
        raise InvalidParameterError("this method requires trusted piecewise-linear output geometry")

    values = {name: _ExactRealRatio(value) for name, value in source.parameterItems}
    knots = [(values["a"], 0), (values["c"], 1)]

    if source.name == "Trapezium" and values["d"] != values["c"]:
        knots.append((values["d"], 1))

    if values["b"] != knots[-1][0]:
        knots.append((values["b"], 0))

    return _PointPieces(PiecewiseLinearMembership(tuple(knots), boundary="zero"), window)


def _Activate(pieces: _Pieces, strength: Fraction, family: str) -> _Pieces:
    """Split at an exact clipping threshold or scale both endpoint grades."""

    if family not in ("logic", "algebraic"):
        raise InvalidParameterError("only minimum clipping and product activation have supported geometry")

    result = []

    for piece in pieces:
        left, right = piece.left, piece.right
        assert left is not None and right is not None
        lower, upper = piece.leftGrade, piece.rightGrade

        if family == "algebraic":
            lower, upper = lower * strength, upper * strength

        elif min(lower, upper) < strength < max(lower, upper):
            split = left + (right - left) * (strength - lower) / (upper - lower)
            result.append(_PointPiece(left, split, min(lower, strength), strength, piece.leftClosed, True))
            result.append(_PointPiece(split, right, strength, min(upper, strength), True, piece.rightClosed))

            continue

        else:
            lower, upper = min(lower, strength), min(upper, strength)

        result.append(_PointPiece(left, right, lower, upper, piece.leftClosed, piece.rightClosed))

    return tuple(result)


def _Outputs(fuzzySet: ScalarFuzzySet, window: ContinuousUniverse) -> tuple[_Pieces, ...]:
    """Unwrap only engine-owned maximum aggregates of supported activations."""

    from .defuzzification import _PartitionedMembership
    from .inference import _ActivatedMembership, _AggregatedMembership

    _RequireStandardSet(fuzzySet)
    membership = fuzzySet.membershipFunction

    if type(membership) is not _PartitionedMembership:
        return (_LinearPieces(fuzzySet, window),)

    aggregate = membership.source

    if (
        type(aggregate) is not _AggregatedMembership or type(aggregate.aggregation) is not SNormPolicy
        or aggregate.aggregation.family != "logic"
    ):
        raise InvalidParameterError("alternative defuzzifiers require maximum aggregation")

    outputs = []

    for activated in aggregate.sources:
        _RequireStandardSet(activated)
        part = activated.membershipFunction

        if type(part) is not _PartitionedMembership or type(part.source) is not _ActivatedMembership:
            raise InvalidParameterError("unsupported activated output")

        rule = part.source

        if type(rule.activation) is not TNormPolicy:
            raise InvalidParameterError("defuzzification requires built-in activation")

        outputs.append(_Activate(
            _LinearPieces(rule.source, window), _ExactRealRatio(rule.strength), rule.activation.family,
        ))

    return tuple(outputs)


def _Envelope(first: _Pieces, second: _Pieces) -> _Pieces:
    """Merge two ordered partitions for integration, splitting every internal crossing."""

    result = []
    i = j = 0

    while i < len(first) and j < len(second):
        a, b = first[i], second[j]
        assert a.left is not None and a.right is not None and b.left is not None and b.right is not None
        left, right = max(a.left, b.left), min(a.right, b.right)

        if left < right:
            start, stop = a.GradeAt(left) - b.GradeAt(left), a.GradeAt(right) - b.GradeAt(right)
            cuts = [left, right]

            if start * stop < 0:
                cuts.insert(1, left + (right - left) * start / (start - stop))

            for lower, upper in pairwise(cuts):
                result.append(_PointPiece(
                    lower, upper, max(a.GradeAt(lower), b.GradeAt(lower)),
                    max(a.GradeAt(upper), b.GradeAt(upper)), True, True,
                ))

        i += int(a.right <= b.right)
        j += int(b.right <= a.right)

    return tuple(result)


def _Bisector(pieces: _Pieces) -> Fraction:
    """Locate the first crossing exactly, then bracket a curved area root for 64 halvings."""

    masses = tuple(_PieceMoments(piece)[0] for piece in pieces)
    target = sum(masses, Fraction(0)) / 2

    if not target:
        raise UndefinedResultError("the integration window has zero area")

    for piece, mass in zip(pieces, masses, strict=True):
        if mass < target:
            target -= mass

            continue

        left, right = piece.left, piece.right
        assert left is not None and right is not None

        if mass == target:
            return right

        if piece.leftGrade == piece.rightGrade:
            return left + target / piece.leftGrade

        lower, upper = left, right

        for _ in range(64):
            middle = (lower + upper) / 2
            area = (middle - left) * (piece.leftGrade + piece.GradeAt(middle)) / 2

            if area == target:
                return middle

            if area < target:
                lower = middle

            else:
                upper = middle

        return (lower + upper) / 2

    raise NumericalError("the continuous area failed to reach its bisector")


def _ContinuousValue(fuzzySet: ScalarFuzzySet, window: ContinuousUniverse, method: str) -> Fraction:
    """Integrate the upper envelope or use the union of its highest component maxima."""

    outputs = _Outputs(fuzzySet, window)

    if method == "bisector":
        envelope = outputs[0]

        for parts in outputs[1:]:
            envelope = _Envelope(envelope, parts)

        return _Bisector(envelope)

    pieces = tuple(piece for output in outputs for piece in output)
    peak = max(max(piece.leftGrade, piece.rightGrade) for piece in pieces)

    if not peak:
        raise UndefinedResultError("there is no positive maximum")

    points: set[Fraction] = set()
    plateaus = []

    for piece in pieces:
        assert piece.left is not None and piece.right is not None

        if piece.leftClosed and piece.leftGrade == peak:
            points.add(piece.left)

        if piece.rightClosed and piece.rightGrade == peak:
            points.add(piece.right)

        if piece.leftGrade == peak == piece.rightGrade and piece.left < piece.right:
            plateaus.append((piece.left, piece.right))

    return _Maximum(points, method, plateaus)
