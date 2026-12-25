# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Executable contracts for bounded scalar inference response plots."""

import subprocess
import sys
import warnings
from math import nextafter
from xml.etree import ElementTree

import pytest

from fuzzyroutines import (
    CentroidPolicy, ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy, ScalarFuzzySet, SNormPolicy,
    TNormPolicy, Trapezoid, Triangle,
)
from fuzzyroutines import response_plots as responsePlots
from fuzzyroutines.exceptions import (
    InvalidDomainError, InvalidParameterError, InvalidParameterTypeError, UndefinedResultError,
)
from fuzzyroutines.inference import (
    AffineConsequent, FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, SugenoModel, SugenoRule, TermCondition,
)
from fuzzyroutines.response_plots import ExportResponsePlot


_UNIT = ContinuousUniverse(0, 1, True, True)
_POLICY = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))


def _Variable(name, membership):
    """Bind a scalar membership function to a unit-interval named input."""

    return FuzzyVariable(name, (LinguisticTerm("Active", ScalarFuzzySet(_UNIT, membership)),))


def _Sugeno():
    """Use an affine response with a predictable output-domain failure."""

    def Grade(coordinate):
        """Return a tiny positive grade at one coordinate to expose firing underflow."""

        return nextafter(0, 1) if coordinate == 0.25 else coordinate

    inputs = (_Variable("Signal", Grade), _Variable("Load", Grade), _Variable("Bias", Grade))
    consequent = AffineConsequent(0, (("Signal", 0.75), ("Load", 1), ("Bias", 0.25)))
    rule = SugenoRule("Respond", TermCondition("Signal", "Active"), consequent, weight=0.5)

    return SugenoModel(inputs, (rule,), _POLICY, _UNIT)


def _Mamdani():
    """Give a fully fired input the independently known trapezoid centroid."""

    def Grade(coordinate):
        """Use the input coordinate directly as the antecedent grade."""

        return coordinate

    inputs = (_Variable("Signal", Grade),)
    output = _Variable("Response", Trapezoid(0, 0.125, 0.5, 1))
    rule = MamdaniRule("Respond", TermCondition("Signal", "Active"), "Active")

    return MamdaniModel(inputs, output, (rule,), _POLICY, TNormPolicy("logic"), SNormPolicy("logic"))


def _ObserveSamples(monkeypatch):
    """Capture coordinates and results from real scalar evaluation."""

    observed = []
    evaluate = responsePlots._EvaluateSample

    def Observe(model, inputs, domain, policy, method):
        """Record the result while using the production calculation and rendering."""

        sample = evaluate(model, inputs, domain, policy, method)
        observed.append((inputs, sample))

        return sample

    monkeypatch.setattr(responsePlots, "_EvaluateSample", Observe)

    return observed


def test_ResponseModuleImportKeepsOptionalRenderingDependenciesUnloaded():
    """Import the public response API without activating any plotting backend."""

    code = """
import sys
from fuzzyroutines.response_plots import ExportResponsePlot
assert callable(ExportResponsePlot)
assert not {'matplotlib', 'numpy', 'PIL'} & sys.modules.keys()
"""
    process = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True, check=False)
    assert process.returncode == 0, process.stderr


