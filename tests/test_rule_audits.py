# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify sampled rule coverage and directional evidence against scalar references."""

from dataclasses import FrozenInstanceError, replace as Replace
from fractions import Fraction
from itertools import pairwise, product

import pytest

from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.defuzzification import CentroidPolicy
from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError, UndefinedResultError
from fuzzyroutines.inference import (
    AffineConsequent, AllOf, ConstantConsequent, FuzzyVariable, InferencePolicy,
    MamdaniModel, MamdaniRule, SugenoModel, SugenoRule, TermCondition,
)
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.rule_audits import AuditRules, RuleCoverage

_UNIT = ContinuousUniverse(0, 1, True, True)
_LOGIC = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
_CONSEQUENTS = (Fraction(1), Fraction(1, 8), Fraction(7, 8), Fraction(0))
_COORDINATES = tuple(Fraction(index, 8) for index in range(9))


def _Terms() -> tuple[LinguisticTerm, ...]:
    """Build complementary membership functions in low, high order."""

    return tuple(
        LinguisticTerm(name, ScalarFuzzySet(_UNIT, PiecewiseLinearMembership(points)))
        for name, points in (("low", ((0, 1), (1, 0))), ("high", ((0, 0), (1, 1))))
    )


def _SquareModel(family: str) -> SugenoModel:
    """Construct four equally weighted zero-order rules on the unit square."""

    pairs = tuple(product(("low", "high"), repeat=2))
    rules = tuple(
        SugenoRule(f"{xTerm}-{yTerm}", AllOf((TermCondition("x", xTerm), TermCondition("y", yTerm))), ConstantConsequent(value))
        for (xTerm, yTerm), value in zip(pairs, _CONSEQUENTS, strict=True)
    )

    return SugenoModel((FuzzyVariable("x", _Terms()), FuzzyVariable("y", _Terms())), rules,
                       Replace(_LOGIC, conjunction=TNormPolicy(family)), _UNIT)


def _Reference(x: Fraction, y: Fraction, family: str) -> Fraction:
    """Compute the four weights and normalized output in independent exact arithmetic."""

    weights = (min(1 - x, 1 - y), min(1 - x, y), min(x, 1 - y), min(x, y))

    if family == "algebraic":
        weights = ((1 - x) * (1 - y), (1 - x) * y, x * (1 - y), x * y)

    return sum(weight * value for weight, value in zip(weights, _CONSEQUENTS, strict=True)) / sum(weights)


