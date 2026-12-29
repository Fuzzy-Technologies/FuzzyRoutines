# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Executable contracts for public scientific plot export."""

import subprocess
import sys
from fractions import Fraction
from unittest.mock import patch
from math import nextafter
from xml.etree import ElementTree

import pytest

from fuzzyroutines import (
    ContinuousUniverse,
    CreateUniversalFuzzyScale,
    DiscreteUniverse,
    Gaussian,
    LinguisticTerm,
    ScalarFuzzySet,
    Triangle,
)
from fuzzyroutines.exceptions import InvalidDomainError, InvalidParameterError
from fuzzyroutines.plotting import (
    ExportMembershipPlot,
    PlotSamplingError,
    _PreparePlotSeries,
)
from fuzzyroutines.point_membership import DiscreteMembershipTable, PiecewiseLinearMembership

_SVG_NS = {"svg": "http://www.w3.org/2000/svg"}


def test_ImportPlottingWithoutOptionalBackend():
    """Import the module without attempting Matplotlib or Pillow imports."""

    code = """
import sys
from importlib.abc import MetaPathFinder

class RejectBackend(MetaPathFinder):
    \"\"\"Make attempted optional imports visible even if errors are caught.\"\"\"

    def FindSpec(self, fullname, path=None, target=None):
        \"\"\"Reject any plotting backend package at import time.\"\"\"

        assert fullname.partition('.')[0] not in {'matplotlib', 'PIL'}, fullname

setattr(RejectBackend, "find_spec", RejectBackend.FindSpec)
sys.meta_path.insert(0, RejectBackend())
import fuzzyroutines.plotting
"""
    subprocess.run([sys.executable, "-c", code], check=True, timeout=10)


@pytest.mark.parametrize(("suffix", "signature", "options"), [
    (".png", b"\x89PNG\r\n\x1a\n", {"transparent": True}),
    (".JPEG", b"\xff\xd8", {"background": "#ffffff"}),
    (".svg", b"<?xml", {}),
])
def test_ExportPublicArtifactDeterministically(tmpPath, suffix, signature, options):
    """Publish each real format twice with stable bytes and Unicode filenames."""

    pytest.importorskip("matplotlib")
    directory = tmpPath / "review figures 温度"
    directory.mkdir()
    model = CreateUniversalFuzzyScale()
    first = ExportMembershipPlot(model, str(directory / f"first{suffix}"), sampleCount=5, **options)
    second = ExportMembershipPlot(model, directory / f"second{suffix}", sampleCount=5, **options)
    assert first.is_absolute() and second.is_absolute()
    assert first.read_bytes().startswith(signature)
    assert first.read_bytes() == second.read_bytes()


def test_ExportKnownOpenTriangleWithoutEvaluatingExcludedEndpoint(tmpPath):
    """Render the ADR triangle jump as separate paths and filled and open marks."""

    pytest.importorskip("matplotlib")
    universe = ContinuousUniverse(-1, 1, rightClosed=True)
    term = LinguisticTerm("Triangle", ScalarFuzzySet(universe, Triangle(-1, 0, 0)))
    series = _PreparePlotSeries(term, (-1, 1), 3)
    assert series.openMarkers == ((-1, 0), (0, 0))
    assert series.markers == ((0, 1),)
    assert all(point != -1 for path in series.paths for point, _ in path)
    assert len(series.paths) == 2
    assert series.paths[0][-1][0] < 0 < series.paths[1][0][0]
    assert series.paths[0][1][1] == pytest.approx(0.5)
    assert series.paths[1][1][1] == 0

    path = ExportMembershipPlot(term.fuzzySet, tmpPath / "jump.svg", sampleCount=3)
    root = ElementTree.parse(path).getroot()
    groups = {item.attrib["id"]: item for item in root.findall(".//svg:g[@id]", _SVG_NS)}
    assert "series-0-path-0" in groups and "series-0-path-1" in groups
    actual = groups["series-0-markers"].find(".//svg:use", _SVG_NS)
    opened = groups["series-0-open-markers"].findall(".//svg:use", _SVG_NS)
    assert actual is not None and "fill: #a99aff" in actual.attrib["style"]
    assert len(opened) == 2 and all("fill: none" in item.attrib["style"] for item in opened)


