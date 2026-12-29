# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bounded scalar inference response curves and heatmaps with masked failures."""

import importlib
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise, product
from math import isfinite, nan, prod
from os import PathLike
from pathlib import Path
from textwrap import wrap
from typing import Any, Literal, cast

from ._defuzzifiers import _CheckOutputMethod, _EvaluateMamdani
from fuzzyroutines._plot_export import WritePlotExport, _PlotFormat
from fuzzyroutines._plot_render import _RenderFigure
from fuzzyroutines._plot_sampling import _ClosedPlotGrid
from fuzzyroutines.defuzzification import CentroidPolicy
from fuzzyroutines.domain import ContinuousUniverse, DiscreteUniverse, IntegrationDomain
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
    UndefinedResultError,
)
from fuzzyroutines.inference import MamdaniModel, SugenoModel
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.numeric import _ExactRealRatio, _RequireFiniteReal

__all__ = ["ExportResponsePlot"]

type _Model = MamdaniModel | SugenoModel
type _AxisBounds = tuple[MembershipScalar, MembershipScalar, int]
type _Status = Literal["invalid", "undefined", "numerical"]

_MAX_EVALUATIONS = 10_000
_STATUS_STYLE: dict[_Status, tuple[str, str, str]] = {
    "invalid": ("Invalid input or output", "#e5a054", "x"),
    "undefined": ("Undefined (no firing or zero area)", "#aeb8c9", "o"),
    "numerical": ("Numerical failure", "#ee7899", "+"),
}


@dataclass(frozen=True, slots=True)
class _Axis:
    """Validated bounds, units and plotting topology for one sampled input."""

    name: str
    label: str
    left: float
    right: float
    count: int
    discrete: bool


@dataclass(frozen=True, slots=True)
class _Sample:
    """One scalar response or the reason its sample must stay masked."""

    value: float | None = None
    status: _Status | None = None


