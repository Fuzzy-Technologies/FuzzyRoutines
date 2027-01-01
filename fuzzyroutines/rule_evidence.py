# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Paired evidence from explicit scalar Mamdani and Sugeno rule evaluations."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import pairwise
from typing import Literal, cast

from .defuzzification import Centroid, CentroidPolicy
from .domain import ContinuousUniverse, IntegrationDomain
from .exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
    UndefinedResultError,
)
from .inference import (
    ConstantConsequent,
    InputGrade,
    MamdaniModel,
    MamdaniRule,
    MamdaniRuleTrace,
    SugenoModel,
    SugenoRule,
    _PrepareInputs,
    _RequireName,
    _RuleStrengths,
)
from .membership import MembershipScalar
from .numeric import _CheckedRealRatio, _RequireGrade
from .operators import SNormPolicy

__all__ = [
    "CompareRuleEvidence", "ObserveRuleEvidence", "RuleEvidence", "RuleEvidenceComparison",
    "RuleObservation", "RuleSupport",
]

_MAX_SAMPLES = 1025
_MAX_RULE_SAMPLES = 100000

type _Model = MamdaniModel | SugenoModel
type _SampleId = str | int
type _ConsequentId = str | tuple[Fraction, tuple[tuple[str, Fraction], ...]]
type _Opposition = tuple[_ConsequentId, _ConsequentId]
type _Grades = tuple[MembershipScalar, ...]
type _Status = Literal["ok", "no-firing", "undefined", "numerical"]


@dataclass(frozen=True, slots=True)
class RuleEvidence:
    """One rule's established activation and consequent evidence.

    Attributes:
        ruleId: Exact name in the model.
        consequentId: Mamdani term name or Sugeno pair of exact intercept and
            sorted nonzero named coefficients. Constant and equivalent affine
            consequents share an identity.
        antecedentGrade: Degree established by the input expression.
        weight: Declared multiplicative rule weight.
        firingStrength: Effective weight after antecedent evaluation.
        activatedGrades: Mamdani output samples after activation, if available.
        consequentValue: Sugeno consequence in output units, if available.
        normalizedStrength: Sugeno share of total firing, if available.
        contribution: Sugeno normalized contribution in output units, if available.
        sign: Sign of that contribution, including zero, or `None` if unavailable.
    """

    ruleId: str
    consequentId: _ConsequentId
    antecedentGrade: MembershipScalar
    weight: MembershipScalar
    firingStrength: MembershipScalar
    activatedGrades: _Grades | None = None
    consequentValue: MembershipScalar | None = None
    normalizedStrength: MembershipScalar | None = None
    contribution: MembershipScalar | None = None
    sign: Literal[-1, 0, 1] | None = None


