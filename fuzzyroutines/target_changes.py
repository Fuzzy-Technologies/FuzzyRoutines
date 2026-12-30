# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Rank declared target witnesses by exact input change cost."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Literal

from .defuzzification import CentroidPolicy
from .domain import IntegrationDomain
from .exceptions import InvalidParameterError, InvalidParameterTypeError, NumericalError
from .inference import (
    MamdaniModel,
    MamdaniResult,
    SugenoModel,
    SugenoResult,
    SugenoRuleTrace,
)
from .membership import MembershipScalar
from .numeric import _ExactRealRatio
from .rule_audits import _MAX_EVALUATIONS, _Coordinate, _OrderInputs, _OutputPolicy
from .target_queries import QueryTargets, TargetMatch, TargetQuery, _Limit

__all__ = ["RankTargetChanges", "TargetChange", "TargetChanges"]

type _Coordinates = tuple[tuple[str, MembershipScalar], ...]
type _Deltas = tuple[tuple[str, Fraction], ...]
type _Result = MamdaniResult | SugenoResult
type _Status = Literal["ranked", "incomplete", "unattained", "missing-baseline", "baseline-unavailable", "empty-candidates"]


@dataclass(frozen=True, slots=True)
class TargetChange:
    """One supported change with a replayed output and named rule evidence.

    Attributes:
        sampleId: Original ID of the feasible candidate.
        inputs: Complete named coordinates in model order.
        deltas: Signed candidate minus baseline input differences in input units.
        distance: Exact weighted change cost, in units of the supplied costs.
        residual: Distance to the original target interval in output units.
        output: Reproduced scalar output, in model output units.
        outputDelta: Signed change from the baseline output, in output units.
        changedRuleIds: Sorted names with changes in recorded antecedent grade
            or firing strength, and in Sugeno consequent value, normalized
            strength or contribution. These changes describe the trace.
        enteredInterval: Baseline outside and candidate inside the original interval.
        enteredToleranceBand: Baseline outside and candidate inside the target
            expanded by the absolute tolerance.
    """

    sampleId: str | int
    inputs: _Coordinates
    deltas: _Deltas
    distance: Fraction
    residual: Fraction
    output: MembershipScalar
    outputDelta: Fraction
    changedRuleIds: tuple[str, ...]
    enteredInterval: bool
    enteredToleranceBand: bool


@dataclass(frozen=True, slots=True)
class TargetChanges:
    """Bounded ranking and scope of the supporting finite search.

    Attributes:
        status: `ranked` for a complete failure-free scan with matches,
            `unattained` for a complete failure-free scan without matches,
            and `incomplete` when rows failed or remained unvisited. Other
            statuses identify missing or unavailable baseline or an empty dataset.
        message: Reason when a baseline or candidate source is unavailable.
        baselineInputs: Declared baseline coordinates in model order, if supplied.
        baselineOutput: Baseline scalar output, if evaluated successfully.
        baselineResidual: Distance from the baseline output to the original interval.
        axisScales: Positive distance scales in model order, in input units.
        axisCosts: Nonnegative costs in model order, per unit scaled change.
        query: Underlying target query and its complete set of observed matches
            and failures, if run.
        changes: First ranked alternatives by distance and then source order.
        nearestTieCount: Number of observed matches at the smallest observed distance.
        changesTruncated: Whether the return limit omitted ranked alternatives.
    """

    status: _Status
    message: str | None
    baselineInputs: _Coordinates | None
    baselineOutput: MembershipScalar | None
    baselineResidual: Fraction | None
    axisScales: _Coordinates
    axisCosts: _Coordinates
    query: TargetQuery | None = None
    changes: tuple[TargetChange, ...] = ()
    nearestTieCount: int = 0
    changesTruncated: bool = False


def _Scalar(
    model: MamdaniModel | SugenoModel, inputs: _Coordinates,
    domain: IntegrationDomain | None, centroid: CentroidPolicy | None,
) -> _Result:
    """Evaluate the public scalar method with the same settings as the query."""

    if isinstance(model, SugenoModel):
        return model.Evaluate(dict(inputs))

    return model.Evaluate(dict(inputs), domain, centroid)


