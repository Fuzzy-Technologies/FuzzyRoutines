# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Analytical, enumerated and failure-path controls for monotone grade ranges."""

from collections import UserString
from fractions import Fraction
from itertools import product
from sys import float_info as FloatInfo

import pytest

from fuzzyroutines import grade_bounds as GradeBoundsModule
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from fuzzyroutines.factor_evidence import FactorEvidence
from fuzzyroutines.grade_bounds import (
    EvaluateGradeBounds,
    GradeCombination,
    GradeInterval,
    GradeReference,
    WeightedGradeMean,
)

FACTORS = (
    FactorEvidence("a", Fraction(4, 5), 40, "observed"),
    FactorEvidence("b", None, 25, "missing"),
    FactorEvidence("c", Fraction(1, 2), 20, "observed"),
    FactorEvidence("d", Fraction(1, 5), 15, "observed"),
)
EXPRESSION = GradeCombination("max", WeightedGradeMean(), GradeCombination(
    "min", GradeReference("a"), GradeCombination("probabilistic-sum", GradeReference("b"), GradeReference("c")),
))


def test_Adr0035ControlPreservesObservedSupportAndCompleteBranches():
    """Recover the partial and complete means, branches and exact corner traces."""

    result = EvaluateGradeBounds(FACTORS, EXPRESSION, policy="bounds", dependence="independent", threshold=Fraction(7, 10))

    assert result.observedEvidence.observedWeight == 75
    assert result.observedEvidence.coverage == Fraction(3, 4)
    assert result.observedEvidence.value == Fraction(3, 5)
    assert result.bounds == GradeInterval(Fraction(1, 2), Fraction(4, 5))
    assert result.boundKind == "attainable" and result.thresholdStatus == "undecided"
    assert result.lowerWitness is not None and result.upperWitness is not None
    assert result.lowerWitness.assignments == (("a", Fraction(4, 5)), ("b", 0), ("c", Fraction(1, 2)), ("d", Fraction(1, 5)))
    assert result.upperWitness.assignments[1] == ("b", 1)
    lowMean, lowCritical = result.lowerWitness.trace.branches
    highMean, highCritical = result.upperWitness.trace.branches
    assert (lowMean.value, highMean.value) == (Fraction(9, 20), Fraction(7, 10))
    assert (lowCritical.value, highCritical.value) == (Fraction(1, 2), Fraction(4, 5))
    assert lowMean.denominator == highMean.denominator == 100
    assert highMean.contributions == (("a", Fraction(8, 25)), ("b", Fraction(1, 4)), ("c", Fraction(1, 10)), ("d", Fraction(3, 100)))
    assert result.lowerWitness.trace.value == result.bounds.lower
    assert result.upperWitness.trace.value == result.bounds.upper


def ReferenceBoxScores(values):
    """Compute each control with independent scalar arithmetic."""

    a, b, c = values
    probabilisticSum = 1 - (1 - b) * (1 - c)
    weighted = (2 * a + 3 * b + 5 * c) / 10
    conjunctive = a * probabilisticSum

    return weighted, min(weighted, conjunctive), max(weighted, conjunctive)


def test_EnumeratedControlsRecoverBothExtremaAndMonotoneOrdering():
    """Compare nested expressions with exhaustive interior, face and corner scores."""

    a, b, c = tuple(GradeReference(factorId) for factorId in ("a", "b", "c"))
    factors = tuple(FactorEvidence(ref.factorId, None, weight, "missing") for ref, weight in zip((a, b, c), (2, 3, 5), strict=True))
    interaction = GradeCombination("product", a, GradeCombination("probabilistic-sum", b, c))
    expressions = (
        WeightedGradeMean(), GradeCombination("min", WeightedGradeMean(), interaction),
        GradeCombination("max", WeightedGradeMean(), interaction),
    )
    levels = tuple(Fraction(index, 4) for index in range(5))

    for lows, highs in (((0, 0, 0), (4, 4, 4)), ((1, 0, 2), (3, 3, 4)), ((0, 2, 1), (2, 2, 3))):
        grid = tuple(levels[low:high + 1] for low, high in zip(lows, highs, strict=True))
        intervals = {ref.factorId: GradeInterval(axis[0], axis[-1]) for ref, axis in zip((a, b, c), grid, strict=True)}
        samples = tuple(product(*grid))
        independentScores = tuple(ReferenceBoxScores(sample) for sample in samples)

        for expression, scores in zip(expressions, zip(*independentScores, strict=True), strict=True):
            result = EvaluateGradeBounds(factors, expression, policy="bounds", dependence="independent", intervals=intervals)

            assert result.bounds == GradeInterval(min(scores), max(scores))
            assert result.lowerWitness is not None and result.upperWitness is not None
            assert tuple(grade for _, grade in result.lowerWitness.assignments) == samples[0]
            assert tuple(grade for _, grade in result.upperWitness.assignments) == samples[-1]

        for sample, scores in zip(samples, independentScores, strict=True):
            for other, otherScores in zip(samples, independentScores, strict=True):
                if all(low <= high for low, high in zip(sample, other, strict=True)):
                    assert all(low <= high for low, high in zip(scores, otherScores, strict=True))


