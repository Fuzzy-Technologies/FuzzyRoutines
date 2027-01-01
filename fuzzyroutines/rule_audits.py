# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Summarize sampled rule activations and directional changes in scalar output."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import groupby, pairwise, product
from typing import Literal, cast

from ._defuzzifiers import _CheckOutputMethod
from .defuzzification import Centroid, CentroidPolicy, Defuzzify
from .domain import ContinuousUniverse, IntegrationDomain
from .exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
    UndefinedResultError,
)
from .inference import (
    InferencePolicy,
    MamdaniModel,
    MamdaniRule,
    SugenoModel,
    SugenoRule,
    _PrepareInputs,
    _RuleStrengths,
)
from .membership import MembershipScalar
from .numeric import _ExactRealRatio, _RequireFiniteReal
from .operators import SNormPolicy, TNormPolicy

__all__ = ["AuditRules", "InputSensitivity", "MonotonicityWitness", "RuleAudit", "RuleCoverage", "SampleObservation"]

_MAX_EVALUATIONS = 10000

type _Model = MamdaniModel | SugenoModel
type _GeometricMethod = Literal["bisector", "som", "mom", "lom"]
type _Direction = Literal["nondecreasing", "nonincreasing", "unchecked"]
type _SampleId = str | int
type _Inputs = tuple[tuple[str, MembershipScalar], ...]
type _Grid = tuple[tuple[str, tuple[MembershipScalar, ...]], ...]
type _Status = Literal["ok", "no-firing", "invalid", "undefined", "numerical"]


@dataclass(frozen=True, slots=True)
class SampleObservation:
    """One observation of scalar output and rule firing.

    Attributes:
        sampleId: Zero-based grid index or original dataset row ID.
        inputs: Complete named coordinates in model declaration order.
        status: Scalar output available (`"ok"`), zero firing (`"no-firing"`),
            invalid coordinate or value (`"invalid"`), undefined output
            despite processing the sample (`"undefined"`), or numerical failure
            (`"numerical"`).
        output: Scalar output for `"ok"` only.
        firingStrengths: Weighted grades in report rule order, including zeros.
            `None` means evaluation did not establish the strengths.
        message: Diagnostic detail for an evaluation failure, if available.
    """

    sampleId: _SampleId
    inputs: _Inputs
    status: _Status
    output: MembershipScalar | None = None
    firingStrengths: tuple[MembershipScalar, ...] | None = None
    message: str | None = None


@dataclass(frozen=True, slots=True)
class RuleCoverage:
    """Observed firing of one rule, including rows without scalar output.

    Attributes:
        ruleId: Exact name of the rule.
        evaluatedSampleCount: Samples whose firing strengths are known.
        firedSampleCount: Evaluated samples with strictly positive firing.
        maximumFiringStrength: Maximum weighted grade, or `None` when no
            sample established a firing strength.
    """

    ruleId: str
    evaluatedSampleCount: int
    firedSampleCount: int
    maximumFiringStrength: MembershipScalar | None


@dataclass(frozen=True, slots=True)
class MonotonicityWitness:
    """A reproducible wrong-way adjacent step exceeding the tolerance.

    Attributes:
        leftSampleId: Source ID of the row at the lower coordinate.
        rightSampleId: Source ID of the row at the higher coordinate.
        leftCoordinate: Lower coordinate on the examined input axis.
        rightCoordinate: Higher coordinate on the examined input axis.
        leftOutput: Scalar output at the lower coordinate.
        rightOutput: Scalar output at the higher coordinate.
        fixedInputs: Other input coordinates in model declaration order.
        wrongWayStep: Magnitude of the violating step in output units.
        allowedStep: Combined absolute and relative tolerance for this pair.
        policy: Antecedent operators used for both evaluations.
        activation: Mamdani output T-norm, if used.
        aggregation: Mamdani output S-norm, if used.
    """

    leftSampleId: _SampleId
    rightSampleId: _SampleId
    leftCoordinate: MembershipScalar
    rightCoordinate: MembershipScalar
    leftOutput: MembershipScalar
    rightOutput: MembershipScalar
    fixedInputs: _Inputs
    wrongWayStep: Fraction
    allowedStep: Fraction
    policy: InferencePolicy
    activation: TNormPolicy | None
    aggregation: SNormPolicy | None


