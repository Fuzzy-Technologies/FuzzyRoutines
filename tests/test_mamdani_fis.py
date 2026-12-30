# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Synthetic test cases for bounded text FIS mapping to native Mamdani."""

from dataclasses import replace
from fractions import Fraction
from itertools import pairwise

import pytest

from fuzzyroutines.composition import CompositionEvaluationError, ModelComposition
from fuzzyroutines.configuration import (
    AssembleModel,
    DumpModel,
    LoadModel,
    MamdaniBinding,
    MamdaniCentroid,
    ScaleDefinition,
)
from fuzzyroutines.defuzzification import CentroidPolicy
from fuzzyroutines.exceptions import InvalidDomainError, UndefinedResultError
from fuzzyroutines.fis import FisError, ParseFis
from fuzzyroutines.inference import MamdaniModel, MamdaniResult
from fuzzyroutines.linguistic import LinguisticScale
from fuzzyroutines.mamdani_fis import BuildMamdaniFis, LoadMamdaniFis

_MULTI = b"""[System]
Name='Valve bank'
Type='mamdani'
Version=2.0
NumInputs=2
NumOutputs=2
NumRules=3
AndMethod='min'
OrMethod='max'
ImpMethod='min'
AggMethod='max'
DefuzzMethod='centroid'

[Input1]
Name='Valve opening'
Range=[0 4]
NumMFs=2
MF1='low':'trapmf',[-2 -1 0 4]
MF2='high':'trimf',[0 4 5]

[Input2]
Name='Demand'
Range=[0 1]
NumMFs=1
MF1='cool':'trimf',[-1 0 1]

[Output1]
Name='Signed command'
Range=[-3 5]
NumMFs=2
MF1='left':'trimf',[-3 -2 -1]
MF2='right':'trimf',[3 4 5]

[Output2]
Name='Flow rate'
Range=[10 20]
NumMFs=2
MF1='ordinary':'trimf',[10 14 18]
MF2='boost':'trimf',[12 16 20]

[Rules]
1 1, 1 1 (0.5) : 1
2 -1, 2 0 (1) : 2
0 -1, 0 2 (0.5) : 1
"""

_SINGLE = b"""[System]
Name='Valve command'
Type='mamdani'
Version=2.0
NumInputs=1
NumOutputs=1
NumRules=2
AndMethod='prod'
OrMethod='probor'
ImpMethod='prod'
AggMethod='probor'
DefuzzMethod='centroid'

[Input1]
Name='Valve'
Range=[0 1]
NumMFs=2
MF1='low':'trimf',[-1 0 1]
MF2='high':'trimf',[0 1 2]

[Output1]
Name='Command'
Range=[0 1]
NumMFs=2
MF1='low':'trimf',[-1 0 1]
MF2='high':'trimf',[0 1 2]

[Rules]
1, 1 (1) : 1
2, 2 (0.5) : 1
"""


def _PolygonCentroid(knots):
    """Integrate test polygons exactly, including their first area moments."""

    area = Fraction(0)
    moment = Fraction(0)

    for (left, lo), (right, hi) in pairwise(knots):
        area += (right - left) * (lo + hi) / 2
        moment += (right - left) * ((2 * left + right) * lo + (left + 2 * right) * hi) / 6

    return moment / area


