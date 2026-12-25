# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Headless diagrams from scalar Mamdani and Sugeno inference evidence."""

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise
from os import PathLike
from pathlib import Path
from typing import Literal

from ._defuzzifiers import _CheckOutputMethod, _EvaluateMamdani
from ._plot_export import _PlotFormat, WritePlotExport
from ._plot_render import PlotSeries
from ._plot_sampling import _CheckPlotSampleCount, _SamplePoints, SampleSegmentedPlot
from ._rule_plot_render import RenderFailure, RenderMamdani, RenderSugeno
from .defuzzification import CentroidPolicy, _IntegrationPoints
from .domain import IntegrationDomain
from .exceptions import InvalidDomainError, InvalidParameterError, InvalidParameterTypeError, NumericalError, UndefinedResultError
from .fuzzysets import _ContinuousPointSource
from .inference import InputGrade, MamdaniModel, MamdaniResult, MamdaniRuleTrace, SugenoModel
from .membership import MembershipScalar
from .numeric import _ExactRealRatio
from .plotting import _PlotWindow, _PreparePlotSeries
from .point_membership import PiecewiseLinearMembership

__all__ = ["ExportRulePlot"]

type _Window = tuple[MembershipScalar, MembershipScalar]
type _Samples = tuple[tuple[MembershipScalar, MembershipScalar], ...]

_NO_RULE_FIRES = "inference is undefined because no rule fires"


@dataclass(frozen=True, slots=True)
class _MamdaniPanel:
    """Connect one trace to its declared output term and sampled curves."""

    ruleId: str
    trace: MamdaniRuleTrace
    consequent: str
    original: PlotSeries
    activated: PlotSeries


