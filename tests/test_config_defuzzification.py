# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Validate configured Mamdani output selections and scalar round trips."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from fuzzyroutines.configuration import (
    AssembleModel, ConfigurationError, DumpModel, LoadModel, MamdaniBinding, MamdaniDefuzzification,
)
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.domain import IntegrationDomain
from fuzzyroutines.inference import MamdaniModel
from fuzzyroutines.project_configuration import LoadProject

pytest.importorskip("jsonschema")

_GOLDEN_PROJECT = (
    Path(__file__).resolve().parents[1] / "docs" / "schemas" / "config-v1" / "fixtures" / "valid-project.json"
)
_WINDOW = IntegrationDomain(0, 1)
_INPUTS = {"Risk": 0.25}


def _GoldenModel():
    """Copy the canonical model with an explicit centroid policy."""
    return json.loads(_GOLDEN_PROJECT.read_bytes())["models"]["centroid"]


def _SelectionDocument(method="som"):
    """Replace the centroid block with an explicit geometric selection."""
    document = _GoldenModel()
    inference = document["inference"]
    del inference["centroid"]
    inference["defuzzification"] = {"method": method, "domain": {"left": 0, "right": 1}}
    return document


def _Assemble(model, inference):
    """Use the public encoder with the fixture's named definitions."""
    return AssembleModel(model.universes, model.memberships, model.scales, inference=inference)


@pytest.mark.parametrize(("method", "expected"), (
    ("bisector", 0.5), ("som", 0.4375), ("mom", 0.5), ("lom", 0.5625),
))
def test_AssembleModelRoundTripsExplicitSelectionAndExactBindings(method, expected):
    """Bind each method, round-trip v1 JSON and apply it to the real aggregate."""
    model = LoadModel(json.dumps(_GoldenModel()).encode())
    original = model.inference
    assert isinstance(original, MamdaniBinding) and original.centroid is not None
    choice = MamdaniDefuzzification(domain=_WINDOW, method=method)
    binding = replace(original, centroid=None, defuzzification=choice)
    encoded = DumpModel(_Assemble(model, binding))
    restored = LoadModel(encoded)
    assert DumpModel(restored) == encoded
    assert json.loads(encoded) == _SelectionDocument(method)

    restoredBinding = restored.inference
    assert isinstance(restoredBinding, MamdaniBinding) and restoredBinding.centroid is None
    assert restoredBinding.defuzzification == choice
    assert restoredBinding.inputs == (("risk", "risk"),) and restoredBinding.ruleIds == ("respond",)
    assert (restoredBinding.outputId, restoredBinding.outputScaleId) == ("response", "response")
    trace = restoredBinding.model.Evaluate(_INPUTS)
    assert trace.value is None and trace.rules[0].firingStrength == 0.875
    # The triangle is clipped to 7/8, leaving maxima from 7/16 to 9/16.
    assert Defuzzify(trace.outputSet, choice.method, choice.domain) == expected


def test_ProductActivationPreservesTheDeclaredAlternative(monkeypatch):
    """Reconstruct without calling membership or inference and evaluate after loading."""
    document = _SelectionDocument()
    document["inference"]["activation"] = "algebraic"

    def FailEvaluation(*arguments, **options):
        """Fail immediately if codec reconstruction evaluates a model."""
        raise AssertionError("Configuration load must leave evaluation to the caller.")

    with monkeypatch.context() as patched:
        patched.setattr(MamdaniModel, "Evaluate", FailEvaluation)
        loaded = LoadModel(json.dumps(document).encode())

    binding = loaded.inference
    assert isinstance(binding, MamdaniBinding) and binding.defuzzification is not None
    assert binding.model.activation.family == "algebraic"
    trace = binding.model.Evaluate(_INPUTS)
    assert trace.rules[0].firingStrength == 0.875
    assert Defuzzify(trace.outputSet, binding.defuzzification.method, binding.defuzzification.domain) == 0.5


