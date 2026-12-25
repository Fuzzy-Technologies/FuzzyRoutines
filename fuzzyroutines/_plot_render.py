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
from threading import RLock
from typing import Any

from fuzzyroutines._plot_export import _PlotFormat, _RequireJpegBackground
from fuzzyroutines.exceptions import InvalidDomainError, InvalidParameterError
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
) -> bytes:
    """Encode a single-panel scientific figure using the optional backend.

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

    def Draw(figure: Any) -> None:
        """Draw the prepared membership evidence on the shared canvas."""
        _DrawPlot(figure, series, window, title, coordinateLabel, termColors or {})

    return _RenderFigure(
        Draw, outputFormat, title=title, labels=(coordinateLabel, *(item.label for item in series)),
        background=background, transparent=transparent, svgTextAsPaths=svgTextAsPaths,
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
) -> None:
    """Draw each supplied path independently and every marker without a line."""

    axis = figure.add_subplot()
    figure.subplots_adjust(left=0.09, right=0.97, bottom=0.16, top=0.77)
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

        handles.append(lineClass(
            [], [], color=color, label=item.label, linestyle=lineStyle if hasPath else "None",
            marker=markerStyle if markers or not hasPath else "None",
        ))

    axis.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.02), ncols=min(5, len(handles)), frameon=False)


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
