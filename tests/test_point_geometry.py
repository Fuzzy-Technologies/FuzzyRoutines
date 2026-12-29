# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent geometry and integral checks for point-defined memberships."""

from fractions import Fraction

import pytest

from fuzzyroutines import (
    AlphaCut, Centroid, CentroidPolicy, ContinuousInterval, ContinuousUniverse, DeriveProperties,
    DiscreteUniverse, Height, IntegrationDomain, ScalarFuzzySet,
)
from fuzzyroutines._point_geometry import _PieceMoments, _PointPieces
from fuzzyroutines.exceptions import InvalidDomainError, InvalidParameterError, InvalidParameterTypeError, UndefinedResultError
from fuzzyroutines.point_membership import DiscreteMembershipTable, PiecewiseLinearMembership


def test_PointTablePropertiesAndCutsRemainDiscrete():
    """Keep the declared points, gaps, and singleton masses distinct from segment area."""

    table = DiscreteMembershipTable(((-4, 0), (2, Fraction(1, 2)), (11, 1)))
    fuzzySet = ScalarFuzzySet(table.universe, table)
    properties = DeriveProperties(table, table.universe)
    assert properties.isExact and properties.height == 1
    assert properties.positiveSupport.points == (2, 11)
    assert properties.supportClosure == properties.positiveSupport
    assert properties.core.points == (11,)
    assert properties.boundary.points == (2,)
    assert AlphaCut(fuzzySet, Fraction(1, 2)).points == (2, 11)
    assert AlphaCut(fuzzySet, 0).points == (-4, 2, 11)

    singleton = DiscreteMembershipTable(((11, Fraction(1, 4)),))
    assert DeriveProperties(singleton, singleton.universe).positiveSupport.points == (11,)
    assert AlphaCut(ScalarFuzzySet(singleton.universe, singleton), Fraction(1, 4)).points == (11,)

    with pytest.raises(InvalidParameterTypeError, match="continuous centroid requires"):
        Centroid(fuzzySet, IntegrationDomain(-4, 11))

    with pytest.raises(InvalidDomainError, match="declared table point"):
        DeriveProperties(table, DiscreteUniverse((2, 7)))


def test_PointPropertiesMergeSupportClosureButKeepAnInteriorZeroGap():
    """Retain the zero knot as a hole in positive support and keep clipped plateaus."""

    curve = PiecewiseLinearMembership(((0, 0), (2, 1), (5, 1), (6, 0), (8, 1), (9, 0)))
    universe = ContinuousUniverse(1, 8)
    fuzzySet = ScalarFuzzySet(universe, curve)
    properties = DeriveProperties(curve, universe)
    assert properties.isExact and properties.height == Height(fuzzySet) == 1
    assert properties.positiveSupport.intervals == (ContinuousInterval(1, 6), ContinuousInterval(6, 8))
    assert properties.supportClosure.intervals == (ContinuousInterval(1, 8),)
    assert properties.core.intervals == (ContinuousInterval(2, 5, True, True),)
    assert properties.boundary.intervals == (
        ContinuousInterval(1, 2), ContinuousInterval(5, 6), ContinuousInterval(6, 8),
    )
    assert AlphaCut(fuzzySet, Fraction(1, 2), continuous=True).intervals == (
        ContinuousInterval(1, Fraction(11, 2), False, True), ContinuousInterval(7, 8, True, False),
    )
    assert AlphaCut(fuzzySet, 1, continuous=True) == properties.core
    assert AlphaCut(fuzzySet, 0, continuous=True).intervals == (ContinuousInterval(1, 8),)


def test_PointGradeOneAtAnExcludedEndpointIsASupremumWithoutACore():
    """Keep endpoint limits as height evidence without adding excluded points."""

    curve = PiecewiseLinearMembership(((0, 0), (2, 1)))
    universe = ContinuousUniverse(0, 2, True, False)
    properties = DeriveProperties(curve, universe)
    assert properties.height == 1
    assert properties.core.isEmpty
    assert properties.supportClosure.intervals == (ContinuousInterval(0, 2, True, False),)
    assert AlphaCut(ScalarFuzzySet(universe, curve), 1, continuous=True).isEmpty


@pytest.mark.parametrize("boundary", ("zero", "clamp"))
def test_PointBoundaryExtensionPreservesJumpsOrUnboundedPlateaus(boundary):
    """Derive exact regions using the declared behavior outside the closed knots."""

    curve = PiecewiseLinearMembership(((0, Fraction(1, 2)), (2, 1)), boundary=boundary)
    universe = ContinuousUniverse()
    fuzzySet = ScalarFuzzySet(universe, curve)
    properties = DeriveProperties(curve, universe)
    if boundary == "zero":
        assert properties.positiveSupport.intervals == (ContinuousInterval(0, 2, True, True),)
        assert properties.boundary.intervals == (ContinuousInterval(0, 2, True, False),)
        assert properties.core.intervals == (ContinuousInterval(2, 2, True, True),)
        assert AlphaCut(fuzzySet, Fraction(1, 2), continuous=True) == properties.positiveSupport

    else:
        assert properties.positiveSupport.intervals == (ContinuousInterval(),)
        assert properties.boundary.intervals == (ContinuousInterval(None, 2, False, False),)
        assert properties.core.intervals == (ContinuousInterval(2, None, True, False),)

    assert properties.supportClosure == properties.positiveSupport
    assert AlphaCut(fuzzySet, 0, continuous=True).intervals == (ContinuousInterval(),)