def _RuleValues(result: _Result) -> dict[str, tuple[MembershipScalar, ...]]:
    """Index rule-level scalar evidence by the stable declared rule names."""

    values: dict[str, tuple[MembershipScalar, ...]] = {}

    for rule in result.rules:
        fields: tuple[MembershipScalar, ...] = (rule.antecedentGrade, rule.firingStrength)

        if isinstance(rule, SugenoRuleTrace):
            fields += (rule.consequentValue, rule.normalizedStrength, rule.contribution)

        values[rule.name] = fields

    return values


def _Rank(
    original: _Coordinates, scales: _Coordinates, costs: _Coordinates, matches: tuple[TargetMatch, ...],
) -> list[tuple[Fraction, _Deltas, TargetMatch]]:
    """Compute exact scaled changes and sort them stably by cost only."""

    base = tuple(_ExactRealRatio(value) for _, value in original)
    factors = tuple(
        _ExactRealRatio(cost) / _ExactRealRatio(scale) for (_, scale), (_, cost) in zip(scales, costs, strict=True)
    )
    ranked = []

    for match in matches:
        deltas = tuple((name, _ExactRealRatio(value) - origin) for (name, value), origin in zip(match.inputs, base, strict=True))
        distance = sum((abs(delta) * factor for (_, delta), factor in zip(deltas, factors, strict=True)), Fraction())
        ranked.append((distance, deltas, match))

    ranked.sort(key=lambda row: row[0])

    return ranked