@pytest.mark.parametrize("family", ["logic", "algebraic"])
def test_UnitSquareMatchesIndependentDirectionalReference(family: str) -> None:
    """Use exact cell arithmetic and compare each axis without changing other policies."""

    model = _SquareModel(family)
    report = AuditRules(
        model, grid={"y": _COORDINATES, "x": _COORDINATES},
        directions={"x": "nonincreasing", "y": "nonincreasing"},
    )
    expected = {(x, y): _Reference(x, y, family) for x, y in product(_COORDINATES, repeat=2)}

    assert report.sampleKind == "grid" and report.grid == (("x", _COORDINATES), ("y", _COORDINATES)), "Use model axis order"
    assert tuple(sample.sampleId for sample in report.samples) == tuple(range(81)), "Report dense grid IDs in enumeration order"
    assert tuple(sample.inputs[0][1] for sample in report.samples[:9]) == (0,) * 9, "Vary the final axis fastest"

    for sample, value in zip(report.samples, expected.values(), strict=True):
        assert sample.status == "ok", "Every fixture coordinate has firing rules and a scalar output"
        assert sample.output == pytest.approx(value, rel=0, abs=3e-16), "Allow binary64 reduction round-off"

    xAxis, yAxis = report.inputSensitivity
    xSteps = [(expected[(right, y)] - expected[(left, y)], left, right, y)
              for y in _COORDINATES for left, right in pairwise(_COORDINATES)]
    ySteps = [expected[(x, right)] - expected[(x, left)] for x in _COORDINATES for left, right in pairwise(_COORDINATES)]
    violations = [step for step, *_ in xSteps if step > 0]

    assert xAxis.eligiblePairCount == yAxis.eligiblePairCount == 72, "Compare 8 edges on each of 9 slices"
    assert xAxis.violatingPairCount == len(violations) == (6 if family == "logic" else 0), "Match exact positive steps along X"
    assert yAxis.violatingPairCount == 0 == sum(step > 0 for step in ySteps), "Match exact nonincreasing Y slices"
    assert xAxis.maxAbsoluteStep == pytest.approx(max(abs(step) for step, *_ in xSteps), rel=0, abs=3e-16), "Preserve sampled sensitivity"
    assert report.samples[6].output == pytest.approx(Fraction(11, 32), rel=0, abs=3e-16), "Match the shared starting sample"
    nextOutput = Fraction(29, 80) if family == "logic" else Fraction(21, 64)
    assert report.samples[15].output == pytest.approx(nextOutput, rel=0, abs=3e-16), "Match the changed T-norm at (1/8, 3/4)"
    assert report.policy == Replace(_LOGIC, conjunction=TNormPolicy(family)), "Record every antecedent operator"
    assert report.ruleCoverage == tuple(RuleCoverage(rule.name, 81, 64, 1) for rule in model.rules), "Summarize positive firing at each rule's 8×8 support"

    if family == "logic":
        witness = xAxis.witness
        assert witness is not None, "Keep the strongest detected violation"
        assert xAxis.largestWrongWayStep == pytest.approx(Fraction(13, 320), rel=0, abs=3e-16), "Match the maximum increase"
        exactMaxima = {(left, right, (("y", y),)) for step, left, right, y in xSteps if step == Fraction(13, 320)}
        assert (witness.leftCoordinate, witness.rightCoordinate, witness.fixedInputs) in exactMaxima, "Allow binary64 round-off to distinguish mathematically tied maxima"
        left, right = report.samples[witness.leftSampleId], report.samples[witness.rightSampleId]
        assert (left.inputs[0][1], right.inputs[0][1]) == (witness.leftCoordinate, witness.rightCoordinate), "Retain both coordinates and grid IDs"
        assert (left.output, right.output) == (witness.leftOutput, witness.rightOutput), "Retain both scalar results"
        assert witness.policy == report.policy, "Keep operator settings with the witness"

    else:
        assert xAxis.largestWrongWayStep == 0 and xAxis.witness is None, "The product sample has no wrong-way steps"


def test_ReversedDirectionAndExactToleranceBoundary() -> None:
    """The reversed product direction disagrees everywhere and exact tolerance equality is accepted."""

    reversedAudit = AuditRules(_SquareModel("algebraic"), grid={"x": _COORDINATES, "y": _COORDINATES},
                               directions={"x": "nondecreasing"})
    assert reversedAudit.inputSensitivity[0].violatingPairCount == 72, "Every product-model step decreases along X"
    assert reversedAudit.inputSensitivity[0].witness is not None, "Provide a witness in the reversed direction"
    assert reversedAudit.inputSensitivity[1].status == "unchecked", "Omitted direction leaves sensitivity unchecked"
    model = _SquareModel("algebraic")
    bound = {"grid": {"x": (0, 1)}, "fixedInputs": {"y": 0}, "directions": {"x": "nondecreasing"}}
    absolute = AuditRules(model, **bound, absoluteTolerance=Fraction(1, 8)).inputSensitivity[0]
    relative = AuditRules(model, **bound, relativeTolerance=Fraction(1, 8)).inputSensitivity[0]
    below = AuditRules(model, **bound, absoluteTolerance=Fraction(127, 1024)).inputSensitivity[0]
    assert absolute.violatingPairCount == relative.violatingPairCount == 0, "Equality to the absolute or relative tolerance is accepted"
    assert absolute.largestWrongWayStep == relative.largestWrongWayStep == Fraction(1, 8), "Retain the raw wrong-way size"
    assert below.witness is not None and below.witness.wrongWayStep == Fraction(1, 8), "A strictly larger step violates the tolerance"