def test_PreparePlotSeriesRetainsHistoricalTailAndExactAnalyticKnot():
    """Evaluate historical terms in order and include an off-grid triangle apex."""

    scale = CreateUniversalFuzzyScale()
    minimum = _PreparePlotSeries(scale.terms[0], (0, 1), 3)
    assert minimum.paths[0][1] == (0.5, 1 / (1 + (8 * 0.5) ** 20))
    assert tuple(term.name for term in scale.terms) == ("Min", "Low", "Med", "High", "Max")

    apex = Fraction(37, 100)
    triangle = ScalarFuzzySet(ContinuousUniverse(0, 1, True, True), Triangle(0, apex, 1))
    prepared = _PreparePlotSeries(LinguisticTerm("Triangle", triangle), (0, 1), 4)
    exactPoint, exactGrade = prepared.paths[0][2]
    assert exactPoint is apex and exactGrade == 1


def test_ExportPiecewiseMembershipRetainsKnotsAndZeroBoundaryJumps(tmpPath):
    """Preserve the off-grid apex and draw separate paths with one-sided zero limits."""

    pointModule = pytest.importorskip("fuzzyroutines.point_membership")
    apex = Fraction(1, 3)
    knots = ((0, Fraction(1, 4)), (apex, 1), (1, Fraction(3, 4)))
    universe = ContinuousUniverse(-1, 2, True, True)
    fuzzySet = ScalarFuzzySet(universe, pointModule.PiecewiseLinearMembership(knots, boundary="zero"))
    term = LinguisticTerm("Piecewise membership", fuzzySet)
    series = _PreparePlotSeries(term, (-1, 2), 2)
    assert len(series.paths) == 3
    assert all(grade == 0 for index in (0, 2) for _, grade in series.paths[index])
    assert any(point is apex and grade == 1 for point, grade in series.paths[1])
    assert series.markers == (knots[0], knots[-1]) and series.openMarkers == ((0, 0), (1, 0))

    clipped = _PreparePlotSeries(term, (0, 1), 2)
    assert clipped.paths == (knots,) and not clipped.markers and not clipped.openMarkers

    pytest.importorskip("matplotlib")
    destination = ExportMembershipPlot(fuzzySet, tmpPath / "piecewise.svg", sampleCount=2)
    root = ElementTree.parse(destination).getroot()
    groups = {item.get("id") for item in root.findall(".//svg:g[@id]", _SVG_NS)}
    assert {"series-0-path-0", "series-0-path-1", "series-0-path-2", "series-0-open-markers"} <= groups


def test_PreparePiecewiseMembershipRespectsDeclaredExtensionAndOpenBounds():
    """Keep declared end limits and report evaluation errors under error extension."""

    pointModule = pytest.importorskip("fuzzyroutines.point_membership")
    knots = ((0, Fraction(1, 4)), (Fraction(1, 3), 1), (1, Fraction(3, 4)))
    universe = ContinuousUniverse(0, 2, False, True)
    clamped = ScalarFuzzySet(universe, pointModule.PiecewiseLinearMembership(knots, boundary="clamp"))
    series = _PreparePlotSeries(LinguisticTerm("Clamped", clamped), (0, 2), 2)
    assert series.openMarkers == (knots[0],)
    assert len(series.paths) == 1 and series.paths[0][-1] == (2, Fraction(3, 4))
    assert series.paths[0][0] == knots[0]
    assert all(coordinate > 0 for coordinate, _ in series.paths[0][1:])

    error = ScalarFuzzySet(universe, pointModule.PiecewiseLinearMembership(knots, boundary="error"))

    with pytest.raises(PlotSamplingError, match="at 2") as failure:
        _PreparePlotSeries(LinguisticTerm("Error extension", error), (0, 2), 2)

    assert isinstance(failure.value.__cause__, InvalidDomainError)


