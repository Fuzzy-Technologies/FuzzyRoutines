# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent scalar and sampled reference cases for paired rule evidence."""

from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
from numbers import Real

import pytest

from fuzzyroutines import (
    ContinuousUniverse,
    IntegrationDomain,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
)
from fuzzyroutines.exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
    UndefinedResultError,
)
from fuzzyroutines.inference import (
    AffineConsequent,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    InputGrade,
    MamdaniModel,
    MamdaniRule,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.rule_audits import AuditRules
from fuzzyroutines.rule_evidence import (
    CompareRuleEvidence,
    ObserveRuleEvidence,
    RuleEvidence,
    RuleSupport,
)

UNIT = ContinuousUniverse(0, 1, True, True)
SIGNED = ContinuousUniverse(-1, 1, True, True)
WINDOW = IntegrationDomain(-1, 1)
POLICY = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))


def _Term(name, universe, points):
    """Build a continuous term with a hand-computable piecewise linear grade."""

    return LinguisticTerm(name, ScalarFuzzySet(universe, PiecewiseLinearMembership(points)))


def _Input(name):
    """Supply the two complementary linear input terms."""

    return FuzzyVariable(name, (_Term("left", UNIT, ((0, 1), (1, 0))), _Term("right", UNIT, ((0, 0), (1, 1)))))


def _Sugeno():
    """Give opposing consequences on the left and shared zero consequences on the right."""

    left = TermCondition("x", "left")
    right = TermCondition("x", "right")

    return SugenoModel((_Input("x"), _Input("unused")), (
        SugenoRule("positive", left, ConstantConsequent(1), Fraction(1, 4)),
        SugenoRule("negative", left, ConstantConsequent(-1), Fraction(1, 4)),
        SugenoRule("zero-2", right, AffineConsequent(0, (("unused", 0),))),
        SugenoRule("zero-1", right, ConstantConsequent(0)),
    ), POLICY, SIGNED)


def _Mamdani():
    """Produce symmetric outer or central evidence with the same centroid."""

    output = FuzzyVariable("y", (
        _Term("left", SIGNED, ((-1, 1), (0, 0), (1, 0))),
        _Term("right", SIGNED, ((-1, 0), (0, 0), (1, 1))),
        _Term("central", SIGNED, ((-1, 0), (0, 1), (1, 0))),
        _Term("empty", SIGNED, ((-1, 0), (1, 0))),
    ))
    left, right = TermCondition("x", "left"), TermCondition("x", "right")

    return MamdaniModel((_Input("x"),), output, (
        MamdaniRule("right-outer", left, "right"),
        MamdaniRule("left-outer", left, "left"),
        MamdaniRule("center", right, "central"),
    ), POLICY, TNormPolicy("logic"), SNormPolicy("logic"))


