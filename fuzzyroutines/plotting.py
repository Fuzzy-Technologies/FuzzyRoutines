# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Optional headless export of scalar membership sets, callables and scales."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite, ulp
from os import PathLike
from pathlib import Path
from typing import cast

from fuzzyroutines._plot_export import WritePlotExport, _PlotFormat
from fuzzyroutines._plot_render import (
    PlotAlpha,
    PlotCut,
    PlotObservation,
    PlotSeries,
    RenderPlot,
)
from fuzzyroutines._plot_sampling import (
    PlotSamplingError,
    SampleDiscretePlot,
    SampleSegmentedPlot,
    _CheckPlotSampleCount,
    _ClipPlotWindow,
    _SamplePlotInterval,
    _SamplePoints,
)
from fuzzyroutines.alphacuts import AlphaCut, SampleAlphaCut, _RequireAlpha
from fuzzyroutines.domain import ContinuousUniverse, DiscreteUniverse, IntegrationDomain
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from fuzzyroutines.fuzzysets import ScalarFuzzySet
from fuzzyroutines.linguistic import (
    FuzzificationPolicy,
    LinguisticScale,
    LinguisticTerm,
)
from fuzzyroutines.membership import (
    MembershipCallable,
    MembershipScalar,
    _GetAnalyticalSource,
)
from fuzzyroutines.numeric import _ExactRealRatio, _RequireFiniteReal
from fuzzyroutines.point_membership import (
    DiscreteMembershipTable,
    PiecewiseLinearMembership,
)

__all__ = ["ExportMembershipPlot", "PlotSamplingError"]

type _Window = tuple[MembershipScalar, MembershipScalar]
type _Sample = tuple[MembershipScalar, MembershipScalar]

_KNOT_KEYS = {
    "Hyperbolic": ("c",),
    "Bell": ("a", "b", "c"),
    "Parabolic": ("a", "b"),
    "Triangle": ("a", "b", "c"),
    "Trapezium": ("a", "b", "c", "d"),
    "Exponential": ("a",),
    "Sigmoidal": ("b",),
}


