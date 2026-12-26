# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Private optional headless rendering of prepared scalar plot data."""

import importlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from io import BytesIO
from math import ulp
from textwrap import fill, wrap
from threading import RLock
from typing import Any

from fuzzyroutines._plot_export import _PlotFormat, _RequireJpegBackground
from fuzzyroutines.exceptions import InvalidDomainError, InvalidParameterError
from fuzzyroutines.linguistic import FuzzificationResult
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.numeric import _ExactRealRatio

_PALETTE = ("#a99aff", "#4dd8d0", "#ffd166", "#ff8c9d", "#8cdb91")
_LINE_STYLES = ("solid", "dashed", "dashdot", "dotted")
_POINT_STYLES = ("o", "s", "D", "^")
_CANVAS_COLOR = "#121829"
_TEXT_COLOR = "#edf0f8"
_TICK_COLOR = "#c6cede"
_GRID_COLOR = "#8490ab"
_RENDER_LOCK = RLock()

type _Sample = tuple[MembershipScalar, MembershipScalar]


@dataclass(frozen=True, slots=True)
class PlotSeries:
    """Prepared membership data in declaration order.

    Attributes:
        label: Legend text, retained even for a clipped series.
        paths: Separate ordered paths with established continuity.
        markers: Discrete samples and isolated actual grades.
        openMarkers: Known limits at excluded edges or beside actual grades.
    """

    label: str
    paths: tuple[tuple[_Sample, ...], ...] = ()
    markers: tuple[_Sample, ...] = ()
    openMarkers: tuple[_Sample, ...] = ()


@dataclass(frozen=True, slots=True)
class PlotObservation:
    """One exact input coordinate and its scalar policy result."""

    coordinate: MembershipScalar
    result: FuzzificationResult


@dataclass(frozen=True, slots=True)
class PlotCut:
    """Visible weak-cut points and a concise provenance label for one term."""

    points: tuple[_Sample, ...]
    label: str
    isExact: bool


@dataclass(frozen=True, slots=True)
class PlotAlpha:
    """Requested alpha threshold and cut evidence in term order."""

    threshold: MembershipScalar
    cuts: tuple[PlotCut, ...]


def RenderPlot(
    series: tuple[PlotSeries, ...],
    window: tuple[MembershipScalar, MembershipScalar],
    outputFormat: _PlotFormat,
    *,
    title: str,
    coordinateLabel: str = "Coordinate",
    transparent: bool = False,
    background: str | None = None,
    svgTextAsPaths: bool = False,
    termColors: Mapping[str, str] | None = None,
    observation: PlotObservation | None = None,
    alpha: PlotAlpha | None = None,
) -> bytes:
    """Encode a scientific membership figure using the optional backend.

    Args:
        series: Prepared data in palette and legend order. The caller must
            separate discontinuous paths and supply no paths for discrete data.
        window: Finite increasing display bounds, already validated.
        outputFormat: PNG, JPEG or SVG.
        title: Literal figure title and SVG metadata title.
        coordinateLabel: Literal coordinate label including any declared units.
        transparent: Whether the canvas and axes backgrounds are clear.
        background: Explicit opaque `#RRGGBB` color required for JPEG.
        svgTextAsPaths: Whether SVG text becomes outlines.
        termColors: Validated overrides keyed by exact series label.
        observation: Optional exact scalar membership and selection evidence.
        alpha: Optional threshold and ordered exact or sampled cut points.

    Returns:
        Complete PNG, JPEG or UTF-8 SVG bytes with deterministic metadata.

    Raises:
        InvalidParameterError: If the format or JPEG options are invalid, or
            if DejaVu Sans cannot represent the supplied labels.
        InvalidDomainError: If there are no renderable samples in any series.
        ImportError: If the optional Matplotlib backend is unavailable.
    """

    if not any(item.markers or item.openMarkers or any(item.paths) for item in series):
        raise InvalidDomainError("The display window contains no renderable samples.")

    observationLabels = () if observation is None else _ObservationLabels(observation)
    alphaLabels = () if alpha is None else (
        f"Alpha = {alpha.threshold} (grade ≥ alpha)",
        *(f"{item.label}: {cut.label}" for item, cut in zip(series, alpha.cuts, strict=True)),
    )
    legendLabels = tuple(item.label if observation is None else fill(item.label, 22) for item in series)
    width, height, header = 10.8, 5.3, 5.3 * 0.23

    if observation is not None:
        width, height, header = _ObservationLayout(observationLabels, legendLabels)

    figureSize = (width, height + 0.23 * max(0, len(alphaLabels) - 2))

    def Draw(figure: Any) -> None:
        """Draw the prepared membership evidence on the shared canvas."""

        _DrawPlot(figure, series, window, title, coordinateLabel, termColors or {}, observation, alpha,
                  observationLabels, alphaLabels, legendLabels, header)

    return _RenderFigure(
        Draw, outputFormat, title=title, labels=(coordinateLabel, *(item.label for item in series), *observationLabels, *alphaLabels),
        figureSize=figureSize, background=background, transparent=transparent, svgTextAsPaths=svgTextAsPaths,
    )