def test_ConstrainedDomainAndNonmonotoneCounterexampleAreClearlySeparate():
    """Keep outer corners honest for dependent grades and reject arbitrary functions."""

    factors = (FactorEvidence("x", None, 1, "missing"), FactorEvidence("y", None, 1, "missing"))
    expression = GradeCombination("product", GradeReference("x"), GradeReference("y"))
    envelope = EvaluateGradeBounds(factors, expression, policy="bounds", dependence="constrained", threshold=Fraction(1, 2))
    grid = tuple(Fraction(index, 8) for index in range(9))
    feasible = tuple(value * (1 - value) for value in grid)
    counterexample = tuple(4 * value * (1 - value) for value in grid)

    assert envelope.boundKind == "outer" and envelope.bounds == GradeInterval(0, 1)
    assert envelope.thresholdStatus == "undecided" and max(feasible) == Fraction(1, 4)
    assert envelope.upperWitness is not None and sum(grade for _, grade in envelope.upperWitness.assignments) == 2
    assert (counterexample[0], counterexample[-1], max(counterexample)) == (0, 0, 1)

    with pytest.raises(InvalidParameterTypeError, match="supported grade expression"):
        EvaluateGradeBounds(factors, lambda value: 4 * value * (1 - value), policy="bounds", dependence="independent")


@pytest.mark.parametrize("threshold,status", [
    (Fraction(1, 5), "at-or-above"), (Fraction(1, 4), "at-or-above"),
    (Fraction(1, 2), "undecided"), (Fraction(3, 4), "undecided"), (Fraction(4, 5), "below"),
])
def test_ThresholdPredicateIncludesEquality(threshold, status):
    """Certify all or none for an inclusive threshold only when the interval permits."""

    factor = FactorEvidence("gap", None, 1, "missing")
    bound = EvaluateGradeBounds(
        (factor,), GradeReference("gap"), policy="bounds", dependence="independent",
        intervals={"gap": GradeInterval(Fraction(1, 4), Fraction(3, 4))}, threshold=threshold,
    )

    assert bound.threshold == threshold and bound.thresholdStatus == status


def test_UnobservedZeroWeightFactorStillAffectsAnExplicitInteraction():
    """Keep a zero-weight interaction unobserved, withhold when requested and preserve observed coverage."""

    factors = (FactorEvidence("zero", None, 0, "missing"), FactorEvidence("known", Fraction(1, 2), 4, "observed"))
    reference = GradeReference("zero")
    expression = GradeCombination("max", reference, WeightedGradeMean())
    intervals = {"zero": GradeInterval(1, 1)}
    available = EvaluateGradeBounds(factors, expression, policy="bounds", dependence="independent", intervals=intervals, threshold=1)
    withheld = EvaluateGradeBounds(factors, expression, policy="abstain", dependence="independent", intervals=intervals, threshold=1)
    mean = EvaluateGradeBounds(factors, WeightedGradeMean(), policy="abstain", dependence="independent")

    assert available.observedEvidence.coverage == withheld.observedEvidence.coverage == 1
    assert available.bounds == GradeInterval(1, 1) and available.thresholdStatus == "at-or-above"
    assert withheld.reason == "abstained" and withheld.thresholdStatus == "unavailable"
    assert withheld.bounds is withheld.lowerWitness is withheld.upperWitness is withheld.boundKind is None
    assert mean.bounds == GradeInterval(Fraction(1, 2), Fraction(1, 2))
    assert mean.lowerWitness is not None and mean.lowerWitness.trace.contributions[0] == ("zero", 0)