def test_ExportDiscreteSingletonAndUnknownContinuityWithoutJoining(tmpPath):
    """Keep exact singleton samples and render custom continuous samples as markers."""

    pytest.importorskip("matplotlib")
    points = []

    def Membership(point):
        """Record the original scalar input and include a zero grade."""

        points.append(point)

        return 0 if point <= 0.5 else 1

    singleton = Fraction(2, 5)
    discrete = ExportMembershipPlot(Membership, tmpPath / "discrete.svg", universe=DiscreteUniverse((singleton,)))
    assert len(points) == 1 and points[0] is singleton
    assert b'id="series-0-markers"' in discrete.read_bytes()
    assert b'id="series-0-path-0"' not in discrete.read_bytes()

    continuous = ExportMembershipPlot(
        Membership, tmpPath / "custom.svg", universe=ContinuousUniverse(0, 1, True, True), sampleCount=4,
    )
    assert b'id="series-0-markers"' in continuous.read_bytes()
    assert b'id="series-0-path-0"' not in continuous.read_bytes()


def test_PiecewisePlotIncludesExactKnotsWhenTheBaseGridCannotFit():
    """Retain nearby rational knots even when binary64 rounds two together."""

    middle = Fraction(2**54 + 1, 2**54)
    right = nextafter(1, 2)
    knots = ((1, 0.25), (middle, 1), (right, 0.125))
    universe = ContinuousUniverse(1, right, True, True)
    fuzzySet = ScalarFuzzySet(universe, PiecewiseLinearMembership(knots))
    series = _PreparePlotSeries(LinguisticTerm("Narrow curve", fuzzySet), (1, right), 401)
    assert series.paths == (knots,)
    assert series.paths[0][1][0] is middle


@pytest.mark.parametrize("rationalMiddle", (False, True))
def test_ExportPiecewiseSvgSeparatesCloseKnotsInOriginalCoordinateUnits(tmpPath, rationalMiddle):
    """Keep the true relative horizontal position and readable limits in the SVG."""

    pytest.importorskip("matplotlib")
    adjacent = nextafter(1, 2)
    middle = Fraction(2**54 + 1, 2**54) if rationalMiddle else adjacent
    right = nextafter(adjacent, 2)
    curve = PiecewiseLinearMembership(((1, 0.25), (middle, 1), (right, 0.125)))
    universe = ContinuousUniverse(1, right, True, True)
    destination = ExportMembershipPlot(curve, tmpPath / "close-knots.svg", universe=universe)
    svg = ElementTree.parse(destination).getroot()
    path = svg.find(".//svg:g[@id='series-0-path-0']/svg:path", _SVG_NS)
    assert path is not None
    tokens = path.attrib["d"].split()
    assert tokens[::3] == ["M", "L", "L"]
    leftX, middleX, rightX = map(float, tokens[1::3])
    leftY, middleY, rightY = map(float, tokens[2::3])
    assert leftX < middleX < rightX
    assert middleY < leftY < rightY
    assert (middleX - leftX) / (rightX - leftX) == pytest.approx(float((Fraction(middle) - 1) / (Fraction(right) - 1)))
    xAxis = svg.find(".//svg:g[@id='matplotlib.axis_1']", _SVG_NS)
    assert xAxis is not None
    labels = [element.text for element in xAxis.findall(".//svg:text", _SVG_NS)]
    assert labels[:2] == ["1", "1.0000000000000004"]