def test_EqualSugenoOutputsVerifyAllEvidenceFields():
    """Distinguish weak opposing contributions from strong agreeing rules at zero."""

    model = _Sugeno()
    leftInputs = {"unused": Fraction(1, 2), "x": 0}
    rightInputs = {"x": 1, "unused": Fraction(1, 2)}
    left = ObserveRuleEvidence(model, leftInputs, modelId="signed/v1", sampleId="left")
    right = ObserveRuleEvidence(model, rightInputs, modelId="signed/v1", sampleId="right")
    positive, negative, zero = (Fraction(1), ()), (Fraction(-1), ()), (Fraction(0), ())
    pair = CompareRuleEvidence(left, right, weakSupportThreshold=Fraction(1, 2), opposingConsequents=((positive, negative),))

    assert (left.modelId, left.sampleId, right.sampleId) == ("signed/v1", "left", "right")
    assert left.inputs == (("x", 0), ("unused", Fraction(1, 2)))
    assert right.inputs == (("x", 1), ("unused", Fraction(1, 2)))
    assert left.inputGrades == (
        InputGrade("x", "left", 0, 1), InputGrade("x", "right", 0, 0),
        InputGrade("unused", "left", Fraction(1, 2), Fraction(1, 2)),
        InputGrade("unused", "right", Fraction(1, 2), Fraction(1, 2)),
    )
    assert right.inputGrades[:2] == (InputGrade("x", "left", 1, 0), InputGrade("x", "right", 1, 1))
    assert left.rules == (
        RuleEvidence("positive", positive, 1, Fraction(1, 4), Fraction(1, 4), None, 1, Fraction(1, 2), Fraction(1, 2), 1),
        RuleEvidence("negative", negative, 1, Fraction(1, 4), Fraction(1, 4), None, -1, Fraction(1, 2), Fraction(-1, 2), -1),
        RuleEvidence("zero-2", zero, 0, 1, 0, None, 0, 0, 0, 0),
        RuleEvidence("zero-1", zero, 0, 1, 0, None, 0, 0, 0, 0),
    )
    assert right.rules == (
        RuleEvidence("positive", positive, 0, Fraction(1, 4), 0, None, 1, 0, 0, 0),
        RuleEvidence("negative", negative, 0, Fraction(1, 4), 0, None, -1, 0, 0, 0),
        RuleEvidence("zero-2", zero, 1, 1, 1, None, 0, Fraction(1, 2), 0, 0),
        RuleEvidence("zero-1", zero, 1, 1, 1, None, 0, Fraction(1, 2), 0, 0),
    )
    assert (left.status, left.output, left.message, right.status, right.output, right.message) == ("ok", 0, None, "ok", 0, None)
    assert (left.integrationDomain, left.centroidPolicy, left.samplePoints, left.consequentGrades, left.aggregateGrades) == (None,) * 5
    assert pair.left is left and pair.right is right
    assert pair.changedRuleIds == ("negative", "positive", "zero-1", "zero-2")
    assert pair.leftSupport == RuleSupport(Fraction(1, 2), Fraction(1, 4), ("negative", "positive"), True, ((positive, negative),))
    assert pair.rightSupport == RuleSupport(Fraction(2), 1, ("zero-1", "zero-2"), False, ())
    assert (pair.absoluteTolerance, pair.relativeTolerance, pair.outputDistance, pair.outputTolerance) == (0, 0, 0, 0)
    assert pair.similarOutput is True and pair.masksDifferentEvidence is True
    assert pair.sampledAggregateL1 is None and pair.maximumSampledGradeDifference is None
    assert CompareRuleEvidence(left, right).leftSupport.opposingConsequents is None
    assert left.output == model.Evaluate(leftInputs).value
    assert right.output == model.Evaluate(rightInputs).value

    audit = AuditRules(model, dataset=(("left", leftInputs), ("right", rightInputs)))
    assert tuple((sample.sampleId, sample.status, sample.output) for sample in audit.samples) == (
        ("left", "ok", left.output), ("right", "ok", right.output),
    )


def test_EqualMamdaniCentroidsHaveDifferentGroupAndAggregateSamples():
    """Check every sampled layer and both geometric distances by hand."""

    model = _Mamdani()
    settings = {"modelId": "shape/v1", "integrationDomain": WINDOW, "sampleCount": 5}
    left = ObserveRuleEvidence(model, {"x": 0}, sampleId="outer", **settings)
    right = ObserveRuleEvidence(model, {"x": 1}, sampleId="center", **settings)
    pair = CompareRuleEvidence(left, right, opposingConsequents=(("left", "right"),))
    half = Fraction(1, 2)
    leftGrades = (1, half, 0, 0, 0)
    rightGrades = (0, 0, 0, half, 1)
    centerGrades = (0, half, 1, half, 0)
    zero = (0,) * 5

    assert left.samplePoints == right.samplePoints == (-1, -half, 0, half, 1)
    assert left.rules == (
        RuleEvidence("right-outer", "right", 1, 1, 1, rightGrades),
        RuleEvidence("left-outer", "left", 1, 1, 1, leftGrades),
        RuleEvidence("center", "central", 0, 1, 0, zero),
    )
    assert right.rules == (
        RuleEvidence("right-outer", "right", 0, 1, 0, zero),
        RuleEvidence("left-outer", "left", 0, 1, 0, zero),
        RuleEvidence("center", "central", 1, 1, 1, centerGrades),
    )
    assert left.consequentGrades == (("right", rightGrades), ("left", leftGrades), ("central", zero))
    assert right.consequentGrades == (("right", zero), ("left", zero), ("central", centerGrades))
    assert left.aggregateGrades == (1, half, 0, half, 1)
    assert right.aggregateGrades == centerGrades
    assert pair.changedRuleIds == ("center", "left-outer", "right-outer")
    assert pair.leftSupport == RuleSupport(Fraction(2), 1, ("left-outer", "right-outer"), None, (("left", "right"),))
    assert pair.rightSupport == RuleSupport(Fraction(1), 1, ("center",), None, ())
    assert left.output == right.output == model.Evaluate({"x": 0}, WINDOW).value == model.Evaluate({"x": 1}, WINDOW).value == 0
    assert pair.outputDistance == 0 and pair.masksDifferentEvidence is True
    assert pair.sampledAggregateL1 == 1 and pair.maximumSampledGradeDifference == 1


