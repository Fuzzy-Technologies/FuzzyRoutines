# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Coverage, immutable provenance and exact arithmetic for partial factor observations."""

from dataclasses import FrozenInstanceError
from fractions import Fraction
from itertools import product
from numbers import Real
from sys import float_info as floatInfo

import pytest

from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError
from fuzzyroutines.factor_evidence import FactorEvidence, SummarizeFactors


def test_CoolingSensorsRetainObservedAndSuppliedContributions():
    """Exclude offline sensors and keep provenance independent of calculation policy."""

    rows = (
        FactorEvidence("flow", 0, 3, "observed"),
        FactorEvidence("air", 0.75, 4, "observed"),
        FactorEvidence("ambient", 0.5, 2, "assumed"),
        FactorEvidence("safety", 1, 1, "overridden"),
        FactorEvidence("load", None, 2, "missing"),
        FactorEvidence("spare", 1, 8, "observed", applicable=False),
        FactorEvidence("monitor", 1, 0, "observed"),
    )
    observed = SummarizeFactors(rows, policy="observed")
    supplied = SummarizeFactors(rows, policy="supplied")
    withheld = SummarizeFactors(rows, policy="abstain")

    for report in (observed, supplied, withheld):
        assert tuple(row.factor for row in report.contributions) == rows, "Preserve every factor in input order"
        assert (report.applicableWeight, report.observedWeight) == (12, 7), "Missing mass must stay applicable"
        assert report.coverage == Fraction(7, 12), "Neither assumptions nor overrides add observations"

    assert [row.reason for row in observed.contributions] == [
        "included", "included", "unobserved", "unobserved", "missing", "inapplicable", "zero-weight",
    ], "Keep measured zero distinct from exclusions"
    assert (observed.numerator, observed.usedWeight, observed.value) == (3, 7, Fraction(3, 7))
    assert [row.weightedGrade for row in supplied.contributions] == [0, 3, 1, 1, None, None, None]
    assert [row.contribution for row in supplied.contributions] == [
        0, Fraction(3, 10), Fraction(1, 10), Fraction(1, 10), None, None, None,
    ], "Normalize only grades explicitly selected by the caller"
    assert (supplied.numerator, supplied.usedWeight, supplied.value) == (5, 10, Fraction(1, 2))
    assert withheld.reason == "incomplete" and withheld.value is None
    assert withheld.usedWeight == withheld.numerator == 0
    assert withheld.contributions[0].reason == "abstained"
    assert all(row.contribution is None for row in withheld.contributions)


def test_PortablePartialRecordMatchesResearchControl():
    """Reproduce ADR-0035 with exact decimal grades, named IDs and integer weights."""

    rows = (
        FactorEvidence(10, Fraction(4, 5), 40, "observed"),
        FactorEvidence("10", None, 25, "missing"),
        FactorEvidence(12, Fraction(1, 2), 20, "observed"),
        FactorEvidence(13, Fraction(1, 5), 15, "observed"),
    )
    report = SummarizeFactors(rows, policy="observed")

    assert (report.observedWeight, report.applicableWeight, report.coverage) == (75, 100, Fraction(3, 4))
    assert report.numerator == 45 and report.value == Fraction(3, 5), "Renormalize by measured mass"
    assert tuple(row.factor.factorId for row in report.contributions) == (10, "10", 12, 13)

    with pytest.raises(FrozenInstanceError):
        report.contributions = ()

    with pytest.raises(FrozenInstanceError):
        report.contributions[0].reason = "missing"

    with pytest.raises(FrozenInstanceError):
        report.contributions[0].factor.grade = None


def test_MissingZeroAndNoApplicableMassHaveDifferentResults():
    """Separate an absent denominator from zero coverage and a measured zero."""

    missing = FactorEvidence("missing", None, 1, "missing")
    inactive = FactorEvidence("inactive", 1, 9, "observed", False)
    weightless = FactorEvidence("weightless", None, 0, "missing")
    zero = FactorEvidence("zero", 0, 1, "observed")
    none = SummarizeFactors((inactive, weightless), policy="observed")
    unavailable = SummarizeFactors((missing,), policy="observed")
    measured = SummarizeFactors((zero, weightless, inactive), policy="abstain")

    assert none.reason == "no-applicable-weight" and none.coverage is none.value is None
    assert unavailable.reason == "no-usable-evidence" and unavailable.coverage == 0 and unavailable.value is None
    assert measured.reason == "ok" and measured.coverage == 1 and measured.value == 0
    assert measured.contributions[0].contribution == 0, "A zero reading has an actual contribution"


def test_StateAndApplicabilityGridUsesIntegerMassAccounting():
    """Check all pairs of evidence states and flags against a small integer ledger."""

    states = ("missing", "observed", "assumed", "overridden")
    choices = tuple(product(states, (False, True)))

    for first, second in product(choices, repeat=2):
        rows = tuple(
            FactorEvidence(index, None if state == "missing" else grade, weight, state, flag)
            for index, ((state, flag), weight, grade) in enumerate(zip((first, second), (3, 5), (0, 1), strict=True))
        )
        total = 3 * first[1] + 5 * second[1]
        measured = 3 * (first == ("observed", True)) + 5 * (second == ("observed", True))

        for policy in ("observed", "supplied", "abstain"):
            report = SummarizeFactors(rows, policy=policy)
            eligible = {("observed", True)}

            if policy == "supplied":
                eligible.update({("assumed", True), ("overridden", True)})

            elif policy == "abstain" and measured < total:
                eligible.clear()

            numerator = 5 * (second in eligible)
            denominator = 3 * (first in eligible) + numerator
            assert report.coverage == (Fraction(measured, total) if total else None), (first, second, policy)
            assert report.usedWeight == denominator and report.numerator == numerator, (first, second, policy)
            assert report.value == (Fraction(numerator, denominator) if denominator else None), (first, second, policy)


