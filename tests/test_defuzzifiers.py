# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent atom, plateau, activation and piece-integral witnesses."""

from fractions import Fraction
from math import sqrt

import pytest

from fuzzyroutines.defuzzification import Centroid, Defuzzify
from fuzzyroutines.domain import ContinuousUniverse, DiscreteUniverse, IntegrationDomain
from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError, UndefinedResultError
from fuzzyroutines.fuzzysets import ScalarFuzzySet
from fuzzyroutines.membership import Trapezoid
from fuzzyroutines.point_membership import DiscreteMembershipTable, PiecewiseLinearMembership

_METHODS = ("centroid", "bisector", "som", "mom", "lom")


def _Finite(grades):
    """Create non-uniform atoms independently of the integral implementation."""

    source = DiscreteMembershipTable(tuple(zip((0, 2, 10), grades, strict=True)))

    return ScalarFuzzySet(source.universe, source)


def _Curve(*knots):
    """Use a zero extension to expose one-sided limits at both endpoints."""

    return ScalarFuzzySet(ContinuousUniverse(), PiecewiseLinearMembership(knots, boundary="zero"))


@pytest.mark.parametrize(
    ("grades", "expected"),
    [
        ((Fraction(1, 4), 1, 1), (Fraction(16, 3), 2, 2, 6, 10)),
        ((1, 0, 1), (5, 0, 0, 5, 10)),
        ((1, Fraction(1, 2**80), 1), (Fraction(10 * 2**80 + 2, 2**81 + 1), 2, 0, 5, 10)),
    ],
)
def test_AtomicMethodsPreserveHalfMassTiesAndNarrowDifferences(grades, expected):
    """A positive middle atom can move the leftmost crossing despite float rounding."""

    assert tuple(Defuzzify(_Finite(grades), method) for method in _METHODS) == expected


def test_IntegralBisectorAndCentroidUseDifferentMeasures():
    """Compare the ramp to exact integrals and both endpoint atoms."""

    ramp = _Curve((0, 0), (2, 1))
    window = IntegrationDomain(0, 2)
    assert Defuzzify(ramp, "centroid", window) == Centroid(ramp, window) == Fraction(4, 3)
    assert float(Defuzzify(ramp, "bisector", window)) == pytest.approx(sqrt(2), abs=1e-15, rel=0)
    atoms = ScalarFuzzySet(DiscreteUniverse((0, 2)), ramp.membershipFunction)
    assert Defuzzify(atoms, "centroid") == Defuzzify(atoms, "bisector") == 2


def test_PlateauUnionIgnoresIsolatedPeakAndSurvivesTruncation():
    """An isolated tied point contributes no length to the continuous mean."""

    source = _Curve((0, 1), (1, 1), (2, 0), (3, 1), (5, 1), (7, 0), (9, 1))
    window = IntegrationDomain(0, 9)
    assert Defuzzify(source, "som", window) == 0
    assert Defuzzify(source, "mom", window) == Fraction(17, 6)
    assert Defuzzify(source, "lom", window) == 9
    assert Defuzzify(source, "mom", IntegrationDomain(1, 5)) == 4
    isolated = _Curve((0, 0), (1, 1), (3, 0), (6, 1), (9, 0))
    assert Defuzzify(isolated, "mom", window) == Fraction(7, 2)


def test_LeftmostHalfAreaAndAsymmetricPlateau():
    """The bisector stops before a gap and need not equal the centroid."""

    source = _Curve((0, 1), (2, 0), (4, 0), (6, 1))
    assert Defuzzify(source, "bisector", IntegrationDomain(0, 6)) == 2
    trapezoid = ScalarFuzzySet(ContinuousUniverse(), Trapezoid(0, 0.125, 0.5, 1))
    window = IntegrationDomain(0, 1)
    assert Defuzzify(trapezoid, "bisector", window) == Fraction(13, 32)
    assert Defuzzify(trapezoid, "mom", window) == Fraction(5, 16)
    assert Defuzzify(trapezoid, "centroid", window) == pytest.approx(37 / 88)


@pytest.mark.parametrize("method", _METHODS)
def test_EmptyMassAndPointOnlyMaximum(method):
    """Separate an attained maximum on a boundary from positive area."""

    with pytest.raises(UndefinedResultError):
        Defuzzify(_Finite((0, 0, 0)), method)

    window = IntegrationDomain(0, 1)

    with pytest.raises(UndefinedResultError):
        Defuzzify(_Curve((2, 1), (3, 0)), method, window)

    point = _Curve((1, 1), (3, 0))

    if method in ("centroid", "bisector"):
        with pytest.raises(UndefinedResultError):
            Defuzzify(point, method, window)

    else:
        assert Defuzzify(point, method, window) == 1


def test_MethodEligibilityIsExplicit():
    """An unproved callback may only use the existing integral contract."""

    window = IntegrationDomain(0, 1)
    callback = ScalarFuzzySet(ContinuousUniverse(), lambda x: 0.5)
    assert Defuzzify(callback, "centroid", window) == 0.5

    with pytest.raises(InvalidParameterTypeError):
        Defuzzify(callback, "mom")

    with pytest.raises(InvalidParameterError):
        Defuzzify(callback, "bisector", window)

    with pytest.raises(InvalidParameterError):
        Defuzzify(_Finite((1, 1, 1)), "mom", window)

    with pytest.raises(InvalidParameterError):
        Defuzzify(callback, "approximate", window)


@pytest.mark.parametrize("method", ("bisector", "som", "mom", "lom"))
def test_ExactDefuzzificationAcceptsInheritedUniverseMembership(method):
    """Use the declared interval when its membership method is inherited unchanged."""

    class InheritedUniverse(ContinuousUniverse):
        """Retain the built-in endpoint membership rules."""

    source = PiecewiseLinearMembership(((0, 0), (1, 1), (2, 0)))
    curve = ScalarFuzzySet(InheritedUniverse(0, 2, True, True), source)

    assert Defuzzify(curve, method, IntegrationDomain(0, 2)) == 1


def test_RejectOverriddenAtomGradesAndNonIntervalUniverses():
    """Validate even overridden grades and require an actual continuous interval."""

    class InvalidGradeSet(ScalarFuzzySet):
        """Override the ordinary grade validation in a discrete evaluator."""

        def Membership(self, coordinate):
            """Return grades outside the unit interval at both atoms."""

            return -1 if coordinate == 0 else 2

    class InterruptedUniverse(ContinuousUniverse):
        """Model a domain with a missing interior point."""

        def Contains(self, coordinate):
            """Exclude the peak of the test membership."""

            return super().Contains(coordinate) and coordinate != 1

    with pytest.raises(InvalidParameterError):
        Defuzzify(InvalidGradeSet(DiscreteUniverse((0, 1)), lambda x: 0.5), "centroid")

    curve = ScalarFuzzySet(InterruptedUniverse(), PiecewiseLinearMembership(((0, 0), (1, 1), (2, 0))))

    with pytest.raises(InvalidParameterError, match="requires the standard scalar evaluator"):
        Defuzzify(curve, "som", IntegrationDomain(0, 2))
