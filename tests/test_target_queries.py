# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Analytical finite target sets, scalar replays and bounded failure paths."""

from dataclasses import FrozenInstanceError
from fractions import Fraction
from numbers import Real
from sys import float_info as floatInfo

import pytest

from fuzzyroutines import (
    ContinuousUniverse,
    IntegrationDomain,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
    Triangle,
)
from fuzzyroutines.exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
)
from fuzzyroutines.inference import (
    AllOf,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    MamdaniModel,
    MamdaniRule,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.target_queries import QueryTargets

_LOGIC = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
_WINDOW = IntegrationDomain(-3, 3)


def _Variable(name, left, right, peaks):
    """Build unit-radius triangular terms on a closed universe."""

    domain = ContinuousUniverse(left, right, True, True)

    return FuzzyVariable(name, tuple(
        LinguisticTerm(label, ScalarFuzzySet(domain, Triangle(x - 1, x, x + 1))) for label, x in peaks
    ))


def _Model(kind):
    """Return left, right, left responses at three consecutive triangular peaks."""

    inputs = (
        _Variable("x", -1, 3, (("a", 0), ("b", 1), ("c", 2))),
        _Variable("gate", 0, 2, (("on", 1),)),
    )
    antecedents = tuple(
        AllOf((TermCondition("x", name), TermCondition("gate", "on"))) for name in ("a", "b", "c")
    )

    if kind == "sugeno":
        rules = tuple(
            SugenoRule(str(i), condition, ConstantConsequent(value))
            for i, (condition, value) in enumerate(zip(antecedents, (-2, 2, -2), strict=True))
        )

        return SugenoModel(inputs, rules, _LOGIC, ContinuousUniverse(-3, 3, True, True))

    output = _Variable("y", -3, 3, (("left", -2), ("right", 2)))
    rules = tuple(
        MamdaniRule(str(i), condition, label)
        for i, (condition, label) in enumerate(zip(antecedents, ("left", "right", "left"), strict=True))
    )

    return MamdaniModel(inputs, output, rules, _LOGIC, _LOGIC.conjunction, _LOGIC.disjunction)


def _Constant(callback, value=1):
    """Expose the exact number and order of calls to one scalar membership."""

    term = LinguisticTerm("active", ScalarFuzzySet(ContinuousUniverse(0, 1, True, True), callback))
    rule = SugenoRule("flat", TermCondition("x", "active"), ConstantConsequent(value))

    return SugenoModel((FuzzyVariable("x", (term,)),), (rule,), _LOGIC, ContinuousUniverse())


@pytest.mark.parametrize("kind", ["mamdani", "sugeno"])
def test_DisconnectedGridAgreesWithIndependentEnumeration(kind):
    """Compare every residual with direct triangular areas or normalized constant outputs."""

    model = _Model(kind)
    domain = _WINDOW if kind == "mamdani" else None
    axis = tuple(Fraction(i, 4) for i in range(9))
    report = QueryTargets(
        model, -2, Fraction(-127, 64), grid={"x": axis}, fixedInputs={"gate": 1},
        integrationDomain=domain, absoluteTolerance=1e-12,
    )
    assert report.sampleKind == "grid" and report.fixedInputs == (("gate", 1),)
    assert report.coverage == 1 and report.exhausted and not report.absenceEstablished
    assert tuple(hit.sampleId for hit in report.matches) == (0, 8), "Preserve two disconnected hits"

    for x, (sampleId, residual) in zip(axis, report.residuals, strict=True):
        right = 1 - abs(x - 1)
        left = 1 - right

        if kind == "mamdani":
            # A clipped unit-radius triangle loses the similar top triangle.
            left, right = 1 - (1 - left) ** 2, 1 - (1 - right) ** 2

        output = 2 * (right - left) / (right + left)
        expected = max(0, output + Fraction(127, 64))
        assert sampleId == 4 * x, "Use zero-based indices for grid rows"
        assert residual == pytest.approx(expected, abs=1e-12, rel=0), "Allow centroid quadrature round-off"

    for hit in report.matches:
        point = dict(hit.inputs)
        scalar = model.Evaluate(point, domain) if domain else model.Evaluate(point)
        assert hit.output == scalar.value, "Every retained witness must reproduce its scalar output"


@pytest.mark.parametrize("kind", ["mamdani", "sugeno"])
def test_DatasetPreservesTiesFailuresAndInputSnapshots(kind):
    """Repeated coordinates keep separate IDs while invalid rows prevent absence claims."""

    model = _Model(kind)
    domain = _WINDOW if kind == "mamdani" else None
    rows = (("z", {"x": 2}), (7, {"x": 0}), ("7", {"x": 2}), ("gap", {"x": -1}), ("outside", {"x": 4}))
    report = QueryTargets(
        model, -2, -2, dataset=rows, fixedInputs={"gate": 1}, integrationDomain=domain, absoluteTolerance=1e-12,
    )
    miss = QueryTargets(model, 1, 1, dataset=rows, fixedInputs={"gate": 1}, integrationDomain=domain)
    rows[0][1]["x"] = 1

    assert report.sampleKind == "dataset" and report.coverage == Fraction(3, 5)
    assert tuple(hit.sampleId for hit in report.matches) == ("z", 7, "7"), "Never reorder tied hits"
    assert report.matches[0].inputs == (("x", 2), ("gate", 1)), "Freeze coordinates before evaluation"
    assert tuple(failure.status for failure in report.failures) == ("no-firing", "invalid")
    assert report.residuals[-2:] == (("gap", None), ("outside", None))
    assert miss.exhausted and not miss.matches and not miss.absenceEstablished, "Failed samples leave gaps"

    with pytest.raises(FrozenInstanceError):
        report.matches[0].output = 0


def test_FlatOutputSeparatesRetentionFromScanTruncation():
    """Bound audit and replay calls independently and keep the first hits in declared order."""

    calls = []

    def Record(x):
        """Record membership evaluations in call order."""

        calls.append(x)

        return 1

    model = _Constant(Record)
    grid = {"x": (1, 0, 0.25, 0.75)}
    report = QueryTargets(model, 1, 1, grid=grid, maxEvaluations=4, scanLimit=3, maxMatches=2)

    assert calls == [1, 0, 0.25, 1, 0], "Replay only the retained prefix after the scan"
    assert report.evaluatedCount == 3 and report.declaredCount == 4 and report.coverage == Fraction(3, 4)
    assert report.matchCount == 3 and len(report.matches) == 2 and report.matchesTruncated
    assert not report.exhausted and not report.absenceEstablished
    complete = QueryTargets(model, 1, 1, grid=grid, maxMatches=1)
    assert complete.exhausted and complete.matchesTruncated and complete.matchCount == 4
    exact = QueryTargets(model, 0, 1, grid=grid, maxMatches=4)
    assert exact.exhausted and not exact.matchesTruncated and len(exact.matches) == 4


def test_NarrowBandAbsenceAppliesOnlyToTheScannedSet():
    """A hit halfway between grid points belongs to a different declared set."""

    model = _Model("sugeno")
    settings = {"grid": {"x": (0, 1, 2)}, "fixedInputs": {"gate": 1}}
    partial = QueryTargets(model, 0, 0.01, **settings, scanLimit=2)
    full = QueryTargets(model, 0, 0.01, **settings)

    assert not partial.matches and not partial.exhausted and not partial.absenceEstablished
    assert full.exhausted and full.absenceEstablished and not full.matches
    assert model.Evaluate({"x": 0.5, "gate": 1}).value == 0, "The unsampled midpoint remains feasible"


def test_InclusiveToleranceDoesNotEraseResidualOrOverflow():
    """Use exact distances on both sides, including opposite binary64 extremes."""

    model = _Constant(lambda x: 1)
    unit = {"grid": {"x": (0,)}}

    for low, high in ((0.5, 0.75), (1.25, 1.5)):
        onEdge = QueryTargets(model, low, high, **unit, absoluteTolerance=0.25)
        below = QueryTargets(model, low, high, **unit, absoluteTolerance=Fraction(1, 4) - Fraction(1, 2 ** 80))
        assert onEdge.matches[0].residual == Fraction(1, 4), "Keep raw distance on the tolerance boundary"
        assert below.absenceEstablished, "Do not round a rational tolerance up to the boundary"

    huge = QueryTargets(_Constant(lambda x: 1, floatInfo.max), -floatInfo.max, -floatInfo.max, **unit)
    assert huge.residuals == ((0, 2 * Fraction(floatInfo.max)),), "Subtraction must preserve finite exact distance"


def test_GridOrderAndUndefinedCentroid():
    """Order axes by model declaration and keep positive firing with no integrated area."""

    report = QueryTargets(_Model("sugeno"), -2, 2, grid={"gate": (1, 0.5), "x": (2, 0)})
    assert tuple(hit.inputs for hit in report.matches) == tuple(
        (("x", x), ("gate", gate)) for x in (2, 0) for gate in (1, 0.5)
    ), "Vary the final model axis fastest"
    missing = QueryTargets(
        _Model("mamdani"), -2, 2, grid={"x": (0,)}, fixedInputs={"gate": 1}, integrationDomain=IntegrationDomain(0, 3),
    )
    assert missing.failures[0].status == "undefined" and missing.coverage == 0
    assert missing.exhausted and not missing.absenceEstablished


def test_ScalarReplayRejectsChangingEvidenceEvenAtConstantOutput():
    """The same scalar value cannot excuse non-reproducible firing evidence."""

    strengths = iter((1, 0.5))

    with pytest.raises(NumericalError, match="scalar replay"):
        QueryTargets(_Constant(lambda x: next(strengths)), 0, 2, grid={"x": (0,)})


def test_RejectInvalidPlansBeforeAnyMembershipCall():
    """Validate limits, the full source and target numbers before model work."""

    def Unexpected(x):
        """Fail if invalid metadata reaches the model."""

        raise RuntimeError(f"unexpected call at {x}")

    model = _Constant(Unexpected)
    grid = {"x": (0, 1)}
    badPlans = (
        {"grid": grid, "maxEvaluations": 1, "scanLimit": 1},
        {"grid": grid, "scanLimit": 3, "maxEvaluations": 2},
        {"grid": grid, "maxEvaluations": 10001}, {"grid": grid, "maxMatches": 10001},
        {"grid": grid, "maxMatches": 0}, {"grid": grid, "scanLimit": 0},
        {"grid": grid, "absoluteTolerance": -1}, {"grid": grid, "absoluteTolerance": float("inf")},
        {"grid": grid, "fixedInputs": {"alien": 0}}, {"grid": {"x": (0, 0)}},
        {"dataset": ((1, {"x": 0}), (1, {"x": 1})), "scanLimit": 1},
        {"dataset": ((1, {"x": 0}), (2, {"x": 1})), "maxEvaluations": 1},
        {"grid": grid, "dataset": ()}, {}, {"grid": grid, "integrationDomain": _WINDOW},
    )

    for settings in badPlans:
        with pytest.raises(InvalidParameterError):
            QueryTargets(model, 0, 1, **settings)

    for low, high in ((2, 1), (float("nan"), 1), (1, float("inf"))):
        with pytest.raises(InvalidParameterError):
            QueryTargets(model, low, high, grid=grid)

    for key in ("maxMatches", "scanLimit", "maxEvaluations", "absoluteTolerance", "fixedInputs"):
        with pytest.raises(InvalidParameterTypeError):
            QueryTargets(model, 0, 1, grid=grid, **{key: True})

    with pytest.raises(InvalidParameterTypeError, match="model"):
        QueryTargets(None, 0, 1, grid=grid)

    with pytest.raises(RuntimeError, match="unexpected call"):
        QueryTargets(model, 0, 1, grid=grid, maxMatches=10000, maxEvaluations=10000)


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


def test_ClosedTargetRejectsLossyEndpointsAndTolerances():
    """A hit must not appear when a boundary rounds onto the sampled output."""

    model = _Constant(lambda x: 1, value=0.5)
    half = Fraction(1, 2)
    gap = Fraction(1, 2 ** 80)
    above = _FloatOnlyReal(half + gap)
    grid = {"x": (0,)}
    assert len(QueryTargets(model, _FloatOnlyReal(half), half, grid=grid).matches) == 1

    with pytest.raises(InvalidParameterError, match="exactly"):
        QueryTargets(model, 0, 1, grid={"x": (half, above)})

    precise = QueryTargets(model, 0, 1, grid={"x": (half, half + gap)})
    assert precise.declaredCount == 2 and len(precise.matches) == 2

    for left, right in ((above, above), (above, half), (half, above)):
        with pytest.raises(InvalidParameterError, match="exactly"):
            QueryTargets(model, left, right, grid=grid)

    with pytest.raises(InvalidParameterError, match="exactly"):
        QueryTargets(model, 1, 1, grid=grid, absoluteTolerance=_FloatOnlyReal(half - gap))
