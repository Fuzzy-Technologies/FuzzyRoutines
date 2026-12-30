# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Observed weight coverage and explicit weighted means for named factors.

The caller supplies applicability and provenance. All totals and ratios use
fractions of the supplied real values, including the exact binary value of a
float. This module has no model, persistence or application dependencies.
"""

from dataclasses import dataclass
from fractions import Fraction
from numbers import Rational
from typing import Literal

from .exceptions import InvalidParameterError, InvalidParameterTypeError
from .membership import MembershipScalar
from .numeric import _ExactRealRatio, _RequireFiniteReal, _RequireGrade

__all__ = ["FactorContribution", "FactorEvidence", "FactorSummary", "SummarizeFactors"]

type _State = Literal["observed", "assumed", "overridden", "missing"]
type _Policy = Literal["observed", "supplied", "abstain"]
type _RowReason = Literal["included", "inapplicable", "zero-weight", "missing", "unobserved", "abstained"]
type _Reason = Literal["ok", "no-applicable-weight", "no-usable-evidence", "incomplete"]


def _Weight(value: MembershipScalar) -> Fraction:
    """Preserve integers and rationals beyond the finite float range."""

    if isinstance(value, Rational) and not isinstance(value, bool):
        weight = _ExactRealRatio(value)

    else:
        weight = _ExactRealRatio(_RequireFiniteReal(value, "weight"))

    if weight < 0:
        raise InvalidParameterError("weight must be nonnegative")

    return weight


@dataclass(frozen=True, slots=True, init=False)
class FactorEvidence:
    """An identified grade, its provenance and its original weight.

    Attributes:
        factorId: Stable integer or nonblank string, with no ID conversion.
        grade: Exact grade or `None` for a missing reading.
        weight: Original nonnegative mass, even for an excluded factor.
        state: Source of the grade, independent of applicability.
        applicable: Whether the factor belongs in the coverage denominator.
    """

    factorId: str | int
    grade: Fraction | None
    weight: Fraction
    state: _State
    applicable: bool

    def __init__(
        self, factorId: str | int, grade: MembershipScalar | None, weight: MembershipScalar,
        state: _State, applicable: bool = True,
    ) -> None:
        """Validate one factor and snapshot its numeric inputs.

        Args:
            factorId: Exact case-sensitive identifier. Booleans are invalid.
            grade: Finite grade in $[0, 1]$ or `None` exactly when missing.
            weight: Finite nonnegative weight in common units across factors.
            state: `observed`, `assumed` (including imputation), `overridden`
                or `missing`. Only observations count towards coverage.
            applicable: Explicit inclusion flag. Excluded readings still
                require valid grades and weights.

        Raises:
            InvalidParameterTypeError: An ID, scalar or flag has the wrong type.
            InvalidParameterError: A value is invalid or grade and state disagree.
        """

        if type(factorId) not in (str, int):
            raise InvalidParameterTypeError("factorId must be a string or integer")

        if isinstance(factorId, str) and not factorId.strip():
            raise InvalidParameterError("factorId must not be blank")

        if type(applicable) is not bool:
            raise InvalidParameterTypeError("applicable must be a boolean")

        if type(state) is not str or state not in ("observed", "assumed", "overridden", "missing"):
            raise InvalidParameterError("unknown evidence state")

        if (grade is None) != (state == "missing"):
            raise InvalidParameterError("grade must be None exactly when state is missing")

        try:
            exactGrade = None if grade is None else _ExactRealRatio(_RequireGrade(grade, "grade"))
            exactWeight = _Weight(weight)

        except OverflowError as error:
            raise InvalidParameterError("grade or weight exceeds the supported scalar range") from error

        object.__setattr__(self, "factorId", factorId)
        object.__setattr__(self, "grade", exactGrade)
        object.__setattr__(self, "weight", exactWeight)
        object.__setattr__(self, "state", state)
        object.__setattr__(self, "applicable", applicable)


@dataclass(frozen=True, slots=True)
class FactorContribution:
    """One input and its effect on the selected mean in declaration order.

    Attributes:
        factor: Original validated evidence, including excluded readings.
        reason: `included`, `inapplicable`, `zero-weight`, `missing`,
            `unobserved` or `abstained`, in the context of the selected policy.
        weightedGrade: Weight times grade for included factors, otherwise `None`.
        contribution: Weighted grade divided by used weight, otherwise `None`.
    """

    factor: FactorEvidence
    reason: _RowReason
    weightedGrade: Fraction | None
    contribution: Fraction | None


@dataclass(frozen=True, slots=True)
class FactorSummary:
    """Immutable coverage and calculation trace from `SummarizeFactors`.

    Attributes:
        policy: Requested selection rule.
        contributions: One row per input, preserving all IDs and their order.
        applicableWeight: Sum of original applicable weights, including gaps.
        observedWeight: Applicable weight backed by observations.
        coverage: Observed divided by applicable weight, undefined at zero mass.
        usedWeight: Denominator of the selected mean, zero when withheld.
        numerator: Sum of included weighted grades, zero for an empty selection.
        value: Exact weighted mean, or `None` without a usable selection.
        reason: `ok`, `no-applicable-weight`, `no-usable-evidence` or `incomplete`.
    """

    policy: _Policy
    contributions: tuple[FactorContribution, ...]
    applicableWeight: Fraction
    observedWeight: Fraction
    coverage: Fraction | None
    usedWeight: Fraction
    numerator: Fraction
    value: Fraction | None
    reason: _Reason


def _Selection(factor: FactorEvidence, policy: _Policy, abstain: bool) -> _RowReason:
    """Explain exclusions before evaluating any selected product."""

    if not factor.applicable:
        return "inapplicable"

    if not factor.weight:
        return "zero-weight"

    if factor.state == "missing":
        return "missing"

    if factor.state != "observed" and policy != "supplied":
        return "unobserved"

    return "abstained" if abstain else "included"


def SummarizeFactors(factors: tuple[FactorEvidence, ...], *, policy: _Policy) -> FactorSummary:
    """Measure observed coverage and calculate the explicitly requested mean.

    Args:
        factors: Nonempty ordered tuple with unique IDs and comparable weights.
        policy: `observed` uses observations only. `supplied` additionally
            uses assumptions and overrides. `abstain` requires full observed
            weight coverage. Zero-weight factors never change the mean.

    Returns:
        Exact coverage and ordered contributions. Zero applicable weight
        leaves coverage undefined. With positive applicable weight, a lack of
        usable evidence leaves the mean undefined even when coverage is zero.

    Raises:
        InvalidParameterTypeError: The collection or a factor has the wrong type.
        InvalidParameterError: The tuple is empty, IDs repeat or policy is unknown.
    """

    if not isinstance(factors, tuple) or not all(isinstance(item, FactorEvidence) for item in factors):
        raise InvalidParameterTypeError("factors must be a tuple of FactorEvidence")

    if not factors or len({item.factorId for item in factors}) != len(factors):
        raise InvalidParameterError("factors must be nonempty with unique IDs")

    if type(policy) is not str or policy not in ("observed", "supplied", "abstain"):
        raise InvalidParameterError("unknown factor policy")

    applicable = sum((item.weight for item in factors if item.applicable), Fraction())
    observed = sum((item.weight for item in factors if item.applicable and item.state == "observed"), Fraction())
    coverage = observed / applicable if applicable else None
    abstain = policy == "abstain" and observed < applicable
    rows = tuple((item, _Selection(item, policy, abstain)) for item in factors)
    used = sum((item.weight for item, reason in rows if reason == "included"), Fraction())
    numerator = Fraction()
    contributions = []

    for item, reason in rows:
        weighted = None
        contribution = None

        if reason == "included" and item.grade is not None:
            weighted = item.weight * item.grade
            contribution = weighted / used
            numerator += weighted

        contributions.append(FactorContribution(item, reason, weighted, contribution))

    status: _Reason = "ok"

    if not applicable:
        status = "no-applicable-weight"

    elif abstain:
        status = "incomplete"

    elif not used:
        status = "no-usable-evidence"

    return FactorSummary(
        policy, tuple(contributions), applicable, observed, coverage, used, numerator,
        numerator / used if used else None, status,
    )
