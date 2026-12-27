# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Executable contracts for exact and sampled fuzzy-set properties."""

import math
from fractions import Fraction

import pytest

from fuzzyroutines import (
    ContinuousFuzzyProperties,
    ContinuousInterval,
    ContinuousRegion,
    ContinuousUniverse,
    DeriveProperties,
    DiscreteRegion,
    DiscreteUniverse,
    IntegrationDomain,
    SampleProperties,
)
from fuzzyroutines.FuzzyRoutines import MFunction


def test_ContinuousRegionKeysDistinguishAdjacentMixedScalarSingletons():
    """Use the same exact endpoint identity for containment and region keys."""

    np = pytest.importorskip("numpy")
    offset = 2**53
    endpoint = np.float64(offset)
    interval = ContinuousInterval(endpoint, endpoint, True, True)
    adjacentInterval = ContinuousInterval(offset + 1, offset + 1, True, True)
    equivalentInterval = ContinuousInterval(offset, offset, True, True)
    region = ContinuousRegion((interval,))
    adjacentRegion = ContinuousRegion((adjacentInterval,))
    equivalentRegion = ContinuousRegion((equivalentInterval,))

    assert region.Contains(offset) and not region.Contains(offset + 1), "The NumPy endpoint is exact."
    assert adjacentRegion.Contains(offset + 1) and not adjacentRegion.Contains(offset), "The next integer is distinct."
    assert interval.left is endpoint and interval.right is endpoint, "Endpoint values retain their original scalar type."
    assert interval != adjacentInterval and adjacentInterval != interval, "Mixed scalar coercion merges distinct intervals."
    assert region != adjacentRegion and adjacentRegion != region, "Distinct singleton regions compare equal."
    assert interval == equivalentInterval and equivalentInterval == interval, "Equal endpoints depend on their value."
    assert hash(interval) == hash(equivalentInterval), "Equal intervals need identical hashes."
    assert region == equivalentRegion and equivalentRegion == region, "Region equality must follow its components."
    assert hash(region) == hash(equivalentRegion), "Equal regions need identical hashes."
    assert len({region, adjacentRegion, equivalentRegion}) == 2, "Only exactly equal keys should coalesce."
    assert {region: "base", adjacentRegion: "next"}[equivalentRegion] == "base", "Equal region keys must be interchangeable."


def test_ContinuousRegionKeyPreservesUnboundedSidesAndEndpointClosure():
    """Compare exact finite values while retaining their orientation and closure."""

    closed = ContinuousRegion((ContinuousInterval(Fraction(1, 2), None, leftClosed=True),))
    equivalent = ContinuousRegion((ContinuousInterval(0.5, None, leftClosed=True),))
    opened = ContinuousRegion((ContinuousInterval(0.5, None),))
    lower = ContinuousRegion((ContinuousInterval(None, 0.5, rightClosed=True),))

    assert closed == equivalent and hash(closed) == hash(equivalent), "The same rational coordinate has one key."
    assert closed.Contains(0.5) and not opened.Contains(0.5), "Closure controls membership at the finite boundary."
    assert closed != opened, "Region keys must retain closure flags."
    assert closed != lower, "Region keys must retain which side is unbounded."


def test_ContinuousPropertiesRejectRegionClippedAtAdjacentMixedScalarBoundary():
    """Reject a region whose exact left endpoint lies outside its universe."""

    np = pytest.importorskip("numpy")
    offset = 2**53
    region = ContinuousRegion((ContinuousInterval(np.float64(offset), offset + 2, True, True),))
    universe = ContinuousUniverse(offset + 1, offset + 3, leftClosed=True, rightClosed=True)
    empty = ContinuousRegion()

    assert region.Contains(offset) and not universe.Contains(offset), "The region extends one unit beyond the universe."

    with pytest.raises(ValueError, match="positiveSupport must lie within the declared universe"):
        ContinuousFuzzyProperties(universe, region, region, empty, empty, 1)