def test_OnlyObservedValuesAnchorAnIntervalByDefault():
    """Preserve assumptions and overrides without converting either to observations."""

    factors = (
        FactorEvidence(1, Fraction(1, 2), 1, "observed"), FactorEvidence("1", 1, 1, "assumed"),
        FactorEvidence("overridden", 0, 1, "overridden"), FactorEvidence("off", 1, 15, "observed", False),
    )
    free = EvaluateGradeBounds(factors, WeightedGradeMean(), policy="bounds", dependence="independent")
    restricted = EvaluateGradeBounds(
        factors, WeightedGradeMean(), policy="bounds", dependence="independent",
        intervals={"overridden": GradeInterval(0, Fraction(1, 4)), "1": GradeInterval(1, 1)},
    )

    assert free.bounds == GradeInterval(Fraction(1, 6), Fraction(5, 6))
    assert restricted.bounds == GradeInterval(Fraction(1, 2), Fraction(7, 12))
    assert restricted.observedEvidence == free.observedEvidence
    assert restricted.observedEvidence.coverage == Fraction(1, 3)
    assert tuple(factorId for factorId, _ in restricted.intervals) == (1, "1", "overridden")
    assert tuple(row.factor for row in restricted.observedEvidence.contributions) == factors


def test_InapplicableReferenceAndEmptyMeanStayUnavailable():
    """Distinguish unavailable model inputs from a valid zero-grade expression."""

    factors = (FactorEvidence("off", 1, 5, "observed", False), FactorEvidence("zero", 0, 0, "observed"))
    off = EvaluateGradeBounds(factors, GradeReference("off"), policy="bounds", dependence="independent", threshold=0)
    empty = EvaluateGradeBounds(factors, WeightedGradeMean(), policy="bounds", dependence="independent")
    zero = EvaluateGradeBounds(factors, GradeReference("zero"), policy="bounds", dependence="independent", threshold=0)

    assert off.reason == "inapplicable-reference" and off.bounds is None and off.thresholdStatus == "unavailable"
    assert empty.reason == "no-applicable-weight" and empty.bounds is empty.thresholdStatus is None
    assert zero.reason == "ok" and zero.bounds == GradeInterval(0, 0) and zero.thresholdStatus == "at-or-above"


def test_ExtremeFiniteWeightMassAndTinyInteractionGradesStayExact():
    """Compute beyond binary64 mass limits and retain positive grades below its range."""

    hugeWeight = FloatInfo.max
    tiny = Fraction(1, 10 ** 400)
    factors = (
        FactorEvidence(0, tiny, hugeWeight, "observed"), FactorEvidence(1, None, hugeWeight, "missing"),
    )
    result = EvaluateGradeBounds(factors, WeightedGradeMean(), policy="bounds", dependence="independent")

    assert result.observedEvidence.applicableWeight == 2 * Fraction(hugeWeight)
    assert result.bounds == GradeInterval(tiny / 2, (tiny + 1) / 2)
    assert result.observedEvidence.value == tiny


@pytest.mark.parametrize("lower,upper,error", [
    (1, 0, InvalidDomainError), (-1, 0, InvalidDomainError), (0, 2, InvalidDomainError),
    (0, 1 + Fraction(1, 10 ** 400), InvalidDomainError), (float("nan"), 1, InvalidParameterError),
    (0, float("inf"), InvalidParameterError), (True, 1, InvalidParameterTypeError),
])
def test_GradeIntervalRejectsInvalidEndpoints(lower, upper, error):
    """Reject nonfinite, reversed, out-of-domain and non-scalar intervals."""

    with pytest.raises(error):
        GradeInterval(lower, upper)


def test_InvalidReferencesPoliciesAndRangesFailClosed():
    """Reject unsupported expressions and invalid scenario declarations."""

    with pytest.raises(InvalidParameterTypeError, match="factorId"):
        GradeReference(True)

    with pytest.raises(InvalidParameterError, match="blank"):
        GradeReference(" ")

    with pytest.raises(InvalidParameterError, match="unsupported monotone"):
        GradeCombination("difference", GradeReference("a"), GradeReference("b"))

    with pytest.raises(InvalidParameterTypeError, match="supported grade expression"):
        GradeCombination("min", GradeReference("a"), 0)

    with pytest.raises(InvalidParameterError, match="unknown factor ID"):
        EvaluateGradeBounds(FACTORS, GradeReference("unknown"), policy="bounds", dependence="independent")

    with pytest.raises(InvalidParameterError, match="policy or dependence"):
        EvaluateGradeBounds(FACTORS, EXPRESSION, policy="infer", dependence="independent")

    with pytest.raises(InvalidParameterError, match="policy or dependence"):
        EvaluateGradeBounds(FACTORS, EXPRESSION, policy="bounds", dependence="maybe")

    with pytest.raises(InvalidParameterError, match="observed factor"):
        EvaluateGradeBounds(FACTORS, EXPRESSION, policy="bounds", dependence="independent", intervals={"a": GradeInterval(0, 1)})

    with pytest.raises(InvalidParameterError, match="unknown or inapplicable factor"):
        EvaluateGradeBounds(FACTORS, EXPRESSION, policy="bounds", dependence="independent", intervals={"other": GradeInterval(0, 1)})

    with pytest.raises(InvalidParameterTypeError, match="GradeInterval"):
        EvaluateGradeBounds(FACTORS, EXPRESSION, policy="bounds", dependence="independent", intervals={"b": (0, 1)})

    with pytest.raises(InvalidParameterTypeError, match="must map"):
        EvaluateGradeBounds(FACTORS, EXPRESSION, policy="bounds", dependence="independent", intervals=[])

    with pytest.raises(InvalidParameterError, match="threshold must be finite"):
        EvaluateGradeBounds(FACTORS, EXPRESSION, policy="bounds", dependence="independent", threshold=float("nan"))