def ExportMembershipPlot(
    source: ScalarFuzzySet | LinguisticScale | MembershipCallable,
    destination: str | PathLike[str],
    *,
    universe: ContinuousUniverse | DiscreteUniverse | None = None,
    displayWindow: _Window | None = None,
    sampleCount: int = 401,
    title: str = "Membership functions",
    coordinateLabel: str = "Coordinate",
    formatName: str | None = None,
    background: str | None = None,
    transparent: bool = False,
    overwrite: bool = False,
    svgTextAsPaths: bool = False,
    termColors: Mapping[str, str] | None = None,
    observation: MembershipScalar | None = None,
    observationPolicy: FuzzificationPolicy | None = None,
    alpha: MembershipScalar | None = None,
) -> Path:
    """Export the scalar membership data as a headless scientific figure.

    Discrete universes and unrecognized callables use unconnected markers.
    Built-in formulas and piecewise-linear memberships use paths split at
    known discontinuities. Visible piecewise-linear knots are included exactly.
    All grades come from the scalar set evaluator, and overlays retain the
    term order and common coordinate units declared by the caller.

    Args:
        source: Scalar fuzzy set, ordered scale or standalone membership callable.
        destination: Explicit output path ending in `.png`, `.jpg`, `.jpeg` or `.svg`.
        universe: Required universe for a standalone callable only.
        displayWindow: Inclusive finite increasing limits. The default spans
            the bounded term universes, with axis padding for a singleton.
        sampleCount: Base sample count per visible continuous segment, at least two.
            A narrow piecewise-linear path may use fewer samples and keeps its visible knots.
        title: Literal figure title and SVG metadata title.
        coordinateLabel: Literal coordinate label, including any known units.
        formatName: Optional format, which must agree with the filename suffix.
        background: Explicit opaque `#RRGGBB` color required for JPEG.
        transparent: Whether the PNG or SVG canvas and axes are transparent.
        overwrite: Allow atomic replacement of the destination.
        svgTextAsPaths: Export SVG labels as glyph outlines.
        termColors: Optional opaque `#RRGGBB` colors keyed by exact term
            name. Terms without overrides retain their palette slots.
        observation: Optional exact coordinate in the display window and every
            term universe. Show its scalar grades in term order and its selection.
        observationPolicy: Tie and confidence settings for the observation.
            Requires `observation`. The default uses ordinary scale fuzzification.
        alpha: Optional weak threshold in $[0, 1]$. Highlight exact visible
            discrete cut points and sampled continuous points with their
            clipped domain and actual sample count.

    Returns:
        The absolute path of the published figure.

    Raises:
        InvalidParameterTypeError: If the source, universe or coordinate types are unsuitable.
        InvalidParameterError: If the sample count, labels, colors or format options are invalid.
        InvalidDomainError: If the display window or grid is invalid or has no samples,
            or the observation lies outside the visible common domain.
        PlotSamplingError: If the scalar source fails at a visible coordinate.
        ImportError: If the optional Matplotlib backend is unavailable.
        OSError: If the destination cannot be published, including a collision.
    """

    terms = _PlotTerms(source, universe)
    window = _PlotWindow(terms, displayWindow)
    _CheckPlotSampleCount(sampleCount)
    colors = _PlotTermColors(terms, termColors)
    coordinate = _ObservationCoordinate(terms, window, observation, observationPolicy)
    threshold = None if alpha is None else _RequireAlpha(alpha)

    def Encode(outputFormat: _PlotFormat) -> bytes:
        """Sample only after format and destination validation, then render to memory."""

        observed = None if coordinate is None else _Observe(source, terms, coordinate, observationPolicy)
        series = tuple(_PreparePlotSeries(term, window, sampleCount, coordinate) for term in terms)
        cut = None if threshold is None else PlotAlpha(threshold, tuple(
            _PreparePlotCut(term, item, window, sampleCount, threshold)
            for term, item in zip(terms, series, strict=True)
        ))

        return RenderPlot(
            series, window, outputFormat, title=title, coordinateLabel=coordinateLabel,
            background=background, transparent=transparent, svgTextAsPaths=svgTextAsPaths, termColors=colors,
            observation=observed, alpha=cut,
        )

    return WritePlotExport(
        Path(destination), Encode, formatName=formatName, background=background,
        transparent=transparent, overwrite=overwrite,
    )


def _PlotTerms(
    source: ScalarFuzzySet | LinguisticScale | MembershipCallable,
    universe: ContinuousUniverse | DiscreteUniverse | None,
) -> tuple[LinguisticTerm, ...]:
    """Normalize plot sources to declared terms without evaluating them."""

    if isinstance(source, (LinguisticScale, ScalarFuzzySet)):
        if universe is not None:
            raise InvalidDomainError("Supply a universe only for a standalone membership callable.")

        return source.terms if isinstance(source, LinguisticScale) else (LinguisticTerm("Membership", source),)

    if universe is None:
        raise InvalidDomainError("A standalone membership callable requires an explicit universe.")

    return (LinguisticTerm("Membership", ScalarFuzzySet(universe, source)),)


def _PlotTermColors(terms: tuple[LinguisticTerm, ...], termColors: Mapping[str, str] | None) -> dict[str, str]:
    """Snapshot valid colors by exact term name before sampling or rendering."""

    colors = {} if termColors is None else dict(termColors)
    names = {term.name for term in terms}

    for name, color in colors.items():
        if name not in names:
            raise InvalidParameterError(f"Unknown plot term name for color override: {name!r}.")

        if not isinstance(color, str) or re.fullmatch(r"#[0-9a-fA-F]{6}", color) is None:
            raise InvalidParameterError(f"Plot term {name!r} requires an opaque #RRGGBB color.")

    return colors