def ExportRulePlot(
    model: MamdaniModel | SugenoModel,
    inputs: Mapping[str, MembershipScalar],
    destination: str | PathLike[str],
    *,
    integrationDomain: IntegrationDomain | None = None,
    centroidPolicy: CentroidPolicy | None = None,
    defuzzificationMethod: Literal["bisector", "som", "mom", "lom"] | None = None,
    ruleIds: tuple[str, ...] | None = None,
    displayWindow: _Window | None = None,
    sampleCount: int = 201,
    formatName: str | None = None,
    title: str = "Rule contributions",
    background: str | None = None,
    transparent: bool = False,
    overwrite: bool = False,
    svgTextAsPaths: bool = False,
    mobile: bool = False,
) -> Path:
    """Evaluate one scalar observation and export its rule diagram.

    Args:
        model: Scalar Mamdani or Sugeno model.
        inputs: Exact runtime input names and their scalar coordinates.
        destination: Explicit PNG, JPEG or SVG output path.
        integrationDomain: Optional Mamdani output interval.
        centroidPolicy: Optional Mamdani quadrature policy, used with the interval.
        defuzzificationMethod: Optional geometric Mamdani method. Requires an
            integration domain and excludes centroidPolicy. Omit for centroid.
        ruleIds: Optional unique identifiers in model order, for example project
            wire IDs. If omitted, use the model's exact rule names.
        displayWindow: Optional Mamdani output window, separate from integration.
            Defaults to the integration interval or bounded output universe.
        sampleCount: Base sample count for each visible Mamdani curve segment.
        formatName: Explicit format when supplied, matching the file suffix.
        title: Literal figure title and SVG metadata title.
        background: Explicit opaque `#RRGGBB` color required for JPEG.
        transparent: Clear PNG or SVG background.
        overwrite: Permit atomic replacement of an existing output.
        svgTextAsPaths: Export SVG text as glyph outlines.
        mobile: Use a narrow layout with readable labels at phone widths.

    Returns:
        Absolute path to the published diagram. Domain and numerical evaluation
        failures produce diagnostic figures. Their text identifies the failure
        instead of reporting an inferred output.

    Raises:
        InvalidParameterTypeError: A model, rule ID, sample count or option has the wrong type.
        InvalidParameterError: Invalid configuration, identifiers or format options.
        InvalidDomainError: Invalid display window or no visible output samples.
        PlotSamplingError: A membership cannot be sampled for the diagram.
        ImportError: The optional plotting backend is unavailable.
        OSError: The output path cannot be published.
    """
    if not isinstance(model, (MamdaniModel, SugenoModel)):
        raise InvalidParameterTypeError("model must be a scalar MamdaniModel or SugenoModel")

    if not isinstance(mobile, bool):
        raise InvalidParameterTypeError("mobile must be a boolean")

    _CheckOutputMethod(model, integrationDomain, centroidPolicy, defuzzificationMethod)
    ids = _RuleIds(model, ruleIds)
    _CheckPlotSampleCount(sampleCount)
    window = None

    if isinstance(model, MamdaniModel):
        if integrationDomain is not None and not isinstance(integrationDomain, IntegrationDomain):
            raise InvalidParameterTypeError("integrationDomain must be an IntegrationDomain")

        if centroidPolicy is not None:
            if not isinstance(centroidPolicy, CentroidPolicy):
                raise InvalidParameterTypeError("centroidPolicy must be a CentroidPolicy")
            if integrationDomain is None:
                raise InvalidParameterError("a centroid policy requires an integration domain")

        if displayWindow is None and integrationDomain is not None:
            displayWindow = (integrationDomain.left, integrationDomain.right)

        window = _PlotWindow(model.output.terms, displayWindow)

    elif integrationDomain is not None or centroidPolicy is not None or displayWindow is not None:
        raise InvalidParameterError("Centroid and display-window options require a Mamdani model.")

    def Encode(outputFormat: _PlotFormat) -> bytes:
        """Evaluate after destination checks and keep failures explicit."""
        try:
            if isinstance(model, MamdaniModel):
                selected = _EvaluateMamdani(model, inputs, integrationDomain, centroidPolicy, defuzzificationMethod)

            else:
                result = model.Evaluate(inputs)

        except (InvalidDomainError, NumericalError) as error:
            zeroFiring = isinstance(error, UndefinedResultError) and str(error) == _NO_RULE_FIRES
            return RenderFailure(
                inputs, ids, tuple(rule.name for rule in model.rules), error, zeroFiring, outputFormat,
                title, background, transparent, svgTextAsPaths, mobile,
            )

        if isinstance(model, MamdaniModel):
            assert window is not None
            panels, aggregate = _MamdaniEvidence(model, selected.trace, ids, window, sampleCount, selected.integrationDomain)
            return RenderMamdani(
                panels, aggregate, selected, model, window, _InputCaption(selected.trace.inputGrades), outputFormat,
                title, background, transparent, svgTextAsPaths, mobile,
            )

        return RenderSugeno(
            result, ids, model, _InputCaption(result.inputGrades), outputFormat, title, background, transparent, svgTextAsPaths, mobile,
        )

    return WritePlotExport(
        Path(destination), Encode, formatName=formatName, background=background,
        transparent=transparent, overwrite=overwrite,
    )


def _RuleIds(model: MamdaniModel | SugenoModel, ruleIds: tuple[str, ...] | None) -> tuple[str, ...]:
    """Resolve one exact identifier per scalar rule in declaration order."""
    if ruleIds is None:
        return tuple(rule.name for rule in model.rules)

    if not isinstance(ruleIds, tuple) or any(not isinstance(name, str) for name in ruleIds):
        raise InvalidParameterTypeError("ruleIds must be a tuple of strings")

    if len(ruleIds) != len(model.rules) or len(set(ruleIds)) != len(ruleIds) or any(not name.strip() for name in ruleIds):
        raise InvalidParameterError("ruleIds must contain one nonblank unique identifier per rule")

    return ruleIds


def _InputCaption(grades: tuple[InputGrade, ...]) -> str:
    """Use the coordinates recorded in the scalar evaluation."""
    coordinates = {grade.variable: float(grade.coordinate) for grade in grades}
    return "Inputs: " + ", ".join(f"{name}={value:.10g}" for name, value in coordinates.items())