def test_SugenoHeatmapUsesDeclaredAxisOrderFixedInputAndMaskedFailures(tmpPath, monkeypatch):
    """Check every row-major scalar call and visible mask labels in a real SVG."""

    pytest.importorskip("matplotlib")
    observed = _ObserveSamples(monkeypatch)
    destination = ExportResponsePlot(
        _Sugeno(), tmpPath / "surface.svg", axes={"Signal": (-0.25, 0.75, 5), "Load": (0, 0.5, 2)},
        fixedInputs={"Bias": 0.5}, inputUnits={"Signal": "mV", "Load": "N", "Bias": "V"},
        outputLabel="Demand", outputUnit="mA", maxEvaluations=10,
    )
    assert [tuple(inputs[name] for name in ("Signal", "Load", "Bias")) for inputs, _ in observed] == [
        (signal, load, 0.5) for load in (0, 0.5) for signal in (-0.25, 0, 0.25, 0.5, 0.75)
    ]
    assert [sample.status for _, sample in observed] == [
        "invalid", "undefined", "numerical", None, None,
        "invalid", "undefined", "numerical", None, "invalid",
    ]
    assert [sample.value for _, sample in observed if sample.status is None] == [0.5, 0.6875, 1]
    root = ElementTree.parse(destination).getroot()
    labels = set(root.itertext())
    assert {"Signal (mV)", "Load (N)", "Demand (mA)", "Fixed inputs: Bias (V) = 0.5"} <= labels
    assert {"Invalid input or output", "Undefined (no firing or zero area)", "Numerical failure"} <= labels
    ids = {element.get("id") for element in root.iter()}
    assert {"response-heatmap", "response-masks"} <= ids


@pytest.mark.parametrize(("extension", "magic", "options"), (
    ("png", b"\x89PNG\r\n\x1a\n", {"transparent": True}),
    ("jpeg", b"\xff\xd8", {"background": "#121829"}),
    ("svg", b"<?xml", {"svgTextAsPaths": True}),
))
def test_MamdaniCurveExportsKnownCentroidAndNoFire(tmpPath, monkeypatch, extension, magic, options):
    """Export all formats, mask the no-fire endpoint and use the centroid result."""

    pytest.importorskip("matplotlib")
    observed = _ObserveSamples(monkeypatch)
    destination = ExportResponsePlot(
        _Mamdani(), tmpPath / f"curve.{extension}", axes={"Signal": (0, 1, 3)},
        integrationDomain=IntegrationDomain(0, 1), **options,
    )
    assert destination == tmpPath / f"curve.{extension}"
    assert destination.read_bytes().startswith(magic)
    first, middle, last = (sample for _, sample in observed)
    assert first.value is None and first.status == "undefined"
    assert middle.status is None
    assert last.value == pytest.approx(37 / 88, rel=0, abs=1e-12)


def test_AllFailedResponseShowsMasksWithoutAColorScale(tmpPath):
    """A failed slice shows its status in place of synthetic zero responses."""

    pytest.importorskip("matplotlib")
    destination = ExportResponsePlot(
        _Sugeno(), tmpPath / "failed.svg", axes={"Signal": (-1, 0, 3), "Load": (0, 1, 2)},
        fixedInputs={"Bias": 0}, outputLabel="Unobserved output",
    )
    root = ElementTree.parse(destination).getroot()
    assert "No valid responses" in set(root.itertext())
    ids = {element.get("id") for element in root.iter()}
    assert "response-masks" in ids and "response-heatmap" not in ids
    assert "Unobserved output" not in set(root.itertext())


def test_MamdaniResponseDistinguishesNonFiniteCentroidMomentsFromNoFiring(tmpPath):
    """Keep the scalar exception contract and classify the overflow as numerical."""

    pytest.importorskip("matplotlib")

    def Grade(coordinate):
        """Fire fully at each positive sampled input."""

        return int(coordinate > 0)

    domain = IntegrationDomain(1e154, 3e154)
    universe = ContinuousUniverse(1e154, 3e154, True, True)
    term = LinguisticTerm("Active", ScalarFuzzySet(universe, Triangle(1e154, 2e154, 3e154)))
    output = FuzzyVariable("Response", (term,))
    rule = MamdaniRule("Respond", TermCondition("Signal", "Active"), "Active")
    model = MamdaniModel(
        (_Variable("Signal", Grade),), output, (rule,), _POLICY, TNormPolicy("logic"), SNormPolicy("logic"),
    )

    with pytest.raises(UndefinedResultError, match="centroid moments must be finite") as error:
        model.Evaluate({"Signal": 1}, domain)

    assert type(error.value) is UndefinedResultError, "Centroid overflow must preserve the scalar exception type."
    destination = ExportResponsePlot(
        model, tmpPath / "overflow.svg", axes={"Signal": (0, 1, 3)}, integrationDomain=domain,
    )
    root = ElementTree.parse(destination).getroot()
    text = " ".join(root.itertext())
    assert "Undefined (no firing or zero area): 1" in text and "Numerical failure: 2" in text, (
        "Only the zero-strength sample is undefined. Non-finite centroid moments are numerical failures."
    )
    ids = {element.get("id") for element in root.iter()}
    assert {"response-undefined", "response-numerical"} <= ids