@dataclass(frozen=True, slots=True)
class InputSensitivity:
    """Adjacent output differences for one input in exact fixed-input slices.

    Attributes:
        inputName: Exact name of the examined input.
        direction: Requested nondecreasing, nonincreasing or unchecked direction.
        status: `"unchecked"`, `"insufficient"` when a requested check has no
            eligible pairs, `"violations"`, or `"no-violations"` on this sample.
        eligiblePairCount: Adjacent distinct coordinates with unique, valid
            observations at both endpoints.
        violatingPairCount: Eligible pairs moving the wrong way beyond tolerance.
        maxAbsoluteStep: Largest absolute change in output units, or `None`
            when there are no eligible pairs.
        largestWrongWayStep: Largest wrong-way change before tolerance. Zero
            when every eligible pair moves in the expected direction or is
            flat, and `None` for an unchecked input or no eligible pairs.
        repeatedCoordinateCount: Positions holding multiple rows, counted once
            per slice and coordinate.
        incomparableSampleCount: Rows participating in no eligible pair.
        insufficientSliceCount: Fixed-input slices having no eligible pairs.
        witness: Largest violating step, with ties broken by sorted fixed
            coordinates and then by the lower examined coordinate.
    """

    inputName: str
    direction: _Direction
    status: Literal["unchecked", "insufficient", "violations", "no-violations"]
    eligiblePairCount: int
    violatingPairCount: int
    maxAbsoluteStep: Fraction | None
    largestWrongWayStep: Fraction | None
    repeatedCoordinateCount: int
    incomparableSampleCount: int
    insufficientSliceCount: int
    witness: MonotonicityWitness | None


@dataclass(frozen=True, slots=True)
class RuleAudit:
    """Immutable scalar audit report, bounded by the declared sample limit.

    Attributes:
        sampleKind: `"grid"` or `"dataset"`.
        inputNames: Model input names in declaration order.
        grid: Declared coordinate sequences, in model input order, or `None`
            for dataset sampling.
        fixedInputs: Coordinates supplied for every sample.
        maxEvaluations: Applied upper bound on the number of observations.
        absoluteTolerance: Absolute tolerance in output units.
        relativeTolerance: Relative per-pair tolerance multiplier.
        policy: Antecedent operator settings.
        activation: Mamdani output T-norm, if used.
        aggregation: Mamdani output S-norm, if used.
        outputMethod: Scalar selection method. Sugeno uses
            `"normalized-weighted-average"`.
        integrationDomain: Mamdani output interval, or `None` for Sugeno.
        centroidPolicy: Effective Mamdani centroid settings, when applicable.
        samples: Observations in grid enumeration or dataset source order.
        ruleCoverage: Weighted rule coverage in rule declaration order.
        inputSensitivity: Directional and sensitivity summaries in input order.
    """

    sampleKind: Literal["grid", "dataset"]
    inputNames: tuple[str, ...]
    grid: _Grid | None
    fixedInputs: _Inputs
    maxEvaluations: int
    absoluteTolerance: Fraction
    relativeTolerance: Fraction
    policy: InferencePolicy
    activation: TNormPolicy | None
    aggregation: SNormPolicy | None
    outputMethod: str
    integrationDomain: IntegrationDomain | None
    centroidPolicy: CentroidPolicy | None
    samples: tuple[SampleObservation, ...]
    ruleCoverage: tuple[RuleCoverage, ...]
    inputSensitivity: tuple[InputSensitivity, ...]


def _Coordinate(value: object, label: str) -> float:
    """Validate a sample declaration while preserving its underlying scalar."""

    try:
        return _RequireFiniteReal(value, label)

    except OverflowError as error:
        raise InvalidParameterError(f"{label} must be a representably finite real number") from error


