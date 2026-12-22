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
from .configuration import ModelConfiguration, ScaleDefinition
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
        preset is None and command.scale is None and defaults is not None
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

    scaleId = preset.scaleId if preset is not None else command.scale

    if scaleId is None:
        raise _PlotUsageError("An explicit scale or an applicable plot preset is required.")

    definition = model.scales.get(scaleId)

    if definition is None:
        raise _PlotUsageError(f"Unknown scale ID: {scaleId!r}.")

    title, coordinateLabel, termColors = _PlotScale(definition, preset, units.get(definition.universeId))

    def _KeepDiagnostic(record: logging.LogRecord) -> bool:
        """Exclude only Matplotlib's cold-start progress notice from the CLI protocol."""

        return record.getMessage() != "Matplotlib is building the font cache; this may take a moment."

    fontLogger = logging.getLogger("matplotlib.font_manager")
    fontLogger.addFilter(_KeepDiagnostic)

    try:
        ExportMembershipPlot(
            definition.scale, command.output, formatName=command.plotFormat, background=command.background,
            overwrite=command.overwrite, title=title, coordinateLabel=coordinateLabel, termColors=termColors,
        )

    finally:
        fontLogger.removeFilter(_KeepDiagnostic)

    return {"output": command.output, "format": command.plotFormat}