def test_SaturationAndDuplicateConsequencesKeepDistinctRuleEvidence():
    """Report changing product activations under a saturated grouped output."""

    basic = _Mamdani()
    model = replace(basic, activation=TNormPolicy("algebraic"), aggregation=SNormPolicy("boundary"), rules=(
        MamdaniRule("varying", TermCondition("x", "right"), "central"),
        MamdaniRule("stable", TermCondition("x", "left"), "central"),
        MamdaniRule("duplicate", TermCondition("x", "left"), "central"),
    ))
    settings = {"modelId": "saturation", "integrationDomain": WINDOW, "sampleCount": 3}
    left = ObserveRuleEvidence(model, {"x": 0}, sampleId=1, **settings)
    right = ObserveRuleEvidence(model, {"x": Fraction(1, 2)}, sampleId=2, **settings)
    pair = CompareRuleEvidence(left, right, opposingConsequents=())

    assert left.rules[0].activatedGrades == (0, 0, 0)
    assert right.rules[0].activatedGrades == (0, Fraction(1, 2), 0)
    assert left.consequentGrades == right.consequentGrades == (("central", (0, 1, 0)),)
    assert left.aggregateGrades == right.aggregateGrades == (0, 1, 0)
    assert pair.changedRuleIds == ("duplicate", "stable", "varying")
    assert pair.sampledAggregateL1 == 0 and pair.masksDifferentEvidence is True
    assert pair.leftSupport.opposingConsequents == pair.rightSupport.opposingConsequents == ()

    with pytest.raises(InvalidParameterError, match="distinct known"):
        CompareRuleEvidence(left, right, opposingConsequents=(("central", "central"),))


def test_RepeatedCoordinatesAndReorderedIdentifiersAreAligned():
    """Keep row IDs distinct and compare by exact rule identity."""

    model = _Sugeno()
    left = ObserveRuleEvidence(model, {"x": 1, "unused": 0}, modelId="same", sampleId="first")
    right = ObserveRuleEvidence(model, {"unused": 0, "x": 1}, modelId="same", sampleId="second")
    reordered = replace(right, rules=tuple(reversed(right.rules)))
    pair = CompareRuleEvidence(left, reordered)

    assert (pair.left.sampleId, pair.right.sampleId) == ("first", "second")
    assert pair.left.inputs == pair.right.inputs
    assert pair.changedRuleIds == () and pair.masksDifferentEvidence is False

    with pytest.raises(FrozenInstanceError):
        left.output = 5


@pytest.mark.parametrize("corruption", ["missing", "duplicate", "alien", "consequent", "absent", "fake-numerical"])
def test_ComparisonRejectsMalformedRuleIdentityRecordsOnEitherSide(corruption):
    """Reject absent, repeated or substituted rule identities symmetrically."""

    model = _Sugeno()
    observation = ObserveRuleEvidence(model, {"x": 1, "unused": 0}, modelId="same", sampleId="original")
    rules = observation.rules
    assert rules is not None
    variants = {
        "missing": rules[1:],
        "duplicate": (*rules[:-1], rules[0]),
        "alien": (replace(rules[0], ruleId="not-a-model-rule"), *rules[1:]),
        "consequent": (replace(rules[0], consequentId=rules[1].consequentId), *rules[1:]),
        "absent": None,
        "fake-numerical": None,
    }
    corrupt = replace(observation, rules=variants[corruption])

    if corruption == "fake-numerical":
        corrupt = replace(corrupt, status="numerical", output=None, message="missing rules")

    for left, right in ((corrupt, observation), (observation, corrupt)):
        with pytest.raises(InvalidParameterError, match="rule|consequent"):
            CompareRuleEvidence(left, right)


