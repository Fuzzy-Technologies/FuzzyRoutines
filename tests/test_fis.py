# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Source positions, bounds and native Sugeno semantics for inert text FIS."""

from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
from math import exp
from pathlib import Path

import pytest

from fuzzyroutines.composition import CompositionEvaluationError, ModelComposition
from fuzzyroutines.configuration import (
    AssembleModel,
    DumpModel,
    LoadModel,
    ScaleDefinition,
    SugenoBinding,
)
from fuzzyroutines.exceptions import UndefinedResultError
from fuzzyroutines.fis import (
    BuildFisAntecedent,
    BuildFisMembership,
    BuildSugenoFis,
    FisError,
    FisLocation,
    FisMembership,
    LoadSugenoFis,
    ParseFis,
)
from fuzzyroutines.inference import AffineConsequent, SugenoModel
from fuzzyroutines.linguistic import LinguisticScale

_EVIDENCE = Path(__file__).resolve().parents[1] / "docs/adr/evidence/0028/weighted-response.fis"

_MULTI = """% Synthetic case with deliberately shuffled fields and sections
[System]
Name='  Motor % #  '
Version=2
Type='sugeno'
NumRules=3
NumInputs=2
NumOutputs=2
AndMethod='prod'
OrMethod='probor'
ImpMethod='prod'
AggMethod='sum'
DefuzzMethod='wtaver'

[Output2]
Name='alarm'
Range=[0 20]
NumMFs=2
MF2='linear alarm':'linear',[0 2 1]
MF1='simple alarm':'constant',[6]

[Input2]
Name='gate'
Range=[0 4]
NumMFs=1
MF1='center':'trimf',[0 2 4]

[Output1]
Name='response'
NumMFs=2
Range=[-10 10]
MF1='simple':'constant',[2]
MF2='linear response':'linear',[1 2 1]

[Input1]
MF2='high':'trimf',[1 3 4]
Name='load' % Preserve literal name, discard comment.
Range=[0 4]
MF1='low':'trimf',[0 1 3]
NumMFs=2

[Rules]
1 0, 1 0 (0.5) : 1
2 -1, 2 1 (0.75) : 2
1 1, 0 2 (1) : 1
"""


def test_OriginalWitnessPreservesNoFiringAndNativeTraces():
    """Replay the independent weighted-response witness without a default output."""

    loaded = LoadSugenoFis(_EVIDENCE.read_bytes(), noFiring="raise")
    model = loaded.model
    assert isinstance(model, SugenoModel)
    assert loaded.document.system.name.value == "weighted_response"
    assert loaded.document.outputs[0].range.value == (0, 10)
    assert [model.Evaluate({"load": x}).value for x in (1, 2, 3)] == [2, 4, 8]
    midpoint = model.Evaluate({"load": 2})
    assert [(rule.name, rule.antecedentGrade, rule.firingStrength) for rule in midpoint.rules] == [
        ("rule1", Fraction(1, 2), Fraction(1, 2)), ("rule2", Fraction(1, 2), Fraction(1, 4)),
    ]

    for boundary in (0, 4):
        with pytest.raises(UndefinedResultError):
            model.Evaluate({"load": boundary})


def test_ReorderedDeclarationsAndNamedOutputsKeepSourceEvidence():
    """Exercise omission, negation, OR, product, weights and affine term order."""

    parsed = ParseFis(_MULTI.replace("\n", "\r\n").encode())
    imported = BuildSugenoFis(parsed, noFiring="raise")
    assert imported.document is parsed
    document, model = imported.document, imported.model
    assert document.system.name.value == "  Motor % #  "
    assert tuple(variable.name.value for variable in document.inputs) == ("load", "gate")
    assert tuple(variable.name.value for variable in document.outputs) == ("response", "alarm")
    assert tuple(mf.name for mf in document.inputs[0].memberships) == ("low", "high")
    assert document.rules[1].antecedents == (2, -1) and document.rules[1].connector == 2
    assert document.inputs[0].memberships[1].location.path == "Input1.MF2"
    assert document.inputs[0].memberships[1].location.line == _MULTI.splitlines().index("MF2='high':'trimf',[1 3 4]") + 1

    with pytest.raises(FrozenInstanceError):
        document.rules[1].weight = 1

    assert isinstance(model, ModelComposition)
    assert model.inputIds == ("input1", "input2")
    assert tuple(binding.outputId for binding in model.outputs) == ("output1", "output2")
    assert tuple(rule.name for rule in model.outputs[0].model.rules) == ("rule1", "rule2")
    assert tuple(rule.name for rule in model.outputs[1].model.rules) == ("rule2", "rule3")
    affine = model.outputs[1].model.rules[1].consequent
    assert isinstance(affine, AffineConsequent)
    assert affine.coefficients == (("load", 0), ("gate", 2)) and affine.intercept == 1

    left, right = model.Evaluate({"input1": 2, "input2": 1})
    assert left.outcome.value == pytest.approx(Fraction(53, 13))
    assert right.outcome.value == pytest.approx(Fraction(66, 13))
    assert tuple(rule.firingStrength for rule in left.outcome.rules) == (Fraction(1, 4), Fraction(9, 16))
    assert tuple(rule.firingStrength for rule in right.outcome.rules) == (Fraction(9, 16), Fraction(1, 4))

    left, right = model.Evaluate({"input1": 2, "input2": 0})
    assert left.outcome.value == pytest.approx(Fraction(11, 4))
    assert right.outcome.value == 6
    assert tuple(rule.firingStrength for rule in left.outcome.rules) == (Fraction(1, 4), Fraction(3, 4))
    assert tuple(rule.firingStrength for rule in right.outcome.rules) == (Fraction(3, 4), 0)

    with pytest.raises(CompositionEvaluationError) as failed:
        model.Evaluate({"input1": 0, "input2": 2})

    assert failed.value.outputId == "output1" and isinstance(failed.value.__cause__, UndefinedResultError)


