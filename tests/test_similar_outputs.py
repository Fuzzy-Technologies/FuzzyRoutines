# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent numerical and cost checks for sampled output comparisons."""

from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
from itertools import product
from pathlib import Path
from xml.etree import ElementTree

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
    AffineConsequent,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    MamdaniModel,
    MamdaniRule,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.rule_audits import AuditRules
from fuzzyroutines.similar_outputs import FindSimilarOutputs, SimilarOutputReport

POLICY = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
SPAN = ContinuousUniverse(-4, 4, True, True)
CONDITION = TermCondition("x", "active")
WINDOW = IntegrationDomain(-4, 4)


def _Identity(membership=None, offset=0):
    """Produce a single active rule with a known affine response."""

    grade = membership if membership is not None else PiecewiseLinearMembership(((-4, 1), (4, 1)))
    active = LinguisticTerm("active", ScalarFuzzySet(SPAN, grade))
    rule = SugenoRule("track", CONDITION, AffineConsequent(offset, (("x", 1),)))

    return SugenoModel((FuzzyVariable("x", (active,)),), (rule,), POLICY, SPAN)


def _Mamdani():
    """Clip the same symmetric triangle with different input grades."""

    active = LinguisticTerm("active", ScalarFuzzySet(SPAN, Triangle(-4, 0, 4)))
    output = LinguisticTerm("center", ScalarFuzzySet(SPAN, Triangle(-2, 0, 2)))

    return MamdaniModel(
        (FuzzyVariable("x", (active,)),), FuzzyVariable("y", (output,)),
        (MamdaniRule("track", CONDITION, "center"),), POLICY, POLICY.conjunction, POLICY.disjunction,
    )


def _Ids(report):
    """Return pairs of source IDs in report order."""

    return [(pair.left.sampleId, pair.right.sampleId) for pair in report.matches]


def test_ExactExhaustionAcrossSignsTolerancesAndIndependentLimits():
    """Enumerate all source pairs from coordinates before using recorded outputs."""

    model = _Identity()
    coordinates = (-3, -2, 0, -3, 1, 2, Fraction(3, 2), 3)
    ids = ("z", 8, 0, "a", -1, "8", "b", 12)
    dataset = tuple((key, {"x": x}) for key, x in zip(ids, coordinates, strict=True))
    pairs = [(i, j) for i in range(len(ids)) for j in range(i + 1, len(ids))]

    for absolute, relative in product((0, Fraction(1, 2), 1), (0, Fraction(1, 3), 2)):
        audit = AuditRules(model, dataset=dataset, absoluteTolerance=absolute, relativeTolerance=relative)

        for budget, limit in product((1, 8, 27, 28, 29), (1, 4, 100)):
            expected = []
            similar = 0

            for i, j in pairs[:budget]:
                a, b = coordinates[i], coordinates[j]
                distance = abs(a - b)

                if distance <= absolute or distance <= relative * max(abs(a), abs(b)):
                    similar += 1

                    if a != b:
                        expected.append((ids[i], ids[j], distance, max(absolute, relative * max(abs(a), abs(b)))))

            report = FindSimilarOutputs(model, audit, modelId="id", maxComparisons=budget, maxMatches=limit)
            assert isinstance(report, SimilarOutputReport) and report.audit is audit
            assert (report.modelId, report.maxComparisons, report.maxMatches) == ("id", budget, limit)
            assert report.eligiblePairs == 28 and report.comparedPairs == min(budget, 28)
            assert report.scanTruncated == (budget < 28)
            assert report.similarPairs == similar and similar <= report.replayCount <= 2 * similar
            assert report.matchCount == len(expected) and report.matchesTruncated == (len(expected) > limit)
            actual = [
                (pair.left.sampleId, pair.right.sampleId, pair.outputDistance, pair.outputTolerance)
                for pair in report.matches
            ]
            assert actual == expected[:limit]


def test_NonTransitiveChainAndTruncatedEmptyPrefix():
    """Never infer endpoint similarity from a common near neighbor."""

    model = _Identity()
    audit = AuditRules(model, grid={"x": (0, 2, 1)}, absoluteTolerance=1)
    prefix = FindSimilarOutputs(model, audit, modelId="id", maxComparisons=1)
    assert prefix.scanTruncated and not prefix.matchesTruncated
    assert prefix.replayCount == prefix.similarPairs == prefix.matchCount == 0
    full = FindSimilarOutputs(model, audit, modelId="id")
    assert _Ids(full) == [(0, 2), (1, 2)]

    with pytest.raises(FrozenInstanceError):
        full.matchCount = 0