def _OrderInputs(names: tuple[str, ...], values: Mapping[str, MembershipScalar]) -> _Inputs:
    """Snapshot exactly the requested input names, preserving declaration order."""

    if not isinstance(values, Mapping):
        raise InvalidParameterTypeError("input coordinates must be supplied as a mapping")

    if values.keys() != set(names):
        raise InvalidParameterError("sample inputs must match the declared non-fixed input names")

    return tuple((name, _Coordinate(values[name], name)) for name in names)


def _GridRows(
    names: tuple[str, ...], grid: Mapping[str, tuple[MembershipScalar, ...]], limit: int,
    *, coordinateKey: Callable[[MembershipScalar], Fraction] = _ExactRealRatio,
) -> tuple[_Grid, tuple[tuple[_SampleId, _Inputs], ...]]:
    """Check the product bound before validating coordinates or generating rows."""

    if not isinstance(grid, Mapping):
        raise InvalidParameterTypeError("grid must be a mapping")

    if not names or grid.keys() != set(names):
        raise InvalidParameterError("grid must contain exactly the non-fixed input names and at least one axis")

    count = 1

    for name in names:
        axis = grid[name]

        if not isinstance(axis, tuple):
            raise InvalidParameterTypeError(f"grid axis {name!r} must be a tuple")

        if not axis:
            raise InvalidParameterError(f"grid axis {name!r} must be non-empty")

        count *= len(axis)

        if count > limit:
            raise InvalidParameterError("grid sample count exceeds maxEvaluations")

    axes: _Grid = tuple((name, tuple(_Coordinate(value, name) for value in grid[name])) for name in names)

    for name, axis in axes:
        if len({coordinateKey(coordinate) for coordinate in axis}) != len(axis):
            raise InvalidParameterError(f"grid coordinates for {name!r} must be distinct")

    return axes, tuple(
        (index, tuple(zip(names, coordinates, strict=True)))
        for index, coordinates in enumerate(product(*(axis for _, axis in axes)))
    )


def _DatasetRows(
    names: tuple[str, ...], dataset: tuple[tuple[_SampleId, Mapping[str, MembershipScalar]], ...], limit: int,
) -> tuple[tuple[_SampleId, _Inputs], ...]:
    """Snapshot row IDs and coordinates before any model evaluations."""

    if not isinstance(dataset, tuple):
        raise InvalidParameterTypeError("dataset must be a tuple of (sample ID, inputs) rows")

    if not 1 <= len(dataset) <= limit:
        raise InvalidParameterError("dataset must contain between 1 and maxEvaluations rows")

    seen: set[_SampleId] = set()
    rows: list[tuple[_SampleId, _Inputs]] = []

    for row in dataset:
        if not isinstance(row, tuple) or len(row) != 2:
            raise InvalidParameterTypeError("each dataset row must be a (sample ID, inputs) tuple")

        sampleId, inputs = row

        if type(sampleId) not in (str, int):
            raise InvalidParameterTypeError("sample ID must be a string or integer")

        if sampleId == "" or sampleId in seen:
            raise InvalidParameterError("dataset IDs must be non-empty and unique")

        seen.add(sampleId)
        rows.append((sampleId, _OrderInputs(names, inputs)))

    return tuple(rows)


def _OutputPolicy(
    model: _Model, domain: IntegrationDomain | None, centroid: CentroidPolicy | None, method: _GeometricMethod | None,
) -> tuple[str, CentroidPolicy | None]:
    """Reject invalid scalar selection settings before any sampled calls."""

    if isinstance(model, SugenoModel):
        if domain is not None or centroid is not None or method is not None:
            raise InvalidParameterError("Sugeno uses its native weighted average without Mamdani output settings")

        return "normalized-weighted-average", None

    if not isinstance(domain, IntegrationDomain):
        raise InvalidParameterTypeError("a Mamdani audit requires an explicit IntegrationDomain")

    if centroid is not None and not isinstance(centroid, CentroidPolicy):
        raise InvalidParameterTypeError("centroidPolicy must be a CentroidPolicy")

    domain.ValidateWithin(cast(ContinuousUniverse, model.output.terms[0].fuzzySet.universe))
    _CheckOutputMethod(model, domain, centroid, method)

    if method is not None:
        return method, None

    return "centroid", centroid if centroid is not None else CentroidPolicy()