@pytest.mark.parametrize(("family", "parameters", "point", "grade"), (
    ("trimf", (-1, 1, 3), 0, 0.5),
    ("trapmf", (-1, 1, 1, 3), 2, 0.5),
    ("gaussmf", (2, 1), 3, exp(-0.5)),
    ("sigmf", (-2, 1), 2, 1 / (1 + exp(2))),
))
def test_AdmittedGeometryFollowsTheDeclaredFormula(family, parameters, point, grade):
    """Check outside feet, a zero-width plateau, Gaussian order and signed slope."""

    member = FisMembership("synthetic", family, parameters, FisLocation("Input1.MF1", 12))
    function = BuildFisMembership(member, (0, 5))
    assert function.Evaluate(point) == pytest.approx(grade)


@pytest.mark.parametrize("domain", ((), (0,), (0, 1, 2)))
def test_MembershipBuilderRequiresExactlyTwoEndpoints(domain):
    """Direct mapper calls reject invalid domain sizes with source diagnostics."""

    member = FisMembership("synthetic", "trimf", (0, 1, 2), FisLocation("Input1.MF1", 12))

    with pytest.raises(FisError) as caught:
        BuildFisMembership(member, domain)

    assert (caught.value.category, caught.value.path, caught.value.line) == ("invalid_number", "Input1.MF1", 12)


@pytest.mark.parametrize(("field", "value", "path"), (
    ("antecedents", (True,), "Rules[1].Input[1]"),
    ("antecedents", (False,), "Rules[1].Input[1]"),
    ("antecedents", (1.0,), "Rules[1].Input[1]"),
    ("antecedents", (-1.0,), "Rules[1].Input[1]"),
    ("antecedents", ("1",), "Rules[1].Input[1]"),
    ("connector", True, "Rules[1].Connector"),
    ("connector", 1.0, "Rules[1].Connector"),
    ("connector", 2.0, "Rules[1].Connector"),
))
def test_DirectAntecedentBuilderRejectsNonintegerSlots(field, value, path):
    """A manually supplied slot or connector has the same strict type as parsed text."""

    imported = LoadSugenoFis(_EVIDENCE.read_bytes(), noFiring="raise")
    assert isinstance(imported.model, SugenoModel)
    altered = replace(imported.document.rules[0], **{field: value})

    with pytest.raises(FisError) as caught:
        BuildFisAntecedent(altered, imported.model.inputs)

    assert caught.value.path == path and caught.value.line == imported.document.rules[0].location.line