@pytest.mark.parametrize("scale", [floatInfo.max, 2.0 ** -1074, 10 ** 400, Fraction(1, 10 ** 400)])
def test_CommonWeightScalePreservesMeanAndCoverage(scale):
    """Keep the original denominator even beyond the floating-point range."""

    rows = (
        FactorEvidence(0, 0.25, scale, "observed"),
        FactorEvidence(1, 0.75, scale, "observed"),
        FactorEvidence(2, None, scale, "missing"),
    )
    report = SummarizeFactors(rows, policy="observed")

    assert report.applicableWeight == 3 * Fraction(scale), "Sum the exact masses before dividing"
    assert report.coverage == Fraction(2, 3) and report.value == Fraction(1, 2)
    assert report.contributions[0].contribution == Fraction(1, 8)


def test_ExtremeWeightImbalanceRetainsTinyObservedSupport():
    """Detect positive support even when its float representation would be zero."""

    rows = (
        FactorEvidence(0, 0.25, 2.0 ** -1074, "observed"),
        FactorEvidence(1, 1, 2.0 ** 1023, "overridden"),
    )
    observed = SummarizeFactors(rows, policy="observed")
    supplied = SummarizeFactors(rows, policy="supplied")

    assert observed.coverage == Fraction(1, 2 ** 2097 + 1), "Coverage must retain small positive mass"
    assert observed.value == Fraction(1, 4) and supplied.value < 1
    assert supplied.coverage == observed.coverage, "An override cannot convert support to full coverage"


@pytest.mark.parametrize("grade", [-0.01, 1.01, 10 ** 400, float("nan"), float("inf")])
def test_InvalidGradeCannotHideBehindAnExclusion(grade):
    """Validate all supplied grades, including zero-weight and inapplicable rows."""

    with pytest.raises(InvalidParameterError, match="grade"):
        FactorEvidence("a", grade, 0, "observed", False)


@pytest.mark.parametrize("weight", [-1, -float("inf"), float("inf"), float("nan")])
def test_WeightMustBeFiniteAndNonnegative(weight):
    """Reject invalid original mass even for an unavailable grade."""

    with pytest.raises(InvalidParameterError, match="weight"):
        FactorEvidence("a", None, weight, "missing")


@pytest.mark.parametrize("fields", [
    (True, 1, 1, "observed"), (1.5, 1, 1, "observed"), (1, True, 1, "assumed"),
    (1, "1", 1, "observed"), (1, 1, False, "observed"), (1, 1, 1, "observed", 0),
])
def test_NonScalarAndCoercibleInputsAreRejected(fields):
    """Do not coerce IDs, grades, weights or applicability flags."""

    with pytest.raises(InvalidParameterTypeError):
        FactorEvidence(*fields)


@pytest.mark.parametrize("fields", [
    ("  ", 1, 1, "observed"), (1, 1, 1, "other"), (1, 0, 1, "missing"),
    (1, None, 0, "observed"), (1, None, 1, "overridden", False), (1, None, 1, "assumed"),
])
def test_FactorStateMustMatchTheGrade(fields):
    """Require a stable identifier and an unambiguous reading state."""

    with pytest.raises(InvalidParameterError):
        FactorEvidence(*fields)


def test_SelectionRequiresOrderedUniqueFactorsAndExplicitPolicy():
    """Reject ambiguous factor sets and undeclared calculation choices."""

    row = FactorEvidence("a", 1, 1, "observed")

    with pytest.raises(InvalidParameterError, match="unique"):
        SummarizeFactors((row, FactorEvidence("a", None, 0, "missing", False)), policy="observed")

    with pytest.raises(InvalidParameterError, match="nonempty"):
        SummarizeFactors((), policy="observed")

    with pytest.raises(InvalidParameterTypeError, match="tuple"):
        SummarizeFactors([row], policy="observed")

    with pytest.raises(InvalidParameterTypeError, match="FactorEvidence"):
        SummarizeFactors((None,), policy="observed")

    with pytest.raises(InvalidParameterError, match="policy"):
        SummarizeFactors((row,), policy="automatic")

    with pytest.raises(TypeError, match="policy"):
        SummarizeFactors((row,))


@Real.register
class _FloatOnlyReal:
    """Expose an exact magnitude through comparison but a rounded float conversion."""

    def __init__(self, magnitude: Fraction) -> None:
        """Retain the value before conversion."""

        self.magnitude = magnitude

    def __float__(self) -> float:
        """Round as required by the float protocol."""

        return float(self.magnitude)

    def __eq__(self, other: object) -> bool:
        """Compare the original magnitude with the converted number."""

        return self.magnitude == other


def test_LossyWeightsCannotEraseMissingEvidenceOrChangeAnObservedGrade():
    """A positive missing weight must not round to zero and permit a score."""

    tiny = Fraction(1, 2 ** 1200)
    observed = FactorEvidence("a", _FloatOnlyReal(Fraction(1, 2)), 1, "observed")
    exact = SummarizeFactors((observed, FactorEvidence("b", None, tiny, "missing")), policy="abstain")
    assert exact.coverage < 1 and exact.value is None and exact.reason == "incomplete"

    for weight in (tiny, -tiny):
        with pytest.raises(InvalidParameterError, match="exactly"):
            FactorEvidence("b", None, _FloatOnlyReal(weight), "missing")

    with pytest.raises(InvalidParameterError, match="exactly"):
        FactorEvidence("a", _FloatOnlyReal(Fraction(1, 2) + tiny), 1, "observed")