def _PlotWindow(terms: tuple[LinguisticTerm, ...], displayWindow: _Window | None) -> _Window:
    """Select finite display limits from the declared universes or caller bounds."""

    if displayWindow is None:
        bounds = []

        for term in terms:
            universe = term.fuzzySet.universe

            if isinstance(universe, DiscreteUniverse):
                bounds.append((universe.points[0], universe.points[-1]))

            elif universe.left is None or universe.right is None:
                raise InvalidDomainError("An unbounded plot universe requires an explicit display window.")

            else:
                bounds.append((universe.left, universe.right))

        left = min((cast(float, lower) for lower, _ in bounds), key=_ExactRealRatio)
        right = max((cast(float, upper) for _, upper in bounds), key=_ExactRealRatio)

        if _ExactRealRatio(left) == _ExactRealRatio(right):
            point = float(left)
            padding = max(abs(point) * 0.05, 0.5)
            lower, upper = point - padding, point + padding
            left, right = lower if isfinite(lower) else point, upper if isfinite(upper) else point

    else:
        if not isinstance(displayWindow, tuple) or len(displayWindow) != 2:
            raise InvalidParameterTypeError("Plot display window must be a tuple of two real coordinates.")

        left = _RequireFiniteReal(displayWindow[0], "left display limit")
        right = _RequireFiniteReal(displayWindow[1], "right display limit")

    if _ExactRealRatio(left) >= _ExactRealRatio(right) or float(left) >= float(right):
        raise InvalidDomainError("Plot display window must have distinct increasing display limits.")

    return left, right


def _ObservationCoordinate(
    terms: tuple[LinguisticTerm, ...], window: _Window, observation: MembershipScalar | None,
    policy: FuzzificationPolicy | None,
) -> MembershipScalar | None:
    """Validate the observation against the display and all term domains."""

    if policy is not None and not isinstance(policy, FuzzificationPolicy):
        raise InvalidParameterTypeError("observationPolicy must be a FuzzificationPolicy.")

    if observation is None:
        if policy is not None:
            raise InvalidParameterError("observationPolicy requires an observation.")

        return None

    coordinate = _RequireFiniteReal(observation, "observation")
    left, position, right = map(_ExactRealRatio, (window[0], coordinate, window[1]))

    if not left <= position <= right or not all(term.fuzzySet.universe.Contains(coordinate) for term in terms):
        raise InvalidDomainError("The observation must belong to the visible common domain.")

    return coordinate


@dataclass(frozen=True, slots=True, eq=False)
class _ObservationSet(ScalarFuzzySet):
    """Forward scalar membership without adding a second wrapper validation pass."""

    original: ScalarFuzzySet
    label: str

    def Membership(self, coordinate: MembershipScalar) -> MembershipScalar:
        """Keep the original evaluation and tag its series on failure."""

        return _SamplePoints(self.original, self.label, (coordinate,))[0][1]


def _ObservationTerm(term: LinguisticTerm) -> LinguisticTerm:
    """Associate term identity and universe with its context-aware observation evaluator."""

    fuzzySet = term.fuzzySet

    return LinguisticTerm(term.name, _ObservationSet(fuzzySet.universe, fuzzySet.membershipFunction, fuzzySet, term.name))


def _Observe(
    source: ScalarFuzzySet | LinguisticScale | MembershipCallable, terms: tuple[LinguisticTerm, ...],
    coordinate: MembershipScalar, policy: FuzzificationPolicy | None,
) -> PlotObservation:
    """Obtain the ordered grades and policy decision without replaying evaluations."""

    if isinstance(source, LinguisticScale) and type(source).Fuzzify is not LinguisticScale.Fuzzify:
        try:
            return PlotObservation(coordinate, source.Fuzzify(coordinate, policy))

        except PlotSamplingError:
            raise

        except Exception as error:
            raise PlotSamplingError(f"Could not fuzzify the plot observation at {coordinate!r} with {type(source).__name__}.") from error

    scale = LinguisticScale(tuple(_ObservationTerm(term) for term in terms))

    return PlotObservation(coordinate, scale.Fuzzify(coordinate, policy))