def ExportResponsePlot(
    model: MamdaniModel | SugenoModel,
    destination: str | PathLike[str],
    *,
    axes: Mapping[str, tuple[MembershipScalar, MembershipScalar, int]],
    fixedInputs: Mapping[str, MembershipScalar] | None = None,
    integrationDomain: IntegrationDomain | None = None,
    centroidPolicy: CentroidPolicy | None = None,
    defuzzificationMethod: Literal["bisector", "som", "mom", "lom"] | None = None,
    inputUnits: Mapping[str, str] | None = None,
    outputLabel: str | None = None,
    outputUnit: str | None = None,
    maxEvaluations: int = _MAX_EVALUATIONS,
    title: str = "Inference response",
    formatName: str | None = None,
    background: str | None = None,
    transparent: bool = False,
    overwrite: bool = False,
    svgTextAsPaths: bool = False,
    mobile: bool = False,
) -> Path:
    """Export a sampled one-input response curve or two-input heatmap.

    Invalid, undefined and numerical results remain masked, including when
    every point fails. The grid, fixed inputs and observed failure counts
    appear on the figure. Sampling does not establish monotonicity or coverage.

    Args:
        model: A scalar Mamdani or Sugeno model.
        destination: Explicit output path with PNG, JPEG or SVG suffix.
        axes: One or two exact input names in X then Y order. Each value is a
            finite inclusive (left, right, count) tuple, with at least two
            distinct display samples.
        fixedInputs: One finite coordinate for every other model input.
        integrationDomain: Required Mamdani output interval. Omit for Sugeno.
        centroidPolicy: Optional Mamdani quadrature settings.
        defuzzificationMethod: Optional geometric Mamdani method. Requires an
            integration domain and excludes centroidPolicy. Omit for centroid.
        inputUnits: Units keyed by exact sampled or fixed input name.
        outputLabel: Response axis or colorbar label. Defaults to the Mamdani
            output name or "Response" for Sugeno.
        outputUnit: Unit appended to the response label.
        maxEvaluations: Grid product limit, from 1 through 10,000. The limit
            counts model evaluations rather than Mamdani quadrature samples.
        title: Figure title and SVG metadata title.
        formatName: Optional format, which must agree with the filename suffix.
        background: Explicit opaque color in #RRGGBB form for JPEG.
        transparent: Request transparent PNG or SVG canvas and axes.
        overwrite: Allow atomic replacement of the destination.
        svgTextAsPaths: Export SVG labels as glyph outlines.
        mobile: Use a narrow layout with readable labels at phone widths.

    Returns:
        The absolute path of the published figure.

    Raises:
        InvalidParameterTypeError: Invalid model, input collection or argument type.
        InvalidParameterError: Invalid binding, limit, label or format setting.
        InvalidDomainError: Invalid plotting bounds or Mamdani integration window.
        ImportError: Optional Matplotlib backend is unavailable.
        OSError: The destination cannot be published.
    """

    _ValidateModel(model, integrationDomain, centroidPolicy)
    _CheckOutputMethod(model, integrationDomain, centroidPolicy, defuzzificationMethod)

    if not isinstance(mobile, bool):
        raise InvalidParameterTypeError("mobile must be a boolean")

    axisSpecs, fixed, units = _BindInputs(model, axes, fixedInputs, inputUnits, maxEvaluations)
    names = tuple(axis.name for axis in axisSpecs)
    title = _ValidateLabel(title, "title")
    output = outputLabel if outputLabel is not None else (model.output.name if isinstance(model, MamdaniModel) else "Response")
    unit = _ValidateLabel(outputUnit, "outputUnit") if outputUnit is not None else None
    responseLabel = _WithUnit(_ValidateLabel(output, "outputLabel"), unit)

    def Encode(outputFormat: _PlotFormat) -> bytes:
        """Evaluate only after destination checks, then draw the prepared grid."""

        grids = tuple(_ClosedPlotGrid(axis.left, axis.right, axis.count) for axis in axisSpecs)
        samples = tuple(
            _EvaluateSample(
                model, {**fixed, **dict(zip(names, reversed(coordinates), strict=True))},
                integrationDomain, centroidPolicy, defuzzificationMethod,
            )
            for coordinates in product(*reversed(grids))
        )
        notes = _PlotNotes(axisSpecs, fixed, units, samples, lineWidth=46 if mobile else 108)
        if defuzzificationMethod is not None:
            notes = (f"Method: {defuzzificationMethod}", *notes)

        height = 5.9 + 0.25 * len(notes) if mobile else 5.3 + 0.24 * len(notes)

        def Draw(figure: Any) -> None:
            """Draw valid responses and the status of every masked point."""

            _DrawResponse(figure, axisSpecs, grids, samples, responseLabel, title, notes, height, mobile)

        labels = (title, responseLabel, *(axis.label for axis in axisSpecs), *notes)

        return _RenderFigure(
            Draw, outputFormat, title=title, labels=labels, figureSize=(5.0 if mobile else 10.8, height),
            description="Scalar inference response samples. " + " ".join(notes),
            background=background, transparent=transparent, svgTextAsPaths=svgTextAsPaths,
        )

    return WritePlotExport(
        Path(destination), Encode, formatName=formatName, background=background,
        transparent=transparent, overwrite=overwrite,
    )


def _ValidateModel(model: _Model, domain: IntegrationDomain | None, policy: CentroidPolicy | None) -> None:
    """Check the calculation mode and centroid binding before any evaluation."""

    if isinstance(model, MamdaniModel):
        if not isinstance(domain, IntegrationDomain):
            raise InvalidParameterTypeError("Mamdani response plots require an IntegrationDomain.")

        if policy is not None and not isinstance(policy, CentroidPolicy):
            raise InvalidParameterTypeError("centroidPolicy must be a CentroidPolicy.")

        universe = cast(ContinuousUniverse, model.output.terms[0].fuzzySet.universe)
        domain.ValidateWithin(universe)

    elif not isinstance(model, SugenoModel):
        raise InvalidParameterTypeError("Response plots require a MamdaniModel or SugenoModel.")

    elif domain is not None or policy is not None:
        raise InvalidParameterError("Sugeno response plots do not take Mamdani centroid options.")


def _ValidateLabel(value: str, name: str) -> str:
    """Require nonempty single-line labels for the figure and its metadata."""

    if not isinstance(value, str):
        raise InvalidParameterTypeError(f"{name} must be a string.")

    if not value.strip() or not value.isprintable():
        raise InvalidParameterError(f"{name} must be a nonblank printable label.")

    return value


def _WithUnit(label: str, unit: str | None) -> str:
    """Append only the unit explicitly supplied by the caller."""

    return f"{label} ({unit})" if unit is not None else label