def test_PointMomentsMatchIndependentIntegralsOnNonuniformTruncatedPieces():
    """Integrate x/2, 1 and 6-x independently across a truncated window."""

    curve = PiecewiseLinearMembership(((0, 0), (2, 1), (5, 1), (6, 0)))
    window = ContinuousUniverse(1, Fraction(11, 2), True, True)
    pieces = _PointPieces(curve, window)
    assert tuple(map(_PieceMoments, pieces)) == (
        (Fraction(3, 4), Fraction(7, 6)),
        (Fraction(3), Fraction(21, 2)),
        (Fraction(3, 8), Fraction(47, 24)),
    )
    fullSet = ScalarFuzzySet(ContinuousUniverse(0, 6, True, True), curve)
    policy = CentroidPolicy(maximumDepth=0)
    assert Centroid(fullSet, IntegrationDomain(0, 6), policy) == Fraction(29, 9)
    assert Centroid(fullSet, IntegrationDomain(1, Fraction(11, 2)), policy) == Fraction(109, 33)


@pytest.mark.parametrize(("boundary", "expected"), (("zero", Fraction(10, 9)), ("clamp", Fraction(40, 27))))
def test_PointCentroidIncludesOnlyTheSelectedExtensionMass(boundary, expected):
    """Use the interior trapezoid and constant exterior densities selected by policy."""

    curve = PiecewiseLinearMembership(((0, Fraction(1, 2)), (2, 1)), boundary=boundary)
    fuzzySet = ScalarFuzzySet(ContinuousUniverse(), curve)
    assert Centroid(fuzzySet, IntegrationDomain(-2, 4), CentroidPolicy(maximumDepth=0)) == expected


def test_PointCentroidTreatsAPositiveIsolatedKnotAsZeroArea():
    """Keep a closed positive point in the exact region while its area stays zero."""

    curve = PiecewiseLinearMembership(((0, 1), (2, 0)), boundary="zero")
    universe = ContinuousUniverse(-2, 0, True, True)
    fuzzySet = ScalarFuzzySet(universe, curve)
    assert DeriveProperties(curve, universe).positiveSupport.intervals == (ContinuousInterval(0, 0, True, True),)
    assert AlphaCut(fuzzySet, 1, continuous=True).intervals == (ContinuousInterval(0, 0, True, True),)

    with pytest.raises(UndefinedResultError, match="zero membership area"):
        Centroid(fuzzySet, IntegrationDomain(-2, 0))


def test_ZeroPointCurveHasNoSupportOrArea():
    """Preserve an empty positive region and reject defuzzification without mass."""

    curve = PiecewiseLinearMembership(((0, 0), (2, 0)))
    universe = ContinuousUniverse(0, 2, True, True)
    fuzzySet = ScalarFuzzySet(universe, curve)
    assert DeriveProperties(curve, universe).positiveSupport.isEmpty
    assert AlphaCut(fuzzySet, 0.5, continuous=True).isEmpty

    with pytest.raises(UndefinedResultError, match="zero membership area"):
        Centroid(fuzzySet, IntegrationDomain(0, 2))


def test_PointGeometryKeepsAdjacentLargeIntegersAndFractionalCrossings():
    """Retain exact edge locations even where binary64 merges distinct coordinates."""

    base = 2**53
    curve = PiecewiseLinearMembership(((base, 0), (base + 1, 1), (base + 3, 0)))
    universe = ContinuousUniverse(base, base + 3, True, True)
    fuzzySet = ScalarFuzzySet(universe, curve)
    assert AlphaCut(fuzzySet, Fraction(1, 2), continuous=True).intervals == (
        ContinuousInterval(base + Fraction(1, 2), base + 2, True, True),
    )
    assert Centroid(fuzzySet, IntegrationDomain(base, base + 3)) == base + Fraction(4, 3)


def test_PointGeometryDoesNotPromoteMixedIntegerAndNumpyCoordinateComparisons():
    """Honor exact point identity when NumPy would round an adjacent Python integer."""

    np = pytest.importorskip("numpy")
    base = 2**53
    first = np.float64(base)
    table = DiscreteMembershipTable(((first, 1), (base + 1, 1)))
    fuzzyTable = ScalarFuzzySet(table.universe, table)
    cut = AlphaCut(fuzzyTable, 1)
    assert cut.points == DeriveProperties(table, table.universe).core.points == table.universe.points
    assert cut.Contains(base + 1) and not cut.Contains(base + 2)

    curve = PiecewiseLinearMembership(((first, 0), (base + 1, 1), (base + 2, 0)))
    universe = ContinuousUniverse(first, np.float64(base + 2), True, True)
    bounded = IntegrationDomain(first, base + 1)
    assert bounded.Contains(base + 1) and not bounded.Contains(base + 2)
    assert Centroid(ScalarFuzzySet(universe, curve), bounded) == base + Fraction(2, 3)