@dataclass(frozen=True, slots=True)
class RuleObservation:
    """Immutable trace snapshot bound to the exact model used to collect it.

    Attributes:
        modelId: Caller-supplied stable model or model-revision identifier.
        sampleId: Caller-supplied row identifier, independent of coordinates.
        inputs: Exact named input coordinates in model declaration order.
        inputGrades: Recorded memberships, identified by variable and term.
        status: Scalar output outcome. No firing means established zero
            weights. Undefined means scalar evaluation rejected an established
            activation. Numerical means representability or convergence failed.
        output: Original scalar output when available.
        rules: Evidence in declaration order, or `None` if weights are unknown.
        integrationDomain: Mamdani scalar and sampling window, if applicable.
        centroidPolicy: Mamdani scalar numerical settings, if applicable.
        samplePoints: Shared coordinates of all Mamdani series, if applicable.
        consequentGrades: Grouped Mamdani samples keyed by output term.
        aggregateGrades: Samples of the actual Mamdani aggregate, if available.
        message: Evaluation failure detail, if available.
    """

    modelId: str
    sampleId: _SampleId
    inputs: tuple[tuple[str, MembershipScalar], ...]
    inputGrades: tuple[InputGrade, ...]
    status: _Status
    output: MembershipScalar | None
    rules: tuple[RuleEvidence, ...] | None
    integrationDomain: IntegrationDomain | None
    centroidPolicy: CentroidPolicy | None
    samplePoints: _Grades | None
    consequentGrades: tuple[tuple[_ConsequentId, _Grades], ...] | None
    aggregateGrades: _Grades | None
    message: str | None
    _model: _Model = field(repr=False, compare=False)
    _rulesUnavailable: bool = field(default=False, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class RuleSupport:
    """Support and declared opposition for one observation.

    Attributes:
        totalFiringStrength: Exact sum of recorded effective weights. Multiple
            rules can make the total exceed one.
        maximumFiringStrength: Largest effective weight.
        leadingRuleIds: All positive rules tied at the largest effective weight.
        weak: Whether positive support falls strictly below the supplied
            threshold, or `None` without a threshold or positive firing.
        opposingConsequents: Declared pairs with simultaneous evidence, or
            `None` if no relation was supplied. An empty tuple means the
            supplied relation had no supported pair.
    """

    totalFiringStrength: Fraction
    maximumFiringStrength: MembershipScalar
    leadingRuleIds: tuple[str, ...]
    weak: bool | None
    opposingConsequents: tuple[_Opposition, ...] | None


@dataclass(frozen=True, slots=True)
class RuleEvidenceComparison:
    """Aligned trace evidence and scalar proximity for two observations.

    Attributes:
        left: First observation, including its original scalar and rule rows.
        right: Second observation, including its original scalar and rule rows.
        changedRuleIds: Sorted IDs whose recorded evidence differs, or `None`
            when a rule snapshot was unavailable.
        leftSupport: Support summary when the first observation has weights.
        rightSupport: Support summary when the second observation has weights.
        absoluteTolerance: Caller-selected scalar tolerance in output units.
        relativeTolerance: Caller-selected dimensionless scalar tolerance.
        outputDistance: Absolute distance in output units, if both outputs exist.
        outputTolerance: Applied output tolerance when both outputs exist.
        similarOutput: Whether distance is within tolerance, if comparable.
        masksDifferentEvidence: Whether comparable similar outputs have
            different recorded rule evidence or aggregate samples.
        sampledAggregateL1: Trapezoidal area between sampled Mamdani aggregates,
            in output-coordinate units, or `None` when unavailable. The fixed
            grid can miss changes between points and has no error guarantee.
        maximumSampledGradeDifference: Largest aggregate difference on the
            grid, in dimensionless membership units, or `None` when unavailable.
    """

    left: RuleObservation
    right: RuleObservation
    changedRuleIds: tuple[str, ...] | None
    leftSupport: RuleSupport | None
    rightSupport: RuleSupport | None
    absoluteTolerance: Fraction
    relativeTolerance: Fraction
    outputDistance: Fraction | None
    outputTolerance: Fraction | None
    similarOutput: bool | None
    masksDifferentEvidence: bool | None
    sampledAggregateL1: Fraction | None
    maximumSampledGradeDifference: Fraction | None


def _ConsequentIdentity(rule: MamdaniRule | SugenoRule) -> _ConsequentId:
    """Return a term identity or an order-independent exact affine identity."""

    consequent = rule.consequent

    if isinstance(consequent, str):
        return consequent

    if isinstance(consequent, ConstantConsequent):
        return _CheckedRealRatio(consequent.value), ()

    coefficients = tuple(sorted(
        (name, _CheckedRealRatio(value)) for name, value in consequent.coefficients if value != 0
    ))

    return _CheckedRealRatio(consequent.intercept), coefficients


def _MamdaniSettings(
    model: MamdaniModel, domain: IntegrationDomain | None, policy: CentroidPolicy | None, sampleCount: int,
) -> tuple[IntegrationDomain, CentroidPolicy, _Grades]:
    """Validate the common closed sampling window before invoking callbacks."""

    if not isinstance(domain, IntegrationDomain):
        raise InvalidParameterTypeError("Mamdani evidence requires an explicit IntegrationDomain")

    if policy is not None and not isinstance(policy, CentroidPolicy):
        raise InvalidParameterTypeError("centroidPolicy must be a CentroidPolicy")

    if type(sampleCount) is not int:
        raise InvalidParameterTypeError("sampleCount must be an integer")

    if not 2 <= sampleCount <= _MAX_SAMPLES or sampleCount * len(model.rules) > _MAX_RULE_SAMPLES:
        raise InvalidParameterError(f"sampleCount requires 2 to {_MAX_SAMPLES} points and at most {_MAX_RULE_SAMPLES} rule samples")

    domain.ValidateWithin(cast(ContinuousUniverse, model.output.terms[0].fuzzySet.universe))
    left, right = map(_CheckedRealRatio, (domain.left, domain.right))
    step = (right - left) / (sampleCount - 1)

    return domain, CentroidPolicy() if policy is None else policy, tuple(left + index * step for index in range(sampleCount))


def _GroupedGrades(
    rules: tuple[RuleEvidence, ...], points: _Grades, aggregation: SNormPolicy,
) -> tuple[tuple[_ConsequentId, _Grades], ...]:
    """Fold activated rule series for each consequent using the model's s-norm."""

    grouped: dict[_ConsequentId, _Grades] = {}
    zero = (0,) * len(points)

    for rule in rules:
        current = grouped.get(rule.consequentId, zero)
        grouped[rule.consequentId] = tuple(
            aggregation.Evaluate(previous, grade)
            for previous, grade in zip(current, cast(_Grades, rule.activatedGrades), strict=True)
        )

    return tuple(grouped.items())


def _Sign(value: MembershipScalar) -> Literal[-1, 0, 1]:
    """Return the sign of a recorded output contribution."""

    amount = cast(float, value)

    if amount < 0:
        return -1

    return 1 if amount > 0 else 0


def ObserveRuleEvidence(
    model: MamdaniModel | SugenoModel,
    inputs: Mapping[str, MembershipScalar],
    *,
    modelId: str,
    sampleId: str | int,
    integrationDomain: IntegrationDomain | None = None,
    centroidPolicy: CentroidPolicy | None = None,
    sampleCount: int = 129,
) -> RuleObservation:
    """Collect a reusable trace and its native scalar output from one evaluation.

    Args:
        model: Scalar model. Custom membership functions must be pure.
        inputs: Exactly the declared input names and finite coordinates.
        modelId: Nonempty caller-defined model or revision identifier.
        sampleId: Nonempty string or integer identifying the observation.
        integrationDomain: Explicit closed window for Mamdani. Omit for Sugeno.
        centroidPolicy: Mamdani scalar quadrature settings. Omit for Sugeno.
        sampleCount: Mamdani grid size including endpoints, from 2 through
            1025, with at most 100,000 rule samples. Ignored for Sugeno.

    Returns:
        Scalar outcome and trace captured from the existing inference stages.
        Mamdani traces add a sampled view of the activated sets and the actual
        aggregate. The exact fixed grid does not provide an error bound.
        Pure membership callbacks can be called at extra output coordinates.

    Raises:
        InvalidParameterTypeError: Argument types violate the input contract.
        InvalidParameterError: Settings or inputs violate the model contract.
            Errors raised by caller-provided membership functions propagate.
    """

    if not isinstance(model, (MamdaniModel, SugenoModel)):
        raise InvalidParameterTypeError("model must be a MamdaniModel or SugenoModel")

    _RequireName(modelId, "modelId")

    if isinstance(sampleId, str):
        _RequireName(sampleId, "sampleId")

    elif type(sampleId) is not int:
        raise InvalidParameterTypeError("sampleId must be a string or integer")

    points = None

    if isinstance(model, MamdaniModel):
        integrationDomain, centroidPolicy, points = _MamdaniSettings(model, integrationDomain, centroidPolicy, sampleCount)

    elif integrationDomain is not None or centroidPolicy is not None:
        raise InvalidParameterError("Sugeno uses its native weighted average without Mamdani settings")

    coordinates, inputGrades, gradesByTerm = _PrepareInputs(model.inputs, inputs)
    snapshot = RuleObservation(
        modelId, sampleId, tuple(coordinates.items()), inputGrades, "numerical", None, None,
        integrationDomain, centroidPolicy, points, None, None, None, model,
    )
    traces: tuple[MamdaniRuleTrace, ...] = ()
    aggregate = None

    try:
        declaredRules: tuple[MamdaniRule | SugenoRule, ...] = model.rules
        firings = _RuleStrengths(declaredRules, gradesByTerm, model.policy)
        evidence = tuple(
            RuleEvidence(rule.name, _ConsequentIdentity(rule), antecedent, rule.weight, strength)
            for rule, (antecedent, strength) in zip(declaredRules, firings, strict=True)
        )
        snapshot = replace(snapshot, rules=evidence)

        if not any(strength > 0 for _, strength in firings):
            return replace(snapshot, status="no-firing")

        if isinstance(model, SugenoModel):
            scalar = model._EvaluateFired(coordinates, inputGrades, firings)
            byName = {trace.name: trace for trace in scalar.rules}
            rows = tuple(
                replace(row, consequentValue=trace.consequentValue, normalizedStrength=trace.normalizedStrength,
                        contribution=trace.contribution, sign=_Sign(trace.contribution))
                for row in evidence for trace in (byName[row.ruleId],)
            )

            return replace(snapshot, status="ok", output=scalar.value, rules=rows)

        traces, aggregate = model._Aggregate(firings)
        value = Centroid(aggregate, cast(IntegrationDomain, integrationDomain), centroidPolicy)
        snapshot = replace(snapshot, status="ok", output=value)

    except UndefinedResultError as error:
        snapshot = replace(
            snapshot, status="numerical" if error._nonFiniteCentroid else "undefined", message=str(error),
            _rulesUnavailable=snapshot.rules is None and error._nonFiniteCentroid,
        )

    except NumericalError as error:
        snapshot = replace(snapshot, message=str(error), _rulesUnavailable=snapshot.rules is None)

    if aggregate is None:
        return snapshot

    grid = cast(_Grades, points)
    activatedByName = {trace.name: tuple(trace.activatedSet.Membership(point) for point in grid) for trace in traces}
    rows = tuple(replace(row, activatedGrades=activatedByName[row.ruleId]) for row in cast(tuple[RuleEvidence, ...], snapshot.rules))
    aggregation = cast(MamdaniModel, model).aggregation

    return replace(
        snapshot, rules=rows, consequentGrades=_GroupedGrades(rows, grid, aggregation),
        aggregateGrades=tuple(aggregate.Membership(point) for point in grid),
    )


def _Tolerance(value: MembershipScalar, name: str) -> Fraction:
    """Validate a nonnegative finite scalar tolerance and preserve its exact ratio."""

    ratio = _CheckedRealRatio(value, name)

    if ratio < 0:
        raise InvalidParameterError(f"{name} must be non-negative")

    return ratio


def _OppositionPairs(model: _Model, pairs: tuple[_Opposition, ...] | None) -> tuple[_Opposition, ...] | None:
    """Accept only known, distinct consequent IDs, without reciprocal duplicates."""

    if pairs is None:
        return None

    if not isinstance(pairs, tuple) or any(not isinstance(pair, tuple) or len(pair) != 2 for pair in pairs):
        raise InvalidParameterTypeError("opposingConsequents must be a tuple of consequent-ID pairs")

    known = {_ConsequentIdentity(rule) for rule in model.rules}
    seen: set[frozenset[_ConsequentId]] = set()

    for pair in pairs:
        for identity in pair:
            if isinstance(identity, str):
                continue

            if not isinstance(identity, tuple) or len(identity) != 2 or not isinstance(identity[1], tuple):
                raise InvalidParameterTypeError("opposition requires a term or affine consequent ID")

            _CheckedRealRatio(identity[0], "opposition intercept")

            for item in identity[1]:
                if not isinstance(item, tuple) or len(item) != 2 or not isinstance(item[0], str):
                    raise InvalidParameterTypeError("opposition coefficients require named pairs")

                _CheckedRealRatio(item[1], "opposition coefficient")

        try:
            identities = frozenset(pair)

        except TypeError as error:
            raise InvalidParameterTypeError("opposition requires hashable consequent IDs") from error

        if len(identities) != 2 or not identities <= known or identities in seen:
            raise InvalidParameterError("opposition requires unique pairs of distinct known consequent IDs")

        seen.add(identities)

    return pairs


def _Support(
    observation: RuleObservation, weakThreshold: MembershipScalar | None, opposition: tuple[_Opposition, ...] | None,
) -> RuleSupport | None:
    """Summarize positive firing and test only the caller's opposition relation."""

    rules = observation.rules

    if rules is None:
        return None

    maximum = max(cast(float, rule.firingStrength) for rule in rules)
    total = sum((_CheckedRealRatio(rule.firingStrength) for rule in rules), Fraction())
    leading = tuple(sorted(rule.ruleId for rule in rules if maximum > 0 and rule.firingStrength == maximum))
    weak = maximum < cast(float, weakThreshold) if maximum > 0 and weakThreshold is not None else None
    conflicts = None

    if opposition is not None:
        if observation.consequentGrades is not None:
            supported = {identity for identity, grades in observation.consequentGrades if any(cast(float, grade) > 0 for grade in grades)}

        elif isinstance(observation._model, SugenoModel) and observation.status == "ok":
            supported = {rule.consequentId for rule in rules if cast(float, rule.firingStrength) > 0}

        else:
            supported = set()

        if maximum == 0 or observation.consequentGrades is not None or observation.status == "ok":
            conflicts = tuple(pair for pair in opposition if pair[0] in supported and pair[1] in supported)

    return RuleSupport(total, maximum, leading, weak, conflicts)


def _Geometry(left: RuleObservation, right: RuleObservation) -> tuple[Fraction | None, Fraction | None]:
    """Integrate absolute node distances by the trapezoid rule in output units."""

    if left.aggregateGrades is None or right.aggregateGrades is None or left.samplePoints is None:
        return None, None

    differences = tuple(
        abs(_CheckedRealRatio(first) - _CheckedRealRatio(second))
        for first, second in zip(left.aggregateGrades, right.aggregateGrades, strict=True)
    )
    widths = (
        _CheckedRealRatio(last) - _CheckedRealRatio(first) for first, last in pairwise(left.samplePoints)
    )
    area = sum((width * (first + last) / 2 for width, (first, last) in zip(widths, pairwise(differences), strict=True)), Fraction())

    return area, max(differences)


def _RulesById(
    observation: RuleObservation, expected: Mapping[str, _ConsequentId],
) -> dict[str, RuleEvidence] | None:
    """Check both identity dimensions against the model before aligning traces."""

    rules = observation.rules

    if rules is None:
        if observation._rulesUnavailable and observation.status == "numerical" and observation.output is None:
            return None

        raise InvalidParameterError("observation is missing its model rule records")

    if observation._rulesUnavailable:
        raise InvalidParameterError("observation contains rule records after unavailable firings")

    if not isinstance(rules, tuple) or any(not isinstance(rule, RuleEvidence) for rule in rules):
        raise InvalidParameterTypeError("observation requires a tuple of rule records")

    indexed: dict[str, RuleEvidence] = {}

    for rule in rules:
        if not isinstance(rule.ruleId, str) or rule.ruleId in indexed or rule.ruleId not in expected:
            raise InvalidParameterError("observation contains a repeated or unknown rule ID")

        if rule.consequentId != expected[rule.ruleId]:
            raise InvalidParameterError(f"consequent ID for rule {rule.ruleId!r} differs from the model")

        indexed[rule.ruleId] = rule

    if indexed.keys() != expected.keys():
        raise InvalidParameterError("observation is missing one or more model rule IDs")

    return indexed


def CompareRuleEvidence(
    left: RuleObservation,
    right: RuleObservation,
    *,
    absoluteTolerance: MembershipScalar = 0,
    relativeTolerance: MembershipScalar = 0,
    weakSupportThreshold: MembershipScalar | None = None,
    opposingConsequents: tuple[_Opposition, ...] | None = None,
) -> RuleEvidenceComparison:
    r"""Compare existing evidence using IDs and matching scalar and sampling settings.

    Two available outputs are similar when their absolute distance is at most
    $\max(t_\mathrm{abs}, t_\mathrm{rel}\max(|a|, |b|))$. The comparison uses
    recorded degrees, effective weights, contributions and sampled activation.
    These quantities describe the inference evidence. They do not measure
    causal influence or calibrated probabilities.

    Args:
        left: First collected observation.
        right: Second observation of the same model instance and model ID.
        absoluteTolerance: Finite nonnegative tolerance in output units.
        relativeTolerance: Finite nonnegative dimensionless tolerance.
        weakSupportThreshold: Optional threshold in $[0,1]$ for the largest
            positive effective weight. Equal maxima are treated as tied.
        opposingConsequents: Optional relation on distinct known consequent
            IDs. Mamdani opposition requires positive sampled activation of
            both groups. Sugeno opposition requires positive effective weight
            for both groups in a successful scalar evaluation.

    Returns:
        Both original observations and their aligned evidence. Missing scalar
        output, rule evidence or aggregate samples remain distinguishable.
        The Mamdani distance is sampled and does not establish shape equality.

    Raises:
        InvalidParameterTypeError: A supplied argument has the wrong type.
        InvalidParameterError: Model provenance, scalar or sampling settings,
            opposition pairs or tolerances are incompatible.
    """

    if not isinstance(left, RuleObservation) or not isinstance(right, RuleObservation):
        raise InvalidParameterTypeError("left and right must be collected rule observations")

    if left._model is not right._model or left.modelId != right.modelId:
        raise InvalidParameterError("observations must come from the same model instance and ID")

    if (left.integrationDomain, left.centroidPolicy, left.samplePoints) != (right.integrationDomain, right.centroidPolicy, right.samplePoints):
        raise InvalidParameterError("observations require identical scalar and sampling settings")

    expected = {rule.name: _ConsequentIdentity(rule) for rule in left._model.rules}
    leftRules = _RulesById(left, expected)
    rightRules = _RulesById(right, expected)
    absolute = _Tolerance(absoluteTolerance, "absoluteTolerance")
    relative = _Tolerance(relativeTolerance, "relativeTolerance")
    weak = None if weakSupportThreshold is None else _RequireGrade(weakSupportThreshold, "weakSupportThreshold")
    opposition = _OppositionPairs(left._model, opposingConsequents)
    changed = None
    distance, appliedTolerance, similar, masks = None, None, None, None
    area, maximum = _Geometry(left, right)

    if leftRules is not None and rightRules is not None:
        changed = tuple(sorted(ruleId for ruleId, item in leftRules.items() if item != rightRules[ruleId]))

    if left.output is not None and right.output is not None:
        first, second = map(_CheckedRealRatio, (left.output, right.output))
        distance = abs(first - second)
        appliedTolerance = max(absolute, relative * max(abs(first), abs(second)))
        similar = distance <= appliedTolerance
        masks = None if changed is None else similar and bool(changed or maximum)

    return RuleEvidenceComparison(
        left, right, changed, _Support(left, weak, opposition), _Support(right, weak, opposition),
        absolute, relative, distance, appliedTolerance, similar, masks, area, maximum,
    )
