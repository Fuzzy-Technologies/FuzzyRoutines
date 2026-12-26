# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Selection and presentation binding for data-only calculator plot requests."""

from __future__ import annotations

import logging
from argparse import Namespace
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from ._plot_export import _PlotFormat, _ResolvePlotFormat
from .configuration import MamdaniBinding, ModelConfiguration, ScaleDefinition
from .exceptions import InvalidParameterError
from .plotting import ExportMembershipPlot

if TYPE_CHECKING:
    from .project_configuration import ProjectPlot, ProjectSnapshot


class _PlotUsageError(Exception):
    """Invalid plot output options or unresolved command selectors."""


def _PlotOutputFormat(output: str, background: str | None) -> _PlotFormat:
    """Check the requested suffix and JPEG-only background before reading a project."""

    try:
        outputFormat = _ResolvePlotFormat(Path(output), None, background, False)

    except InvalidParameterError as error:
        raise _PlotUsageError(str(error)) from error

    if background is not None and outputFormat != "jpeg":
        raise _PlotUsageError("--background is available only for JPEG output.")

    return outputFormat


def _SelectPlot(
    command: Namespace, project: ProjectSnapshot,
) -> tuple[ModelConfiguration, ProjectPlot | None, Mapping[str, str]]:
    """Resolve explicit selectors before applying a compatible project default."""

    modelId = command.model
    plotId = command.plot
    preset = None

    if command.evaluation is not None:
        evaluation = project.evaluations.get(command.evaluation)

        if evaluation is None or modelId is not None and modelId != evaluation.modelId:
            raise _PlotUsageError("The evaluation ID must resolve to a scenario for the selected model.")

        modelId = evaluation.modelId

    if plotId is not None:
        preset = project.plots.get(plotId)

        if preset is None:
            raise _PlotUsageError(f"Unknown plot ID: {plotId!r}.")

        if modelId is not None and modelId != preset.modelId:
            raise _PlotUsageError(f"Plot {plotId!r} belongs to model {preset.modelId!r}.")

        modelId = preset.modelId

    defaults = project.defaults

    if modelId is None:
        if defaults is None:
            raise _PlotUsageError("An explicit project model ID is required.")

        modelId = defaults.modelId

    try:
        model = project.SelectModel(modelId)

    except KeyError as error:
        raise _PlotUsageError(f"Unknown model ID: {modelId!r}.") from error

    if (
        not command.rules and not command.response and preset is None and command.scale is None and defaults is not None
        and defaults.plotId is not None and modelId == defaults.modelId
    ):
        preset = project.plots[defaults.plotId]

    return model, preset, project.units.get(modelId, {})


def _PlotScale(
    definition: ScaleDefinition, preset: ProjectPlot | None, unit: str | None,
) -> tuple[str, str, dict[str, str]]:
    """Bind display labels and translate wire term IDs to runtime term names."""

    title = "Membership functions"
    coordinateLabel = "Coordinate"
    colors = {}

    if preset is not None:
        if preset.title is not None:
            title = preset.title

        if preset.xLabel is not None:
            coordinateLabel = preset.xLabel

        colors = {
            term.name: preset.termColors[termId]
            for termId, term in zip(definition.termIds, definition.scale.terms, strict=True)
            if termId in preset.termColors
        }

    if unit is not None:
        coordinateLabel = f"{coordinateLabel} ({unit})"

    return title, coordinateLabel, colors


