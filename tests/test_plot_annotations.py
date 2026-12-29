# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify exact observation evidence and honest alpha annotations at the plot boundary."""

from fractions import Fraction
from unittest.mock import patch
from xml.etree import ElementTree

import pytest

from fuzzyroutines import (
    ContinuousUniverse,
    DiscreteUniverse,
    FuzzificationPolicy,
    LinguisticScale,
    LinguisticTerm,
    ScalarFuzzySet,
    Triangle,
)
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from fuzzyroutines.plotting import ExportMembershipPlot, PlotSamplingError
from fuzzyroutines.point_membership import PiecewiseLinearMembership

_SVG = {"svg": "http://www.w3.org/2000/svg"}


def _SvgGroups(path):
    """Return editable labels and groups by their deterministic artist identifiers."""

    tree = ElementTree.parse(path)
    groups = {item.attrib["id"]: item for item in tree.findall(".//svg:g[@id]", _SVG)}
    labels = [item.text for item in tree.findall(".//svg:text", _SVG)]

    return groups, labels


def test_OffGridObservationKeepsItsExactTypeOrderedGradesAndTiePolicy(tmpPath):
    """Observe an exact rational that does not occur in the display grid."""

    point = Fraction(1, 3)
    evaluated = []

    def Grade(coordinate):
        """Use a rational-only witness to detect rounding or nearest-sample substitution."""

        evaluated.append(coordinate)

        return Fraction(2, 3) if coordinate == point else 0

    universe = ContinuousUniverse(0, 1, True, True)
    model = LinguisticScale(tuple(LinguisticTerm(name, ScalarFuzzySet(universe, Grade)) for name in ("Zeta", "Alpha")))
    policy = FuzzificationPolicy(tiePolicy="last")

    with patch("fuzzyroutines.plotting.RenderPlot", return_value=b"annotated plot") as render:
        ExportMembershipPlot(model, tmpPath / "observation.svg", observation=point, observationPolicy=policy, sampleCount=2)

    observation = render.call_args.kwargs["observation"]
    assert observation.coordinate is point, "The exact measurement object must remain unchanged."
    assert evaluated.count(point) == 2, "The annotation must evaluate each term once at this off-grid coordinate."
    expected = model.Fuzzify(point, policy)
    assert tuple(item.term.name for item in observation.result.memberships) == tuple(item.term.name for item in expected.memberships)
    assert observation.result.confidence == expected.confidence and observation.result.policy == expected.policy
    assert tuple(item.grade for item in observation.result.memberships) == (Fraction(2, 3),) * 2
    assert tuple(item.name for item in observation.result.selectedTerms) == ("Alpha",)
    assert observation.result.isTie


def test_SvgDrawsObservationAndGradeBarsInTermOrderAndColors(tmpPath):
    """Check real SVG artist identities, units, grade values, and visible decision text."""

    pytest.importorskip("matplotlib")
    universe = ContinuousUniverse(0.0, 40.0, True, True)
    model = LinguisticScale(tuple(
        LinguisticTerm(name, ScalarFuzzySet(universe, Triangle(*knots)))
        for name, knots in (("Zeta", (0, 10, 30)), ("Alpha", (10, 30, 40)))
    ))
    output = ExportMembershipPlot(
        model, tmpPath / "heat.svg", observation=20, observationPolicy=FuzzificationPolicy(tiePolicy="all"),
        alpha=0.5, sampleCount=5, coordinateLabel="Temperature (°C)", termColors={"Zeta": "#355070"},
    )
    groups, labels = _SvgGroups(output)
    assert {"observation-line", "alpha-threshold", "series-0-observation", "series-1-observation"} <= groups.keys()
    assert "Temperature (°C)" in labels and "Observation at 20" in labels
    assert "Selected: Zeta, Alpha | Tie: Zeta, Alpha" in labels
    assert any(label.startswith("Policy: all") for label in labels)
    assert "Zeta: sampled [0.0, 40.0], 5 samples" in labels
    assert labels.index("Zeta") < labels.index("Alpha"), "Bars and legend must keep declaration order."

    for index, color in enumerate(("#355070", "#4dd8d0")):
        curve = groups[f"series-{index}-path-0"].find(".//svg:path", _SVG)
        bar = groups[f"observation-bar-{index}"].find(".//svg:path", _SVG)
        grade = groups[f"observation-grade-{index}"].find(".//svg:text", _SVG)
        assert curve is not None and bar is not None and grade is not None
        assert f"stroke: {color}" in curve.attrib["style"] and f"fill: {color}" in bar.attrib["style"]
        assert grade.text == "0.5", "The annotated grade must agree with the exact scalar tie."