def test_MultiOutputPreservesIndependentDomainsAndRuleSlots():
    """Compare disconnected and overlapping aggregates with exact clipped polygons."""

    document = ParseFis(_MULTI)
    imported = BuildMamdaniFis(document, noFiring="raise")
    assert imported.document is document
    assert imported.document.system.name.value == "Valve bank"
    assert isinstance(imported.model, ModelComposition)
    assert imported.integrationDomain is None
    assert imported.model.inputIds == ("input1", "input2")
    assert imported.model.failurePolicy == "fail-fast"
    assert tuple(binding.outputId for binding in imported.model.outputs) == ("output1", "output2")
    assert tuple(binding.model.output.name for binding in imported.model.outputs) == ("Signed command", "Flow rate")
    assert all(binding.inputs == (("Valve opening", "input1"), ("Demand", "input2")) for binding in imported.model.outputs)
    assert [tuple(rule.name for rule in binding.model.rules) for binding in imported.model.outputs] == [
        ("rule1", "rule2"), ("rule1", "rule3"),
    ]

    result = imported.Evaluate({"input2": Fraction(1, 4), "input1": 1})
    assert isinstance(result, tuple)
    command, flow = (item.outcome for item in result)
    assert isinstance(command, MamdaniResult) and isinstance(flow, MamdaniResult)
    assert tuple((grade.variable, grade.term, grade.grade) for grade in command.inputGrades) == (
        ("Valve opening", "low", Fraction(3, 4)), ("Valve opening", "high", Fraction(1, 4)),
        ("Demand", "cool", Fraction(3, 4)),
    )
    assert command.inputGrades == flow.inputGrades
    assert tuple((rule.name, rule.firingStrength) for rule in command.rules) == (("rule1", Fraction(3, 8)), ("rule2", Fraction(1, 4)))
    assert tuple((rule.name, rule.firingStrength) for rule in flow.rules) == (("rule1", Fraction(3, 8)), ("rule3", Fraction(1, 8)))

    leftArea = 2 * Fraction(3, 8) - Fraction(3, 8) ** 2
    rightArea = 2 * Fraction(1, 4) - Fraction(1, 4) ** 2
    exactCommand = (-2 * leftArea + 4 * rightArea) / (leftArea + rightArea)
    flowKnots = tuple((Fraction(x), Fraction(y)) for x, y in (
        (10, 0), (Fraction(23, 2), Fraction(3, 8)), (Fraction(33, 2), Fraction(3, 8)),
        (Fraction(35, 2), Fraction(1, 8)), (Fraction(39, 2), Fraction(1, 8)), (20, 0),
    ))
    exactFlow = _PolygonCentroid(flowKnots)
    assert command.integrationDomain is not None and flow.integrationDomain is not None
    assert (command.integrationDomain.left, command.integrationDomain.right) == (-3, 5)
    assert (flow.integrationDomain.left, flow.integrationDomain.right) == (10, 20)
    assert command.value == pytest.approx(exactCommand, abs=8e-9, rel=0)
    assert flow.value == pytest.approx(exactFlow, abs=1e-8, rel=0)
    for index in range(-24, 41):
        coordinate = Fraction(index, 8)
        expected = max(
            min(Fraction(3, 8), max(0, 1 - abs(coordinate + 2))),
            min(Fraction(1, 4), max(0, 1 - abs(coordinate - 4))),
        )
        assert command.outputSet.Membership(coordinate) == pytest.approx(expected, abs=1e-12, rel=0)

    for index in range(80, 161):
        coordinate = Fraction(index, 8)
        expected = max(
            min(Fraction(3, 8), max(0, 1 - abs(coordinate - 14) / 4)),
            min(Fraction(1, 8), max(0, 1 - abs(coordinate - 16) / 4)),
        )
        assert flow.outputSet.Membership(coordinate) == pytest.approx(expected, abs=1e-12, rel=0)


def test_ScalarImportKeepsNativeNamesAndProductBeforeProbabilisticSum():
    """Check all aggregate ordinates and the centroid of an independent quadratic."""

    imported = LoadMamdaniFis(_SINGLE, noFiring="raise")
    assert isinstance(imported.model, MamdaniModel)
    assert imported.model.inputs[0].name == "Valve"
    assert imported.model.output.name == "Command"
    assert imported.model.activation.family == imported.model.aggregation.family == "algebraic"
    result = imported.Evaluate({"Valve": Fraction(1, 4)})
    assert isinstance(result, MamdaniResult) and result.integrationDomain is not None
    assert (result.integrationDomain.left, result.integrationDomain.right) == (0, 1)
    a, b = Fraction(3, 4), Fraction(1, 8)
    assert tuple(rule.firingStrength for rule in result.rules) == (a, b)

    for n in range(17):
        y = Fraction(n, 16)
        left, right = a * (1 - y), b * y
        assert result.rules[0].activatedSet.Membership(y) == pytest.approx(left, abs=1e-12, rel=0)
        assert result.rules[1].activatedSet.Membership(y) == pytest.approx(right, abs=1e-12, rel=0)
        assert result.outputSet.Membership(y) == pytest.approx(left + right - left * right, abs=1e-12, rel=0)

    coefficients = (a, b - a - a * b, a * b)
    area = sum(coefficient / (degree + 1) for degree, coefficient in enumerate(coefficients))
    moment = sum(coefficient / (degree + 2) for degree, coefficient in enumerate(coefficients))
    assert result.value == pytest.approx(moment / area, abs=1e-9, rel=0)


