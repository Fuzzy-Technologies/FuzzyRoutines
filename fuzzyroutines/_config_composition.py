# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Decode and encode the opt-in named-output JSON composition envelope."""

from dataclasses import dataclass
from json import loads
from typing import cast

from ._config_export import _EncodeJsonBytes, _Object, _Wire
from ._config_json import ConfigPath, ConfigPointer, ConfigurationError, DecodeConfigJson, JsonNumber, JsonValue
from ._model_composition import _MAX_OUTPUTS, _RequireExternalId
from ._project_snapshot import _LoadProjectData
from .composition import FailurePolicy, ModelComposition, OutputBinding
from .configuration import MamdaniBinding
from .exceptions import InvalidParameterError
from .project_configuration import DumpProject, ProjectSnapshot


@dataclass(frozen=True, slots=True)
class _OutputSource:
    """Retain the wire IDs used to bind one runtime output."""

    outputId: str
    modelId: str
    routes: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class _CompositionProject:
    """Keep the project, composition, and aligned output provenance for round trips."""

    project: ProjectSnapshot
    composition: ModelComposition
    sources: tuple[_OutputSource, ...]


def _Error(category: str, path: ConfigPath, message: str) -> ConfigurationError:
    """Build a stable configuration diagnostic at the precise wire location."""

    return ConfigurationError(message, category=category, pointer=ConfigPointer(path))


def _Fields(value: JsonValue, fields: set[str], path: ConfigPath) -> dict[str, JsonValue]:
    """Require every declared member exactly once and reject unknown members."""

    if not isinstance(value, dict):
        raise _Error("invalid-shape", path, "Expected a composition object.")

    if extra := value.keys() - fields:
        raise _Error("invalid-shape", (*path, min(extra)), "Unexpected composition field.")

    if missing := fields - value.keys():
        raise _Error("invalid-shape", (*path, min(missing)), "Missing required composition field.")

    return value


def _Id(value: JsonValue, path: ConfigPath) -> str:
    """Use the in-memory composition's exact ASCII ID grammar on the wire."""

    try:
        _RequireExternalId(value)

    except InvalidParameterError as error:
        raise _Error("invalid-value", path, str(error)) from error

    return cast(str, value)


def _BindSource(project: ProjectSnapshot, value: JsonValue, index: int) -> tuple[_OutputSource, OutputBinding]:
    """Resolve one output to an inline scalar model and all of its wire input IDs."""

    path: ConfigPath = ("outputs", index)
    wire = _Fields(value, {"id", "model", "inputs"}, path)
    outputId = _Id(wire["id"], (*path, "id"))
    modelId = _Id(wire["model"], (*path, "model"))
    model = project.models.get(modelId)

    if model is None:
        raise _Error("unresolved-reference", (*path, "model"), f"Unknown inline model ID {modelId!r}.")

    binding = model.inference

    if binding is None:
        raise _Error("invalid-value", (*path, "model"), "Composition outputs require scalar inference models.")

    if isinstance(binding, MamdaniBinding) and binding.defuzzification is not None:
        raise _Error("invalid-value", (*path, "model"), "Composition v1 supports Mamdani centroid or fuzzy-set output.")

    wireIds = {inputId for inputId, _ in binding.inputs}
    inputMap = _Fields(wire["inputs"], wireIds, (*path, "inputs"))
    routes = tuple((inputId, _Id(inputMap[inputId], (*path, "inputs", inputId))) for inputId, _ in binding.inputs)
    runtimeRoutes = tuple((variable.name, externalId) for variable, (_, externalId) in zip(binding.model.inputs, routes, strict=True))
    centroid = binding.centroid if isinstance(binding, MamdaniBinding) else None
    runtime = OutputBinding(outputId, binding.model, runtimeRoutes, None if centroid is None else centroid.domain,
                            None if centroid is None else centroid.policy)

    return _OutputSource(outputId, modelId, routes), runtime


def _DecodeComposition(encoded: bytes) -> _CompositionProject:
    """Read one bounded, versioned composition without file or model execution."""

    decoded = DecodeConfigJson(encoded, embeddedProject=True)

    if not isinstance(decoded, dict):
        raise _Error("invalid-shape", (), "Expected a composition object.")

    if decoded.get("kind") != "composition":
        raise _Error("unsupported-kind", ("kind",), "Expected a composition envelope.")

    wire = _Fields(decoded, {"kind", "schemaVersion", "project", "failurePolicy", "outputs"}, ())
    version = wire["schemaVersion"]

    if not isinstance(version, JsonNumber):
        raise _Error("invalid-shape", ("schemaVersion",), "Expected an integral composition schema version.")

    exact = version.ExactDecimal()

    if exact != exact.to_integral_value():
        raise _Error("invalid-shape", ("schemaVersion",), "Expected an integral composition schema version.")

    if exact != 1:
        raise _Error("unsupported-version", ("schemaVersion",), "Unsupported composition schema version.")

    policy = wire["failurePolicy"]

    if policy != "fail-fast" and policy != "per-output":
        raise _Error("invalid-value", ("failurePolicy",), "Choose fail-fast or per-output.")

    outputs = wire["outputs"]

    if not isinstance(outputs, list) or not 1 <= len(outputs) <= _MAX_OUTPUTS:
        raise _Error("invalid-shape", ("outputs",), f"Expected an array of 1–{_MAX_OUTPUTS} output bindings.")

    try:
        project = _LoadProjectData(wire["project"], False)

    except ConfigurationError as error:
        raise ConfigurationError(str(error), category=error.category, pointer="/project" + error.pointer) from error

    sources = []
    bindings = []
    seen: set[str] = set()

    for index, value in enumerate(outputs):
        source, binding = _BindSource(project, value, index)

        if source.outputId in seen:
            raise _Error("duplicate-id", ("outputs", index, "id"), "Composition output IDs must be unique.")

        seen.add(source.outputId)
        sources.append(source)
        bindings.append(binding)

    try:
        composition = ModelComposition(tuple(bindings), cast(FailurePolicy, policy))

    except InvalidParameterError as error:
        raise _Error("invalid-value", ("outputs",), str(error)) from error

    return _CompositionProject(project, composition, tuple(sources))


def _EncodeComposition(snapshot: _CompositionProject) -> bytes:
    """Write canonical JSON and validate limits and references in the final representation."""

    project = cast(_Object, loads(DumpProject(snapshot.project)))
    outputs: list[_Wire] = [
        {"id": source.outputId, "model": source.modelId, "inputs": dict(source.routes)}
        for source in snapshot.sources
    ]
    encoded = _EncodeJsonBytes({"kind": "composition", "schemaVersion": 1, "project": project,
                                "failurePolicy": snapshot.composition.failurePolicy, "outputs": outputs})
    _DecodeComposition(encoded)

    return encoded