def _RenderFigure(
    draw: Callable[[Any], None],
    outputFormat: _PlotFormat,
    *,
    title: str,
    labels: tuple[str, ...],
    figureSize: tuple[float, float] = (10.8, 5.3),
    description: str = "Scientific membership plot from scalar samples.",
    background: str | None = None,
    transparent: bool = False,
    svgTextAsPaths: bool = False,
) -> bytes:
    """Render one figure under the shared headless backend and style lock."""
    if outputFormat not in ("png", "jpeg", "svg"):
        raise InvalidParameterError("This renderer supports PNG, JPEG and SVG.")

    jpegBackground = _RequireJpegBackground(background, transparent) if outputFormat == "jpeg" else None

    try:
        matplotlib = importlib.import_module("matplotlib")

    except ModuleNotFoundError as error:
        if error.name == "matplotlib":
            raise ImportError("Scientific plot rendering requires Matplotlib. Install fuzzyroutines[plot].") from error

        raise

    with _RENDER_LOCK:
        faceColor = "none" if transparent or jpegBackground is not None else _CANVAS_COLOR
        style = {key: matplotlib.rcParamsDefault[key] for key in matplotlib.rcParamsDefault if key != "backend"}
        style.update({
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "figure.facecolor": faceColor,
            "axes.facecolor": faceColor,
            "axes.edgecolor": _GRID_COLOR,
            "axes.formatter.use_locale": False,
            "axes.labelcolor": _TEXT_COLOR,
            "grid.alpha": 0.2,
            "grid.color": _GRID_COLOR,
            "legend.labelcolor": _TEXT_COLOR,
            "text.color": _TEXT_COLOR,
            "text.parse_math": False,
            "svg.fonttype": "path" if svgTextAsPaths else "none",
            "svg.hashsalt": "fuzzyroutines-scientific-plot-v1",
            "xtick.color": _TICK_COLOR,
            "ytick.color": _TICK_COLOR,
        })

        with matplotlib.rc_context(style):
            _CheckPlotGlyphs((title, *labels))
            figure = importlib.import_module("matplotlib.figure").Figure(figsize=figureSize, dpi=160)

            try:
                draw(figure)
                return _EncodePlot(figure, outputFormat, title, jpegBackground, description)

            finally:
                figure.clear()


def _CheckPlotGlyphs(labels: tuple[str, ...]) -> None:
    """Reject unsupported literal text before the renderer attempts font fallback."""

    fontManager = importlib.import_module("matplotlib.font_manager")
    fontPath = fontManager.findfont("DejaVu Sans", fallback_to_default=False)
    font = importlib.import_module("matplotlib.ft2font").FT2Font(fontPath)
    codePoints = font.get_charmap()

    for label in labels:
        for character in label:
            if character != "\n" and ord(character) not in codePoints:
                raise InvalidParameterError(f"DejaVu Sans lacks plot label glyph U+{ord(character):04X}.")