def test_DiscreteRegionKeysDistinguishAdjacentMixedScalarPoints():
    """Use exact coordinate identity for containment, equality, and hashing."""

    np = pytest.importorskip("numpy")
    offset = 2**53
    point = np.float64(offset)
    region = DiscreteRegion((0, point))
    adjacentRegion = DiscreteRegion((0, offset + 1))
    equivalentRegion = DiscreteRegion((Fraction(0), offset))

    assert region.points[1] is point, "The declared point retains its original scalar type."
    assert region.Contains(offset) and not region.Contains(offset + 1), "The NumPy coordinate is exact."
    assert adjacentRegion.Contains(offset + 1) and not adjacentRegion.Contains(offset), "The next integer is distinct."
    assert region != adjacentRegion and adjacentRegion != region, "Mixed scalar coercion merges distinct regions."
    assert region == equivalentRegion and equivalentRegion == region, "Region equality must compare exact point values."
    assert hash(region) == hash(equivalentRegion), "Equal regions need identical hashes."
    assert len({region, adjacentRegion, equivalentRegion}) == 2, "Only exactly equal keys should coalesce."
    assert {region: "base", adjacentRegion: "next"}[equivalentRegion] == "base", "Equal region keys must be interchangeable."


def test_TrianglePropertiesDistinguishSupportClosureCoreAndBoundary():
    """Verify that triangle properties distinguish support closure core and boundary."""

    membershipFunction = MFunction("triangle", a=0.0, b=2.0, c=1.0)

    properties = DeriveProperties(membershipFunction, ContinuousUniverse())

    assert properties.isExact, "Analytical family geometry must be marked exact."
    assert properties.positiveSupport == ContinuousRegion((ContinuousInterval(0.0, 2.0),))
    assert properties.supportClosure == ContinuousRegion(
        (ContinuousInterval(0.0, 2.0, True, True),)
    )
    assert properties.core == ContinuousRegion((ContinuousInterval(1.0, 1.0, True, True),))
    assert properties.boundary == ContinuousRegion(
        (ContinuousInterval(0.0, 1.0), ContinuousInterval(1.0, 2.0))
    )
    assert properties.height == 1.0, "A triangle containing its apex must be normal."


def test_GaussianSupportRemainsRealLineDespiteFloatingPointUnderflow():
    """Verify that gaussian support remains real line despite floating point underflow."""

    membershipFunction = MFunction("gaussian", a=0.0, b=1.0)

    properties = DeriveProperties(membershipFunction, ContinuousUniverse())

    assert membershipFunction.mju(1.0e6) == 0.0, "The regression setup must reach float underflow."
    assert properties.positiveSupport.Contains(1.0e6), (
        "Analytical Gaussian support must not be inferred from underflowed evaluations."
    )
    assert properties.supportClosure == ContinuousRegion((ContinuousInterval(),))
    assert properties.core == ContinuousRegion((ContinuousInterval(0.0, 0.0, True, True),))
    assert properties.height == 1.0, "A Gaussian universe containing its centre must have height one."


def test_ShoulderPropertiesRetainUnboundedSupportAndCore():
    """Verify that shoulder properties retain unbounded support and core."""

    membershipFunction = MFunction("sShoulder", a=0.0, b=1.0)

    properties = DeriveProperties(membershipFunction, ContinuousUniverse())

    assert properties.positiveSupport == ContinuousRegion((ContinuousInterval(0.0, None),))
    assert properties.core == ContinuousRegion((ContinuousInterval(1.0, None, True, False),))
    assert properties.boundary == ContinuousRegion((ContinuousInterval(0.0, 1.0),))
    assert properties.height == 1.0, "The right shoulder attains full membership from b onward."