def test_ErrorBoundaryRequiresTheAnalyzedDomainToStayWithinTheKnots():
    """Reject undefined external coordinates without rejecting a valid inner window."""

    curve = PiecewiseLinearMembership(((0, 0), (2, 1)))
    universe = ContinuousUniverse(-1, 3, True, True)
    fuzzySet = ScalarFuzzySet(universe, curve)

    with pytest.raises(InvalidDomainError, match="outside the closed knot interval"):
        DeriveProperties(curve, universe)

    with pytest.raises(InvalidDomainError, match="outside the closed knot interval"):
        AlphaCut(fuzzySet, 0, continuous=True)

    with pytest.raises(InvalidDomainError, match="outside the closed knot interval"):
        Centroid(fuzzySet, IntegrationDomain(-1, 2))

    assert Centroid(fuzzySet, IntegrationDomain(0, 2)) == Fraction(4, 3)


def test_ExactContinuousCutRejectsAnOverriddenSetEvaluator():
    """Fail closed when the declared points no longer specify the actual set grades."""

    class CustomSet(ScalarFuzzySet):
        """Provide a uniform grade unrelated to the point membership."""

        def Membership(self, coordinate):
            """Return a constant grade independent of the declared source."""

            return 0.5

    curve = PiecewiseLinearMembership(((0, 0), (2, 1)))
    fuzzySet = CustomSet(ContinuousUniverse(0, 2, True, True), curve)

    with pytest.raises(InvalidParameterTypeError, match="built-in piecewise-linear membership"):
        AlphaCut(fuzzySet, 0.5, continuous=True)

    with pytest.raises(InvalidParameterError, match="exact continuous height is unavailable"):
        Height(fuzzySet)

    assert Centroid(fuzzySet, IntegrationDomain(0, 2)) == 1


def test_ExactPointGeometryRejectsACustomUniverseWithAnInteriorGap():
    """Reject closed endpoint evidence when membership excludes interior coordinates."""

    class GapUniverse(ContinuousUniverse):
        """A nominally closed interval whose membership has an interior hole."""

        def Contains(self, coordinate):
            """Exclude the interval around the declared grade-one knot."""

            return super().Contains(coordinate) and not Fraction(1, 2) < coordinate < Fraction(3, 2)

    curve = PiecewiseLinearMembership(((0, 0), (1, 1), (2, 0)))
    universe = GapUniverse(0, 2, True, True)
    fuzzySet = ScalarFuzzySet(universe, curve)
    domain = IntegrationDomain(0, 2)
    assert universe.Contains(0) and universe.Contains(2) and not universe.Contains(1)

    with pytest.raises(InvalidDomainError):
        fuzzySet.Membership(1)

    with pytest.raises(InvalidParameterTypeError, match="standard continuous universe membership"):
        DeriveProperties(curve, universe)

    with pytest.raises(InvalidParameterTypeError, match="standard continuous universe membership"):
        Height(fuzzySet)

    with pytest.raises(InvalidParameterTypeError, match="standard continuous universe membership"):
        AlphaCut(fuzzySet, 1, continuous=True)

    with pytest.raises(InvalidParameterTypeError, match="standard continuous universe membership"):
        Centroid(fuzzySet, domain)


def test_ExactPointCentroidRequiresAnUnmodifiedIntegrationDomainContract():
    """A replacement continuous window must represent the original closed domain."""

    class GapDomain(IntegrationDomain):
        """Exclude the center of the declared integration interval."""

        def Contains(self, coordinate):
            """Delegate endpoint validation and exclude the coordinate at one."""

            return super().Contains(coordinate) and coordinate != 1

    class UncheckedDomain(IntegrationDomain):
        """Permit a window whose bounds extend outside the input universe."""

        def ValidateWithin(self, universe):
            """Skip the standard endpoint validation."""

            return self

    curve = PiecewiseLinearMembership(((0, 0), (1, 1), (2, 0)), boundary="zero")
    fuzzySet = ScalarFuzzySet(ContinuousUniverse(0, 2, True, True), curve)

    for domain in (GapDomain(0, 2), UncheckedDomain(-1, 2)):
        with pytest.raises(InvalidParameterTypeError, match="standard closed integration-domain membership"):
            Centroid(fuzzySet, domain)


def test_ExactPointGeometryAcceptsInheritedStandardMembership():
    """Preserve inherited membership when the interval contracts are unchanged."""

    class InheritedUniverse(ContinuousUniverse):
        """Inherit the standard endpoint and membership rules."""

    class InheritedDomain(IntegrationDomain):
        """Inherit the standard closed integration-domain rules."""

    curve = PiecewiseLinearMembership(((0, 0), (1, 1), (2, 0)))
    universe = InheritedUniverse(0, 2, True, True)
    fuzzySet = ScalarFuzzySet(universe, curve)
    assert Height(fuzzySet) == 1
    assert AlphaCut(fuzzySet, 1, continuous=True) == DeriveProperties(curve, universe).core
    assert Centroid(fuzzySet, InheritedDomain(0, 2)) == 1
