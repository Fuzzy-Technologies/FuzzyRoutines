# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bounded target queries on finite scalar model inputs.

Only declared observations can supply witnesses. The audit evaluates the
requested prefix and the public scalar method verifies each retained hit.
No interpolation or continuous inverse is implied.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from .defuzzification import CentroidPolicy
from .domain import IntegrationDomain
from .exceptions import InvalidParameterError, InvalidParameterTypeError, NumericalError
from .inference import MamdaniModel, MamdaniResult, SugenoModel, SugenoResult
from .membership import MembershipScalar
from .numeric import _ExactRealRatio
from .rule_audits import (
    _MAX_EVALUATIONS,
    AuditRules,
    SampleObservation,
    _Coordinate,
    _DatasetRows,
    _GridRows,
    _OrderInputs,
)

__all__ = ["QueryTargets", "TargetMatch", "TargetQuery"]

type _Inputs = tuple[tuple[str, MembershipScalar], ...]
type _Dataset = tuple[tuple[str | int, Mapping[str, MembershipScalar]], ...]


@dataclass(frozen=True, slots=True)
class TargetMatch:
    """One retained observation independently replayed through scalar evaluation.

    Attributes:
        sampleId: Zero-based grid index or unchanged dataset ID.
        inputs: Complete coordinates in model order, including fixed values.
        output: Reproduced scalar value in model output units.
        residual: Distance to the original closed interval, before tolerance.
    """

    sampleId: str | int
    inputs: _Inputs
    output: MembershipScalar
    residual: Fraction


@dataclass(frozen=True, slots=True)
class TargetQuery:
    """Finite search extent, failures and verified witnesses in source order.

    Attributes:
        lower: Inclusive lower bound in output units.
        upper: Inclusive upper bound in output units.
        absoluteTolerance: Allowed distance outside the original interval.
        sampleKind: Declared source, `grid` or `dataset`.
        fixedInputs: Shared coordinates in model order.
        integrationDomain: Mamdani output window or `None` for Sugeno.
        centroidPolicy: Effective Mamdani quadrature settings or `None`.
        maxEvaluations: Hard limit on the complete declared sample count.
        scanLimit: Maximum rows to audit after validating the complete plan.
        maxMatches: Maximum additional scalar replays and retained witnesses.
        declaredCount: Number of grid combinations or dataset rows.
        evaluatedCount: Rows visited, including failures and excluding replays.
        exhausted: Whether the audit visited every declared row.
        coverage: Successful scalar outputs divided by declared count.
        matchCount: All hits in the visited prefix, before retention limits.
        matchesTruncated: Whether any such hits were omitted from the witnesses.
        matches: First retained hits. Each incurred exactly one scalar replay.
        residuals: ID and exact interval distance for each visited row, with
            `None` for a failed observation.
        failures: Audit failures with inputs, category and available diagnostics.
        absenceEstablished: True only for a complete failure-free scan with no
            hit. This statement applies exclusively to the declared finite set.
    """

    lower: Fraction
    upper: Fraction
    absoluteTolerance: Fraction
    sampleKind: Literal["grid", "dataset"]
    fixedInputs: _Inputs
    integrationDomain: IntegrationDomain | None
    centroidPolicy: CentroidPolicy | None
    maxEvaluations: int
    scanLimit: int
    maxMatches: int
    declaredCount: int
    evaluatedCount: int
    exhausted: bool
    coverage: Fraction
    matchCount: int
    matchesTruncated: bool
    matches: tuple[TargetMatch, ...]
    residuals: tuple[tuple[str | int, Fraction | None], ...]
    failures: tuple[SampleObservation, ...]
    absenceEstablished: bool


def _Limit(value: int, name: str, ceiling: int = _MAX_EVALUATIONS) -> int:
    """Validate a positive work or retention bound before expanding the source."""

    if type(value) is not int:
        raise InvalidParameterTypeError(f"{name} must be an integer")

    if not 1 <= value <= ceiling:
        raise InvalidParameterError(f"{name} must be between 1 and {ceiling}")

    return value


def _Verify(
    model: MamdaniModel | SugenoModel, sample: SampleObservation, residual: Fraction,
    domain: IntegrationDomain | None, centroid: CentroidPolicy | None,
) -> TargetMatch:
    """Reject changed outputs or firing evidence, even within target tolerance."""

    inputs = dict(sample.inputs)
    result: MamdaniResult | SugenoResult

    if isinstance(model, SugenoModel):
        result = model.Evaluate(inputs)

    else:
        result = model.Evaluate(inputs, domain, centroid)

    strengths = tuple(rule.firingStrength for rule in result.rules)

    if result.value is None or result.value != sample.output or strengths != sample.firingStrengths:
        raise NumericalError(f"scalar replay disagrees with audited sample {sample.sampleId!r}")

    return TargetMatch(sample.sampleId, sample.inputs, result.value, residual)