def test_LogisticCanHaveHeightOneWithAnEmptyCore():
    """Verify that logistic can have height one with an empty core."""

    membershipFunction = MFunction("logistic", a=2.0, b=0.0)

    properties = DeriveProperties(membershipFunction, ContinuousUniverse())

    assert properties.core.isEmpty, "A logistic function never attains membership one at finite x."
    assert properties.boundary == ContinuousRegion((ContinuousInterval(),))
    assert properties.height == 1.0, "The logistic height is the supremum approached at +infinity."


def test_BoundedLogisticUniverseProducesANonNormalSet():
    """Verify that bounded logistic universe produces a nonnormal set."""

    membershipFunction = MFunction("logistic", a=2.0, b=0.0)
    universe = ContinuousUniverse(-1.0, 1.0, leftClosed=True, rightClosed=True)

    properties = DeriveProperties(membershipFunction, universe)

    assert properties.core.isEmpty, "No finite coordinate can enter the logistic core."
    assert properties.height == pytest.approx(membershipFunction.mju(1.0), abs=1e-12, rel=0.0)
    assert properties.height < 1.0, "A bounded logistic set must remain non-normal."


def test_UniverseOutsideTriangleProducesTheEmptyFuzzySet():
    """Verify that universe outside triangle produces the empty fuzzy set."""

    membershipFunction = MFunction("triangle", a=0.0, b=2.0, c=1.0)
    universe = ContinuousUniverse(3.0, 4.0, leftClosed=True, rightClosed=True)

    properties = DeriveProperties(membershipFunction, universe)

    assert properties.positiveSupport.isEmpty, "A disjoint universe must have empty positive support."
    assert properties.supportClosure.isEmpty, "The relative support closure must also be empty."
    assert properties.core.isEmpty, "The empty fuzzy set has an empty core."
    assert properties.boundary.isEmpty, "The empty fuzzy set has no transition region."
    assert properties.height == 0.0, "The empty fuzzy set has height zero."


def test_RelativeSupportClosureDoesNotImportAnExternalLimitPoint():
    """Verify that relative support closure does not import an external limit point."""

    membershipFunction = MFunction("triangle", a=0.0, b=2.0, c=1.0)
    universe = ContinuousUniverse(2.0, 3.0, leftClosed=True, rightClosed=True)

    properties = DeriveProperties(membershipFunction, universe)

    assert properties.positiveSupport.isEmpty
    assert properties.supportClosure.isEmpty, (
        "closure_X(S intersect X) must stay empty when X contains no positive-support points."
    )


def test_OpenUniverseClipsRegionsWithoutLosingSupremum():
    """Verify that open universe clips regions without losing supremum."""

    membershipFunction = MFunction("triangle", a=0.0, b=2.0, c=1.0)
    universe = ContinuousUniverse(0.0, 1.0, leftClosed=False, rightClosed=False)

    properties = DeriveProperties(membershipFunction, universe)

    assert properties.core.isEmpty, "The excluded apex must not belong to the relative core."
    assert properties.height == 1.0, "Height is a supremum and need not be attained in the universe."
    assert not properties.positiveSupport.Contains(0.0), "The open universe must exclude its left endpoint."
    assert not properties.positiveSupport.Contains(1.0), "The open universe must exclude its right endpoint."


def test_DiscreteUniversePropertiesAreExactAtEveryDeclaredCoordinate():
    """Verify that discrete universe properties are exact at every declared coordinate."""

    membershipFunction = MFunction("triangle", a=0.0, b=2.0, c=1.0)
    universe = DiscreteUniverse((0.0, 0.5, 1.0, 1.5, 2.0, 3.0))

    properties = DeriveProperties(membershipFunction, universe)

    assert properties.isExact, "A finite declared universe is evaluated exhaustively."
    assert properties.positiveSupport.points == (0.5, 1.0, 1.5)
    assert properties.supportClosure == properties.positiveSupport, (
        "Every subset is closed in the declared discrete topology."
    )
    assert properties.core.points == (1.0,)
    assert properties.boundary.points == (0.5, 1.5)
    assert properties.height == 1.0


