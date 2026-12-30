# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Find pairs of nearby scalar results with different rule evidence.

Search a finite rule audit in source order. Each comparison concerns only
its two observations. Similarity need not be transitive.
"""

from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, islice

from .exceptions import InvalidParameterError, InvalidParameterTypeError, NumericalError
from .inference import MamdaniModel, SugenoModel, _RequireName
from .membership import MembershipScalar
from .numeric import _ExactRealRatio, _RequireFiniteReal, _RequireGrade
from .rule_audits import _MAX_EVALUATIONS, RuleAudit, SampleObservation
from .rule_evidence import (
    CompareRuleEvidence,
    ObserveRuleEvidence,
    RuleEvidenceComparison,
    RuleObservation,
    _MamdaniSettings,
    _Opposition,
    _OppositionPairs,
    _Tolerance,
)

__all__ = ["FindSimilarOutputs", "SimilarOutputReport"]


@dataclass(frozen=True, slots=True)
class SimilarOutputReport:
    """Bounded pair search with separate scan and retention limits.

    Attributes:
        modelId: Caller-supplied model revision used for trace collection.
        audit: Original report including all rows and both tolerances.
        unavailable: Rows without a scalar result, in source order.
        eligiblePairs: Number of unordered pairs of successful observations.
        maxComparisons: Applied limit on scalar pair comparisons.
        comparedPairs: Number of pairs checked for scalar proximity.
        similarPairs: Checked pairs within tolerance, including equal evidence.
        replayCount: Calls to collect evidence for similar outputs.
        matchCount: Similar pairs with different evidence among checked pairs.
        maxMatches: Applied limit on retained comparisons.
        matches: First matching comparisons, in pair enumeration order.
        scanTruncated: Some eligible pairs remain unchecked.
        matchesTruncated: Some known matches could not be retained.
    """

    modelId: str
    audit: RuleAudit
    unavailable: tuple[SampleObservation, ...]
    eligiblePairs: int
    maxComparisons: int
    comparedPairs: int
    similarPairs: int
    replayCount: int
    matchCount: int
    maxMatches: int
    matches: tuple[RuleEvidenceComparison, ...]
    scanTruncated: bool
    matchesTruncated: bool


def _CheckLimit(value: int, name: str, maximum: int) -> None:
    """Reject non-integer and out-of-range budgets before collecting evidence."""

    if type(value) is not int:
        raise InvalidParameterTypeError(f"{name} must be an integer")

    if not 1 <= value <= maximum:
        raise InvalidParameterError(f"{name} must be between 1 and {maximum}")


def _AvailableRows(
    model: MamdaniModel | SugenoModel, audit: RuleAudit, sampleCount: int,
) -> list[tuple[SampleObservation, Fraction]]:
    """Check audit settings and index exactly the rows with recorded outputs."""

    if not isinstance(model, (MamdaniModel, SugenoModel)) or not isinstance(audit, RuleAudit):
        raise InvalidParameterTypeError("a scalar model and its RuleAudit are required")

    if audit.inputNames != tuple(variable.name for variable in model.inputs) or audit.policy != model.policy:
        raise InvalidParameterError("audit inputs or inference policy differ from the model")

    if tuple(item.ruleId for item in audit.ruleCoverage) != tuple(rule.name for rule in model.rules):
        raise InvalidParameterError("audit rule IDs or order differ from the model")

    if isinstance(model, MamdaniModel):
        if audit.outputMethod != "centroid" or audit.activation != model.activation or audit.aggregation != model.aggregation:
            raise InvalidParameterError("Mamdani requires a centroid audit with matching operators")

        _MamdaniSettings(model, audit.integrationDomain, audit.centroidPolicy, sampleCount)

    elif audit.outputMethod != "normalized-weighted-average" or audit.integrationDomain is not None or audit.centroidPolicy is not None:
        raise InvalidParameterError("Sugeno requires a normalized weighted average audit")

    _CheckLimit(len(audit.samples), "audit size", _MAX_EVALUATIONS)
    seen: set[str | int] = set()
    rows = []

    for row in audit.samples:
        if isinstance(row.sampleId, str):
            _RequireName(row.sampleId, "sampleId")

        elif type(row.sampleId) is not int:
            raise InvalidParameterTypeError("sampleId must be a string or integer")

        if row.sampleId in seen or (row.status == "ok") != (row.output is not None):
            raise InvalidParameterError("audit requires unique IDs and outputs exactly for successful rows")

        seen.add(row.sampleId)

        if row.output is not None:
            rows.append((row, _ExactRealRatio(_RequireFiniteReal(row.output, "output"))))

    return rows


def FindSimilarOutputs(
    model: MamdaniModel | SugenoModel,
    audit: RuleAudit,
    *,
    modelId: str,
    maxComparisons: int = 1000,
    maxMatches: int = 100,
    sampleCount: int = 129,
    weakSupportThreshold: MembershipScalar | None = None,
    opposingConsequents: tuple[_Opposition, ...] | None = None,
) -> SimilarOutputReport:
    r"""Find similar outputs that mask different rule or aggregate evidence.

    For successful rows in source order, visit pairs $(i,j)$ with $i<j$ in
    lexicographic order. Compare exact ratios of recorded outputs using the
    audit tolerances $|a-b|\leq\max(t_\mathrm{abs}, t_\mathrm{rel}\max(|a|,|b|))$.
    Only similar pairs require replay. Check each replay against the original
    scalar output and weighted rule firing strengths. The audit cannot identify the original
    model instance, so the caller must supply it and use pure callbacks.

    Args:
        model: Original Sugeno or Mamdani model used for the audit.
        audit: Grid or dataset report from `AuditRules`. Mamdani requires
            centroid output. String sample IDs must contain non-whitespace.
        modelId: Nonblank stable model revision for the collected observations.
        maxComparisons: Visit at most this many eligible pairs, from 1 to 10,000.
        maxMatches: Retain this many matches at most, from 1 to 100.
        sampleCount: Mamdani points per trace, from 2 to 1025 with at most
            100,000 rule samples. Ignored for Sugeno.
        weakSupportThreshold: Optional grade threshold for maximum firing.
        opposingConsequents: Optional pairs of distinct known consequent IDs.

    Returns:
        First matches with original IDs, distances and aligned evidence.
        Each visited similar pair costs at most two trace collections.
        Sampling and integration costs depend on the model and its settings.

    Raises:
        InvalidParameterTypeError: Wrong model, report, budget or option type.
        InvalidParameterError: Incompatible audit, ID, budget or trace settings.
        NumericalError: Replay failed to reproduce the output or firings.
            Callback exceptions during trace collection propagate.
    """

    _RequireName(modelId, "modelId")
    _CheckLimit(maxComparisons, "maxComparisons", 10000)
    _CheckLimit(maxMatches, "maxMatches", 100)
    rows = _AvailableRows(model, audit, sampleCount)
    absolute = _Tolerance(audit.absoluteTolerance, "absoluteTolerance")
    relative = _Tolerance(audit.relativeTolerance, "relativeTolerance")
    _OppositionPairs(model, opposingConsequents)

    if weakSupportThreshold is not None:
        _RequireGrade(weakSupportThreshold, "weakSupportThreshold")

    def Replay(row: SampleObservation) -> RuleObservation:
        """Reproduce the audited scalar and firing vector before comparing traces."""

        trace = ObserveRuleEvidence(
            model, dict(row.inputs), modelId=modelId, sampleId=row.sampleId,
            integrationDomain=audit.integrationDomain, centroidPolicy=audit.centroidPolicy, sampleCount=sampleCount,
        )

        if trace.output != row.output or trace.rules is None or tuple(item.firingStrength for item in trace.rules) != row.firingStrengths:
            raise NumericalError(f"replay differs from audit at sample {row.sampleId!r}")

        return trace

    eligible = len(rows) * (len(rows) - 1) // 2
    similar = replays = found = 0
    matches: list[RuleEvidenceComparison] = []
    left = None

    for (first, a), (second, b) in islice(combinations(rows, 2), maxComparisons):
        if abs(a - b) > max(absolute, relative * max(abs(a), abs(b))):
            continue

        similar += 1

        # A run of pairs shares the same left row. Keep only this extra trace.
        if left is None or left.sampleId != first.sampleId:
            left = Replay(first)
            replays += 1

        comparison = CompareRuleEvidence(
            left, Replay(second), absoluteTolerance=absolute, relativeTolerance=relative,
            weakSupportThreshold=weakSupportThreshold, opposingConsequents=opposingConsequents,
        )
        replays += 1

        if comparison.masksDifferentEvidence:
            found += 1

            if len(matches) < maxMatches:
                matches.append(comparison)

    return SimilarOutputReport(
        modelId, audit, tuple(row for row in audit.samples if row.output is None),
        eligible, maxComparisons, min(eligible, maxComparisons), similar, replays,
        found, maxMatches, tuple(matches), eligible > maxComparisons, found > maxMatches,
    )