@pytest.mark.parametrize(("observation", "threshold", "grades"), [(0.5, 0.0, (0, 0)), (0.25, 1.0, (1, 0))])
def test_NoMatchPreservesBothZeroAndPositiveObservationGrades(tmpPath, observation, threshold, grades):
    """Draw no match for a coverage gap or minimum-confidence abstention."""

    pytest.importorskip("matplotlib")
    universe = ContinuousUniverse(0, 1, True, True)
    scale = LinguisticScale((
        LinguisticTerm("low", ScalarFuzzySet(universe, Triangle(0, 0.25, 0.5))),
        LinguisticTerm("high", ScalarFuzzySet(universe, Triangle(0.5, 0.75, 1))),
    ))
    path = ExportMembershipPlot(
        scale, tmpPath / "no-match.svg", observation=observation,
        observationPolicy=FuzzificationPolicy(minimumConfidence=threshold),
    )
    groups, labels = _SvgGroups(path)
    assert "No match" in labels
    assert tuple(float(groups[f"observation-grade-{i}"].find(".//svg:text", _SVG).text) for i in range(2)) == grades


def test_DiscreteCutIncludesEqualityAndIgnoresClippedPoints(tmpPath):
    """Retain only visible, qualifying coordinates even below binary64 grade resolution."""

    threshold = Fraction(1, 3)

    def Grade(point):
        """Fail if the alpha cut tries to evaluate a clipped discrete observation."""

        assert point != 2, "Clipped points must not be evaluated."

        return threshold if point == 0 else threshold - Fraction(1, 2**64)

    source = ScalarFuzzySet(DiscreteUniverse((0, 1, 2)), Grade)

    with patch("fuzzyroutines.plotting.RenderPlot", return_value=b"cut") as render:
        ExportMembershipPlot(source, tmpPath / "cut.svg", displayWindow=(0, 1), alpha=threshold, observation=1)

    annotation = render.call_args.kwargs["alpha"]
    cut, = annotation.cuts
    assert cut.isExact and cut.points == ((0, threshold),)
    assert cut.label == "exact discrete, 1/2 visible points"

    pytest.importorskip("matplotlib")
    svg = ExportMembershipPlot(source, tmpPath / "actual.svg", displayWindow=(0, 1), alpha=threshold)
    groups, labels = _SvgGroups(svg)
    assert "series-0-alpha-cut" in groups and "Membership: exact discrete, 1/2 visible points" in labels
    assert "Alpha = 1/3 (grade ≥ alpha)" in labels


def test_ContinuousCutReportsActualResolutionAndNeverInventsCrossings(tmpPath):
    """Keep the cut sampled when its true threshold crossings fall between grid points."""

    source = ScalarFuzzySet(ContinuousUniverse(0.0, 1.0, True, True), Triangle(0, 0.5, 1))

    with patch("fuzzyroutines.plotting.RenderPlot", return_value=b"cut") as render:
        ExportMembershipPlot(source, tmpPath / "continuous.svg", sampleCount=3, alpha=0.5)

    cut, = render.call_args.kwargs["alpha"].cuts
    assert not cut.isExact and cut.label == "sampled [0.0, 1.0], 3 samples"
    assert cut.points == ((0.5, 1),), "The exact crossings at 1/4 and 3/4 are not grid samples."