def _MamdaniEvidence(
    model: MamdaniModel,
    result: MamdaniResult,
    ruleIds: tuple[str, ...],
    window: _Window,
    sampleCount: int,
    domain: IntegrationDomain | None = None,
) -> tuple[tuple[_MamdaniPanel, ...], PlotSeries]:
    """Sample declared consequents and their actual activation and aggregate sets."""
    terms = {term.name: term for term in model.output.terms}
    panels = []
    vertices: list[MembershipScalar] = []

    for rule, trace, ruleId in zip(model.rules, result.rules, ruleIds, strict=True):
        term = terms[rule.consequent]
        original = _PreparePlotSeries(term, window, sampleCount)
        points = _IntegrationPoints(trace.activatedSet)
        curve = _ContinuousPointSource(term.fuzzySet)

        if curve is not None:
            level = trace.firingStrength if model.activation.family == "logic" else None
            points = _PointVertices(curve, level)
            vertices.extend(points)

        paths = tuple(_ActivatedPath(model, trace, path, points) for path in original.paths)
        markers = _SamplePoints(trace.activatedSet, ruleId, (coordinate for coordinate, _ in original.markers))
        limits = tuple(
            (coordinate, model.activation.Evaluate(trace.firingStrength, grade))
            for coordinate, grade in original.openMarkers
        )
        if model.activation.family == "drastic":
            markers = (*markers, *(sample for path in paths for sample in path))
            paths, limits = (), ()

        activated = PlotSeries("Activated", paths, markers, limits)
        panels.append(_MamdaniPanel(ruleId, trace, rule.consequent, original, activated))

    # Unknown or drastic geometry gets markers. For known geometry split
    # the aggregate at every observed jump before sampling the trace set.
    canDraw = model.aggregation.family != "drastic" and all(panel.activated.paths for panel in panels)
    breaks = tuple(coordinate for panel in panels for coordinate, _ in panel.original.markers) if canDraw else ()
    extra = (*_IntegrationPoints(result.outputSet), *vertices)
    domain = domain or result.integrationDomain

    if domain is not None:
        extra = (*extra, domain.left, domain.right)

    sampled = SampleSegmentedPlot(
        result.outputSet, "Aggregate", window, breakCoordinates=breaks,
        samplesPerSegment=sampleCount, extraCoordinates=extra, allowSparseGrid=True,
    )
    groups = tuple(segment.samples for segment in sampled.segments)
    aggregate = (
        PlotSeries("Aggregate", groups, sampled.breakMarkers) if canDraw
        else PlotSeries("Aggregate", markers=tuple(sample for group in groups for sample in group))
    )

    if not any(groups) and not aggregate.markers:
        raise InvalidDomainError("The display window contains no renderable output samples.")

    return tuple(panels), aggregate


def _PointVertices(
    curve: PiecewiseLinearMembership, level: MembershipScalar | None,
) -> tuple[MembershipScalar, ...]:
    """Retain knots and minimum-clipping corners even between display samples."""

    vertices = [coordinate for coordinate, _ in curve.knots]

    if level is not None:
        threshold = _ExactRealRatio(level)

        for (start, lower), (end, upper) in pairwise(curve.knots):
            a, b = _ExactRealRatio(lower), _ExactRealRatio(upper)

            if min(a, b) < threshold < max(a, b):
                x, y = _ExactRealRatio(start), _ExactRealRatio(end)
                vertices.append(x + (y - x) * (threshold - a) / (b - a))

    return tuple(vertices)


def _ActivatedPath(
    model: MamdaniModel, trace: MamdaniRuleTrace, path: _Samples, additional: tuple[MembershipScalar, ...],
) -> _Samples:
    """Apply the activation to each path's own limits and evaluate inserted crossings."""

    if not path:
        return ()

    lower, upper = _ExactRealRatio(path[0][0]), _ExactRealRatio(path[-1][0])
    samples = {
        _ExactRealRatio(coordinate): (coordinate, model.activation.Evaluate(trace.firingStrength, grade))
        for coordinate, grade in path
    }

    for point in additional:
        position = _ExactRealRatio(point)

        if lower < position < upper and position not in samples:
            samples[position] = (point, trace.activatedSet.Membership(point))

    return tuple(samples[position] for position in sorted(samples))