@pytest.mark.parametrize("errorType", [NumericalError, UndefinedResultError])
def test_ExtraMamdaniSamplesPropagateCallbackErrors(errorType):
    """Keep a callback failure at a new grid point separate from scalar status."""

    def Membership(coordinate):
        """Return a constant membership except at one diagnostic-only coordinate."""

        if coordinate == Fraction(1, 3):
            raise errorType("diagnostic-only coordinate")

        return 1

    output = FuzzyVariable("output", (LinguisticTerm("constant", ScalarFuzzySet(UNIT, Membership)),))
    model = replace(_Mamdani(), output=output, rules=(MamdaniRule("active", TermCondition("x", "left"), "constant"),))
    window = IntegrationDomain(0, 1)
    coarse = ObserveRuleEvidence(model, {"x": 0}, modelId="constant", sampleId="coarse", integrationDomain=window, sampleCount=3)

    assert coarse.status == "ok" and coarse.output == model.Evaluate({"x": 0}, window).value == 0.5

    with pytest.raises(errorType, match="diagnostic-only coordinate"):
        ObserveRuleEvidence(model, {"x": 0}, modelId="constant", sampleId="fine", integrationDomain=window, sampleCount=4)


@pytest.mark.parametrize("errorType, status", [(NumericalError, "numerical"), (UndefinedResultError, "undefined")])
def test_ActualScalarFailureRetainsAvailableMamdaniSamples(errorType, status):
    """Keep established weights and samples when the native centroid fails."""

    def Membership(coordinate):
        """Return a constant membership except at one quadrature point."""

        if coordinate == Fraction(1, 4):
            raise errorType("scalar quadrature coordinate")

        return 1

    output = FuzzyVariable("output", (LinguisticTerm("constant", ScalarFuzzySet(UNIT, Membership)),))
    model = replace(_Mamdani(), output=output, rules=(MamdaniRule("active", TermCondition("x", "left"), "constant"),))
    window = IntegrationDomain(0, 1)

    with pytest.raises(errorType, match="scalar quadrature coordinate"):
        model.Evaluate({"x": 0}, window)

    observation = ObserveRuleEvidence(model, {"x": 0}, modelId="constant", sampleId=1, integrationDomain=window, sampleCount=3)
    pair = CompareRuleEvidence(observation, observation)

    assert (observation.status, observation.output, observation.message) == (status, None, "scalar quadrature coordinate")
    assert observation.aggregateGrades == (1, 1, 1)
    assert pair.changedRuleIds == () and pair.sampledAggregateL1 == 0
    assert pair.outputDistance is None


@pytest.mark.parametrize("other", ["model", "modelId", "kind", "domain", "grid"])
def test_ComparisonRejectsIncompatibleProvenanceAndSampling(other):
    """Require matching model identity and an identical centroid and sampling setup."""

    model = _Mamdani()
    left = ObserveRuleEvidence(model, {"x": 0}, modelId="one", sampleId=0, integrationDomain=WINDOW, sampleCount=5)

    if other == "kind":
        right = ObserveRuleEvidence(_Sugeno(), {"x": 0, "unused": 0}, modelId="one", sampleId=1)

    else:
        right = ObserveRuleEvidence(
            _Mamdani() if other == "model" else model, {"x": 0}, modelId="two" if other == "modelId" else "one", sampleId=1,
            integrationDomain=IntegrationDomain(-1, 0) if other == "domain" else WINDOW,
            sampleCount=3 if other == "grid" else 5,
        )

    with pytest.raises(InvalidParameterError, match="same model|identical scalar"):
        CompareRuleEvidence(left, right)


def test_NoFiringUndefinedAndNumericalOutcomesRemainDistinct():
    """Keep known firings and zero shapes separate from unavailable evidence."""

    model = replace(_Mamdani(), rules=(MamdaniRule("empty", TermCondition("x", "right"), "empty"),))
    settings = {"modelId": "empty", "integrationDomain": WINDOW, "sampleCount": 3}
    noFiring = ObserveRuleEvidence(model, {"x": 0}, sampleId=0, **settings)
    undefined = ObserveRuleEvidence(model, {"x": 1}, sampleId=1, **settings)
    pair = CompareRuleEvidence(noFiring, undefined, weakSupportThreshold=Fraction(1, 2))
    numericModel = replace(model, rules=(replace(model.rules[0], weight=5e-324),))
    numerical = ObserveRuleEvidence(numericModel, {"x": 0.5}, sampleId=0, **settings)

    assert (noFiring.status, noFiring.output, noFiring.aggregateGrades) == ("no-firing", None, None)
    assert (undefined.status, undefined.output, undefined.aggregateGrades) == ("undefined", None, (0, 0, 0))
    assert pair.leftSupport == RuleSupport(Fraction(0), 0, (), None, None)
    assert pair.rightSupport == RuleSupport(Fraction(1), 1, ("empty",), False, None)
    assert pair.changedRuleIds == ("empty",)
    assert (pair.outputDistance, pair.similarOutput, pair.masksDifferentEvidence, pair.sampledAggregateL1) == (None,) * 4
    assert (numerical.status, numerical.output, numerical.rules) == ("numerical", None, None)
    assert "underflow" in numerical.message
    knownRules = ObserveRuleEvidence(numericModel, {"x": 0}, sampleId=2, **settings)
    unavailable = CompareRuleEvidence(numerical, knownRules)
    assert unavailable.changedRuleIds is None and unavailable.leftSupport is None
    assert unavailable.rightSupport == RuleSupport(Fraction(0), 0, (), None, None)

    for coordinate in (0, 1):
        with pytest.raises(UndefinedResultError):
            model.Evaluate({"x": coordinate}, WINDOW)

    with pytest.raises(NumericalError, match="underflow"):
        numericModel.Evaluate({"x": 0.5}, WINDOW)