def _PlotInference(
    command: Namespace, model: ModelConfiguration, units: Mapping[str, str], scenario: Mapping[str, float],
) -> None:
    """Translate wire identifiers only after checking that each input is bound once."""

    binding = model.inference

    if binding is None:
        raise _PlotUsageError("The selected model has no inference rules.")

    variables = tuple(zip(binding.inputs, binding.model.inputs, strict=True))
    names = {key: variable.name for (key, _), variable in variables}
    values = {**scenario, **command.input}
    axes: dict[str, tuple[float, float, int]] = command.axis

    if values.keys() & axes.keys() or values.keys() | axes.keys() != names.keys():
        raise _PlotUsageError("Bind each model input exactly once as a fixed value or an axis.")

    inputs = {names[key]: value for key, value in values.items()}
    centroid = binding.centroid if isinstance(binding, MamdaniBinding) else None
    selection = binding.defuzzification if isinstance(binding, MamdaniBinding) else None
    choice = centroid or selection
    domain = None if choice is None else choice.domain
    method = None if selection is None else selection.method
    policy = None if centroid is None else centroid.policy

    if command.rules:
        from .rule_plots import ExportRulePlot

        ExportRulePlot(
            binding.model, inputs, command.output, integrationDomain=domain, centroidPolicy=policy,
            defuzzificationMethod=method, ruleIds=binding.ruleIds, formatName=command.plotFormat, background=command.background,
            overwrite=command.overwrite, mobile=command.mobile,
        )

        return

    if isinstance(binding, MamdaniBinding):
        if domain is None:
            raise _PlotUsageError("A Mamdani response needs a configured centroid domain or defuzzification method and domain.")

        outputId = model.scales[binding.outputScaleId].universeId
        outputLabel = binding.outputId

    else:
        outputId = binding.outputUniverseId
        outputLabel = "Response"

    from .response_plots import ExportResponsePlot

    inputUnits = {
        names[key]: units[scale.universeId]
        for key, scaleId in binding.inputs
        if (scale := model.scales[scaleId]).universeId in units
    }
    ExportResponsePlot(
        binding.model, command.output, axes={names[key]: spec for key, spec in axes.items()},
        fixedInputs=inputs, inputUnits=inputUnits, outputLabel=outputLabel, outputUnit=units.get(outputId),
        integrationDomain=domain, centroidPolicy=policy, defuzzificationMethod=method,
        formatName=command.plotFormat,
        background=command.background, overwrite=command.overwrite, mobile=command.mobile,
    )


def _PlotResult(command: Namespace, document: ModelConfiguration | ProjectSnapshot) -> dict[str, object]:
    """Render the configured scale and publish only to the caller's output path."""

    preset = None
    units: Mapping[str, str] = {}

    if isinstance(document, ModelConfiguration):
        if command.model is not None or command.plot is not None:
            raise _PlotUsageError("Standalone models do not accept model or plot selectors.")

        model = document

    else:
        model, preset, units = _SelectPlot(command, document)

    scenario: Mapping[str, float] = {}

    if command.evaluation is not None:
        if isinstance(document, ModelConfiguration):
            raise _PlotUsageError("Standalone models do not accept evaluation selectors.")

        scenario = document.evaluations[command.evaluation].inputs

    def _KeepDiagnostic(record: logging.LogRecord) -> bool:
        """Exclude only Matplotlib's cold-start progress notice from the CLI protocol."""

        return record.getMessage() != "Matplotlib is building the font cache; this may take a moment."

    fontLogger = logging.getLogger("matplotlib.font_manager")
    fontLogger.addFilter(_KeepDiagnostic)

    try:
        if command.rules or command.response:
            _PlotInference(command, model, units, scenario)

        else:
            _PlotMembership(command, model, preset, units)

    finally:
        fontLogger.removeFilter(_KeepDiagnostic)

    return {"output": command.output, "format": command.plotFormat}


def _PlotMembership(
    command: Namespace, model: ModelConfiguration, preset: ProjectPlot | None, units: Mapping[str, str],
) -> None:
    """Apply presentation settings to the selected membership scale."""

    scaleId = preset.scaleId if preset is not None else command.scale

    if scaleId is None:
        raise _PlotUsageError("An explicit scale or an applicable plot preset is required.")

    definition = model.scales.get(scaleId)

    if definition is None:
        raise _PlotUsageError(f"Unknown scale ID: {scaleId!r}.")

    title, coordinateLabel, termColors = _PlotScale(definition, preset, units.get(definition.universeId))

    ExportMembershipPlot(
        definition.scale, command.output, formatName=command.plotFormat, background=command.background,
        overwrite=command.overwrite, title=title, coordinateLabel=coordinateLabel, termColors=termColors,
    )