def _DrawPlot(
    figure: Any,
    series: tuple[PlotSeries, ...],
    window: tuple[MembershipScalar, MembershipScalar],
    title: str,
    coordinateLabel: str,
    termColors: Mapping[str, str],
    observation: PlotObservation | None,
    alpha: PlotAlpha | None,
    observationLabels: tuple[str, ...],
    alphaLabels: tuple[str, ...],
    legendLabels: tuple[str, ...],
    header: float,
) -> None:
    """Draw paths, markers and requested annotations without connecting gaps."""

    height = figure.get_figheight()
    bottom = 0.16 + 0.22 * len(alphaLabels) / height

    if observation is None:
        axis = figure.add_subplot()
        figure.subplots_adjust(left=0.09, right=0.97, bottom=bottom, top=0.77)

    else:
        grid = figure.add_gridspec(1, 2, width_ratios=(1.65, 1))
        axis = figure.add_subplot(grid[0])
        bars = figure.add_subplot(grid[1])
        figure.subplots_adjust(left=0.09, right=0.91, bottom=bottom, top=1 - header / height, wspace=0.68)
        _DrawObservationBars(bars, observation, observationLabels, legendLabels, termColors)

    figure.suptitle(title, fontsize=18, fontweight="bold", y=0.95)
    coordinateTransform = _PlotXAxis(axis, window)
    axis.set_ylim(0, 1)
    axis.set_yticks((0, 0.25, 0.5, 0.75, 1))
    axis.set_xlabel(coordinateLabel)
    axis.set_ylabel("Membership grade")
    axis.set_axisbelow(True)
    axis.grid(True)
    lineClass = importlib.import_module("matplotlib.lines").Line2D
    handles = []
    observationCoordinate = None

    if observation is not None:
        positions, _ = _PlotValues(((observation.coordinate, 0),), coordinateTransform)
        observationCoordinate = positions[0]
        axis.axvline(observationCoordinate, color=_TEXT_COLOR, linestyle="dotted", linewidth=1.1, gid="observation-line")

    if alpha is not None:
        axis.axhline(float(alpha.threshold), color=_TEXT_COLOR, linestyle="dashed", linewidth=1.1, gid="alpha-threshold")

        for index, label in enumerate(alphaLabels):
            figure.text(0.09, (0.25 + 0.22 * (len(alphaLabels) - index - 1)) / height, label, fontsize=9,
                        gid=f"alpha-provenance-{index}")

    for seriesIndex, item in enumerate(series):
        color = termColors.get(item.label, _PALETTE[seriesIndex % len(_PALETTE)])
        cycle = seriesIndex // len(_PALETTE)
        lineStyle = _LINE_STYLES[cycle % len(_LINE_STYLES)]
        markerStyle = _POINT_STYLES[cycle % len(_POINT_STYLES)]
        markers = list(item.markers)
        hasPath = False

        for pathIndex, path in enumerate(item.paths):
            if len(path) < 2:
                markers.extend(path)
                continue

            hasPath = True
            coordinates, grades = _PlotValues(path, coordinateTransform)
            axis.plot(coordinates, grades, color=color, linestyle=lineStyle, gid=f"series-{seriesIndex}-path-{pathIndex}")

        if markers:
            coordinates, grades = _PlotValues(tuple(markers), coordinateTransform)
            axis.scatter(coordinates, grades, color=color, marker=markerStyle, clip_on=False, gid=f"series-{seriesIndex}-markers")

        if item.openMarkers:
            coordinates, grades = _PlotValues(item.openMarkers, coordinateTransform)
            axis.scatter(
                coordinates, grades, facecolors="none", edgecolors=color, marker=markerStyle,
                clip_on=False, gid=f"series-{seriesIndex}-open-markers",
            )

        if alpha is not None:
            cut = alpha.cuts[seriesIndex]

            if cut.points:
                coordinates, grades = _PlotValues(cut.points, coordinateTransform)
                kind = "cut" if cut.isExact else "samples"
                axis.scatter(coordinates, grades, facecolors="none", edgecolors=color, marker=markerStyle,
                             clip_on=False, zorder=4, s=56, gid=f"series-{seriesIndex}-alpha-{kind}")

        if observation is not None:
            grade = observation.result.memberships[seriesIndex].grade
            axis.scatter([observationCoordinate], [float(grade)], color=color, edgecolors=_TEXT_COLOR, marker="D",
                         clip_on=False, zorder=5, s=56, gid=f"series-{seriesIndex}-observation")

        handles.append(lineClass(
            [], [], color=color, label=legendLabels[seriesIndex], linestyle=lineStyle if hasPath else "None",
            marker=markerStyle if markers or not hasPath else "None",
        ))

    columns = min(5 if observation is None else 2, len(handles))
    axis.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.02), ncols=columns, frameon=False)


def _ObservationLabels(observation: PlotObservation) -> tuple[str, ...]:
    """Describe the actual selection and the policy that produced it."""

    result = observation.result
    policy = result.policy
    selected = ", ".join(term.name for term in result.selectedTerms)
    state = f"Selected: {selected}" if result.isMatch else "No match"

    if result.isTie:
        state += f" | Tie: {', '.join(term.name for term in result.tiedTerms)}"

    summary = (
        f"Observation at {observation.coordinate}", state,
        f"Policy: {policy.tiePolicy}; tie tolerance {policy.tieTolerance}; minimum confidence {policy.minimumConfidence}",
    )

    return tuple(line for label in summary for line in wrap(label, width=44, break_on_hyphens=False))


def _ObservationLayout(labels: tuple[str, ...], legendLabels: tuple[str, ...]) -> tuple[float, float, float]:
    """Reserve physical room above the panels for wrapped titles and legends."""

    lineHeight = 0.19
    rows = (len(legendLabels) + 1) // 2
    legendLines = sum(sorted((label.count("\n") + 1 for label in legendLabels), reverse=True)[:rows])
    extraHeader = lineHeight * max(0, len(labels) - 3, legendLines - 3)
    height = 5.2 + extraHeader + 0.2 * max(0, len(legendLabels) - 8)

    return 11.5, height, 5.2 * 0.23 + extraHeader