def test_ExportPiecewiseSvgRejectsKnotsThatStillCollapseAfterConditioning(tmpPath):
    """Raise a domain error if distinct exact samples map to the same artist coordinate."""

    pytest.importorskip("matplotlib")
    middle = nextafter(1, 2)
    nearby = Fraction(middle) + Fraction(1, 2**120)
    right = nextafter(middle, 2)
    knots = ((1, 0.25), (middle, 1), (nearby, 0.5), (right, 0.125))
    universe = ContinuousUniverse(1, right, True, True)
    curve = PiecewiseLinearMembership(knots)
    target = tmpPath / "indistinguishable.svg"

    with pytest.raises(InvalidDomainError, match="cannot distinguish"):
        ExportMembershipPlot(curve, target, universe=universe)

    assert not target.exists()


def test_PiecewisePlotDrawsAContinuousSegmentBetweenAdjacentJumpKnots():
    """Draw the interior line even when no binary64 sample fits between its knots."""

    right = nextafter(1, 2)
    outer = (nextafter(1, 0), nextafter(right, 2))
    knots = ((1, 0.5), (right, 0.75))
    universe = ContinuousUniverse(*outer, True, True)
    fuzzySet = ScalarFuzzySet(universe, PiecewiseLinearMembership(knots, boundary="zero"))
    series = _PreparePlotSeries(LinguisticTerm("Adjacent jumps", fuzzySet), outer, 401)
    assert series.paths == (((outer[0], 0), (1, 0)), knots, ((right, 0), (outer[1], 0)))
    assert series.markers == knots
    assert series.openMarkers == ((1, 0), (right, 0))


def test_AdjacentJumpSvgKeepsSeparateExteriorZeroLines(tmpPath):
    """Preserve both exterior limits on the drawing without connecting a jump."""

    pytest.importorskip("matplotlib")
    right = nextafter(1, 2)
    outer = (nextafter(1, 0), nextafter(right, 2))
    universe = ContinuousUniverse(*outer, True, True)
    source = PiecewiseLinearMembership(((1, 0.5), (right, 0.75)), boundary="zero")
    destination = ExportMembershipPlot(source, tmpPath / "jumps.svg", universe=universe)
    root = ElementTree.parse(destination).getroot()
    paths = []

    for index in range(3):
        path = root.find(f".//svg:g[@id='series-0-path-{index}']/svg:path", _SVG_NS)
        assert path is not None
        tokens = path.attrib["d"].split()
        assert tokens[::3] == ["M", "L"]
        paths.append(tuple(float(tokens[i]) for i in (1, 2, 4, 5)))

    leftPath, slope, rightPath = paths
    assert leftPath[1] == leftPath[3] == rightPath[1] == rightPath[3] > slope[1] > slope[3]
    assert leftPath[2] == slope[0] and slope[2] == rightPath[0]
    width = rightPath[2] - leftPath[0]
    assert [(end - start) / width for start, _, end, _ in paths] == pytest.approx((0.2, 0.4, 0.4))


@pytest.mark.parametrize("boundary", ("zero", "clamp", "error"))
@pytest.mark.parametrize(("leftClosed", "rightClosed"), ((False, True), (True, False), (False, False)))
def test_AdjacentPiecewiseSvgDrawsThePathToExcludedKnots(tmpPath, boundary, leftClosed, rightClosed):
    """Use the one-sided limits even when no binary64 interior point is visible."""

    pytest.importorskip("matplotlib")
    right = nextafter(1, 2)
    universe = ContinuousUniverse(1, right, leftClosed, rightClosed)
    source = PiecewiseLinearMembership(((1, 0.5), (right, 0.75)), boundary=boundary)
    destination = ExportMembershipPlot(source, tmpPath / "open-knots.svg", universe=universe)
    root = ElementTree.parse(destination).getroot()
    path = root.find(".//svg:g[@id='series-0-path-0']/svg:path", _SVG_NS)
    assert path is not None
    tokens = path.attrib["d"].split()
    assert tokens[::3] == ["M", "L"]
    leftX, leftY, rightX, rightY = map(float, (tokens[1], tokens[2], tokens[4], tokens[5]))
    assert leftX < rightX and leftY > rightY
    openGroup = root.find(".//svg:g[@id='series-0-open-markers']", _SVG_NS)
    assert openGroup is not None
    openMarkers = openGroup.findall("svg:path", _SVG_NS) + openGroup.findall(".//svg:use", _SVG_NS)
    assert len(openMarkers) == int(not leftClosed) + int(not rightClosed)
    assert all("fill: none" in marker.attrib["style"] for marker in openMarkers)


