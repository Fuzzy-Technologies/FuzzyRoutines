# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Public readable-rule parsing, formatting and standalone model binding."""

import json
from dataclasses import replace
from math import copysign
from pathlib import Path
from random import Random
from string import ascii_letters as ASCII_LETTERS
from typing import Literal

import pytest

from fuzzyroutines.configuration import ConfigurationError, LoadModel, MamdaniBinding, SugenoBinding
from fuzzyroutines.exceptions import InvalidParameterTypeError
from fuzzyroutines.inference import AffineConsequent, AllOf, MamdaniRule, NotCondition, SugenoRule, TermCondition
from fuzzyroutines.project_configuration import DumpProject, LoadProject
from fuzzyroutines.rule_grammar import BindRule, FormatConfiguredRule, FormatRule, ParseRule, RuleTextError

_FIXTURE = Path(__file__).resolve().parents[1] / "docs" / "schemas" / "config-v1" / "fixtures" / "valid-project.json"
_MAMDANI = 'RULE respond "Respond" IF NOT "Risk" IS "High" THEN TERM "Central" WEIGHT 1'
_CONSTANT = 'RULE base "Base" IF NOT "Risk" IS "High" THEN CONSTANT 0.25 WEIGHT 1'
_AFFINE = ('RULE adjust "Настройка" IF "Risk" IS "High" AND ("Aux" IS "High" AND NOT "Risk" IS "High") '
           'THEN AFFINE(0.5, "Aux": -0, "Risk": 0.5) WEIGHT 0.5')


def test_PublicRoundTripPreservesSpansAndCanonicalBytes() -> None:
    """Retain the exact half-open byte spans, signed zero and original spelling."""

    source = 'RULE next "温度" IF "Risk" IS "High" THEN AFFINE(0,"Risk":-0) WEIGHT 1'.encode()
    draft = ParseRule(source)
    assert draft.identifier == "next" and draft.name == "温度"
    start, end = draft.identifierSpan
    assert source[start:end] == b"next"
    start, end = draft.nameSpan
    assert source[start:end] == '"温度"'.encode()
    canonical = FormatRule(draft)
    assert canonical == source.replace(b',"Risk":-0', b', "Risk": -0') + b"\n"
    assert FormatRule(ParseRule(canonical)) == canonical


def test_PublicMalformedAndCanonicalErrorsRetainOriginalOffsets() -> None:
    """Report hostile tokens and expanded-output overflow at their source bytes."""

    prefix = 'RULE next "温度" IF "Risk" IS "High" '.encode()
    source = prefix + b'+ "More" THEN CONSTANT 0 WEIGHT 1'

    with pytest.raises(RuleTextError) as malformed:
        ParseRule(source)

    assert (malformed.value.category, malformed.value.offset) == ("malformed-input", len(prefix))
    pairs = b"".join(f',"x{index:03d}{"a" * 246}":0'.encode() for index in range(255))
    compact = b'RULE r "R" IF "Risk" IS "High" THEN AFFINE(0' + pairs + b") WEIGHT 1"
    draft = ParseRule(compact)

    with pytest.raises(RuleTextError) as overflow:
        FormatRule(draft)

    assert (overflow.value.category, overflow.value.offset) == ("exceeded-limit", len(compact))


def test_PublicBindingPreservesConfiguredIdsAndScalarParity() -> None:
    """Resolve exact names, preserve the model and return independently owned wire data."""

    pytest.importorskip("jsonschema")
    document = json.loads(_FIXTURE.read_bytes())["models"]["weighted"]
    configuration = LoadModel(json.dumps(document).encode())
    inference = configuration.inference
    assert isinstance(inference, SugenoBinding)
    source = 'RULE next "温度" IF "Risk" IS "High" THEN AFFINE(0.25,"Risk":0.5) WEIGHT 1'.encode()
    bound = BindRule(ParseRule(source), configuration)
    assert isinstance(bound.rule, SugenoRule)
    reference = SugenoRule("温度", TermCondition("Risk", "High"), AffineConsequent(0.25, (("Risk", 0.5),)), 1)
    assert bound.rule == reference
    assert bound.ToWire() == {
        "id": "next", "name": "温度", "weight": 1.0,
        "antecedent": {"kind": "term", "input": "risk", "term": "high"},
        "consequent": {"kind": "affine", "intercept": 0.25, "coefficients": [{"input": "risk", "value": 0.5}]},
    }
    wire = bound.ToWire()
    antecedent = wire["antecedent"]
    assert isinstance(antecedent, dict)
    antecedent["term"] = "different"
    assert bound.ToWire()["antecedent"] == {"kind": "term", "input": "risk", "term": "high"}
    actual = replace(inference.model, rules=(bound.rule,)).Evaluate({"Risk": 0.25})
    expected = replace(inference.model, rules=(reference,)).Evaluate({"Risk": 0.25})
    assert actual == expected and actual.value == 0.375
    assert inference.ruleIds == ("base", "increase")
    unknown = source.replace(b'"Risk" IS', b'"risk" IS')

    with pytest.raises(RuleTextError) as unresolved:
        BindRule(ParseRule(unknown), configuration)

    assert unresolved.value.category == "unresolved-binding"
    assert unresolved.value.offset == unknown.index(b'"risk"')