def test_ContinuousCutPreservesOpenDomainAndNarrowResolution(tmpPath):
    """Do not evaluate an excluded boundary or claim missing binary64 samples."""

    def Grade(point):
        """Require interior membership and supply a constant qualifying grade."""

        assert point > 0, "The open left endpoint must never be sampled."

        return 0.75

    source = ScalarFuzzySet(ContinuousUniverse(0.0, 1.0, rightClosed=True), Grade)

    with patch("fuzzyroutines.plotting.RenderPlot", return_value=b"cut") as render:
        ExportMembershipPlot(source, tmpPath / "open.svg", sampleCount=3, alpha=0.5, observation=1)

    cut, = render.call_args.kwargs["alpha"].cuts
    assert cut.label == "sampled (0.0, 1.0], 3 samples"
    assert len(cut.points) == 3 and all(point > 0 for point, _ in cut.points)

    left, right = 2**53, 2**53 + 2
    narrow = ScalarFuzzySet(
        ContinuousUniverse(left, right, True, True),
        PiecewiseLinearMembership(((left, 0), (right, 1))),
    )

    with patch("fuzzyroutines.plotting.RenderPlot", return_value=b"cut") as render:
        ExportMembershipPlot(narrow, tmpPath / "narrow.svg", sampleCount=5, alpha=0.5)

    cut, = render.call_args.kwargs["alpha"].cuts
    assert cut.label == f"sampled [{left}, {right}], 2 samples" and cut.points == ((right, 1),)


@pytest.mark.parametrize(("options", "errorClass"), [
    ({"observation": 0}, InvalidDomainError),
    ({"observation": 0.25, "displayWindow": (0.5, 1)}, InvalidDomainError),
    ({"observation": float("nan")}, InvalidParameterError),
    ({"observation": float("inf")}, InvalidParameterError),
    ({"observation": True}, InvalidParameterTypeError),
    ({"observationPolicy": FuzzificationPolicy()}, InvalidParameterError),
    ({"observation": 1, "observationPolicy": "all"}, InvalidParameterTypeError),
    ({"alpha": float("inf")}, InvalidParameterError),
    ({"alpha": float("nan")}, InvalidParameterError),
    ({"alpha": 1.1}, InvalidParameterError),
    ({"alpha": True}, InvalidParameterTypeError),
])
def test_InvalidAnnotationOptionsPreserveDestination(tmpPath, options, errorClass):
    """Fail before sampling or replacing an existing file for invalid requests."""

    def Unexpected(coordinate):
        """A validation failure must precede all scalar evaluation."""

        raise AssertionError(f"Unexpected evaluation at {coordinate}.")

    source = ScalarFuzzySet(ContinuousUniverse(0, 1, rightClosed=True), Unexpected)
    destination = tmpPath / "keep.svg"
    destination.write_bytes(b"existing bytes")

    with pytest.raises(errorClass):
        ExportMembershipPlot(source, destination, overwrite=True, **options)

    assert destination.read_bytes() == b"existing bytes"


def test_ObservationRejectsOutsideAnyTermAndPropagatesEvaluatorFailure(tmpPath):
    """Validate the common domain and keep an off-grid scalar error as the cause."""

    def Grade(point):
        """Fail at the original observation while allowing base samples."""

        if point == Fraction(1, 3):
            raise ValueError("measurement unavailable")

        return 0.5

    full = ScalarFuzzySet(ContinuousUniverse(0, 1, True, True), Grade)
    clipped = ScalarFuzzySet(ContinuousUniverse(0.5, 1, True, True), Grade)
    scale = LinguisticScale((LinguisticTerm("full", full), LinguisticTerm("clipped", clipped)))
    destination = tmpPath / "absent.svg"

    with pytest.raises(InvalidDomainError, match="visible common domain"):
        ExportMembershipPlot(scale, destination, observation=Fraction(1, 3), sampleCount=2)

    with pytest.raises(PlotSamplingError, match="Membership.*Fraction") as caught:
        ExportMembershipPlot(full, destination, observation=Fraction(1, 3), sampleCount=2)

    assert isinstance(caught.value.__cause__, ValueError) and not destination.exists()