def test_PiecewisePlotKeepsAnExactExteriorSampleBeyondTheLargestFloat():
    """Use a finite exact endpoint when stepping inward in binary64 would overflow."""

    maximum = sys.float_info.max
    right = Fraction(maximum) + 1
    knots = ((maximum / 2, 0.5), (maximum, 0.75))
    window = (knots[0][0], right)
    universe = ContinuousUniverse(*window, True, True)
    fuzzySet = ScalarFuzzySet(universe, PiecewiseLinearMembership(knots, boundary="zero"))
    series = _PreparePlotSeries(LinguisticTerm("Extreme jump", fuzzySet), window, 2)
    assert series.paths[0][0] == knots[0] and series.paths[0][-1] == knots[-1]
    assert series.paths[1] == ((maximum, 0), (right, 0))
    assert series.paths[1][-1][0] is right
    assert series.markers == (knots[-1],) and series.openMarkers == ((maximum, 0),)


def test_DiscreteTablePlotOnlySamplesVisibleDeclaredPoints(tmpPath):
    """Preserve zero grades and exact point coordinates as unconnected markers."""

    point = Fraction(1, 3)
    table = DiscreteMembershipTable(((-1, 0.25), (point, 0), (1, 0.75)))
    fuzzySet = ScalarFuzzySet(table.universe, table)
    series = _PreparePlotSeries(LinguisticTerm("Table", fuzzySet), (0, 1), 401)
    assert series.markers == table.points[1:] and not series.paths
    assert series.markers[0][0] is point

    pytest.importorskip("matplotlib")
    destination = ExportMembershipPlot(table, tmpPath / "table.svg", universe=table.universe, displayWindow=(0, 1))
    svg = destination.read_bytes()
    assert b'id="series-0-markers"' in svg and b'id="series-0-path-0"' not in svg


def test_ExportPlotGuardsExistingBytesAndReportsScalarFailure(tmpPath):
    """Reject collisions before evaluation and keep existing bytes on failure."""

    target = tmpPath / "existing.svg"
    target.write_bytes(b"previous bytes")
    points = []

    def Fail(point):
        """Record any evaluation and raise a caller error."""

        points.append(point)

        raise RuntimeError("missing observation")

    source = ScalarFuzzySet(DiscreteUniverse((0, 1)), Fail)
    with pytest.raises(FileExistsError):
        ExportMembershipPlot(source, target)

    assert not points
    with pytest.raises(PlotSamplingError, match=r"'Membership' at 0") as error:
        ExportMembershipPlot(source, target, overwrite=True)

    assert isinstance(error.value.__cause__, RuntimeError)
    assert target.read_bytes() == b"previous bytes"


def test_ExportUnboundedSourceRequiresExplicitWindow(tmpPath):
    """Require display limits rather than using an integration range."""

    source = ScalarFuzzySet(ContinuousUniverse(), Gaussian(0, 1))
    target = tmpPath / "unbounded.png"
    with pytest.raises(InvalidDomainError, match="explicit display window"):
        ExportMembershipPlot(source, target)

    assert not target.exists()


@pytest.mark.parametrize("termColors", ({"low": "#112233"}, {"Low": "#112233cc"}))
def test_RejectInvalidPublicTermColorsBeforeSampling(tmpPath, termColors):
    """Reject unknown names and translucent colors at the public renderer boundary."""

    output = tmpPath / "unused.svg"

    with (
        patch("fuzzyroutines.plotting._PreparePlotSeries") as sample,
        pytest.raises(InvalidParameterError, match="color"),
    ):
        ExportMembershipPlot(CreateUniversalFuzzyScale(), output, termColors=termColors)

    sample.assert_not_called()
    assert not output.exists()