def _PreparePlotCut(
    term: LinguisticTerm, series: PlotSeries, window: _Window, sampleCount: int, alpha: MembershipScalar,
) -> PlotCut:
    """Select visible weak-cut points and attach their exact or sampled provenance."""

    fuzzySet = term.fuzzySet
    universe = fuzzySet.universe

    if isinstance(universe, DiscreteUniverse):
        visible = series.markers

        if not visible:
            return PlotCut((), "exact discrete, 0 visible points", True)

        table = DiscreteMembershipTable(visible)
        coordinates = {_ExactRealRatio(point) for point in AlphaCut(ScalarFuzzySet(table.universe, table), alpha).points}
        selected = tuple(sample for sample in visible if _ExactRealRatio(sample[0]) in coordinates)

        return PlotCut(selected, f"exact discrete, {len(selected)}/{len(visible)} visible points", True)

    interval = _ClipPlotWindow(universe, window)

    if interval is None:
        return PlotCut((), "sampled, no visible domain", False)

    left, right = interval.left, interval.right
    span = float(right) - float(left)
    uniform = (
        interval.leftClosed and interval.rightClosed and type(left) is float and type(right) is float
        and isfinite(span) and span / (sampleCount - 1) > 2 * ulp(max(abs(left), abs(right)))
    )

    if uniform:
        def MembershipAt(point: MembershipScalar, /) -> MembershipScalar:
            """Add series context to errors from uniform alpha sampling."""

            return _SamplePoints(fuzzySet, term.name, (point,))[0][1]

        cut = SampleAlphaCut(ScalarFuzzySet(universe, MembershipAt), alpha, IntegrationDomain(left, right), sampleCount)
        samples = tuple(zip(cut.coordinates, cut.grades, strict=True))

    else:
        samples = _SamplePlotInterval(fuzzySet, term.name, interval, sampleCount, (), allowSparseGrid=True).samples

    level = _ExactRealRatio(alpha)
    selected = tuple(sample for sample in samples if _ExactRealRatio(sample[1]) >= level)
    first, last = "[" if interval.leftClosed else "(", "]" if interval.rightClosed else ")"

    return PlotCut(selected, f"sampled {first}{left}, {right}{last}, {len(samples)} samples", False)


def _PreparePlotSeries(
    term: LinguisticTerm, window: _Window, sampleCount: int, observation: MembershipScalar | None = None,
) -> PlotSeries:
    """Assign artists only where scalar or declared analytic geometry supports them."""

    fuzzySet = term.fuzzySet
    universe = fuzzySet.universe

    if isinstance(universe, DiscreteUniverse):
        return PlotSeries(term.name, markers=SampleDiscretePlot(fuzzySet, term.name, window=window))

    function = fuzzySet.membershipFunction
    source = None

    if type(fuzzySet).Membership is ScalarFuzzySet.Membership:
        if type(function) is PiecewiseLinearMembership:
            return _PreparePiecewiseSeries(term, universe, function, window, sampleCount, observation)

        source = _GetAnalyticalSource(function)

    parameters = source.parameters if source is not None else {}
    knots = tuple(parameters[key] for key in _KNOT_KEYS.get(source.name, ())) if source is not None else ()

    if observation is not None and source is not None:
        knots = (*knots, observation)

    triangle = (parameters["a"], parameters["c"], parameters["b"]) if source is not None and source.name == "Triangle" else None
    breaks = (triangle[1],) if triangle is not None and _ExactRealRatio(triangle[1]) == _ExactRealRatio(triangle[2]) else ()
    sampled = SampleSegmentedPlot(
        fuzzySet, term.name, window, breakCoordinates=breaks,
        samplesPerSegment=sampleCount, extraCoordinates=knots,
    )

    if source is None:
        return PlotSeries(term.name, markers=tuple(sample for segment in sampled.segments for sample in segment.samples))

    paths = tuple(segment.samples for segment in sampled.segments)
    limits = _TriangleLimits(universe, window, triangle) if triangle is not None else ()

    return PlotSeries(term.name, paths, sampled.breakMarkers, limits)