@pytest.mark.parametrize("twoAxes", (False, True))
def test_ExtremeFiniteResponseValuesRenderWithoutOverflow(tmpPath, twoAxes):
    """Keep both endpoints of a wide finite output range visible in real units."""

    pytest.importorskip("matplotlib")
    universe = ContinuousUniverse(-1, 1, True, True)

    def Grade(coordinate):
        """Fire the affine rule on the entire input universe."""

        return 1

    signal = FuzzyVariable("Signal", (LinguisticTerm("Active", ScalarFuzzySet(universe, Grade)),))
    consequent = AffineConsequent(0, (("Signal", sys.float_info.max),))
    rule = SugenoRule("Respond", TermCondition("Signal", "Active"), consequent)
    model = SugenoModel((signal, _Variable("Load", Grade)), (rule,), _POLICY, ContinuousUniverse())
    axes = {"Signal": (-1, 1, 3), "Load": (0, 1, 2)} if twoAxes else {"Signal": (-1, 1, 3)}
    fixed = None if twoAxes else {"Load": 0}

    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        destination = ExportResponsePlot(model, tmpPath / "wide.svg", axes=axes, fixedInputs=fixed, outputUnit="V")

    labels = set(ElementTree.parse(destination).getroot().itertext())
    assert {"Response (V)", "-1.79769e+308", "1.79769e+308"} <= labels


def test_ResponseLimitsAndCollisionPrecedeGridAndModelSampling(tmpPath, monkeypatch):
    """Reject oversized, malformed and occupied requests before allocating a grid."""

    def Fail(*args, **kwargs):
        """Expose any attempt to allocate an invalid grid."""

        raise AssertionError("invalid request reached grid allocation")

    monkeypatch.setattr(responsePlots, "_ClosedPlotGrid", Fail)
    model = _Sugeno()
    existing = tmpPath / "existing.svg"
    existing.write_bytes(b"sentinel")
    axes = {"Signal": (0, 1, 101), "Load": (0, 1, 100)}
    fixed = {"Load": 0, "Bias": 0}

    with pytest.raises(InvalidParameterError, match="exceeds maxEvaluations"):
        ExportResponsePlot(model, existing, axes=axes, fixedInputs={"Bias": 0})

    with pytest.raises(InvalidParameterError, match="exactly once"):
        ExportResponsePlot(model, existing, axes={"Signal": (0, 1, 3)}, fixedInputs={"Bias": 0})

    with pytest.raises(InvalidParameterTypeError, match="integer"):
        ExportResponsePlot(model, existing, axes={"Signal": (0, 1, True)}, fixedInputs=fixed)

    with pytest.raises(InvalidDomainError, match="increasing"):
        ExportResponsePlot(model, existing, axes={"Signal": (1, 0, 3)}, fixedInputs=fixed)

    with pytest.raises(InvalidParameterError, match="requires an explicit opaque"):
        ExportResponsePlot(model, tmpPath / "unconfigured.jpg", axes={"Signal": (0, 1, 3)}, fixedInputs=fixed)

    with pytest.raises(FileExistsError):
        ExportResponsePlot(model, existing, axes={"Signal": (0, 1, 3)}, fixedInputs=fixed)

    assert existing.read_bytes() == b"sentinel"