def test_DatasetPreservesInputIdsBreaksAtGapsAndReportsInsufficientSlices() -> None:
    """Duplicate and failed observations block comparisons while unmatched slices remain visible."""

    model = _SquareModel("algebraic")
    model = Replace(model, rules=(model.rules[0],))
    dataset = (
        ("right", {"x": Fraction(3, 4), "y": 0}),
        ("left", {"y": 0, "x": 0}),
        ("repeated-a", {"x": Fraction(1, 2), "y": 0}),
        (21, {"x": Fraction(1, 4), "y": 0}),
        ("repeated-b", {"x": 0.5, "y": 0}),
        ("no match", {"x": 1, "y": 0}),
        ("isolated", {"x": Fraction(1, 4), "y": Fraction(1, 2)}),
    )
    report = AuditRules(model, dataset=dataset, directions={"x": "nondecreasing", "y": "nonincreasing"})
    xAxis, yAxis = report.inputSensitivity
    assert tuple(sample.sampleId for sample in report.samples) == tuple(rowId for rowId, _ in dataset), "Keep source order and IDs"
    assert report.samples[5].status == "no-firing", "Keep all-zero firing separate from invalid inputs"
    assert report.samples[5].firingStrengths == (0,) and report.samples[5].output is None, "All-zero firings are established"
    assert (xAxis.eligiblePairCount, xAxis.repeatedCoordinateCount, xAxis.incomparableSampleCount, xAxis.insufficientSliceCount) == (1, 1, 5, 1), "Do not pair through a duplicate or failed endpoint"
    assert yAxis.eligiblePairCount == 1, "Rows with different X coordinates cannot form a Y pair"
    assert report.ruleCoverage == (RuleCoverage("low-low", 7, 6, 1),), "No-firing observations count as evaluated"
    dataset[0][1]["x"] = 0
    assert report.samples[0].inputs[0] == ("x", Fraction(3, 4)), "Audit rows are immutable snapshots"

    with pytest.raises(FrozenInstanceError):
        setattr(report.samples[0], "output", 2)

    fixed = {"y": 0}
    gap = AuditRules(model, dataset=(("outside", {"x": 2}), ("absent", {"x": 1}), ("ok", {"x": 0})),
                     fixedInputs=fixed, directions={"x": "nonincreasing"})
    assert tuple(sample.status for sample in gap.samples) == ("invalid", "no-firing", "ok"), "Record invalid and absent outputs independently"
    assert gap.samples[0].firingStrengths is None, "Invalid coordinates cannot establish rule firing"
    assert gap.inputSensitivity[0].status == "insufficient" and gap.inputSensitivity[0].maxAbsoluteStep is None, "An empty comparison set provides no evidence"
    assert gap.fixedInputs == (("y", 0),), "Record fixed bindings"


def test_EqualMaximumUsesFirstSortedSliceAndFirstCoordinate() -> None:
    """Source row order does not select a witness when several violations tie."""

    model = _SquareModel("algebraic")
    model = Replace(model, rules=(Replace(model.rules[0], antecedent=TermCondition("x", "low"),
                                           consequent=AffineConsequent(0, (("x", 1),))),))
    rows = tuple((f"{x}-{y}", {"x": x, "y": y})
                 for y in (1, 0) for x in (Fraction(1, 2), Fraction(1, 4), 0))
    audit = AuditRules(model, dataset=rows, directions={"x": "nonincreasing"})
    witness = audit.inputSensitivity[0].witness
    assert witness is not None and (witness.leftSampleId, witness.rightSampleId) == ("0-0", "1/4-0"), "Resolve ties by sorted fixed slice and lower endpoint"