def RankTargetChanges(
    model: MamdaniModel | SugenoModel,
    baseline: Mapping[str, MembershipScalar] | None,
    lower: MembershipScalar,
    upper: MembershipScalar,
    *,
    axisScales: Mapping[str, MembershipScalar],
    axisCosts: Mapping[str, MembershipScalar] | None = None,
    grid: Mapping[str, tuple[MembershipScalar, ...]] | None = None,
    dataset: tuple[tuple[str | int, Mapping[str, MembershipScalar]], ...] | None = None,
    fixedInputs: Mapping[str, MembershipScalar] | None = None,
    integrationDomain: IntegrationDomain | None = None,
    centroidPolicy: CentroidPolicy | None = None,
    absoluteTolerance: MembershipScalar = 0,
    maxEvaluations: int = _MAX_EVALUATIONS,
    scanLimit: int | None = None,
    maxAlternatives: int = 100,
) -> TargetChanges:
    r"""Rank verified feasible observations by exact weighted absolute change.

    For baseline $x$ and candidate $z$, the distance is
    $\sum_i c_i |z_i-x_i|/s_i$. Scales $s_i$ use the units of each input and
    costs $c_i$ apply to one scale unit. A zero cost keeps the input's delta
    visible. Ties follow source order. Incomplete results describe only the
    successful observations already visited. They establish neither a bracket
    nor an optimum over unobserved or failed inputs.

    Args:
        model: Deterministic scalar Mamdani centroid or Sugeno model.
        baseline: Complete baseline coordinates, or `None` when unavailable.
        lower: Inclusive lower bound of the original target in output units.
        upper: Inclusive upper bound of the original target in output units.
        axisScales: Positive finite scale for every named input, in input units.
        axisCosts: Nonnegative finite cost for every named input. Omit for unit costs.
        grid: Declared coordinates per varying input. Supply exactly one source.
        dataset: Feasible rows in source order, preserving correlated combinations
            and IDs. An empty tuple reports an empty candidate source.
        fixedInputs: Shared inputs equal to their baseline coordinates.
        integrationDomain: Required Mamdani centroid window. Omit for Sugeno.
        centroidPolicy: Optional Mamdani numerical settings.
        absoluteTolerance: Nonnegative finite target margin in output units.
        maxEvaluations: Limit on the entire declared source, from 1 to 10,000 rows.
        scanLimit: Optional shorter prefix of the declared source to evaluate.
        maxAlternatives: Limit on returned alternatives and their trace replays,
            from 1 to 10,000. All observed matching rows are ranked first.

    Returns:
        Ranking and supporting query with separate input costs and output
        residuals. The baseline uses one scalar evaluation. The query evaluates
        the visited rows and replays its hits. Each returned alternative uses
        one further scalar evaluation to compare its rule evidence.

    Raises:
        InvalidParameterTypeError: An argument has the wrong type.
        InvalidParameterError: A target, distance, bound, or sampling plan is invalid.
        NumericalError: A candidate output changes on replay or its trace disagrees
            with the baseline's model rule IDs. Unexpected callbacks propagate.
    """

    if not isinstance(model, (MamdaniModel, SugenoModel)):
        raise InvalidParameterTypeError("model must be a MamdaniModel or SugenoModel")

    if (grid is None) == (dataset is None):
        raise InvalidParameterError("provide exactly one of grid or dataset")

    _Limit(maxEvaluations, "maxEvaluations")
    _Limit(maxAlternatives, "maxAlternatives")

    if scanLimit is not None:
        _Limit(scanLimit, "scanLimit", maxEvaluations)

    low = _ExactRealRatio(_Coordinate(lower, "lower"))
    high = _ExactRealRatio(_Coordinate(upper, "upper"))
    tolerance = _ExactRealRatio(_Coordinate(absoluteTolerance, "absoluteTolerance"))

    if low > high or tolerance < 0:
        raise InvalidParameterError("require lower <= upper and nonnegative absoluteTolerance")

    _, policy = _OutputPolicy(model, integrationDomain, centroidPolicy, None)
    names = tuple(variable.name for variable in model.inputs)
    scales = _OrderInputs(names, axisScales)
    costs = _OrderInputs(names, axisCosts) if axisCosts is not None else tuple((name, 1) for name in names)

    if any(_ExactRealRatio(scale) <= 0 for _, scale in scales) or any(_ExactRealRatio(cost) < 0 for _, cost in costs):
        raise InvalidParameterError("axis scales must be positive and axis costs non-negative")

    if baseline is None:
        return TargetChanges("missing-baseline", "A baseline is required to rank changes", None, None, None, scales, costs)

    original = _OrderInputs(names, baseline)
    fixed = {} if fixedInputs is None else fixedInputs

    if not isinstance(fixed, Mapping):
        raise InvalidParameterTypeError("fixedInputs must be a mapping")

    bindings = _OrderInputs(tuple(name for name in names if name in fixed), fixed)
    originalByName = dict(original)

    if any(originalByName[name] != value for name, value in bindings):
        raise InvalidParameterError("fixed inputs must match the baseline coordinates")

    if dataset == ():
        return TargetChanges("empty-candidates", "The declared dataset is empty", original, None, None, scales, costs)

    try:
        reference = _Scalar(model, original, integrationDomain, policy)

    except (InvalidParameterError, InvalidParameterTypeError, NumericalError) as error:
        return TargetChanges("baseline-unavailable", str(error), original, None, None, scales, costs)

    if reference.value is None:
        return TargetChanges("baseline-unavailable", "The baseline has no scalar output", original, None, None, scales, costs)

    baselineValue = _ExactRealRatio(reference.value)
    baselineResidual = max(Fraction(), low - baselineValue, baselineValue - high)
    query = QueryTargets(
        model, low, high, grid=grid, dataset=dataset, fixedInputs=dict(bindings),
        integrationDomain=integrationDomain, centroidPolicy=policy, absoluteTolerance=tolerance,
        maxEvaluations=maxEvaluations, scanLimit=scanLimit, maxMatches=maxEvaluations,
    )
    status: _Status = "ranked"

    if not query.exhausted or query.failures:
        status = "incomplete"

    elif query.absenceEstablished:
        status = "unattained"

    result = TargetChanges(status, None, original, reference.value, baselineResidual, scales, costs, query)

    if not query.matches:
        return result

    ranked = _Rank(original, scales, costs, query.matches)
    baselineRules = _RuleValues(reference)
    changes = []

    for distance, deltas, match in ranked[:maxAlternatives]:
        replay = _Scalar(model, match.inputs, integrationDomain, policy)
        candidateRules = _RuleValues(replay)

        if replay.value is None or replay.value != match.output or candidateRules.keys() != baselineRules.keys():
            raise NumericalError(f"change replay disagrees with audited sample {match.sampleId!r}")

        changed = tuple(sorted(name for name, values in candidateRules.items() if values != baselineRules[name]))
        changes.append(TargetChange(
            match.sampleId, match.inputs, deltas, distance, match.residual, replay.value,
            _ExactRealRatio(replay.value) - baselineValue, changed,
            baselineResidual > 0 and match.residual == 0, baselineResidual > tolerance,
        ))

    return replace(
        result, changes=tuple(changes), nearestTieCount=sum(row[0] == ranked[0][0] for row in ranked),
        changesTruncated=len(ranked) > len(changes),
    )