def QueryTargets(
    model: MamdaniModel | SugenoModel, lower: MembershipScalar, upper: MembershipScalar, *,
    grid: Mapping[str, tuple[MembershipScalar, ...]] | None = None,
    dataset: _Dataset | None = None,
    fixedInputs: Mapping[str, MembershipScalar] | None = None,
    integrationDomain: IntegrationDomain | None = None,
    centroidPolicy: CentroidPolicy | None = None,
    absoluteTolerance: MembershipScalar = 0,
    maxEvaluations: int = _MAX_EVALUATIONS,
    scanLimit: int | None = None,
    maxMatches: int = 100,
) -> TargetQuery:
    r"""Find observations in a closed target interval using a bounded scalar audit.

    A successful output $y$ has residual $\max(0, l-y, y-u)$ for target
    $[l,u]$. Compare exact ratios of recorded values to the absolute tolerance.
    This comparison does not account for quadrature error automatically.

    Args:
        model: Deterministic Sugeno weighted average or Mamdani centroid model.
        lower: Finite lower endpoint in output units.
        upper: Finite upper endpoint, at least `lower`. Equal endpoints select a point.
        grid: Nonempty tuple of distinct finite values per non-fixed input.
            The final axis in model order varies fastest. Supply exactly one source.
        dataset: Ordered tuple of unique integer or nonempty string IDs paired
            with non-fixed coordinates. Different IDs may share coordinates.
        fixedInputs: Shared coordinates, disjoint from the varying inputs.
        integrationDomain: Required output window for Mamdani, absent for Sugeno.
        centroidPolicy: Optional Mamdani integration settings.
        absoluteTolerance: Nonnegative finite margin in output units, inclusive.
        maxEvaluations: Hard declaration limit from 1 to 10,000 rows, checked
            before expansion. It bounds audit work separately from replays.
        scanLimit: Visit only this many initial rows, from 1 to `maxEvaluations`.
            Omit to visit the entire validated source.
        maxMatches: Retain and verify at most this many hits, from 1 to 10,000.

    Returns:
        A report of all visited IDs, residuals, failures and retained matches.
        At most `scanLimit + min(scanLimit, maxMatches)` model evaluations are
        required, excluding the internal cost of each centroid integration.

    Raises:
        InvalidParameterTypeError: Wrong model, source, scalar or limit type.
        InvalidParameterError: Invalid interval, tolerance, bound or sampling plan.
        NumericalError: Scalar replay changes the output or firing strengths.
            Unexpected callback errors and scalar replay exceptions propagate.
    """

    if not isinstance(model, (MamdaniModel, SugenoModel)):
        raise InvalidParameterTypeError("model must be a MamdaniModel or SugenoModel")

    if (grid is None) == (dataset is None):
        raise InvalidParameterError("provide exactly one of grid or dataset")

    _Limit(maxEvaluations, "maxEvaluations")
    _Limit(maxMatches, "maxMatches")
    limit = maxEvaluations if scanLimit is None else _Limit(scanLimit, "scanLimit", maxEvaluations)
    low = _ExactRealRatio(_Coordinate(lower, "lower"))
    high = _ExactRealRatio(_Coordinate(upper, "upper"))
    tolerance = _ExactRealRatio(_Coordinate(absoluteTolerance, "absoluteTolerance"))

    if low > high or tolerance < 0:
        raise InvalidParameterError("require lower <= upper and nonnegative absoluteTolerance")

    names = tuple(variable.name for variable in model.inputs)
    fixed = {} if fixedInputs is None else fixedInputs

    if not isinstance(fixed, Mapping):
        raise InvalidParameterTypeError("fixedInputs must be a mapping")

    bindings = _OrderInputs(tuple(name for name in names if name in fixed), fixed)
    varying = tuple(name for name in names if name not in fixed)

    # Validate the unvisited suffix too, including duplicate IDs. Converting
    # grid rows to dataset rows preserves dense indices across a partial scan.
    if dataset is not None:
        rows = _DatasetRows(varying, dataset, maxEvaluations)

    else:
        assert grid is not None
        _, rows = _GridRows(varying, grid, maxEvaluations)

    audit = AuditRules(
        model, dataset=tuple((key, dict(row)) for key, row in rows[:limit]),
        fixedInputs=dict(bindings), integrationDomain=integrationDomain,
        centroidPolicy=centroidPolicy, maxEvaluations=maxEvaluations,
    )
    matches = []
    failures = []
    residuals: list[tuple[str | int, Fraction | None]] = []
    hits = 0

    for sample in audit.samples:
        if sample.output is None:
            failures.append(sample)
            residuals.append((sample.sampleId, None))
            continue

        value = _ExactRealRatio(sample.output)
        residual = max(Fraction(), low - value, value - high)
        residuals.append((sample.sampleId, residual))

        if residual <= tolerance:
            hits += 1

            if hits <= maxMatches:
                matches.append(_Verify(model, sample, residual, audit.integrationDomain, audit.centroidPolicy))

    count = len(audit.samples)
    exhausted = count == len(rows)

    return TargetQuery(
        low, high, tolerance, "grid" if grid is not None else "dataset", bindings,
        audit.integrationDomain, audit.centroidPolicy, maxEvaluations, limit, maxMatches,
        len(rows), count, exhausted, Fraction(count - len(failures), len(rows)), hits,
        hits > len(matches), tuple(matches), tuple(residuals), tuple(failures),
        exhausted and not failures and hits == 0,
    )