def _BindInputs(
    model: _Model, axes: Mapping[str, _AxisBounds], fixedInputs: Mapping[str, MembershipScalar] | None,
    inputUnits: Mapping[str, str] | None, maxEvaluations: int,
) -> tuple[tuple[_Axis, ...], dict[str, float], dict[str, str]]:
    """Snapshot inputs and enforce the model evaluation budget before allocating a grid."""

    if not isinstance(axes, Mapping) or (fixedInputs is not None and not isinstance(fixedInputs, Mapping)):
        raise InvalidParameterTypeError("axes and fixedInputs must be mappings keyed by model input name.")

    if inputUnits is not None and not isinstance(inputUnits, Mapping):
        raise InvalidParameterTypeError("inputUnits must be a mapping keyed by model input name.")

    if isinstance(maxEvaluations, bool) or not isinstance(maxEvaluations, int):
        raise InvalidParameterTypeError("maxEvaluations must be an integer.")

    if not 1 <= maxEvaluations <= _MAX_EVALUATIONS:
        raise InvalidParameterError(f"maxEvaluations must be between 1 and {_MAX_EVALUATIONS}.")

    if len(axes) not in (1, 2):
        raise InvalidParameterError("Response plots require one or two sampled inputs.")

    sampled = dict(axes)
    fixed = {} if fixedInputs is None else dict(fixedInputs)
    units = {} if inputUnits is None else dict(inputUnits)
    variables = {variable.name: variable for variable in model.inputs}

    if sampled.keys() & fixed.keys() or sampled.keys() | fixed.keys() != variables.keys():
        raise InvalidParameterError("axes and fixedInputs must bind each model input exactly once.")

    if not units.keys() <= variables.keys():
        raise InvalidParameterError("inputUnits must use declared model input names.")

    units = {name: _ValidateLabel(value, f"inputUnits[{name!r}]") for name, value in units.items()}
    axisSpecs = []

    for name, bounds in sampled.items():
        if not isinstance(bounds, tuple) or len(bounds) != 3:
            raise InvalidParameterTypeError(f"Axis {name!r} requires a (left, right, count) tuple.")

        left = _RequireFiniteReal(bounds[0], f"{name} left")
        right = _RequireFiniteReal(bounds[1], f"{name} right")
        count = bounds[2]

        if _ExactRealRatio(left) >= _ExactRealRatio(right) or float(left) >= float(right):
            raise InvalidDomainError(f"Axis {name!r} requires distinct increasing display bounds.")

        if isinstance(count, bool) or not isinstance(count, int):
            raise InvalidParameterTypeError(f"Axis {name!r} sample count must be an integer.")

        if count < 2:
            raise InvalidParameterError(f"Axis {name!r} requires at least two samples.")

        discrete = isinstance(variables[name].terms[0].fuzzySet.universe, DiscreteUniverse)
        axisSpecs.append(_Axis(name, _WithUnit(name, units.get(name)), left, right, count, discrete))

    if prod(axis.count for axis in axisSpecs) > maxEvaluations:
        raise InvalidParameterError(f"Response grid exceeds maxEvaluations={maxEvaluations}.")

    fixedCoordinates = {name: _RequireFiniteReal(fixed[name], name) for name in variables if name in fixed}

    return tuple(axisSpecs), fixedCoordinates, units


def _EvaluateSample(
    model: _Model, inputs: Mapping[str, MembershipScalar], domain: IntegrationDomain | None,
    policy: CentroidPolicy | None, method: Literal["bisector", "som", "mom", "lom"] | None,
) -> _Sample:
    """Use scalar inference and isolate known failures to the sampled coordinate."""

    try:
        value = (
            _EvaluateMamdani(model, inputs, domain, policy, method).value
            if isinstance(model, MamdaniModel) else model.Evaluate(inputs).value
        )

        if value is None or not isfinite(value):
            return _Sample(status="numerical")

    except UndefinedResultError as error:
        return _Sample(status="numerical" if error._nonFiniteCentroid else "undefined")

    except (InvalidParameterError, InvalidParameterTypeError):
        return _Sample(status="invalid")

    except ArithmeticError:
        return _Sample(status="numerical")

    return _Sample(float(value))


def _PlotNotes(
    axes: tuple[_Axis, ...], fixed: Mapping[str, float], units: Mapping[str, str], samples: tuple[_Sample, ...],
    *, lineWidth: int,
) -> tuple[str, ...]:
    """Expose grid geometry, units, failure counts and interpretation on the image."""

    shape = " × ".join(str(axis.count) for axis in axes)
    locations = "; ".join(f"{axis.name} [{axis.left}, {axis.right}]" for axis in axes)
    fixedText = "; ".join(f"{_WithUnit(name, units.get(name))} = {value}" for name, value in fixed.items()) or "none"
    masked = tuple(f"{label}: {sum(sample.status == status for sample in samples)}"
                   for status, (label, _, _) in _STATUS_STYLE.items())

    return (
        *wrap(f"Grid: {shape} ({len(samples)} samples), inclusive. {locations}", lineWidth),
        *wrap(f"Fixed inputs: {fixedText}", lineWidth),
        *wrap("Masked samples: " + "; ".join(masked), lineWidth),
        *wrap("Samples only. Monotonicity and global coverage are unverified.", lineWidth),
    )