@pytest.mark.parametrize("failingName", ("cold sensor", "warm sensor"))
def test_ObservationFailureIdentifiesTheSpecificTermAndExactCoordinate(tmpPath, failingName):
    """Distinguish identical grade errors originating from different scale terms."""

    observation = Fraction(3, 8)
    universe = ContinuousUniverse(0, 1, True, True)

    def Unavailable(point):
        """Return an invalid grade at the off-grid coordinate only."""

        return 2 if point == observation else 0

    def Available(point):
        """Evaluate the unaffected term successfully at every coordinate."""

        return point

    scale = LinguisticScale(tuple(
        LinguisticTerm(name, ScalarFuzzySet(universe, Unavailable if name == failingName else Available))
        for name in ("cold sensor", "warm sensor")
    ))
    destination = tmpPath / "keep.svg"
    destination.write_bytes(b"existing bytes")

    with pytest.raises(PlotSamplingError, match=rf"{failingName}.*Fraction\(3, 8\)") as caught:
        ExportMembershipPlot(scale, destination, sampleCount=2, observation=observation, overwrite=True)

    assert isinstance(caught.value.__cause__, InvalidParameterError)
    assert destination.read_bytes() == b"existing bytes"


@pytest.mark.parametrize("count", (5, 7))
def test_AnnotatedFiguresKeepLongTieAndLegendInsideBothCanvases(tmpPath, count):
    """Check real artist bounds for practical label lengths in SVG and PNG exports."""

    pytest.importorskip("matplotlib")
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    from fuzzyroutines._plot_render import _EncodePlot as EncodePlot

    names = (
        "Ambient temperature", "Return air temperature", "Supply air temperature", "Heat exchanger head",
        "Condenser temperature", "Evaporator temperature", "Cooling loop sensor",
    )[:count]
    universe = ContinuousUniverse(0.0, 1.0, True, True)
    scale = LinguisticScale(tuple(
        LinguisticTerm(name, ScalarFuzzySet(universe, Triangle(0, 0.5, 1))) for name in names
    ))

    def CheckLayout(figure, *arguments):
        """Check the laid-out labels before producing the requested encoded file."""

        canvas = FigureCanvasAgg(figure)
        canvas.draw()
        renderer = canvas.get_renderer()
        plot, bars = figure.axes
        legend = plot.get_legend().get_window_extent(renderer)
        title = bars.title.get_window_extent(renderer)
        heading = figure.texts[0].get_window_extent(renderer)

        ticks = tuple(tick.get_window_extent(renderer) for tick in bars.get_yticklabels())

        for label in (legend, title, *ticks):
            assert figure.bbox.contains(label.x0, label.y0) and figure.bbox.contains(label.x1, label.y1), (
                "Labels must fit within the declared image canvas without cropping."
            )

        assert not title.overlaps(legend) and not title.overlaps(heading) and not legend.overlaps(heading)
        assert all(not tick.overlaps(plot.bbox) for tick in ticks), "Bar tick text must stay clear of the curve panel."
        assert all(name in bars.get_title().replace("\n", " ") for name in names), "Preserve all selected and tied names."

        return EncodePlot(figure, *arguments)

    with patch("fuzzyroutines._plot_render._EncodePlot", side_effect=CheckLayout):
        for suffix, signature in (("svg", b"<?xml"), ("png", b"\x89PNG")):
            path = ExportMembershipPlot(
                scale, tmpPath / f"long-tie.{suffix}", observation=0.5, observationPolicy=FuzzificationPolicy(tiePolicy="all"),
                alpha=0.5, sampleCount=7,
            )
            assert path.read_bytes().startswith(signature)


def test_ObservationPreservesAnOverriddenScalarSelectionPolicy(tmpPath):
    """Use a scale subclass's public fuzzification behavior on successful observation."""

    class LastTieScale(LinguisticScale):
        """Set an explicit last-term default for this scale."""

        def Fuzzify(self, coordinate, policy=None):
            """Apply the subclass default when the caller supplied no policy."""

            return super().Fuzzify(coordinate, FuzzificationPolicy(tiePolicy="last") if policy is None else policy)

    universe = ContinuousUniverse(0, 1, True, True)
    terms = tuple(
        LinguisticTerm(name, ScalarFuzzySet(universe, Triangle(0, 0.5, 1))) for name in ("first", "last")
    )
    source = LastTieScale(terms)

    with patch("fuzzyroutines.plotting.RenderPlot", return_value=b"annotation") as render:
        ExportMembershipPlot(source, tmpPath / "subclass.svg", observation=0.5)

    result = render.call_args.kwargs["observation"].result
    assert result == source.Fuzzify(0.5), "The subclass policy and original term references must survive."
    assert result.selectedTerms == (terms[1],)
