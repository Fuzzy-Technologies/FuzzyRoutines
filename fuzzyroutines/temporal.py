# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Scalar relative quantification over an ordered window of membership grades.

Prevalence uses the weighted share of membership on observed eligible support.
The caller supplies the observation order, eligibility, and any durations.
Sample IDs serve as provenance labels.
"""

from bisect import bisect_right as BisectRight
from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from numbers import Rational, Real
from typing import Literal

from .exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from .membership import MembershipScalar
from .numeric import _ExactRealRatio

__all__ = ["EvaluateRelativeQuantifier", "GradeObservation", "RelativeQuantifier", "TemporalQuantifierResult"]

type _Interpolation = Literal["linear", "step"]
type _InputKnot = tuple[MembershipScalar, MembershipScalar]
type _Reason = Literal["empty-window", "no-eligible-observations"]


def _Ratio(value: object, label: str) -> Fraction:
    """Keep exact ratios and reject a lossy fallback through binary64."""

    if isinstance(value, bool) or not isinstance(value, Real):
        raise InvalidParameterTypeError(f"{label} must be a non-boolean real number")

    try:
        ratio = _ExactRealRatio(value)

    except (OverflowError, ValueError, ZeroDivisionError) as error:
        raise InvalidParameterError(f"{label} must be a finite real number") from error

    # Even a one-bit loss in the float fallback can move a grade into the
    # domain or take a step at the wrong point.
    usesFloatFallback = not isinstance(value, Rational) and not callable(getattr(value, "as_integer_ratio", None))

    if usesFloatFallback and value != float(ratio):
        raise InvalidParameterError(f"{label} cannot be represented exactly as a ratio")

    return ratio


def _UnitRatio(value: object, label: str) -> Fraction:
    """Validate the closed unit interval using an exact comparison."""

    ratio = _Ratio(value, label)

    if not 0 <= ratio <= 1:
        raise InvalidDomainError(f"{label} must lie in the closed interval [0, 1]")

    return ratio


def _CheckSequence(value: object, label: str) -> None:
    """Require explicitly ordered items at public collection boundaries."""

    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise InvalidParameterTypeError(f"{label} must be an ordered sequence")


@dataclass(frozen=True, slots=True, init=False)
class RelativeQuantifier:
    """An explicit, normalized, nondecreasing function on the unit interval.

    Attributes:
        knots: Closed-interval `(share, satisfaction)` pairs stored as exact
            ratios. The first is `(0, 0)` and the last is `(1, 1)`. Shares
            strictly increase and satisfaction never decreases.
        interpolation: Linear between knots by default. `"step"` holds each
            knot's satisfaction until the next knot and jumps at that knot.
    """

    knots: tuple[tuple[Fraction, Fraction], ...]
    interpolation: _Interpolation
    _positions: tuple[Fraction, ...] = field(repr=False, compare=False)

    def __init__(self, knots: Sequence[_InputKnot], *, interpolation: _Interpolation = "linear") -> None:
        """Snapshot a caller-visible curve and enforce its normalization.

        Args:
            knots: Ordered two-element tuples of non-boolean real coordinates,
                including both endpoints.
            interpolation: Interior rule. A step takes the new value at the knot.

        Raises:
            InvalidParameterTypeError: A knot lacks a pair of real scalars.
            InvalidParameterError: A value is nonfinite, its exact ratio is unavailable,
                or the interpolation mode is unknown.
            InvalidDomainError: Knot values, endpoints or order are invalid.
        """

        _CheckSequence(knots, "knots")

        if type(interpolation) is not str or interpolation not in ("linear", "step"):
            raise InvalidParameterError("interpolation must be 'linear' or 'step'")

        pairs: list[tuple[Fraction, Fraction]] = []

        for index, knot in enumerate(knots):
            if not isinstance(knot, tuple) or len(knot) != 2:
                raise InvalidParameterTypeError(f"knots[{index}] must be a (share, satisfaction) tuple")

            share = _UnitRatio(knot[0], f"knots[{index}] share")
            satisfaction = _UnitRatio(knot[1], f"knots[{index}] satisfaction")

            if pairs and (share <= pairs[-1][0] or satisfaction < pairs[-1][1]):
                raise InvalidDomainError("quantifier shares must strictly increase and satisfaction must not decrease")

            pairs.append((share, satisfaction))

        if len(pairs) < 2 or pairs[0] != (Fraction(0), Fraction(0)) or pairs[-1] != (Fraction(1), Fraction(1)):
            raise InvalidDomainError("quantifier knots must start at (0, 0) and end at (1, 1)")

        object.__setattr__(self, "knots", tuple(pairs))
        object.__setattr__(self, "interpolation", interpolation)
        object.__setattr__(self, "_positions", tuple(share for share, _ in pairs))

    def __call__(self, share: MembershipScalar, /) -> Fraction:
        """Evaluate the curve at a finite non-boolean share in $[0, 1]$.

        Args:
            share: Weighted mean grade over eligible observations with known grades.

        Returns:
            Satisfaction as an exact ratio of the supplied scalar values.

        Raises:
            InvalidParameterTypeError: The share is not a non-boolean real.
            InvalidParameterError: The share is nonfinite or its exact ratio is unavailable.
            InvalidDomainError: The share is outside $[0, 1]$.
        """

        coordinate = _UnitRatio(share, "share")
        index = BisectRight(self._positions, coordinate) - 1
        left, low = self.knots[index]

        if coordinate == left or self.interpolation == "step":
            return low

        right, high = self.knots[index + 1]

        return low + (coordinate - left) * (high - low) / (right - left)


@dataclass(frozen=True, slots=True, init=False)
class GradeObservation:
    """One named or numbered observation in the supplied window.

    Attributes:
        sampleId: Caller ID. Input positions distinguish repeated IDs.
        grade: Exact stored grade in $[0, 1]$, or `None` when missing.
        eligible: Caller mask. A masked observation stays visible and
            contributes to total coverage support only.
    """

    sampleId: str | int
    grade: Fraction | None
    eligible: bool

    def __init__(self, sampleId: str | int, grade: MembershipScalar | None, eligible: bool = True) -> None:
        """Preserve identity, validate any supplied grade, and store the mask.

        Args:
            sampleId: Source ID as a string or non-boolean integer.
            grade: Known grade in $[0, 1]$, or `None` for a missing reading.
            eligible: Boolean mask. A masked grade is still validated.

        Raises:
            InvalidParameterTypeError: A field has an invalid type.
            InvalidParameterError: The grade is nonfinite or its exact ratio is unavailable.
            InvalidDomainError: The grade is outside $[0, 1]$.
        """

        if isinstance(sampleId, bool) or not isinstance(sampleId, (str, int)):
            raise InvalidParameterTypeError("sampleId must be a string or a non-boolean integer")

        if not isinstance(eligible, bool):
            raise InvalidParameterTypeError("eligible must be a boolean")

        object.__setattr__(self, "sampleId", sampleId)
        object.__setattr__(self, "grade", _UnitRatio(grade, "grade") if grade is not None else None)
        object.__setattr__(self, "eligible", eligible)


@dataclass(frozen=True, slots=True)
class TemporalQuantifierResult:
    """An observed-support relative quantification and its coverage evidence.

    Attributes:
        quantifier: Exact curve used to evaluate the share.
        observations: Source records in their original order, including exclusions.
        durationWeights: Positive duration weights in observation order, in
            caller units. `None` means each observation has unit weight.
        numerator: Weighted membership on known, eligible observations.
        denominator: Total weight of known, eligible observations.
        totalWeight: Weight of all rows in the window, including exclusions.
        eligibleCount: Number of observed, eligible rows, including known zeros.
        missingCount: Eligible rows without a grade. Masked rows are counted separately.
        maskedCount: Rows the caller declared ineligible, regardless of grade.
        share: Numerator divided by denominator, or `None` on empty support.
        satisfaction: Quantifier evaluated on the share, or `None` on empty support.
        reason: Distinguishes an empty window from a nonempty window without
            eligible grades. `None` means the observed share was evaluated.
    """

    quantifier: RelativeQuantifier
    observations: tuple[GradeObservation, ...]
    durationWeights: tuple[Fraction, ...] | None
    numerator: Fraction
    denominator: Fraction
    totalWeight: Fraction
    eligibleCount: int
    missingCount: int
    maskedCount: int
    share: Fraction | None
    satisfaction: Fraction | None
    reason: _Reason | None

    @property
    def sampleCoverage(self) -> Fraction | None:
        """Return the fraction of samples that are eligible and have a known grade, or `None` for an empty window."""

        return Fraction(self.eligibleCount, len(self.observations)) if self.observations else None

    @property
    def durationCoverage(self) -> Fraction | None:
        """Return the time fraction with known grades on eligible rows, or `None` without durations or rows."""

        return self.eligibleFraction if self.durationWeights is not None else None

    @property
    def eligibleFraction(self) -> Fraction | None:
        """Return the weight fraction of eligible rows with known grades, or `None` for an empty window."""

        return self.denominator / self.totalWeight if self.totalWeight else None


def EvaluateRelativeQuantifier(
    observations: Sequence[GradeObservation],
    quantifier: RelativeQuantifier,
    *,
    durationWeights: Sequence[MembershipScalar] | None = None,
) -> TemporalQuantifierResult:
    r"""Quantify weighted prevalence over the observations in the supplied window.

    The share is $\sum_{i\in E} w_i g_i / \sum_{i\in E} w_i$, where $E$
    contains observations with a true mask and a known grade. The share
    describes prevalence on that support, and satisfaction measures how it
    conforms to the supplied quantifier.

    Args:
        observations: One ordered window; timestamps, gaps and inclusion at
            each time boundary belong to the caller.
        quantifier: Normalized relative curve to apply to the observed share.
        durationWeights: Optional positive finite duration per row, including
            masked and missing rows. All weights have the same caller units.
            Omit to use equal sample weights, or slice alongside a prefix.

    Returns:
        Exact evidence and satisfaction, with an explicit reason on empty support.

    Raises:
        InvalidParameterTypeError: A supplied quantifier, observation or weight has the wrong type.
        InvalidParameterError: Weights are misaligned, nonpositive, nonfinite,
            or unavailable as exact ratios.
    """

    if not isinstance(quantifier, RelativeQuantifier):
        raise InvalidParameterTypeError("quantifier must be a RelativeQuantifier")

    _CheckSequence(observations, "observations")
    records = tuple(observations)
    durations = None

    if durationWeights is not None:
        _CheckSequence(durationWeights, "durationWeights")
        durations = tuple(_Ratio(weight, f"durationWeights[{index}]") for index, weight in enumerate(durationWeights))

        if len(durations) != len(records) or any(weight <= 0 for weight in durations):
            raise InvalidParameterError("durationWeights must contain one positive duration per observation")

    numerator = denominator = Fraction(0)
    eligibleCount = missingCount = maskedCount = 0

    for index, observation in enumerate(records):
        if not isinstance(observation, GradeObservation):
            raise InvalidParameterTypeError(f"observations[{index}] must be a GradeObservation")

        if not observation.eligible:
            maskedCount += 1
            continue

        if observation.grade is None:
            missingCount += 1
            continue

        weight = durations[index] if durations is not None else Fraction(1)
        numerator += weight * observation.grade
        denominator += weight
        eligibleCount += 1

    totalWeight = sum(durations, Fraction(0)) if durations is not None else Fraction(len(records))
    share = numerator / denominator if denominator else None
    reason: _Reason | None = None

    if share is None:
        reason = "no-eligible-observations" if records else "empty-window"

    return TemporalQuantifierResult(
        quantifier=quantifier,
        observations=records,
        durationWeights=durations,
        numerator=numerator,
        denominator=denominator,
        totalWeight=totalWeight,
        eligibleCount=eligibleCount,
        missingCount=missingCount,
        maskedCount=maskedCount,
        share=share,
        satisfaction=quantifier(share) if share is not None else None,
        reason=reason,
    )