def _DrawObservationBars(
    axis: Any, observation: PlotObservation, labels: tuple[str, ...], termLabels: tuple[str, ...],
    termColors: Mapping[str, str],
) -> None:
    """Draw each grade in declared order with its corresponding curve color."""

    memberships = observation.result.memberships
    positions = range(len(memberships))
    axis.set_xlim(0, 1)
    axis.set_xticks((0, 0.25, 0.5, 0.75, 1))
    axis.set_ylim(len(memberships) - 0.5, -0.5)
    axis.set_yticks(positions, termLabels)
    axis.set_xlabel("Membership grade")
    axis.set_axisbelow(True)
    axis.grid(True, axis="x")
    axis.set_title("\n".join(labels), fontsize=9, loc="center", pad=12)

    for index, membership in enumerate(memberships):
        color = termColors.get(membership.term.name, _PALETTE[index % len(_PALETTE)])
        grade = float(membership.grade)
        bar = axis.barh(index, grade, color=color, height=0.62)
        bar.patches[0].set_gid(f"observation-bar-{index}")
        axis.text(1.025, index, f"{grade:.6g}", transform=axis.get_yaxis_transform(), va="center", fontsize=9,
                  gid=f"observation-grade-{index}")


def _PlotXAxis(
    axis: Any, window: tuple[MembershipScalar, MembershipScalar],
) -> tuple[Fraction, Fraction] | None:
    """Use a unit interval when the native axis would lose horizontal resolution."""

    lower, upper = map(float, window)
    limits = (lower, upper)
    locator = axis.xaxis.get_major_locator()

    # A viewport hundreds of pixels wide needs enough x steps to avoid cancellation.
    if upper - lower > 1024 * ulp(max(abs(lower), abs(upper))) and locator.nonsingular(*limits) == limits:
        axis.set_xlim(*limits)

        return None

    left, right = map(_ExactRealRatio, window)
    labels = tuple(
        format(value, ".17g") if exact == value else str(exact)
        for value, exact in zip(limits, (left, right), strict=True)
    )
    axis.set_xlim(0, 1)
    axis.set_xticks((0, 1), labels)

    return left, right - left


def _PlotValues(
    samples: tuple[_Sample, ...], coordinateTransform: tuple[Fraction, Fraction] | None,
) -> tuple[list[float], list[float]]:
    """Convert exact samples to binary64 only at the artist boundary."""

    if coordinateTransform is None:
        coordinates = [float(point) for point, _ in samples]

    else:
        origin, span = coordinateTransform
        exact = [_ExactRealRatio(point) for point, _ in samples]
        coordinates = [float((position - origin) / span) for position in exact]

        if len(set(coordinates)) != len(set(exact)):
            raise InvalidDomainError("The narrow plot window cannot distinguish its sampled coordinates.")

    return coordinates, [float(grade) for _, grade in samples]


def _EncodePlot(
    figure: Any, outputFormat: _PlotFormat, title: str, jpegBackground: str | None, description: str,
) -> bytes:
    """Encode with an explicit local canvas and omit volatile metadata."""

    with BytesIO() as output:
        if outputFormat == "png":
            canvas = importlib.import_module("matplotlib.backends.backend_agg").FigureCanvasAgg(figure)
            canvas.print_png(output, metadata={"Software": "FuzzyRoutines"})

        elif jpegBackground is not None:
            _EncodeJpeg(figure, output, jpegBackground)

        else:
            canvas = importlib.import_module("matplotlib.backends.backend_svg").FigureCanvasSVG(figure)
            canvas.print_svg(output, metadata={
                "Creator": "FuzzyRoutines",
                "Description": description,
                "Title": title,
                "Date": None,
            })

        return output.getvalue()


def _EncodeJpeg(figure: Any, output: BytesIO, background: str) -> None:
    """Composite the Agg canvas and axes on an opaque color before encoding."""

    canvas = importlib.import_module("matplotlib.backends.backend_agg").FigureCanvasAgg(figure)
    imageModule = importlib.import_module("PIL.Image")
    canvas.draw()
    size = canvas.get_width_height()

    with (
        imageModule.frombuffer("RGBA", size, canvas.buffer_rgba(), "raw", "RGBA", 0, 1) as rgba,
        imageModule.new("RGBA", size, background) as opaque,
        imageModule.alpha_composite(opaque, rgba) as composited,
        composited.convert("RGB") as rgb,
    ):
        rgb.save(output, format="JPEG", quality=95, subsampling=0, dpi=(figure.dpi, figure.dpi))