def _PreparePiecewiseSeries(
    term: LinguisticTerm, universe: ContinuousUniverse, geometry: PiecewiseLinearMembership,
    window: _Window, sampleCount: int, observation: MembershipScalar | None = None,
) -> PlotSeries:
    """Include exact knots and split paths at visible jumps under zero extension."""

    interval = _ClipPlotWindow(universe, window)

    if interval is None:
        return PlotSeries(term.name)

    breaks: list[MembershipScalar] = []
    limits: list[_Sample] = []
    first, last = geometry.knots[0], geometry.knots[-1]
    left, right = map(_ExactRealRatio, (interval.left, interval.right))
    boundaries = ((first, left < _ExactRealRatio(first[0])), (last, _ExactRealRatio(last[0]) < right))

    for (coordinate, grade), exteriorVisible in boundaries:
        if not left <= _ExactRealRatio(coordinate) <= right:
            continue

        included = interval.Includes(cast(float, coordinate))

        if geometry.boundary == "zero" and exteriorVisible and grade != 0:
            limits.append((coordinate, 0))

            if included:
                breaks.append(coordinate)

        elif not included:
            limits.append((coordinate, grade))

    knots = tuple(coordinate for coordinate, _ in geometry.knots)

    if observation is not None:
        knots = (*knots, observation)

    sampled = SampleSegmentedPlot(
        term.fuzzySet, term.name, window, breakCoordinates=tuple(breaks),
        samplesPerSegment=sampleCount, extraCoordinates=knots,
        allowSparseGrid=True,
    )
    breakPositions = {_ExactRealRatio(coordinate) for coordinate in breaks}
    firstPosition, lastPosition = _ExactRealRatio(first[0]), _ExactRealRatio(last[0])
    openLimits = {_ExactRealRatio(coordinate): (coordinate, grade) for coordinate, grade in limits}
    paths = []

    for segment in sampled.segments:
        # A jump has distinct inside and outside limits. At an excluded knot,
        # the known limit extends the visible path without adding a sample.
        start, end = map(_ExactRealRatio, segment.window)
        prefix = first if start == firstPosition and start in breakPositions else openLimits.get(start)
        suffix = last if end == lastPosition and end in breakPositions else openLimits.get(end)
        path = list(segment.samples)

        if prefix is not None:
            path.insert(0, prefix)

        if suffix is not None:
            path.append(suffix)

        paths.append(tuple(path))

    return PlotSeries(term.name, tuple(paths), sampled.breakMarkers, tuple(limits))


def _TriangleLimits(
    universe: ContinuousUniverse, window: _Window, triangle: tuple[MembershipScalar, MembershipScalar, MembershipScalar],
) -> tuple[_Sample, ...]:
    """Use formula limits at the triangle's declared knots without endpoint evaluation."""

    start, peak, end = map(_ExactRealRatio, triangle)
    left, right = map(_ExactRealRatio, window)
    universeLeft = None if universe.left is None else _ExactRealRatio(universe.left)
    universeRight = None if universe.right is None else _ExactRealRatio(universe.right)
    limits: list[_Sample] = []

    if universeLeft == start and not universe.leftClosed and left <= start < right:
        limits.append((triangle[0], 0))

    if universeRight == end and not universe.rightClosed and left < end <= right:
        limits.append((triangle[2], 1 if peak == end else 0))

    if peak == end and left <= peak < right and (universeLeft is None or universeLeft <= peak) and (
        universeRight is None or peak < universeRight
    ):
        limits.append((triangle[1], 0))

    return tuple(limits)
