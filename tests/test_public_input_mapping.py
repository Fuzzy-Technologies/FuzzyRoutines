# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Public affine mapping boundaries, scale evaluation and v1 project integration."""

import json
from dataclasses import FrozenInstanceError
from math import copysign, inf, nextafter
from pathlib import Path

import pytest

from fuzzyroutines.configuration import ConfigurationError, SugenoBinding
from fuzzyroutines.domain import ContinuousUniverse, DiscreteUniverse
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from fuzzyroutines.input_mapping import AffineInputMapping, MissingObservationError
from fuzzyroutines.presets import CreateUniversalFuzzyScale
from fuzzyroutines.project_configuration import DumpProject, LoadProject


def test_PhysicalTemperatureUsesTheHistoricalScaleUniverse():
    """Bind an explicit physical range to the existing historical scale."""

    scale = CreateUniversalFuzzyScale()
    universe = scale.terms[0].fuzzySet.universe
    assert isinstance(universe, ContinuousUniverse)
    mapping = AffineInputMapping(10, 50, universe, "°C", "1")
    coordinate = mapping.Forward(30, unit="°C")

    assert mapping.targetUniverse is universe
    assert universe.Contains(coordinate)
    assert coordinate == 0.5
    assert scale.Fuzzify(coordinate).selectedTerms[0].name == "Med"
    assert mapping.Inverse(coordinate, unit="1") == 30.0


def test_SourceUnitsAndEndpointRepresentationsAreExplicit():
    """Preserve signed endpoint zero and require the declared unit identity."""

    universe = ContinuousUniverse(-1, -0.0, True, True)
    mapping = AffineInputMapping(-0.0, 1, universe, "kN", "1")

    assert copysign(1, mapping.Forward(1, unit="kN")) == -1
    assert copysign(1, mapping.Inverse(-1, unit="1")) == -1

    with pytest.raises(InvalidParameterError, match="must match 'kN'"):
        mapping.Forward(0.5, unit="kn")

    with pytest.raises(FrozenInstanceError):
        mapping.sourceUnit = "N"


@pytest.mark.parametrize("direction", ["Forward", "Inverse"])
def test_PublicErrorsSeparateMissingInvalidAndOutOfRange(direction):
    """Keep missing data distinct from invalid numbers and adjacent overflow."""

    universe = ContinuousUniverse(0, 1, True, True)
    mapping = AffineInputMapping(0, 1, universe, "1", "1")
    operation = getattr(mapping, direction)

    with pytest.raises(MissingObservationError, match="missing"):
        operation(None, unit="1")

    with pytest.raises(InvalidParameterTypeError, match="float or integer"):
        operation(True, unit="1")

    with pytest.raises(InvalidParameterError, match="exactly representable"):
        operation(2**53 + 1, unit="1")

    with pytest.raises(InvalidDomainError, match="outside the closed input interval"):
        operation(nextafter(1, inf), unit="1")


@pytest.mark.parametrize(
    "universe",
    [
        ContinuousUniverse(0, 1, True, False),
        ContinuousUniverse(0, None, True, False),
    ],
)
def test_TargetUniverseMustBeFiniteAndClosed(universe):
    """Reject target universes with an open or unbounded side."""

    with pytest.raises(InvalidDomainError, match="finite and closed"):
        AffineInputMapping(0, 1, universe, "1", "1")


def test_TargetUniverseMustBeContinuousAndExactlyRepresentable():
    """Reject a discrete domain and a closed domain with a lossy integer bound."""

    with pytest.raises(InvalidParameterTypeError, match="ContinuousUniverse"):
        AffineInputMapping(0, 1, DiscreteUniverse((0, 1)), "1", "1")

    universe = ContinuousUniverse(2**53 + 1, 2**53 + 4, True, True)

    with pytest.raises(InvalidParameterError, match="targetUniverse.left.*exactly representable"):
        AffineInputMapping(0, 1, universe, "1", "1")


def test_RiskNormalizationProducesADeterministicV1Scenario():
    """Bind the physical range to a loaded input scale and evaluate the saved coordinate."""

    pytest.importorskip("jsonschema")
    fixture = Path(__file__).resolve().parents[1] / "docs/schemas/config-v1/fixtures/valid-project.json"
    projectBytes = fixture.read_bytes()
    model = LoadProject(projectBytes).SelectModel()
    universe = model.universes[model.scales["risk"].universeId]
    assert isinstance(universe, ContinuousUniverse), "Load the declared continuous risk input universe."
    mapping = AffineInputMapping(200, 1000, universe, "points", "1")
    observation = 800
    document = json.loads(projectBytes)
    document["evaluations"]["observedRisk"] = {"model": "weighted", "inputs": {"risk": observation}, "trace": True}

    with pytest.raises(ConfigurationError) as failure:
        LoadProject(json.dumps(document).encode("utf-8"))

    assert (failure.value.category, failure.value.pointer) == (
        "invalid-value", "/evaluations/observedRisk/inputs/risk",
    ), "V1 scenarios must keep requiring coordinates in the model's universe."
    document["evaluations"]["observedRisk"]["inputs"]["risk"] = mapping.Forward(observation, unit="points")
    project = LoadProject(json.dumps(document).encode("utf-8"))
    encoded = DumpProject(project)
    restored = LoadProject(encoded)
    scenario = restored.evaluations["observedRisk"]
    binding = restored.SelectModel(scenario.modelId).inference

    assert DumpProject(restored) == encoded, "Retain the normalized scenario deterministically in v1."
    assert scenario.inputs == {"risk": 0.75}, "Persist the expected coordinate under the wire input ID."
    assert mapping.Inverse(scenario.inputs["risk"], unit="1") == observation, "Recover the original physical score."
    assert isinstance(binding, SugenoBinding), "Resolve the saved evaluation's Sugeno binding."
    assert binding.model.Evaluate({"Risk": scenario.inputs["risk"]}).value == 0.796875, (
        "Passing the normalized coordinate under the runtime name must reproduce the weighted score."
    )