def _GridPositions(grid: tuple[float, ...]) -> tuple[float, ...]:
    """Keep evaluated spacing even between the neighbors of a power of two."""

    left, right = _ExactRealRatio(grid[0]), _ExactRealRatio(grid[-1])
    scale = (len(grid) - 1) / (right - left)

    return tuple(float((_ExactRealRatio(value) - left) * scale) for value in grid)


def _CellEdges(positions: tuple[float, ...]) -> tuple[float, ...]:
    """Split adjacent sample cells at their physical midpoints."""

    return (positions[0], *((a + b) / 2 for a, b in pairwise(positions)), positions[-1])


def _LabelAxis(axis: Any, dimension: Literal["x", "y"], specification: _Axis, grid: tuple[float, ...], mobile: bool) -> None:
    """Use the same input geometry for tick marks and plotted values."""

    last = len(grid) - 1
    intervals = min(last, 3 if mobile else 4)
    positions = tuple(round(index * last / intervals) for index in range(intervals + 1))
    labels = tuple(format(float(grid[index]), ".6g") for index in positions)

    if len(set(labels)) != len(labels):
        positions = (0, last)
        labels = tuple(str(float(grid[index])) for index in positions)

    if mobile and len(positions) > 2 and max(map(len, labels)) > 6:
        positions = (0, last)
        labels = (labels[0], labels[-1])

    axisLabel = "\n".join(wrap(specification.label, 32)) if mobile else specification.label

    coordinates = _GridPositions(grid)
    ticksAt = tuple(coordinates[index] for index in positions)

    if dimension == "x":
        axis.set_xlim(0, last)
        axis.set_xticks(ticksAt, labels)

        if max(map(len, labels)) > 4:
            ticks = axis.get_xticklabels()
            ticks[0].set_horizontalalignment("left")
            ticks[-1].set_horizontalalignment("right")

            if max(map(len, labels)) > 18:
                axis.tick_params(axis="x", labelsize=8)

        axis.set_xlabel(axisLabel)

    else:
        axis.set_ylim(0, last)
        axis.set_yticks(ticksAt, labels)

        if max(map(len, labels)) > 5:
            for tick in axis.get_yticklabels():
                tick.set_rotation(90)
                tick.set_fontsize(9)

            if len(positions) == 2:
                axis.get_yticklabels()[0].set_verticalalignment("bottom")
                axis.get_yticklabels()[-1].set_verticalalignment("top")

        axis.set_ylabel(axisLabel)


def _DrawResponse(
    figure: Any, axes: tuple[_Axis, ...], grids: tuple[tuple[float, ...], ...], samples: tuple[_Sample, ...],
    outputLabel: str, title: str, notes: tuple[str, ...], height: float, mobile: bool,
) -> None:
    """Keep masks visible, without drawing a response through unsuccessful samples."""

    panel = figure.add_subplot()
    left = 0.16 if mobile else 0.10
    margin = 0.25 if mobile else 0.24
    bottom = ((0.95 if mobile else 0.7) + margin * len(notes)) / height
    top = 1 - (1.42 if mobile else 0.9) / height
    figure.subplots_adjust(left=left, right=0.96, bottom=bottom, top=top)
    figure.suptitle(title, fontsize=17, fontweight="bold", y=1 - 0.18 / height)
    valid = any(sample.status is None for sample in samples)
    if mobile:
        outputLabel = "\n".join(wrap(outputLabel, 32))

    values, formatter = _DisplayValues(samples)

    if len(axes) == 1:
        _DrawCurve(panel, _GridPositions(grids[0]), samples, values, axes[0].discrete, outputLabel)

        if formatter is not None:
            panel.yaxis.set_major_formatter(formatter)

        if not valid:
            panel.set_yticks(())

    else:
        figure.suppressComposite = True
        _DrawHeatmap(figure, panel, grids, samples, values, outputLabel, valid, formatter, mobile)
        _LabelAxis(panel, "y", axes[1], grids[1], mobile)

    _LabelAxis(panel, "x", axes[0], grids[0], mobile)
    statuses = {sample.status for sample in samples}
    lineClass = importlib.import_module("matplotlib.lines").Line2D
    handles = [
        lineClass([], [], color=color, marker=marker if len(axes) == 1 else "s", linestyle="none", label=label)
        for status, (label, color, marker) in _STATUS_STYLE.items() if status in statuses
    ]

    if handles:
        figure.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 1 - 0.48 / height),
                      ncols=1 if mobile else len(handles), frameon=False, fontsize=11 if mobile else 9)

    if not valid:
        panel.text(0.5, 0.5, "No valid responses", transform=panel.transAxes, ha="center", va="center",
                   fontsize=13, fontweight="bold", bbox={"facecolor": "#121829", "edgecolor": "none"})

    for index, note in enumerate(reversed(notes)):
        figure.text(0.10, (0.18 + margin * index) / height, note, fontsize=11 if mobile else 9, va="bottom")