def test_AntecedentOperatorsAndTiedPeaksPreserveTheirSeparateSemantics():
    """Use product AND and probabilistic OR independently of output activation."""

    encoded = _MULTI.replace(b"AndMethod='min'", b"AndMethod='prod'").replace(b"OrMethod='max'", b"OrMethod='probor'")
    imported = LoadMamdaniFis(encoded, noFiring="raise")
    result = imported.Evaluate({"input1": 1, "input2": Fraction(1, 4)})
    assert isinstance(result, tuple)
    command = result[0].outcome
    assert isinstance(command, MamdaniResult)
    assert tuple(rule.firingStrength for rule in command.rules) == (Fraction(9, 32), Fraction(7, 16))
    assert command.outputSet.Membership(-2) == Fraction(9, 32)
    assert command.outputSet.Membership(4) == Fraction(7, 16)

    equal = LoadMamdaniFis(_MULTI.replace(b"2 -1, 2 0 (1)", b"2 -1, 2 0 (0.5)"), noFiring="raise")
    tieResult = equal.Evaluate({"input1": 2, "input2": 0})
    assert isinstance(tieResult, tuple)
    tie = tieResult[0].outcome
    assert isinstance(tie, MamdaniResult)
    assert tuple(rule.firingStrength for rule in tie.rules) == (Fraction(1, 4), Fraction(1, 4))
    assert tie.value == pytest.approx(1, abs=8e-9, rel=0)


def test_ImportedScalarModelUsesTheExistingCanonicalV1Codec():
    """Round-trip the admitted geometry and centroid using explicit native wire IDs."""

    pytest.importorskip("jsonschema")
    imported = LoadMamdaniFis(_SINGLE, noFiring="raise")
    assert isinstance(imported.model, MamdaniModel) and imported.integrationDomain is not None
    variables = (*imported.model.inputs, imported.model.output)
    universes = {}
    memberships = {}
    scales = {}

    for index, variable in enumerate(variables, 1):
        universeId = f"range{index}"
        universes[universeId] = variable.terms[0].fuzzySet.universe
        memberIds = tuple(f"mf{index}-{position}" for position, _ in enumerate(variable.terms, 1))
        memberships.update(
            (memberId, term.fuzzySet.membershipFunction)
            for memberId, term in zip(memberIds, variable.terms, strict=True)
        )
        scales[f"scale{index}"] = ScaleDefinition(
            LinguisticScale(variable.terms), universeId, ("low", "high"), memberIds,
        )

    binding = MamdaniBinding(
        imported.model, (("input1", "scale1"),), ("rule1", "rule2"), "output1", "scale2",
        MamdaniCentroid(imported.integrationDomain, CentroidPolicy()),
    )
    configuration = AssembleModel(universes, memberships, scales, inference=binding)
    encoded = DumpModel(configuration)
    loaded = LoadModel(encoded)
    assert DumpModel(loaded) == encoded
    native = loaded.inference
    assert isinstance(native, MamdaniBinding) and native.centroid is not None
    assert native.centroid.domain == imported.integrationDomain
    assert native.model.activation == imported.model.activation and native.model.aggregation == imported.model.aggregation
    assert native.ruleIds == ("rule1", "rule2")
    required = imported.Evaluate({"Valve": Fraction(1, 4)})
    actual = native.model.Evaluate({"Valve": Fraction(1, 4)}, native.centroid.domain, native.centroid.policy)
    assert isinstance(required, MamdaniResult)
    assert actual.value == required.value and actual.inputGrades == required.inputGrades
    assert [
        actual.outputSet.Membership(Fraction(n, 16)) for n in range(17)
    ] == [
        required.outputSet.Membership(Fraction(n, 16)) for n in range(17)
    ]