@pytest.mark.parametrize(("before", "after", "category", "path"), (
    ("Type='sugeno'", "Type='sugeno2'", "unsupported_semantics", "System.Type"),
    ("Version=2", "Version=2.000000000000000001", "unsupported_semantics", "System.Version"),
    ("NumOutputs=2", "NumOutputs=65", "limit_exceeded", "System.NumOutputs"),
    ("NumRules=3", "NumRules=4", "bad_reference", "Rules"),
    ("DefuzzMethod='wtaver'", "DefuzzMethod='wtsum'", "unsupported_operator", "System.DefuzzMethod"),
    ("AggMethod='sum'", "AggMethod='max'", "unsupported_operator", "System.AggMethod"),
    ("ImpMethod='prod'", "ImpMethod='min'", "unsupported_operator", "System.ImpMethod"),
    ("AndMethod='prod'", "AndMethod='prod'\nDefault=0", "unsupported_semantics", "System.Default"),
    ("AndMethod='prod'", "AndMethod='prod'\nAndMethod='min'", "duplicate_field", "System.AndMethod"),
    ("Range=[-10 10]", "Range=[10 -10]", "invalid_number", "Output1.Range"),
    ("Range=[-10 10]", "Range=[-10 1e999]", "invalid_number", "Output1.Range"),
    ("Range=[-10 10]", "Range=[-10 1e-999]", "invalid_number", "Output1.Range"),
    ("Name='gate'", "Name='load'", "duplicate_field", "Input2.Name"),
    ("Name='gate'", "Name='ga''te'", "malformed_document", "Input2.Name"),
    ("Name='gate'", "Name='   '", "malformed_document", "Input2.Name"),
    ("Name='gate'", "Name='a'\nPath='script.m'", "unknown_field", "Input2.Path"),
    ("[Input2]", "[Input1]", "duplicate_field", "Input1"),
    ("[Input2]", "[Input0]", "unknown_field", "Input0"),
    ("[Input2]", "[Input3]", "bad_reference", "Input3"),
    ("MF2='high':'trimf',[1 3 4]", "MF3='high':'trimf',[1 3 4]", "bad_reference", "Input1.MF3"),
    ("MF2='high':'trimf',[1 3 4]", "MF2='low':'trimf',[1 3 4]", "duplicate_field", "Input1.MF2"),
    ("MF2='high':'trimf',[1 3 4]", "MF2='high':'trimf',[1 1 4]", "unsupported_membership", "Input1.MF2"),
    ("MF2='high':'trimf',[1 3 4]", "MF2='high':'bellmf',[1 3 4]", "unsupported_membership", "Input1.MF2"),
    ("MF1='simple':'constant',[2]", "MF1='simple':'constant',[22]", "invalid_number", "Output1.MF1"),
    ("MF1='simple':'constant',[2]", "MF1='simple':'constant',[10.0000000000000001]", "invalid_number", "Output1.MF1"),
    ("MF2='linear response':'linear',[1 2 1]", "MF2='linear response':'linear',[1 2]", "malformed_document", "Output1.MF2"),
    ("1 0, 1 0", "0 0, 1 0", "unsupported_semantics", "Rules[1]"),
    ("1 0, 1 0", "3 0, 1 0", "bad_reference", "Rules[1].Input[1]"),
    ("1 0, 1 0", "1 0, -1 0", "bad_reference", "Rules[1].Output[1]"),
    ("1 0, 1 0", "1 0, 0 0", "unsupported_semantics", "Rules[1]"),
    ("(0.5) : 1", "(0.5) : 3", "unsupported_operator", "Rules[1].Connector"),
    ("(0.5) : 1", "(1.00000000000000000001) : 1", "invalid_number", "Rules[1].Weight"),
    ("(0.5) : 1", "(0e99999999999999999999999) : 1", "invalid_number", "Rules[1].Weight"),
))
def test_RejectsMalformedAndUnsupportedSource(before, after, category, path):
    """Return a stable source-bound reason instead of a partial model."""

    data = _MULTI.replace(before, after, 1).encode()

    with pytest.raises(FisError) as caught:
        ParseFis(data)

    assert (caught.value.category, caught.value.path) == (category, path)
    assert caught.value.line is not None


@pytest.mark.parametrize(("encoded", "reason"), (
    (b"\xff", "invalid_encoding"),
    (b"\xef\xbb\xbf", "invalid_encoding"),
    (b"[System]\rName='sample'", "invalid_encoding"),
    (b"%" + b"\x00", "invalid_encoding"),
    (b" " * 1_048_577, "limit_exceeded"),
    (b"\n" * 16_385, "limit_exceeded"),
    (b" " * 8_193, "limit_exceeded"),
))
def test_SourceLimitsAreAppliedBeforeCreatingModels(encoded, reason):
    """Reject invalid encoding and unbounded documents before interpreting fields."""

    with pytest.raises(FisError) as caught:
        ParseFis(encoded)

    assert caught.value.category == reason


def test_NoFiringFallbackAndAllSkippedOutputAreRejected():
    """Require explicit native behavior and a source rule for every output."""

    with pytest.raises(FisError, match="native undefined-output") as caught:
        LoadSugenoFis(_MULTI.encode(), noFiring="midpoint")

    assert caught.value.path == "System.NoFiring"

    skipped = _MULTI.replace("2 -1, 2 1", "2 -1, 2 0").replace("1 1, 0 2", "1 1, 1 0")

    with pytest.raises(FisError, match="Every output") as caught:
        ParseFis(skipped.encode())

    assert caught.value.path == "Output2"