def _DisplayValues(samples: tuple[_Sample, ...]) -> tuple[tuple[float, ...], Any]:
    """Keep extreme plot transforms finite and format ticks in the actual output units."""

    magnitude = max((abs(sample.value) for sample in samples if sample.value is not None), default=0.0)
    scale = magnitude if magnitude and not 1e-100 <= magnitude <= 1e100 else 1.0
    values = tuple(sample.value / scale if sample.value is not None else nan for sample in samples)

    if scale == 1.0:
        return values, None

    def FormatValue(coordinate: float, position: int) -> str:
        """Label only ticks whose represented physical coordinate is finite."""

        value = float(coordinate) * scale

        return format(value, ".6g") if isfinite(value) else ""

    formatter = importlib.import_module("matplotlib.ticker").FuncFormatter(FormatValue)

    return values, formatter


def _DrawCurve(
    panel: Any, coordinates: tuple[float, ...], samples: tuple[_Sample, ...], values: tuple[float, ...],
    discrete: bool, outputLabel: str,
) -> None:
    """Represent gaps and discrete values without connecting across invalid coordinates."""

    panel.set_ylabel(outputLabel)
    panel.grid(True)
    panel.plot(
        coordinates, values,
        color="#a99aff", linestyle="none" if discrete else "solid", marker="o", markersize=3, gid="response-curve",
    )

    for status, (_, color, marker) in _STATUS_STYLE.items():
        positions = [coordinates[index] for index, sample in enumerate(samples) if sample.status == status]

        if positions:
            panel.scatter(positions, [0.025] * len(positions), transform=panel.get_xaxis_transform(),
                          color=color, marker=marker, zorder=3, clip_on=False, gid=f"response-{status}")


def _DrawHeatmap(
    figure: Any, panel: Any, grids: tuple[tuple[float, ...], ...], samples: tuple[_Sample, ...], values: tuple[float, ...],
    outputLabel: str, valid: bool, formatter: Any, mobile: bool,
) -> None:
    """Color successful sample cells and show failed cells in categorical colors."""

    columns, rows = map(len, grids)
    horizontal, vertical = map(_GridPositions, grids)
    irregular = any(
        abs(value - index) > 1e-9 for axis in (horizontal, vertical) for index, value in enumerate(axis)
    )
    extent = (-0.5, columns - 0.5, -0.5, rows - 0.5)
    colors = importlib.import_module("matplotlib.colors")
    rgba = {status: colors.to_rgba(color) for status, (_, color, _) in _STATUS_STYLE.items()}
    masks = tuple(
        [rgba[sample.status] if sample.status is not None else (0.0, 0.0, 0.0, 0.0)
         for sample in samples[start:start + columns]]
        for start in range(0, len(samples), columns)
    )

    if irregular:
        edges = (_CellEdges(horizontal), _CellEdges(vertical))
        panel.pcolormesh(*edges, masks, shading="flat", gid="response-masks")

    else:
        panel.imshow(masks, origin="lower", extent=extent, aspect="auto", interpolation="nearest", gid="response-masks")

    if valid:
        matrix = tuple(values[start:start + columns] for start in range(0, len(values), columns))

        if irregular:
            image = panel.pcolormesh(*edges, matrix, shading="flat", cmap="viridis", gid="response-heatmap")

        else:
            image = panel.imshow(matrix, origin="lower", extent=extent, aspect="auto", interpolation="nearest",
                                 cmap="viridis", gid="response-heatmap")

        if mobile:
            figure.colorbar(image, ax=panel, label=outputLabel, format=formatter, orientation="horizontal", pad=0.18)

        else:
            figure.colorbar(image, ax=panel, label=outputLabel, format=formatter)
