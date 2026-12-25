# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent closed-form witnesses for real Mamdani output envelopes."""

from dataclasses import replace
from fractions import Fraction
from math import nextafter

import pytest

from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy, ScalarFuzzySet,
    SNormPolicy, TNormPolicy, Trapezoid, Triangle,
)
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.exceptions import InvalidParameterError, UndefinedResultError
from fuzzyroutines.inference import FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, TermCondition
from fuzzyroutines.point_membership import PiecewiseLinearMembership


_UNIVERSE = ContinuousUniverse(0, 10, True, True)
_ALTERNATIVES = ("som", "mom", "lom")


def _Mamdani(consequents, *, activation="logic", aggregation="logic", setType=ScalarFuzzySet):
    """Fire the declared consequents with exact supplied rule strengths."""

    constant = PiecewiseLinearMembership(((0, 1), (1, 1)))
    antecedent = LinguisticTerm("On", ScalarFuzzySet(ContinuousUniverse(0, 1, True, True), constant))
    inputs = (FuzzyVariable("Signal", (antecedent,)),)
    terms = tuple(LinguisticTerm(name, setType(_UNIVERSE, membership)) for name, membership, _ in consequents)
    rules = tuple(MamdaniRule(name, TermCondition("Signal", "On"), name, strength)
                  for name, _, strength in consequents)
    policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))

    return MamdaniModel(inputs, FuzzyVariable("Response", terms), rules, policy, TNormPolicy(activation), SNormPolicy(aggregation))


def _CrossingTriangles():
    """Place the rising and falling limbs so aggregation crosses inside a segment."""

    return ("Left", Triangle(0, 2, 4), Fraction(1, 2)), ("Right", Triangle(1, 4, 6), Fraction(3, 4))


def test_MinimumClippedEnvelopeBisectsAfterAnInteriorCrossing():
    """The plateau after the crossing contains the independently computed half-area."""

    result = _Mamdani(_CrossingTriangles()).Evaluate({"Signal": 0})
    fused = result.outputSet
    window = IntegrationDomain(0, 6)
    assert result.value is None
    assert tuple(rule.firingStrength for rule in result.rules) == (Fraction(1, 2), Fraction(3, 4))
    assert tuple(fused.Membership(x) for x in (2, Fraction(5, 2), 3)) == pytest.approx((0.5, 0.5, 2 / 3))

    # Envelope areas after splitting at 1, 5/2, 13/4 and 9/2 are
    # 1/4, 3/4, 15/32, 15/16 and 9/16. At 13/4 the total is 47/32,
    # one sixty-fourth short of half the total area of 95/32.
    crossing = Defuzzify(fused, "bisector", window)
    assert isinstance(crossing, Fraction) and crossing == Fraction(157, 48)
    assert tuple(Defuzzify(fused, method, window) for method in _ALTERNATIVES) == (
        Fraction(13, 4), Fraction(31, 8), Fraction(9, 2),
    )


def test_ProductScaledEnvelopeBisectsAnAffineCumulativeArea():
    """Check the curved area root using a rational residual, independent of any sample grid."""

    result = _Mamdani(_CrossingTriangles(), activation="algebraic").Evaluate({"Signal": 0})
    fused = result.outputSet
    window = IntegrationDomain(0, 6)
    assert tuple(fused.Membership(x) for x in (2, Fraction(5, 2), 3, 4)) == (0.5, 0.375, 0.5, 0.75)
    assert tuple(Defuzzify(fused, method, window) for method in _ALTERNATIVES) == (4, 4, 4)
    crossing = Defuzzify(fused, "bisector", window)
    assert isinstance(crossing, Fraction)
    assert 3 < crossing < Fraction(7, 2)

    # Envelope segment areas are 1/2, 7/32, 27/32 and 3/4. Half the
    # total leaves 7/16 after the first two pieces. The next piece has
    # density (x-1)/4, so half-area must satisfy (x-1)^2 = 23/4.
    assert abs((crossing - 1)**2 - Fraction(23, 4)) < Fraction(1, 2**61)


def test_MaximumPlateausAreUnionedBeforeWeightingTheirLengths():
    """Merge overlap, count separate plateau lengths, and ignore an isolated equal spike."""

    consequents = (
        ("First", Trapezoid(0, 1, 3, 5), 1),
        ("Overlap", Trapezoid(1, 2, 4, 6), 1),
        ("Other", Trapezoid(6, 7, 8, 9), 1),
        ("Isolated", Triangle(5, 6, 7), 1),
    )
    window = IntegrationDomain(0, 9)

    for order in (consequents, tuple(reversed(consequents))):
        fused = _Mamdani(order).Evaluate({"Signal": 0}).outputSet
        assert fused.Membership(6) == 1
        assert tuple(Defuzzify(fused, method, window) for method in _ALTERNATIVES) == (1, Fraction(15, 4), 8)