def test_MamdaniResponseRequiresAnExplicitValidCentroidWindow(tmpPath):
    """Reject structural centroid errors before collecting response samples."""

    model = _Mamdani()
    target = tmpPath / "response.svg"

    with pytest.raises(InvalidParameterTypeError, match="IntegrationDomain"):
        ExportResponsePlot(model, target, axes={"Signal": (0, 1, 3)})

    with pytest.raises(InvalidDomainError):
        ExportResponsePlot(model, target, axes={"Signal": (0, 1, 3)}, integrationDomain=IntegrationDomain(-1, 1))

    with pytest.raises(InvalidParameterError, match="mutually exclusive"):
        ExportResponsePlot(
            model, target, axes={"Signal": (0, 1, 3)}, integrationDomain=IntegrationDomain(0, 1),
            centroidPolicy=CentroidPolicy(), defuzzificationMethod="mom",
        )

    with pytest.raises(InvalidParameterError, match="Mamdani"):
        ExportResponsePlot(_Sugeno(), target, axes={"Signal": (0, 1, 3)}, defuzzificationMethod="lom")

    assert not target.exists()


def test_NearAdjacentBoundsKeepExactEndpointsInsideTheFigure(tmpPath):
    """Anchor endpoint strings toward the plot even when short labels would collide."""

    pytest.importorskip("matplotlib")
    left, right = 0.5, nextafter(0.5, 1.0)
    destination = ExportResponsePlot(
        _Mamdani(), tmpPath / "narrow.svg", axes={"Signal": (left, right, 2)},
        integrationDomain=IntegrationDomain(0, 1),
    )
    svg = ElementTree.parse(destination).getroot()
    width = float(svg.attrib["viewBox"].split()[2])
    labels = {element.text: element for element in svg.iter("{http://www.w3.org/2000/svg}text")}
    first, last = (labels[str(value)] for value in (left, right))
    assert "text-anchor: start" in first.attrib["style"] and "text-anchor: end" in last.attrib["style"]
    assert 0 <= float(first.attrib["x"]) < float(last.attrib["x"]) <= width


@pytest.mark.parametrize("heatmap", (False, True))
def test_AdjacentFloatGridKeepsActualSampleSpacing(tmpPath, heatmap):
    """The representable number 1 lies a third of the way between its two neighbors."""

    pytest.importorskip("matplotlib")
    left, right = nextafter(1.0, 0.0), nextafter(1.0, 2.0)
    grid = (left, 1.0, right)
    positions = responsePlots._GridPositions(grid)
    assert positions == (0.0, 2 / 3, 2.0)
    assert responsePlots._CellEdges(positions) == (0.0, 1 / 3, 4 / 3, 2.0)
    axes = {"Signal": (left, right, 3)}
    fixed = {"Bias": 0.0}

    if heatmap:
        axes["Load"] = (0.0, 0.25, 2)

    else:
        fixed["Load"] = 0.0

    destination = ExportResponsePlot(_Sugeno(), tmpPath / "uneven.svg", axes=axes, fixedInputs=fixed)
    root = ElementTree.parse(destination).getroot()
    layer = "response-heatmap" if heatmap else "response-curve"
    assert root.find(f".//*[@id='{layer}']") is not None


def test_IrregularHeatmapWithAllCellsValid(tmpPath):
    """An entirely transparent mask must still have floating point color channels."""

    pytest.importorskip("matplotlib")
    left, right = nextafter(0.5, 0.0), nextafter(0.5, 1.0)
    destination = ExportResponsePlot(
        _Sugeno(), tmpPath / "all-valid.svg",
        axes={"Signal": (left, right, 3), "Load": (0, 0.25, 2)}, fixedInputs={"Bias": 0.0},
    )
    root = ElementTree.parse(destination).getroot()
    assert root.find(".//*[@id='response-heatmap']") is not None
    assert "Invalid input or output" not in set(root.itertext())