def _ProjectBytes(document: object, formatName: Literal["json", "yaml"]) -> bytes:
    """Encode an authoring document outside the strict v1 conversion API."""

    if formatName == "yaml":
        yaml = pytest.importorskip("yaml")

        return yaml.safe_dump(document, allow_unicode=True).encode("utf-8")

    return json.dumps(document, ensure_ascii=False).encode("utf-8")


@pytest.mark.parametrize("formatName", ("json", "yaml"))
def test_ProjectReadableRulesMatchTypedRulesAndExportPortableWire(formatName: Literal["json", "yaml"]) -> None:
    """Load both authoring codecs, compare ordered trees and evaluate against typed rules."""

    pytest.importorskip("jsonschema")
    document = json.loads(_FIXTURE.read_bytes())
    models = document["models"]
    weighted = models["weighted"]["inference"]
    weighted["inputs"].append({"id": "aux", "name": "Aux", "scale": "risk"})
    weighted["rules"][1] = _AFFINE
    document["evaluations"]["quarter"]["inputs"]["aux"] = 0.25
    with pytest.raises(ConfigurationError) as strict:
        LoadProject(_ProjectBytes(document, formatName), formatName=formatName)

    assert (strict.value.category, strict.value.pointer) == ("invalid-shape", "/models/weighted/inference/rules/1")
    models["centroid"]["inference"]["rules"] = [_MAMDANI]
    project = LoadProject(_ProjectBytes(document, formatName), formatName=formatName, readableRules=True)
    riskHigh = TermCondition("Risk", "High")
    centroid = project.SelectModel("centroid").inference
    assert isinstance(centroid, MamdaniBinding)
    expectedMamdani = MamdaniRule("Respond", NotCondition(riskHigh), "Central", 1)
    assert centroid.model.rules == (expectedMamdani,)
    assert centroid.centroid is not None
    window, policy = centroid.centroid.domain, centroid.centroid.policy
    actualMamdani = centroid.model.Evaluate({"Risk": 0.25}, window, policy)
    referenceMamdani = replace(centroid.model, rules=(expectedMamdani,)).Evaluate({"Risk": 0.25}, window, policy)
    assert actualMamdani.rules[0].firingStrength == referenceMamdani.rules[0].firingStrength == 0.875
    assert actualMamdani.value == referenceMamdani.value == 0.5

    selected = project.SelectModel()
    inference = selected.inference
    assert isinstance(inference, SugenoBinding)
    expected = SugenoRule(
        "Настройка", AllOf((riskHigh, AllOf((TermCondition("Aux", "High"), NotCondition(riskHigh))))),
        AffineConsequent(0.5, (("Aux", -0.0), ("Risk", 0.5))), 0.5,
    )
    assert inference.ruleIds == ("base", "adjust") and inference.model.rules[1] == expected
    coordinates = {"Risk": 0.25, "Aux": 0.25}
    actual = inference.model.Evaluate(coordinates)
    assert actual == replace(inference.model, rules=(inference.model.rules[0], expected)).Evaluate(coordinates)
    assert actual.rules[1].firingStrength == 0.0625 and actual.rules[1].consequentValue == 0.625

    canonicalMamdani = FormatConfiguredRule(project.SelectModel("centroid"), "respond")
    canonicalBase = FormatConfiguredRule(selected, "base")
    canonicalAffine = FormatConfiguredRule(selected, "adjust")
    assert canonicalMamdani == (_MAMDANI + "\n").encode()
    assert canonicalBase == (_CONSTANT + "\n").encode()
    assert canonicalAffine == (_AFFINE + "\n").encode()
    weighted["rules"] = [canonicalBase.decode(), canonicalAffine.decode()]
    models["centroid"]["inference"]["rules"] = [canonicalMamdani.decode()]
    reparsed = LoadProject(_ProjectBytes(document, formatName), formatName=formatName, readableRules=True)
    exported = DumpProject(project, formatName=formatName)
    restored = LoadProject(exported, formatName=formatName)
    assert DumpProject(reparsed) == DumpProject(restored) == DumpProject(project)
    restoredInference = restored.SelectModel().inference
    assert isinstance(restoredInference, SugenoBinding)
    consequent = restoredInference.model.rules[1].consequent
    assert isinstance(consequent, AffineConsequent) and copysign(1, consequent.coefficients[0][1]) == -1
    assert restored.defaults == project.defaults and restored.evaluations == project.evaluations