def test_OppositionWeakSupportPlateauAndMissingRows():
    """Distinguish cancellation from agreement and unchanged plateau evidence."""

    edge = LinguisticTerm("active", ScalarFuzzySet(SPAN, Triangle(-4, -2, 0)))
    flat = LinguisticTerm("flat", ScalarFuzzySet(SPAN, PiecewiseLinearMembership(((-4, 0), (0, 0), (1, 1), (4, 1)))))
    same = TermCondition("x", "flat")
    model = SugenoModel((FuzzyVariable("x", (edge, flat)),), (
        SugenoRule("down", CONDITION, ConstantConsequent(-3), Fraction(1, 8)),
        SugenoRule("up", CONDITION, ConstantConsequent(1), Fraction(3, 8)),
        SugenoRule("shared", same, ConstantConsequent(0)),
        SugenoRule("also", same, ConstantConsequent(0)),
    ), POLICY, SPAN)
    audit = AuditRules(model, grid={"x": (-2, 0, 1, 4, 5)})
    opposition = (((Fraction(-3), ()), (Fraction(1), ())),)
    report = FindSimilarOutputs(
        model, audit, modelId="flat", weakSupportThreshold=Fraction(1, 2), opposingConsequents=opposition,
    )
    assert report.unavailable == (audit.samples[1], audit.samples[4])
    assert [row.status for row in report.unavailable] == ["no-firing", "invalid"]
    assert report.similarPairs == report.eligiblePairs == 3 and _Ids(report) == [(0, 2), (0, 3)]
    pair = report.matches[0]
    assert pair.outputDistance == 0 and pair.left.output == pair.right.output == 0
    assert tuple(item.contribution for item in pair.left.rules[:2]) == (Fraction(-3, 4), Fraction(3, 4))
    assert pair.leftSupport.weak and pair.leftSupport.opposingConsequents == opposition
    assert not pair.rightSupport.weak and pair.rightSupport.opposingConsequents == ()
    assert pair.rightSupport.leadingRuleIds == ("also", "shared")
    assert pair.right.rules[2].consequentId == pair.right.rules[3].consequentId
    prefix = FindSimilarOutputs(model, audit, modelId="flat", maxComparisons=1)
    assert prefix.scanTruncated and prefix.unavailable == report.unavailable


def test_SharedCentroidDifferentAreasAndMissingResults():
    """A clipped triangle loses half a unit of area while keeping centroid zero."""

    model = _Mamdani()
    audit = AuditRules(model, grid={"x": (0, 4, 2, -2)}, integrationDomain=WINDOW)
    report = FindSimilarOutputs(model, audit, modelId="clip", sampleCount=9)
    assert _Ids(report) == [(0, 2), (0, 3)] and report.similarPairs == 3
    assert report.unavailable == (audit.samples[1],)

    for pair in report.matches:
        assert pair.left.output == pair.right.output == 0
        assert pair.changedRuleIds == ("track",)
        assert pair.maximumSampledGradeDifference == Fraction(1, 2)
        assert pair.sampledAggregateL1 == Fraction(1, 2)

    outside = AuditRules(model, grid={"x": (0, 4)}, integrationDomain=IntegrationDomain(2, 4))
    empty = FindSimilarOutputs(model, outside, modelId="gap")
    assert empty.eligiblePairs == empty.comparedPairs == empty.matchCount == empty.replayCount == 0
    assert not empty.scanTruncated and not empty.matchesTruncated
    assert [row.status for row in empty.unavailable] == ["undefined", "no-firing"]


def test_LargeAuditBoundsRealCallbackCallsAndRetainedPairs():
    """Bound even a dense plateau of near neighbors without enumerating all pairs."""

    calls = []

    def Active(x):
        """Count input membership calls during audit and trace collection."""

        calls.append(x)

        return 1

    model = _Identity(Active)
    audit = AuditRules(model, grid={"x": tuple(Fraction(i, 10000) for i in range(10000))}, absoluteTolerance=1)
    calls.clear()
    report = FindSimilarOutputs(model, audit, modelId="dense", maxComparisons=7, maxMatches=2)
    assert report.eligiblePairs == 49995000
    assert report.comparedPairs == report.similarPairs == report.matchCount == 7
    assert report.scanTruncated and report.matchesTruncated
    assert _Ids(report) == [(0, 1), (0, 2)]
    assert len(calls) == report.replayCount == 8