@pytest.mark.parametrize(("mutation", "category", "pointer"), (
    ("both", "invalid-shape", "/inference"),
    ("activation", "invalid-value", "/inference/defuzzification"),
    ("aggregation", "invalid-value", "/inference/defuzzification"),
    ("method", "invalid-shape", "/inference/defuzzification/method"),
    ("outside", "invalid-value", "/inference/defuzzification/domain/right"),
    ("open-boundary", "invalid-value", "/inference/defuzzification/domain/left"),
    ("inverted", "invalid-value", "/inference/defuzzification/domain/right"),
    ("missing-left", "invalid-shape", "/inference/defuzzification/domain/left"),
))
def test_InvalidGeometricSelectionReportsCategoryAndPointer(mutation, category, pointer):
    """Reject incompatible controls, combiners, method IDs and domains."""
    document = _SelectionDocument()
    inference = document["inference"]
    selection = inference["defuzzification"]
    match mutation:
        case "both":
            inference["centroid"] = _GoldenModel()["inference"]["centroid"]
        case "activation":
            inference["activation"] = "boundary"
        case "aggregation":
            inference["aggregation"] = "algebraic"
        case "method":
            selection["method"] = "centroid"
        case "outside":
            selection["domain"]["right"] = 1.25
        case "open-boundary":
            document["universes"]["normalized"]["leftClosed"] = False
        case "inverted":
            selection["domain"] = {"left": 0.75, "right": 0.25}
        case "missing-left":
            del selection["domain"]["left"]

    with pytest.raises(ConfigurationError) as failure:
        LoadModel(json.dumps(document).encode())

    assert failure.value.category == category and failure.value.pointer == pointer


def test_EmbeddedProjectReportsTheConflictingControlsInModelScope():
    """Retain the offending inline model in the schema diagnostic."""
    document = _GoldenModel()
    document["inference"]["defuzzification"] = {"method": "som", "domain": {"left": 0, "right": 1}}
    envelope = {"kind": "project", "schemaVersion": 1, "models": {"choice": document}}

    with pytest.raises(ConfigurationError) as failure:
        LoadProject(json.dumps(envelope).encode())

    assert (failure.value.category, failure.value.pointer) == ("invalid-shape", "/models/choice/inference")


@pytest.mark.parametrize(("mutation", "category", "pointer"), (
    ("both", "unsupported-source", "/inference/defuzzification"),
    ("method", "unsupported-source", "/inference/defuzzification/method"),
    ("outside", "invalid-value", "/inference/defuzzification/domain/right"),
))
def test_AssembleRejectsInvalidProgrammaticChoice(mutation, category, pointer):
    """Fail closed when a directly constructed binding cannot be serialized."""
    model = LoadModel(json.dumps(_GoldenModel()).encode())
    original = model.inference
    assert isinstance(original, MamdaniBinding)
    choice = MamdaniDefuzzification(domain=_WINDOW, method="som")
    binding = replace(original, centroid=None, defuzzification=choice)

    match mutation:
        case "both":
            binding = replace(binding, centroid=original.centroid)
        case "method":
            binding = replace(binding, defuzzification=replace(choice, method="centroid"))
        case "outside":
            binding = replace(binding, defuzzification=replace(choice, domain=IntegrationDomain(0, 1.25)))

    with pytest.raises(ConfigurationError) as failure:
        _Assemble(model, binding)

    assert (failure.value.category, failure.value.pointer) == (category, pointer)


def test_UnsupportedConsequentGeometryReportsTheOwningRule():
    """Reject unsupported rule consequents during data-only validation."""
    document = _SelectionDocument()
    document["memberships"]["symmetric"] = {
        "family": "s_shoulder", "parameters": {"left": 0, "right": 1},
    }

    with pytest.raises(ConfigurationError) as failure:
        LoadModel(json.dumps(document).encode())

    assert (failure.value.category, failure.value.pointer) == ("invalid-value", "/inference/rules/0/consequent")
    assert "geometry" in str(failure.value)