@pytest.mark.parametrize("formatName", ("json", "yaml"))
def test_ProjectReadableRulesRejectInvalidSemanticsAtSourceToken(formatName: Literal["json", "yaml"]) -> None:
    """Keep exact model-relative and UTF-8 token locations across both codecs."""

    pytest.importorskip("jsonschema")
    document = json.loads(_FIXTURE.read_bytes())
    rules = document["models"]["weighted"]["inference"]["rules"]

    for source, token, last, category in (
        ('RULE new "Новый" IF "Risk" IS "HIGH" THEN CONSTANT 0 WEIGHT 1', '"HIGH"', False, "unresolved-binding"),
        ('RULE new "Новый" IF "Risk" IS "High" THEN TERM "High" WEIGHT 1', 'TERM', False, "invalid-rule-semantics"),
        ('RULE new "Новый" IF "Risk" IS "High" THEN CONSTANT 2 WEIGHT 1', '2', False, "invalid-rule-semantics"),
        (('RULE new "Новый" IF "Risk" IS "High" THEN AFFINE(0, "Risk": 1, "Risk": 2) WEIGHT 1'),
         '"Risk"', True, "invalid-rule-semantics"),
        (_CONSTANT, 'base', False, "invalid-rule-semantics"),
        (_CONSTANT.replace("RULE base", "RULE new"), '"Base"', False, "invalid-rule-semantics"),
    ):
        rules[1] = source
        data = _ProjectBytes(document, formatName)
        position = source.rindex(token) if last else source.index(token)

        with pytest.raises(ConfigurationError) as failure:
            LoadProject(data, formatName=formatName, readableRules=True)

        error = failure.value
        assert (error.category, error.pointer, getattr(error, "offset", None)) == (
            category, "/models/weighted/inference/rules/1", len(source[:position].encode()),
        )


def test_ProjectReadableRulesRejectSeededMalformedAndCodeLikeTokens() -> None:
    """Treat unexpected tokens as source data and report their exact location."""

    pytest.importorskip("jsonschema")
    document = json.loads(_FIXTURE.read_bytes())
    rules = document["models"]["weighted"]["inference"]["rules"]
    generator = Random(415)
    tokens = ["".join(generator.choices(ASCII_LETTERS, k=13)) for _ in range(24)]
    prefix = 'RULE new "Новый" IF "Risk" IS "High" '
    offset = len(prefix.encode())

    for token in (*tokens, "XOR", "VERY", "+", "# comment", "__import__(\"os\")", "eval(0)"):
        rules[1] = prefix + token + ' THEN CONSTANT 0 WEIGHT 1'

        with pytest.raises(ConfigurationError) as failure:
            LoadProject(_ProjectBytes(document, "json"), readableRules=True)

        error = failure.value
        assert (error.category, error.pointer, getattr(error, "offset", None)) == (
            "malformed-input", "/models/weighted/inference/rules/1", offset,
        )


def test_TypedExportRejectsAbsentAndUnrepresentableRulesWithoutSourceOffset() -> None:
    """Report typed export failures without inventing a source location."""

    pytest.importorskip("jsonschema")
    document = json.loads(_FIXTURE.read_bytes())["models"]["weighted"]
    inference = document["inference"]
    rule = inference["rules"][1]
    term = {"kind": "term", "input": "risk", "term": "high"}
    rule["antecedent"] = {"kind": "all", "operands": [term] * 1100}
    configuration = LoadModel(json.dumps(document).encode())

    with pytest.raises(RuleTextError) as missing:
        FormatConfiguredRule(configuration, "missing")

    with pytest.raises(RuleTextError) as overflow:
        FormatConfiguredRule(configuration, "increase")

    assert (missing.value.category, missing.value.offset) == ("unresolved-binding", None)
    assert (overflow.value.category, overflow.value.offset) == ("exceeded-limit", None)