def test_ScalarProximityUsesExactAbsoluteOrRelativeBoundary():
    """Apply the documented maximum tolerance without rounding recorded samples."""

    model = SugenoModel((_Input("x"),), (
        SugenoRule("affine", TermCondition("x", "right"), AffineConsequent(0, (("x", 1),))),
    ), POLICY, UNIT)
    left = ObserveRuleEvidence(model, {"x": Fraction(1, 2)}, modelId="linear", sampleId=0)
    right = ObserveRuleEvidence(model, {"x": 1}, modelId="linear", sampleId=1)
    absolute = CompareRuleEvidence(left, right, absoluteTolerance=Fraction(1, 2))
    relative = CompareRuleEvidence(left, right, relativeTolerance=Fraction(1, 2))
    outside = CompareRuleEvidence(left, right, absoluteTolerance=Fraction(49, 100), relativeTolerance=Fraction(49, 100))

    assert absolute.outputDistance == absolute.outputTolerance == relative.outputTolerance == Fraction(1, 2)
    assert absolute.masksDifferentEvidence is True and relative.masksDifferentEvidence is True
    assert outside.similarOutput is False and outside.masksDifferentEvidence is False


@pytest.mark.parametrize("sampleCount", [1, 1026, True, 2.5])
def test_MamdaniRejectsUnboundedOrMalformedGrids(sampleCount):
    """Validate the sampling budget before evaluating a model."""

    with pytest.raises((InvalidParameterError, InvalidParameterTypeError), match="sampleCount"):
        ObserveRuleEvidence(_Mamdani(), {"x": 0}, modelId="budget", sampleId=1, integrationDomain=WINDOW, sampleCount=sampleCount)


def test_InvalidOppositionAndToleranceAreRejected():
    """Reject unknown or duplicate opponents and malformed thresholds."""

    model = _Mamdani()
    observation = ObserveRuleEvidence(model, {"x": 0}, modelId="shape", sampleId=0, integrationDomain=WINDOW, sampleCount=3)

    for relation in ((('left', 'unknown'),), (('left', 'right'), ('right', 'left'))):
        with pytest.raises(InvalidParameterError, match="unique pairs"):
            CompareRuleEvidence(observation, observation, opposingConsequents=relation)

    with pytest.raises(InvalidParameterError, match="non-negative"):
        CompareRuleEvidence(observation, observation, absoluteTolerance=-1)

    with pytest.raises(InvalidParameterError, match="closed interval"):
        CompareRuleEvidence(observation, observation, weakSupportThreshold=2)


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


def test_ComparisonRejectsLossyTolerancesAndNonRealIdentifiers():
    """A rounded threshold or Python numeric alias cannot authorize a comparison."""

    model = _Sugeno()
    sample = ObserveRuleEvidence(model, {"x": 0, "unused": 0.5}, modelId="test", sampleId=1)
    below = _FloatOnlyReal(Fraction(1, 2) - Fraction(1, 2 ** 80))
    assert CompareRuleEvidence(sample, sample, absoluteTolerance=_FloatOnlyReal(0)).similarOutput

    with pytest.raises(InvalidParameterError, match="exactly"):
        CompareRuleEvidence(sample, sample, absoluteTolerance=below)

    for invalid in (True, 1 + 0j):
        with pytest.raises(InvalidParameterTypeError):
            CompareRuleEvidence(sample, sample, opposingConsequents=(((invalid, ()), (Fraction(0), ())),))