def _EvaluateSample(
    model: _Model, sampleId: _SampleId, inputs: _Inputs,
    domain: IntegrationDomain | None, centroid: CentroidPolicy | None, method: _GeometricMethod | None,
) -> SampleObservation:
    """Retain established firing evidence when subsequent output evaluation fails."""

    strengths: tuple[MembershipScalar, ...] | None = None

    try:
        coordinates, grades, gradesByTerm = _PrepareInputs(model.inputs, dict(inputs))
        firings = _RuleStrengths(model.rules, gradesByTerm, model.policy)
        strengths = tuple(strength for _, strength in firings)

        if not any(strengths):
            return SampleObservation(sampleId, inputs, "no-firing", firingStrengths=strengths)

        if isinstance(model, SugenoModel):
            output = model._EvaluateFired(coordinates, grades, firings).value

        else:
            _, outputSet = model._Aggregate(firings)
            window = cast(IntegrationDomain, domain)
            output = Centroid(outputSet, window, centroid) if method is None else Defuzzify(outputSet, method, window)

    except (InvalidParameterError, InvalidParameterTypeError) as error:
        return SampleObservation(sampleId, inputs, "invalid", firingStrengths=strengths, message=str(error))

    except UndefinedResultError as error:
        status: _Status = "numerical" if error._nonFiniteCentroid else "undefined"

        return SampleObservation(sampleId, inputs, status, firingStrengths=strengths, message=str(error))

    except NumericalError as error:
        return SampleObservation(sampleId, inputs, "numerical", firingStrengths=strengths, message=str(error))

    return SampleObservation(sampleId, inputs, "ok", output, strengths)


def _SummarizeCoverage(model: _Model, samples: tuple[SampleObservation, ...]) -> tuple[RuleCoverage, ...]:
    """Count only observations with known firing strengths in coverage."""

    vectors = tuple(sample.firingStrengths for sample in samples if sample.firingStrengths is not None)
    rules: tuple[MamdaniRule | SugenoRule, ...] = model.rules
    results = []

    for index, rule in enumerate(rules):
        strengths = tuple(cast(float, vector[index]) for vector in vectors)
        results.append(RuleCoverage(rule.name, len(vectors), sum(strength > 0 for strength in strengths), max(strengths, default=None)))

    return tuple(results)