@pytest.mark.parametrize("option", ("false", 1, None))
def test_ProjectReadableRulesRequiresBooleanOptIn(option: object) -> None:
    """Reject truthy and falsey substitutes for the explicit authoring flag."""

    with pytest.raises(InvalidParameterTypeError, match="readableRules must be a boolean"):
        LoadProject(b"{}", readableRules=option)


@pytest.mark.parametrize("formatName", ("json", "yaml"))
def test_ProjectReadableRulesRejectsUnserializableV1Depth(formatName: Literal["json", "yaml"]) -> None:
    """Check container depth after lowering an otherwise valid grouped rule."""

    pytest.importorskip("jsonschema")
    document = json.loads(_FIXTURE.read_bytes())
    rules = document["models"]["weighted"]["inference"]["rules"]
    leaf = '"Risk" IS "High"'
    antecedent = leaf

    for level in range(45):
        antecedent = f"{leaf} AND ({antecedent})"

        if level == 39:
            rules[1] = f'RULE deep "Глубина" IF {antecedent} THEN CONSTANT 0.75 WEIGHT 1'
            project = LoadProject(_ProjectBytes(document, formatName), formatName=formatName, readableRules=True)
            assert DumpProject(LoadProject(DumpProject(project))) == DumpProject(project)

    rules[1] = f'RULE deep "Глубина" IF {antecedent} THEN CONSTANT 0.75 WEIGHT 1'

    with pytest.raises(ConfigurationError, match="96-container nesting limit") as overflow:
        LoadProject(_ProjectBytes(document, formatName), formatName=formatName, readableRules=True)

    error = overflow.value
    assert (error.category, error.pointer, getattr(error, "offset", None)) == (
        "exceeded-limit", "/models/weighted/inference/rules/1", len(rules[1].encode()),
    )


@pytest.mark.parametrize(("wideIds", "limit"), ((False, "65,536-node"), (True, "1,048,576-byte")))
def test_ProjectReadableRulesRejectsAggregateWireOverflow(wideIds: bool, limit: str) -> None:
    """Apply strict JSON budgets to the expanded project, even with bounded individual rules."""

    pytest.importorskip("jsonschema")
    model = json.loads(_FIXTURE.read_bytes())["models"]["weighted"]

    if wideIds:
        model["inference"]["inputs"][0]["id"] = "r" * 64
        model["scales"]["risk"]["terms"][0]["id"] = "h" * 64

    antecedent = " OR ".join(['"Risk" IS "High"'] * 900)
    rules = [f'RULE r{index} "Rule {index}" IF {antecedent} THEN CONSTANT 0.5 WEIGHT 1' for index in range(12)]
    model["inference"]["rules"] = rules
    document = {"kind": "project", "schemaVersion": 1, "models": {"weighted": model}}

    with pytest.raises(ConfigurationError, match=limit) as overflow:
        LoadProject(_ProjectBytes(document, "json"), readableRules=True)

    error = overflow.value
    assert error.category == "exceeded-limit"

    if wideIds:
        assert error.pointer == "" and getattr(error, "offset", None) is None

    else:
        ruleIndex = int(error.pointer.split("/")[-1])
        assert error.pointer == f"/models/weighted/inference/rules/{ruleIndex}"
        assert getattr(error, "offset", None) == len(rules[ruleIndex].encode())


def test_PublicBindingRejectsNonlinearGeometricMamdaniConsequent() -> None:
    """Enforce the model's geometric method when binding a previously unused output term."""

    pytest.importorskip("jsonschema")
    model = json.loads(_FIXTURE.read_bytes())["models"]["centroid"]
    del model["inference"]["centroid"]
    model["inference"]["defuzzification"] = {"method": "som", "domain": {"left": 0, "right": 1}}
    model["scales"]["response"]["terms"].append({"id": "curve", "name": "Curve", "membership": "rising"})
    configuration = LoadModel(json.dumps(model).encode())
    source = b'RULE curved "Curved" IF "Risk" IS "High" THEN TERM "Curve" WEIGHT 1'

    with pytest.raises(RuleTextError) as failure:
        BindRule(ParseRule(source), configuration)

    assert (failure.value.category, failure.value.offset) == ("invalid-rule-semantics", source.index(b'"Curve"'))