@pytest.mark.parametrize(("argument", "value", "error"), (
    ("maxComparisons", 0, InvalidParameterError),
    ("maxComparisons", 10001, InvalidParameterError),
    ("maxComparisons", True, InvalidParameterTypeError),
    ("maxMatches", 0, InvalidParameterError),
    ("maxMatches", 101, InvalidParameterError),
    ("maxMatches", 1.5, InvalidParameterTypeError),
    ("modelId", " ", InvalidParameterError),
    ("modelId", 1, InvalidParameterTypeError),
    ("sampleCount", 1, InvalidParameterError),
    ("sampleCount", 1026, InvalidParameterError),
    ("weakSupportThreshold", -0.5, InvalidParameterError),
    ("weakSupportThreshold", True, InvalidParameterTypeError),
    ("opposingConsequents", (("center", "other"),), InvalidParameterError),
))
def test_ValidateOptionsWithoutEligiblePairs(argument, value, error):
    """Reject invalid trace options even if every scalar is missing."""

    model = _Mamdani()
    audit = AuditRules(model, grid={"x": (4,)}, integrationDomain=WINDOW)
    options = {"modelId": "clip", argument: value}

    with pytest.raises(error):
        FindSimilarOutputs(model, audit, **options)


def test_RejectIncompatibleAuditOrIdentityBeforeScan():
    """Reject invalid policies, metadata and IDs even in an unvisited suffix."""

    model = _Identity()
    audit = AuditRules(model, grid={"x": (1, 2, 3)})
    malformed = (
        replace(audit, samples=(*audit.samples[:2], audit.samples[0])),
        replace(audit, samples=(*audit.samples[:2], replace(audit.samples[2], sampleId=" "))),
        replace(audit, samples=(*audit.samples[:2], replace(audit.samples[2], output=None))),
        replace(audit, absoluteTolerance=-1),
        replace(audit, relativeTolerance=float("nan")),
        replace(audit, outputMethod="centroid"),
        replace(audit, inputNames=("z",)),
        replace(audit, ruleCoverage=()),
    )

    for bad in malformed:
        with pytest.raises(InvalidParameterError):
            FindSimilarOutputs(model, bad, modelId="test", maxComparisons=1)

    with pytest.raises(InvalidParameterTypeError):
        FindSimilarOutputs(model, audit.samples, modelId="test")

    with pytest.raises(InvalidParameterTypeError):
        FindSimilarOutputs(None, audit, modelId="test")

    mamdani = _Mamdani()
    geometric = AuditRules(mamdani, grid={"x": (0, 1)}, integrationDomain=WINDOW, defuzzificationMethod="mom")

    with pytest.raises(InvalidParameterError, match="centroid"):
        FindSimilarOutputs(mamdani, geometric, modelId="test")


def test_RejectChangedScalarOrWeightsAndPropagateCallbacks():
    """Fail closed on changed outputs, equal outputs with drifted weights or callback errors."""

    model = _Identity()
    audit = AuditRules(model, grid={"x": (0, 1)}, absoluteTolerance=1)

    with pytest.raises(NumericalError, match="sample 0"):
        FindSimilarOutputs(_Identity(offset=1), audit, modelId="changed")

    with pytest.raises(NumericalError, match="sample 1"):
        FindSimilarOutputs(_Identity(lambda x: 1 - x / 2), audit, modelId="changed")

    def Broken(x):
        """Simulate a later failure in a custom membership function."""

        raise RuntimeError(f"unavailable at {x}")

    with pytest.raises(RuntimeError, match="unavailable"):
        FindSimilarOutputs(_Identity(Broken), audit, modelId="changed")


def test_ExamplesReproduceAccessiblePairedFigure():
    """Execute both narratives and compare the public trace geometry to the shared SVG."""

    content = Path(__file__).resolve().parents[1] / "docs/site/content"
    figure = content / "en/assets/figures/similar-outputs.svg"
    source = figure.read_bytes()
    tree = ElementTree.fromstring(source)
    assert tree.attrib["role"] == "img"

    for label in tree.attrib["aria-labelledby"].split():
        assert tree.find(f".//*[@id='{label}']").text

    for locale in ("en", "ru"):
        page = content / locale / "api/modern/similar-outputs.md"
        text = page.read_text(encoding="utf-8")
        link = text.split("[![", 1)[1].split("](", 1)[1].split(")", 1)[0]
        assert (page.parent / link).resolve() == figure
        example = text.split("```python\n", 1)[1].split("```", 1)[0]
        namespace = {}
        exec(compile(example, str(page), "exec"), namespace)  # noqa: S102 - Execute the repository tutorial in both locales.
        assert namespace["svg"].encode("utf-8") == source
        pair = namespace["pair"]
        assert pair.left.aggregateGrades[2::6] == (0.5, 0, 0.5)
        assert pair.right.aggregateGrades[2::6] == (0, 1, 0)
        assert pair.left.output == pair.right.output == 1