def test_MissingSupportRaisesForTheFailedOutput():
    """Reject no firing for one component without inventing its range midpoint."""

    imported = LoadMamdaniFis(_MULTI, noFiring="raise")

    with pytest.raises(CompositionEvaluationError) as failure:
        imported.Evaluate({"input1": 4, "input2": 0})

    assert failure.value.outputId == "output2"
    assert isinstance(failure.value.__cause__, UndefinedResultError)
    assert "no rule fires" in str(failure.value.__cause__)


def test_NativeBoundsAndZeroAreaRemainDistinct():
    """Distinguish a valid coordinate with zero area from an out-of-range input."""

    inputs, outputs = _SINGLE.split(b"[Output1]")
    zeroArea = inputs + b"[Output1]" + outputs.replace(b"[-1 0 1]", b"[2 3 4]").replace(b"[0 1 2]", b"[3 4 5]")
    imported = LoadMamdaniFis(zeroArea, noFiring="raise")

    with pytest.raises(InvalidDomainError):
        imported.Evaluate({"Valve": -1})

    assert isinstance(imported.model, MamdaniModel)
    aggregate = imported.model.Evaluate({"Valve": 0})
    assert aggregate.rules[0].firingStrength == 1
    assert aggregate.outputSet.Membership(Fraction(1, 2)) == 0

    with pytest.raises(UndefinedResultError, match="area"):
        imported.Evaluate({"Valve": 0})


@pytest.mark.parametrize(("encoded", "path", "category"), (
    (_SINGLE.replace(b"DefuzzMethod='centroid'", b"DefuzzMethod='bisector'"), "System.DefuzzMethod", "unsupported_operator"),
    (_SINGLE.replace(b"ImpMethod='prod'", b"ImpMethod='sum'"), "System.ImpMethod", "unsupported_operator"),
    (_SINGLE.replace(b"AggMethod='probor'", b"AggMethod='sum'"), "System.AggMethod", "unsupported_operator"),
    (_SINGLE.replace(b"MF1='low':'trimf',[-1 0 1]", b"MF1='low':'trimf',[0 0 1]"), "Input1.MF1", "unsupported_membership"),
    (_MULTI.replace(b"[-3 -2 -1]", b"[-3 -3 -1]"), "Output1.MF1", "unsupported_membership"),
))
def test_UnsupportedFamiliesHaveTheirOriginalLine(encoded, path, category):
    """Keep the original field and diagnostic instead of approximating geometry."""

    with pytest.raises(FisError) as failure:
        LoadMamdaniFis(encoded, noFiring="raise")

    assert (failure.value.category, failure.value.path) == (category, path)
    assert failure.value.line is not None


def test_AComponentWithoutConsequencesDoesNotBecomeAZeroModel():
    """Reject a component omitted from every source rule before exposing the model."""

    encoded = _MULTI.replace(b"1 1, 1 1 (0.5)", b"1 1, 1 0 (0.5)").replace(b"0 -1, 0 2 (0.5)", b"0 -1, 1 0 (0.5)")

    with pytest.raises(FisError) as failure:
        LoadMamdaniFis(encoded, noFiring="raise")

    assert (failure.value.category, failure.value.path) == ("unsupported_semantics", "Output2")
    assert failure.value.line is not None


def test_NoFiringPolicyMustBeExplicit():
    """Fail closed for a caller asking for an unqualified fallback."""

    with pytest.raises(TypeError, match="noFiring"):
        LoadMamdaniFis(_SINGLE)

    with pytest.raises(FisError) as failure:
        LoadMamdaniFis(_SINGLE, noFiring="midpoint")

    assert (failure.value.category, failure.value.path) == ("unsupported_semantics", "System.NoFiring")


def test_ManuallyReplacedRuleCannotBypassTheSharedReader():
    """Reject a reconstructed document before looking up its negative output slot."""

    original = ParseFis(_MULTI)
    first = replace(original.rules[0], consequents=(-1, 1))
    changed = replace(original, rules=(first, *original.rules[1:]))

    with pytest.raises(FisError) as failure:
        BuildMamdaniFis(changed, noFiring="raise")

    assert (failure.value.category, failure.value.path) == ("malformed_document", "")