@pytest.mark.parametrize(("rightStrength", "expected"), ((0.5, (2, 3, 4)), (nextafter(0.5, 1), (4, 4, 4))))
def test_MaximumTiesPreserveOneUlpDifferences(rightStrength, expected):
    """Keep equal peaks independent of rule order and distinguish the next float."""

    consequents = (("Right", Triangle(1, 4, 6), rightStrength), ("Left", Triangle(0, 2, 4), 0.5))
    window = IntegrationDomain(0, 6)

    for order in (consequents, tuple(reversed(consequents))):
        fused = _Mamdani(order, activation="algebraic").Evaluate({"Signal": 0}).outputSet
        assert tuple(Defuzzify(fused, method, window) for method in _ALTERNATIVES) == expected


@pytest.mark.parametrize(("activation", "aggregation", "message"), (
    ("boundary", "logic", "activation"), ("logic", "algebraic", "maximum aggregation"),
))
@pytest.mark.parametrize("method", ("bisector", *_ALTERNATIVES))
def test_UnsupportedEnvelopeOperatorsFailWithoutSwitchingMethods(activation, aggregation, message, method):
    """Reject unsupported operators instead of returning an approximate answer."""

    fused = _Mamdani(_CrossingTriangles(), activation=activation, aggregation=aggregation).Evaluate({"Signal": 0}).outputSet

    with pytest.raises(InvalidParameterError, match=message):
        Defuzzify(fused, method, IntegrationDomain(0, 6))


def test_UnsupportedMamdaniCallbackIsNeverSampledAsGeometry():
    """Reject an unverified consequent without running its callback on a grid."""

    def Unknown(coordinate):
        """Fail if an alternative falls back to sampling the output callback."""

        raise AssertionError(f"unexpected output sample at {coordinate}")

    fused = _Mamdani((("Unknown", Unknown, 1),)).Evaluate({"Signal": 0}).outputSet

    for method in ("bisector", *_ALTERNATIVES):
        with pytest.raises(InvalidParameterError):
            Defuzzify(fused, method, IntegrationDomain(0, 6))


@pytest.mark.parametrize("operator", ("activation", "aggregation"))
def test_MamdaniGeometryRejectsAnOverriddenOperator(operator):
    """A supported family name cannot establish an overridden operation's geometry."""

    class UniformActivation(TNormPolicy):
        """Replace clipping with a fixed positive grade."""

        def Evaluate(self, strength, grade):
            """Return a constant independent of the strength and membership."""

            return 0.5

    class MinimumAggregation(SNormPolicy):
        """Replace maximum aggregation with minimum."""

        def Evaluate(self, current, grade):
            """Leave the aggregate at the zero initial grade."""

            return min(current, grade)

    overrides = {"activation": UniformActivation("logic")} if operator == "activation" else {
        "aggregation": MinimumAggregation("logic"),
    }
    model = replace(_Mamdani(_CrossingTriangles()), **overrides)
    fused = model.Evaluate({"Signal": 0}).outputSet
    assert fused.Membership(0) == fused.Membership(4) == (0.5 if operator == "activation" else 0)

    with pytest.raises(InvalidParameterError):
        Defuzzify(fused, "som", IntegrationDomain(0, 6))


@pytest.mark.parametrize("source", (Triangle(0, 1, 3), PiecewiseLinearMembership(((0, 0), (1, 1), (3, 0)), "zero")))
def test_MamdaniGeometryRejectsAnOverriddenConsequentEvaluator(source):
    """A callable's stored points cannot prove an overriding fuzzy set's shape."""

    class UniformSet(ScalarFuzzySet):
        """Replace the declared peak with a uniform positive grade."""

        def Membership(self, coordinate):
            """Return a plateau across the closed output domain."""

            return 0.5

    fused = _Mamdani((("Uniform", source, 1),), setType=UniformSet).Evaluate({"Signal": 0}).outputSet
    assert fused.Membership(0) == fused.Membership(3) == 0.5

    with pytest.raises(InvalidParameterError):
        Defuzzify(fused, "som", IntegrationDomain(0, 3))


def test_IsolatedActivatedEndpointHasMaximumButZeroContinuousArea():
    """Preserve a positive endpoint through aggregation and reject zero-area bisection."""

    spike = PiecewiseLinearMembership(((1, 0), (2, 1)), "zero")
    fused = _Mamdani((("Endpoint", spike, Fraction(1, 2)),)).Evaluate({"Signal": 0}).outputSet
    window = IntegrationDomain(2, 4)
    assert tuple(Defuzzify(fused, method, window) for method in _ALTERNATIVES) == (2, 2, 2)

    with pytest.raises(UndefinedResultError, match="zero area"):
        Defuzzify(fused, "bisector", window)
