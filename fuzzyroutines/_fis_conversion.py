# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bounded exchange between admitted FIS models and existing v1 codecs."""

import json
from typing import Literal, cast

from ._config_composition import _DecodeComposition, _EncodeComposition
from ._config_scale_model import _ConfiguredMembership
from ._model_composition import _RequireExternalId
from .composition import ModelComposition
from .configuration import (
    AssembleModel,
    DumpModel,
    MamdaniBinding,
    MamdaniCentroid,
    ModelConfiguration,
    ScaleDefinition,
    SugenoBinding,
)
from .defuzzification import CentroidPolicy
from .domain import IntegrationDomain
from .exceptions import InvalidParameterError
from .fis import BuildSugenoFis, FisError, FisVariable, ParseFis, SugenoFisImport
from .fis_writer import DumpFis
from .inference import MamdaniModel, SugenoModel
from .linguistic import LinguisticScale
from .mamdani_fis import BuildMamdaniFis, MamdaniFisImport
from .project_configuration import DumpProject, LoadProject

type _Imported = MamdaniFisImport | SugenoFisImport


def _ReadFisModel(encoded: bytes) -> _Imported:
    """Validate and map one complete text FIS without evaluating observations."""

    document = ParseFis(encoded)

    if document.system.kind.value == "mamdani":
        return BuildMamdaniFis(document, noFiring="raise")

    return BuildSugenoFis(document, noFiring="raise")


def _ScalarConfiguration(
    model: MamdaniModel | SugenoModel, domain: IntegrationDomain | None,
    sources: tuple[FisVariable, ...],
) -> ModelConfiguration:
    """Assign positional wire IDs to one native model without changing its terms."""

    universes = {}
    memberships = {}
    scales = {}
    variables = (*model.inputs, model.output) if isinstance(model, MamdaniModel) else model.inputs
    inputs = tuple((f"input{index}", f"scale{index}") for index in range(1, len(model.inputs) + 1))

    for index, variable in enumerate(variables, 1):
        universeId = f"range{index}"
        universes[universeId] = variable.terms[0].fuzzySet.universe
        termIds = tuple(f"term{position}" for position in range(1, len(variable.terms) + 1))
        membershipIds = tuple(f"mf{index}-{termId}" for termId in termIds)

        for membershipId, term in zip(membershipIds, variable.terms, strict=True):
            memberships[membershipId] = cast(_ConfiguredMembership, term.fuzzySet.membershipFunction)

        try:
            scale = LinguisticScale(variable.terms)

        except InvalidParameterError as error:
            location = sources[index - 1].location
            raise FisError(
                str(error), category="unsupported_semantics", path=location.path, line=location.line,
            ) from error

        scales[f"scale{index}"] = ScaleDefinition(scale, universeId, termIds, membershipIds)

    ruleIds = tuple(rule.name for rule in model.rules)
    binding: MamdaniBinding | SugenoBinding

    if isinstance(model, MamdaniModel):
        assert domain is not None
        binding = MamdaniBinding(
            model, inputs, ruleIds, "output1", f"scale{len(variables)}",
            MamdaniCentroid(domain, CentroidPolicy()),
        )

    else:
        universes["outputRange"] = model.outputUniverse
        binding = SugenoBinding(model, inputs, ruleIds, "outputRange")

    return AssembleModel(universes, memberships, scales, inference=binding)


def _NativeProject(source: _Imported, formatName: Literal["json", "yaml"]) -> bytes:
    """Encode one admitted output as a project or several as a JSON composition."""

    model = source.model
    document = source.document
    project: dict[str, object] = {"kind": "project", "schemaVersion": 1}

    if not isinstance(model, ModelComposition):
        domain = source.integrationDomain if isinstance(source, MamdaniFisImport) else None
        configuration = _ScalarConfiguration(model, domain, (*document.inputs, *document.outputs))
        project["models"] = {"fisModel": json.loads(DumpModel(configuration))}
        project["defaults"] = {"model": "fisModel"}
        return DumpProject(LoadProject(json.dumps(project, separators=(",", ":")).encode("utf-8")), formatName=formatName)

    if formatName != "json":
        location = document.system.numOutputs.location
        raise FisError(
            "Multiple outputs require an existing JSON composition v1 destination.",
            category="unsupported_semantics", path=location.path, line=location.line,
        )

    models = {}
    outputs = []

    for index, (binding, output) in enumerate(zip(model.outputs, document.outputs, strict=True), 1):
        outputId = binding.outputId

        if isinstance(binding.model, SugenoModel):
            outputId = output.name.value

            try:
                _RequireExternalId(outputId)

            except InvalidParameterError as error:
                location = output.name.location
                raise FisError(
                    "A Sugeno output name must be representable as a v1 output ID.",
                    category="unsupported_semantics", path=location.path, line=location.line,
                ) from error

        configuration = _ScalarConfiguration(binding.model, binding.integrationDomain, (*document.inputs, output))
        modelId = f"component{index}"
        models[modelId] = json.loads(DumpModel(configuration))
        routes = {f"input{position}": external for position, (_, external) in enumerate(binding.inputs, 1)}
        outputs.append({"id": outputId, "model": modelId, "inputs": routes})

    project["models"] = models
    wire = {
        "kind": "composition", "schemaVersion": 1, "project": project,
        "failurePolicy": "fail-fast", "outputs": outputs,
    }
    return _EncodeComposition(_DecodeComposition(json.dumps(wire, separators=(",", ":")).encode("utf-8")))


def _NativeToFis(source: ModelConfiguration, *, name: str, outputName: str | None) -> bytes:
    """Preserve scalar inference and reject v1 settings outside the FIS profile."""

    binding = source.inference

    if binding is None:
        raise FisError("FIS conversion requires scalar inference.", category="unsupported_semantics", path="System.Type")

    domain = None

    if isinstance(binding, MamdaniBinding):
        if binding.defuzzification is not None or binding.centroid is None or binding.centroid.policy != CentroidPolicy():
            raise FisError(
                "FIS conversion requires a centroid with the native default policy.",
                category="unsupported_semantics", path="System.DefuzzMethod",
            )

        domain = binding.centroid.domain

    return DumpFis(
        binding.model, discardMetadata=True, name=name, outputName=outputName, integrationDomain=domain,
    )


def _CompositionToFis(encoded: bytes, *, name: str, ruleOrder: tuple[str, ...]) -> bytes:
    """Require the caller's shared rule order for a representable JSON composition."""

    source = _DecodeComposition(encoded)

    if any(source.project.units.get(binding.modelId) for binding in source.sources):
        raise FisError("FIS cannot represent named project units.", category="unsupported_semantics", path="System.Units")

    return DumpFis(source.composition, discardMetadata=True, name=name, ruleOrder=ruleOrder)