def _MeasureInput(
    model: _Model, inputName: str, index: int, direction: _Direction,
    samples: tuple[tuple[tuple[Fraction, ...], SampleObservation], ...],
    absoluteTolerance: Fraction, relativeTolerance: Fraction,
) -> InputSensitivity:
    """Compare only neighboring unambiguous rows in each exact fixed-input slice."""

    slices: dict[tuple[Fraction, ...], list[tuple[Fraction, SampleObservation]]] = {}

    for coordinates, sample in samples:
        fixedKey = coordinates[:index] + coordinates[index + 1:]
        slices.setdefault(fixedKey, []).append((coordinates[index], sample))

    eligible = violations = repeated = insufficient = 0
    maxAbsolute = largestWrongWay = Fraction(0)
    comparable: set[_SampleId] = set()
    witness: MonotonicityWitness | None = None
    sign = {"nondecreasing": -1, "nonincreasing": 1, "unchecked": 0}[direction]
    activation = model.activation if isinstance(model, MamdaniModel) else None
    aggregation = model.aggregation if isinstance(model, MamdaniModel) else None

    for fixedKey in sorted(slices):
        ordered = sorted(slices[fixedKey], key=lambda item: item[0])
        neighbors: list[SampleObservation | None] = []
        beforeSlice = eligible

        for _, group in groupby(ordered, key=lambda item: item[0]):
            rows = tuple(sample for _, sample in group)
            repeated += len(rows) > 1
            neighbors.append(rows[0] if len(rows) == 1 else None)

        for left, right in pairwise(neighbors):
            if left is None or right is None or left.output is None or right.output is None:
                continue

            eligible += 1
            comparable.update((left.sampleId, right.sampleId))
            leftValue, rightValue = _ExactRealRatio(left.output), _ExactRealRatio(right.output)
            change = rightValue - leftValue
            maxAbsolute = max(maxAbsolute, abs(change))
            wrongWay = sign * change
            largestWrongWay = max(largestWrongWay, wrongWay)
            tolerance = max(absoluteTolerance, relativeTolerance * max(abs(leftValue), abs(rightValue)))

            if wrongWay <= tolerance:
                continue

            violations += 1

            if witness is None or wrongWay > witness.wrongWayStep:
                witness = MonotonicityWitness(
                    left.sampleId, right.sampleId, left.inputs[index][1], right.inputs[index][1],
                    left.output, right.output, left.inputs[:index] + left.inputs[index + 1:],
                    wrongWay, tolerance, model.policy, activation, aggregation,
                )

        insufficient += eligible == beforeSlice

    status: Literal["unchecked", "insufficient", "no-violations", "violations"]

    if direction == "unchecked":
        status = "unchecked"

    elif not eligible:
        status = "insufficient"

    else:
        status = "violations" if violations else "no-violations"

    return InputSensitivity(
        inputName, direction, status, eligible, violations, maxAbsolute if eligible else None,
        largestWrongWay if eligible and sign else None, repeated, len(samples) - len(comparable), insufficient, witness,
    )