def test_MutableStringProxiesCannotBecomeOperationsOrPolicies():
    """Exclude string proxies that could change an operation or dependence after validation."""

    leaf = GradeReference("a")
    mutableOperation = UserString("min")
    mutablePolicy = UserString("bounds")
    mutableDependence = UserString("constrained")

    with pytest.raises(InvalidParameterError, match="unsupported monotone"):
        GradeCombination(mutableOperation, leaf, leaf)

    with pytest.raises(InvalidParameterError, match="policy or dependence"):
        EvaluateGradeBounds(FACTORS, leaf, policy=mutablePolicy, dependence="independent")

    with pytest.raises(InvalidParameterError, match="policy or dependence"):
        EvaluateGradeBounds(FACTORS, leaf, policy="bounds", dependence=mutableDependence)


def test_ExpressionPreflightEnforcesDepthBeforeNumericWork(monkeypatch):
    """Accept 64 levels and stop a deep chain before recursion or arithmetic."""

    leaf = GradeReference("a")
    chain = leaf

    for _ in range(63):
        chain = GradeCombination("min", chain, leaf)

    report = EvaluateGradeBounds(FACTORS, chain, policy="bounds", dependence="independent")
    assert report.bounds == GradeInterval(Fraction(4, 5), Fraction(4, 5))

    def UnexpectedNumericWork(*arguments, **keywords):
        """Fail if the over-limit expression reaches numeric evaluation."""

        pytest.fail(f"Oversized tree entered numeric evaluation with {len(arguments) + len(keywords)} arguments")

    monkeypatch.setattr(GradeBoundsModule, "SummarizeFactors", UnexpectedNumericWork)
    monkeypatch.setattr(GradeBoundsModule, "_Evaluate", UnexpectedNumericWork)
    beyondBoundary = GradeCombination("min", chain, leaf)

    with pytest.raises(InvalidParameterError, match="depth may not exceed 64"):
        EvaluateGradeBounds(FACTORS, beyondBoundary, policy="bounds", dependence="independent")

    for _ in range(3000):
        beyondBoundary = GradeCombination("min", beyondBoundary, leaf)

    with pytest.raises(InvalidParameterError, match="depth may not exceed 64"):
        EvaluateGradeBounds(FACTORS, beyondBoundary, policy="bounds", dependence="independent")


def test_ExpressionPreflightCountsEverySharedSubtreeOccurrence(monkeypatch):
    """Accept 4,095 expanded nodes and stop a small DAG with enormous expansion."""

    leaf = GradeReference("a")
    repeated = leaf

    for _ in range(11):
        repeated = GradeCombination("min", repeated, repeated)

    result = EvaluateGradeBounds(FACTORS, repeated, policy="bounds", dependence="independent")
    assert result.lowerWitness is not None
    pending = [result.lowerWitness.trace]
    count = 0

    while pending:
        trace = pending.pop()
        count += 1
        pending.extend(trace.branches)

    assert count == 4095

    def UnexpectedNumericWork(*arguments, **keywords):
        """Fail if forbidden trace expansion starts using arithmetic."""

        pytest.fail(f"Oversized tree entered numeric evaluation with {len(arguments) + len(keywords)} arguments")

    monkeypatch.setattr(GradeBoundsModule, "SummarizeFactors", UnexpectedNumericWork)
    monkeypatch.setattr(GradeBoundsModule, "_Evaluate", UnexpectedNumericWork)

    with pytest.raises(InvalidParameterError, match="4095 expanded nodes"):
        EvaluateGradeBounds(FACTORS, GradeCombination("min", repeated, leaf), policy="bounds", dependence="independent")

    for _ in range(35):
        repeated = GradeCombination("min", repeated, repeated)

    with pytest.raises(InvalidParameterError, match="4095 expanded nodes"):
        EvaluateGradeBounds(FACTORS, repeated, policy="bounds", dependence="independent")