def test_PositiveFiringsSurviveAnUndefinedMamdaniOutput() -> None:
    """A positive activation may still give zero output area in the chosen window."""

    variable = FuzzyVariable("x", _Terms())
    output = FuzzyVariable("response", (LinguisticTerm("shape", ScalarFuzzySet(_UNIT, Triangle(0, 0.25, 0.5))),))
    model = MamdaniModel((variable,), output, (MamdaniRule("r", TermCondition("x", "high"), "shape"),),
                         _LOGIC, TNormPolicy("logic"), SNormPolicy("logic"))
    with pytest.raises(InvalidParameterTypeError):
        AuditRules(model, grid={"x": (0, 1)})

    domain = IntegrationDomain(0, 1)
    centroid = AuditRules(model, grid={"x": (0, 1)}, integrationDomain=domain)
    mom = AuditRules(model, grid={"x": (1,)}, integrationDomain=domain, defuzzificationMethod="mom")
    unsupported = AuditRules(model, grid={"x": (0, 1)}, integrationDomain=IntegrationDomain(Fraction(3, 4), 1))
    assert centroid.outputMethod == "centroid" and centroid.centroidPolicy == CentroidPolicy(), "Record effective quadrature policy"
    assert centroid.samples[1].output == pytest.approx(Fraction(1, 4), rel=0, abs=1e-12), "Match analytical centroid within quadrature precision"
    assert mom.samples[0].output == Fraction(1, 4) and mom.centroidPolicy is None, "Use exact mean of the maxima when requested"
    assert tuple(sample.status for sample in unsupported.samples) == ("no-firing", "undefined"), "Distinguish no firing from zero area"
    assert unsupported.samples[1].firingStrengths == (1,), "Preserve known firing even when defuzzification fails"
    assert unsupported.ruleCoverage == (RuleCoverage("r", 2, 1, 1),), "Coverage is independent of scalar output availability"

    with pytest.raises(UndefinedResultError, match="no rule fires"):
        model.Evaluate({"x": 0})


def test_NumericalFailureRemainsAComparisonBarrier() -> None:
    """Weighted firing underflow is kept separate from known zero and invalid samples."""

    def Grade(coordinate: MembershipScalar) -> float:
        """Return a positive grade too small to weight at the middle coordinate."""

        return float.fromhex("0x0.0000000000001p-1022") if coordinate == 0.5 else 1

    variable = FuzzyVariable("x", (LinguisticTerm("a", ScalarFuzzySet(_UNIT, Grade)),))
    model = SugenoModel((variable,), (SugenoRule("r", TermCondition("x", "a"), ConstantConsequent(1), weight=0.5),), _LOGIC, _UNIT)
    report = AuditRules(model, grid={"x": (0, 1, Fraction(1, 2))}, directions={"x": "nonincreasing"})
    assert tuple(sample.status for sample in report.samples) == ("ok", "ok", "numerical"), "Record positive underflow as numerical failure"
    assert report.inputSensitivity[0].eligiblePairCount == 0, "Sorted comparisons cannot bridge numerical gaps"
    assert report.ruleCoverage == (RuleCoverage("r", 2, 2, 0.5),), "Unknown firings must not contribute to coverage"


def test_ValidatesWholeSamplingPlanBeforeEvaluating() -> None:
    """Reject malformed or oversized plans before invoking membership callbacks."""

    def Unexpected(coordinate: MembershipScalar) -> float:
        """Raise a caller-owned error when valid evaluation reaches the callback."""

        raise RuntimeError(f"unexpected callback at {coordinate}")

    variable = FuzzyVariable("x", (LinguisticTerm("a", ScalarFuzzySet(_UNIT, Unexpected)),))
    model = SugenoModel((variable,), (SugenoRule("r", TermCondition("x", "a"), ConstantConsequent(1)),), _LOGIC, _UNIT)

    with pytest.raises(InvalidParameterError, match="exceeds maxEvaluations"):
        AuditRules(_SquareModel("logic"), grid={"x": (0, 1), "y": (0, 1)}, maxEvaluations=3)

    with pytest.raises(InvalidParameterError, match="exceeds maxEvaluations"):
        AuditRules(model, grid={"x": (0, 1)}, maxEvaluations=1)

    with pytest.raises(InvalidParameterError, match="exactly one"):
        AuditRules(model)

    with pytest.raises(InvalidParameterError, match="distinct"):
        AuditRules(model, grid={"x": (0, Fraction(0))})

    with pytest.raises(InvalidParameterError, match="unique"):
        AuditRules(model, dataset=(("dup", {"x": 0}), ("dup", {"x": 1})))

    with pytest.raises(InvalidParameterError, match="finite"):
        AuditRules(model, dataset=(("first", {"x": 0}), ("bad", {"x": float("nan")})))

    with pytest.raises(InvalidParameterError, match="Mamdani output settings"):
        AuditRules(model, grid={"x": (0,)}, integrationDomain=IntegrationDomain(0, 1))

    with pytest.raises(RuntimeError, match="unexpected callback at 0"):
        AuditRules(model, grid={"x": (0,)})