def AuditRules(
    model: MamdaniModel | SugenoModel,
    *,
    grid: Mapping[str, tuple[MembershipScalar, ...]] | None = None,
    dataset: tuple[tuple[_SampleId, Mapping[str, MembershipScalar]], ...] | None = None,
    fixedInputs: Mapping[str, MembershipScalar] | None = None,
    directions: Mapping[str, _Direction] | None = None,
    integrationDomain: IntegrationDomain | None = None,
    centroidPolicy: CentroidPolicy | None = None,
    defuzzificationMethod: _GeometricMethod | None = None,
    absoluteTolerance: MembershipScalar = 0,
    relativeTolerance: MembershipScalar = 0,
    maxEvaluations: int = _MAX_EVALUATIONS,
) -> RuleAudit:
    r"""Sample rule firing and scalar response without altering the model.

    Exactly one sample source is required. In each input's sorted slices, all
    other coordinates must match exactly. A repeated coordinate or a failed
    scalar output blocks comparisons with both neighbors. For adjacent
    outputs $a$ and $b$, a wrong-way change violates the direction only when it
    strictly exceeds $\max(t_\mathrm{abs}, t_\mathrm{rel}\max(|a|, |b|))$.
    Differences and thresholds use exact ratios of the recorded values.

    Args:
        model: Scalar Mamdani or Sugeno rule model.
        grid: Exact sample coordinates for each non-fixed input. Each axis is
            a non-empty tuple of distinct finite coordinates. Axis order is
            the model input order and the last axis varies fastest.
        dataset: Ordered tuple of source ID and input mapping pairs. Each row
            provides the non-fixed coordinates; IDs are unique strings or
            integers. Equal coordinates may occur in multiple rows.
        fixedInputs: Coordinates shared by all observations. Source rows or
            axes supply every other input exactly once.
        directions: Expected direction by input name. Omitted inputs default
            to `"unchecked"`.
        integrationDomain: Required Mamdani output window. Omit for Sugeno.
        centroidPolicy: Optional Mamdani centroid settings.
        defuzzificationMethod: Geometric Mamdani method. Omit for centroid;
            geometric methods exclude `centroidPolicy`.
        absoluteTolerance: Finite non-negative tolerance in output units.
        relativeTolerance: Finite non-negative fractional tolerance.
        maxEvaluations: Hard limit on grid combinations or dataset rows,
            from 1 through 10,000. It does not bound centroid quadrature.

    Returns:
        Audit settings, ordered sample outcomes and sampled coverage and
        sensitivity summaries. Grades are memberships rather than calibrated
        uncertainty. An observation without a scalar output provides no
        directional evidence, and a clean sample cannot establish a global
        property.

    Raises:
        InvalidParameterTypeError: Wrong argument or sample declaration type.
        InvalidParameterError: Inconsistent sample declaration, limit or output
            policy. Sampling retains scalar model domain and numerical failures
            as observations. Unexpected callback exceptions propagate.
    """

    if not isinstance(model, (MamdaniModel, SugenoModel)):
        raise InvalidParameterTypeError("model must be a MamdaniModel or SugenoModel")

    if type(maxEvaluations) is not int:
        raise InvalidParameterTypeError("maxEvaluations must be an integer")

    if not 1 <= maxEvaluations <= _MAX_EVALUATIONS:
        raise InvalidParameterError(f"maxEvaluations must be between 1 and {_MAX_EVALUATIONS}")

    if (grid is None) == (dataset is None):
        raise InvalidParameterError("provide exactly one of grid or dataset")

    outputMethod, centroid = _OutputPolicy(model, integrationDomain, centroidPolicy, defuzzificationMethod)
    absolute = _ExactRealRatio(_Coordinate(absoluteTolerance, "absoluteTolerance"))
    relative = _ExactRealRatio(_Coordinate(relativeTolerance, "relativeTolerance"))

    if min(absolute, relative) < 0:
        raise InvalidParameterError("audit tolerances must be non-negative")

    names = tuple(variable.name for variable in model.inputs)
    fixedValues = {} if fixedInputs is None else fixedInputs
    expectedDirections = {} if directions is None else directions

    if not isinstance(fixedValues, Mapping) or not isinstance(expectedDirections, Mapping):
        raise InvalidParameterTypeError("fixedInputs and directions must be mappings")

    if not (fixedValues.keys() | expectedDirections.keys()) <= set(names):
        raise InvalidParameterError("fixedInputs and directions must refer to declared inputs")

    if any(direction not in ("nondecreasing", "nonincreasing", "unchecked") for direction in expectedDirections.values()):
        raise InvalidParameterError("directions must be nondecreasing, nonincreasing or unchecked")

    fixed = _OrderInputs(tuple(name for name in names if name in fixedValues), fixedValues)
    varying = tuple(name for name in names if name not in fixedValues)

    if grid is not None:
        axes, rows = _GridRows(varying, grid, maxEvaluations)

    else:
        axes = None
        rows = _DatasetRows(varying, cast(tuple[tuple[_SampleId, Mapping[str, MembershipScalar]], ...], dataset), maxEvaluations)

    observations = tuple(
        _EvaluateSample(
            model, sampleId, _OrderInputs(names, dict((*fixed, *inputs))),
            integrationDomain, centroid, defuzzificationMethod,
        )
        for sampleId, inputs in rows
    )
    indexed = tuple((tuple(_ExactRealRatio(value) for _, value in sample.inputs), sample) for sample in observations)
    summaries = tuple(
        _MeasureInput(model, name, index, expectedDirections.get(name, "unchecked"), indexed, absolute, relative)
        for index, name in enumerate(names)
    )

    return RuleAudit(
        "grid" if grid is not None else "dataset", names, axes, fixed, maxEvaluations, absolute, relative, model.policy,
        model.activation if isinstance(model, MamdaniModel) else None,
        model.aggregation if isinstance(model, MamdaniModel) else None,
        outputMethod, integrationDomain, centroid, observations, _SummarizeCoverage(model, observations), summaries,
    )