def test_CommonReaderPreservesMamdaniGeometryAndOperators():
    """Provide one geometry-preserving source for the separate Mamdani binding."""

    text = _EVIDENCE.read_text()
    text = text.replace("Type='sugeno'", "Type='mamdani'").replace("AggMethod='sum'", "AggMethod='probor'")
    text = text.replace("DefuzzMethod='wtaver'", "DefuzzMethod='centroid'")
    text = text.replace("'constant',[2]", "'trimf',[-1 2 5]").replace("'constant',[8]", "'trapmf',[4 7 8 11]")
    document = ParseFis(text.encode())
    assert document.system.kind.value == "mamdani"
    assert document.system.impMethod.value == "prod" and document.system.aggMethod.value == "probor"
    assert [member.parameters for member in document.outputs[0].memberships] == [(-1, 2, 5), (4, 7, 8, 11)]

    with pytest.raises(FisError, match="Expected a Sugeno system") as caught:
        LoadSugenoFis(text.encode(), noFiring="raise")

    assert caught.value.path == "System.Type"


def test_DirectBindingRejectsReplacedOrUnparsedSourceRecords():
    """Check that altered operators and references cannot bypass text validation."""

    document = ParseFis(_MULTI.encode())
    system = replace(document.system, defuzzMethod=replace(document.system.defuzzMethod, value="wtsum"))
    rule = replace(document.rules[0], consequents=(999, 0), weight=2)
    replaced = replace(document, rules=(rule, *document.rules[1:]))
    rebuilt = type(document)(system, document.inputs, document.outputs, document.rules)

    for candidate in (replaced, rebuilt, replace(document, system=system)):
        with pytest.raises(FisError, match="unchanged source records") as caught:
            BuildSugenoFis(candidate, noFiring="raise")

        assert (caught.value.category, caught.value.path, caught.value.line) == ("malformed_document", "", None)

    assert BuildSugenoFis(document, noFiring="raise").document is document

    object.__setattr__(document, "rules", (rule, *document.rules[1:]))

    with pytest.raises(FisError, match="unchanged source records"):
        BuildSugenoFis(document, noFiring="raise")


def test_ExpansionLimitBeforeBindingManyScalarRules():
    """Cap active rule/output pairs even in a short textual declaration."""

    header = _MULTI.split("[Output2]", maxsplit=1)[0].replace("NumOutputs=2", "NumOutputs=64").replace("NumRules=3", "NumRules=257")
    outputs = "\n".join(f"[Output{i}]\nName='response{i}'\nRange=[0 10]\nNumMFs=1\nMF1='level':'constant',[2]" for i in range(1, 65))
    inputs = "\n".join(f"[Input{i}]\nName='input{i}'\nRange=[0 4]\nNumMFs=1\nMF1='term':'trimf',[0 1 3]" for i in (1, 2))
    rule = f"1 0, {' '.join(['1'] * 64)} (1) : 1\n"
    encoded = f"{header}\n{inputs}\n{outputs}\n[Rules]\n{rule * 257}".encode()

    with pytest.raises(FisError, match="expansion limit") as caught:
        ParseFis(encoded)

    assert (caught.value.category, caught.value.path) == ("limit_exceeded", "Rules[257]")


def test_ImportedScalarCanRoundTripThroughCanonicalV1():
    """Use the existing public configuration binding for an admitted scalar model."""

    pytest.importorskip("jsonschema")
    imported = LoadSugenoFis(_EVIDENCE.read_bytes(), noFiring="raise").model
    assert isinstance(imported, SugenoModel)
    variable = imported.inputs[0]
    terms = variable.terms
    memberships = {"m1": terms[0].fuzzySet.membershipFunction, "m2": terms[1].fuzzySet.membershipFunction}
    snapshot = AssembleModel(
        {"inputDomain": terms[0].fuzzySet.universe, "outputDomain": imported.outputUniverse}, memberships,
        {"loadScale": ScaleDefinition(LinguisticScale(terms), "inputDomain", ("t1", "t2"), ("m1", "m2"))},
        inference=SugenoBinding(imported, (("input1", "loadScale"),), ("rule1", "rule2"), "outputDomain"),
    )
    restored = LoadModel(DumpModel(snapshot)).inference
    assert isinstance(restored, SugenoBinding)
    assert [restored.model.Evaluate({"load": x}) for x in (1, 2, 3)] == [imported.Evaluate({"load": x}) for x in (1, 2, 3)]