def test_SampledContinuousQueryCarriesApproximationProvenance():
    """Verify that sampled continuous query carries approximation provenance."""

    membershipFunction = MFunction("gaussian", a=0.0, b=1.0)
    analysisDomain = IntegrationDomain(-2.0, 2.0)

    properties = SampleProperties(membershipFunction, analysisDomain, sampleCount=5)

    assert not properties.isExact, "A finite grid must never claim exact continuous geometry."
    assert properties.method == "uniform-grid"
    assert properties.analysisDomain is analysisDomain
    assert properties.sampleCount == 5
    assert properties.coordinates == (-2.0, -1.0, 0.0, 1.0, 2.0)
    assert properties.heightEstimate == 1.0
    assert properties.positiveSupportSamples.points == properties.coordinates


@pytest.mark.parametrize("sampleCount", [True, 1.5, "5"])
def test_SampledContinuousQueryRejectsNonIntegerCounts(sampleCount):
    """Verify that sampled continuous query rejects noninteger counts."""

    with pytest.raises(TypeError, match="sampleCount"):
        SampleProperties(
            MFunction("gaussian", a=0.0, b=1.0),
            IntegrationDomain(-1.0, 1.0),
            sampleCount=sampleCount,
        )


def test_SampledContinuousQueryRequiresAtLeastTwoPoints():
    """Verify that sampled continuous query requires at least two points."""

    with pytest.raises(ValueError, match="at least two"):
        SampleProperties(
            MFunction("gaussian", a=0.0, b=1.0),
            IntegrationDomain(-1.0, 1.0),
            sampleCount=1,
        )


def test_AllAnalyticalFamiliesReturnValidDerivedPartitions():
    """Verify that all analytical families return valid derived partitions."""

    cases = (
        MFunction("hyperbolic", a=2.0, b=2.0, c=0.0),
        MFunction("bell", a=0.0, b=0.25, c=0.5),
        MFunction("parabolic", a=0.0, b=1.0),
        MFunction("triangle", a=0.0, b=1.0, c=0.5),
        MFunction("trapezium", a=0.0, b=1.0, c=0.25, d=0.75),
        MFunction("exponential", a=0.0, b=1.0),
        MFunction("sigmoidal", a=-2.0, b=0.0),
        MFunction("desirability"),
    )

    for membershipFunction in cases:
        properties = DeriveProperties(membershipFunction, ContinuousUniverse())

        assert 0.0 <= properties.height <= 1.0, (
            f"{membershipFunction.name} height must remain within the membership codomain."
        )
        assert properties.isExact, (
            f"{membershipFunction.name} must use declared geometry instead of a sample scan."
        )


def test_ContinuousIntervalsRejectEmptyOrInvalidComponents():
    """Verify that continuous intervals reject empty or invalid components."""

    with pytest.raises(ValueError, match="singleton"):
        ContinuousInterval(1.0, 1.0)

    with pytest.raises(ValueError, match="left <= right"):
        ContinuousInterval(2.0, 1.0, True, True)

    with pytest.raises(ValueError, match="cannot be closed"):
        ContinuousInterval(None, 1.0, True, True)


def test_DerivationRejectsUnknownUniverseObjects():
    """Verify that derivation rejects unknown universe objects."""

    with pytest.raises(TypeError, match="universe"):
        DeriveProperties(MFunction("gaussian", a=0.0, b=1.0), object())


def test_DerivationDoesNotTreatNaNAsAValidMembershipGrade():
    """Verify that derivation does not treat NaN as a valid membership grade."""

    membershipFunction = MFunction("gaussian", a=0.0, b=1.0)
    membershipFunction.mju = lambda coordinate: math.nan

    with pytest.raises(ValueError, match="finite real number"):
        DeriveProperties(membershipFunction, DiscreteUniverse((0.0, 1.0)))
