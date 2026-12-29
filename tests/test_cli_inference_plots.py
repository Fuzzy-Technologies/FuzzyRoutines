# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check the calculator's inference plots with wire IDs and structured failures."""

import json
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

import pytest

from fuzzyroutines._cli import Main
from fuzzyroutines import response_plots as responsePlots, rule_plots as rulePlots

_PROJECT = Path(__file__).resolve().parents[1] / "docs" / "schemas" / "config-v1" / "fixtures" / "valid-project.json"
_DEFUZZIFICATION_PROJECT = Path(__file__).resolve().parents[1] / "examples" / "defuzzification_project.json"
_SVG_NS = {"svg": "http://www.w3.org/2000/svg"}


@pytest.mark.parametrize("suffix", ("svg", "png", "jpeg"))
@pytest.mark.parametrize("view", ("rules", "response"))
def test_ProjectTraceAndResponsePlots(tmpPath, capsys, suffix, view):
    """Use a stored scenario or ordered axis and compare the trace with a numeric control."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    image = pytest.importorskip("PIL.Image")
    dest = tmpPath / f"Решение α.{suffix}"
    selectors = ("--rules", "--evaluation", "quarter") if view == "rules" else (
        "--response", "--model", "centroid", "--axis", "risk=-0.25:1:6",
    )
    background = ("--background", "#151722") if suffix == "jpeg" else ()
    args = ("plot", "--project", str(_PROJECT), *selectors, "--output", str(dest), *background)
    assert Main(args) == 0
    stdout, stderr = capsys.readouterr()
    assert not stderr and json.loads(stdout) == {
        "command": "plot", "resultVersion": 1, "result": {"output": str(dest), "format": suffix},
    }

    if suffix == "svg":
        svg = ElementTree.parse(dest).getroot()
        text = " ".join(element.text for element in svg.findall(".//svg:text", _SVG_NS) if element.text)
        ids = {element.get("id") for element in svg.iter()}

        if view == "rules":
            assert all(value in text for value in (
                "Inputs: Risk=0.25", "base (Base)", "increase (Increase)", "Weighted average: 0.296875",
                "0.875", "0.125", "0.25", "0.625", "0.21875", "0.078125",
            ))
            assert {f"rule-{index}-{field}" for index in (0, 1) for field in (
                "firing", "normalized", "consequent", "contribution",
            )} <= ids

        else:
            assert "Risk" in text and "Grid: 6 (6 samples)" in text and "Fixed inputs: none" in text
            assert "Invalid input or output: 1" in text and "Undefined (no firing or zero area): 1" in text
            assert {"response-curve", "response-invalid", "response-undefined"} <= ids

    else:
        with image.open(dest) as bitmap:
            assert bitmap.format == suffix.upper() and min(bitmap.size) > 300

            if suffix == "jpeg":
                assert bitmap.mode == "RGB" and bitmap.getpixel((0, 0)) == pytest.approx((21, 23, 34), abs=3)

            bitmap.verify()

    original = dest.read_bytes()
    assert Main(args) == 5
    stdout, stderr = capsys.readouterr()
    assert not stdout and json.loads(stderr)["error"]["category"] == "io"
    assert dest.read_bytes() == original


@pytest.mark.parametrize(
    ("selectors", "diagnostic"),
    (
        (("--rules", "--response"), "not allowed"),
        (("--response",), "--response requires"),
        (("--rules", "--axis", "risk=0:1:5"), "--response requires"),
        (("--scale", "risk", "--evaluation", "quarter"), "--evaluation requires"),
        (("--plot", "risk", "--input", "risk=0.25"), "Plot inputs require"),
        (("--scale", "risk", "--mobile"), "--mobile requires"),
        (("--rules", "--input", "risk=0.25", "--input", "risk=0.5"), "unique ID=NUMBER"),
        (("--response", "--axis", "risk=1:0:5"), "increasing bounds"),
        (("--response", "--axis", "risk=0:1:1"), "at least two"),
        (("--response", "--axis", "risk=0:1:2.5"), "integer count"),
        (("--response", "--axis", "risk=0:1:3", "--axis", "risk=0:1:4"), "unique --axis"),
        (("--response", "--axis", "risk=0:1:3", "--axis", "load=0:1:4", "--axis", "rate=0:1:2"), "one or two"),
        (("--response", "--axis", "risk=0:1:10001"), "10000 evaluations"),
        (("--response", "--axis", "risk=0:1:101", "--axis", "load=0:1:100"), "10000 evaluations"),
    ),
)
def test_RejectInferencePlotSyntaxBeforeOpeningTheProject(tmpPath, capsys, selectors, diagnostic):
    """Reject conflicting views, broken axes and excessive grid sizes before file I/O."""

    target = tmpPath / "rejected.svg"
    assert Main(("plot", "--project", str(tmpPath / "absent.json"), *selectors, "--output", str(target))) == 2
    stdout, stderr = capsys.readouterr()
    error = json.loads(stderr)["error"]
    assert not stdout and error["category"] == "usage" and diagnostic in error["message"]
    assert not target.exists()


def test_ResponseBudgetAcceptsExactlyTenThousandEvaluations(tmpPath, capsys):
    """Accept the boundary budget before reporting an independently missing project."""

    assert Main((
        "plot", "--project", str(tmpPath / "absent.json"), "--response", "--axis", "risk=0:1:100",
        "--axis", "load=0:1:100", "--output", str(tmpPath / "bounded.svg"),
    )) == 5
    stdout, stderr = capsys.readouterr()
    assert not stdout and json.loads(stderr)["error"]["category"] == "io"


@pytest.mark.parametrize(
    ("selectors", "diagnostic"),
    (
        (("--rules", "--evaluation", "Quarter"), "evaluation ID"),
        (("--rules", "--model", "centroid", "--evaluation", "quarter"), "scenario for the selected model"),
        (("--rules",), "each model input exactly once"),
        (("--rules", "--input", "Risk=0.25"), "each model input exactly once"),
        (("--response", "--axis", "risk=0:1:3", "--input", "risk=0.25"), "each model input exactly once"),
        (("--response", "--axis", "unknown=0:1:3"), "each model input exactly once"),
    ),
)
def test_RejectInferencePlotBindingsByExactWireIds(tmpPath, capsys, selectors, diagnostic):
    """Keep schema-valid project bindings distinct from command syntax and rendering."""

    pytest.importorskip("jsonschema")
    target = tmpPath / "unbound.svg"
    assert Main(("plot", "--project", str(_PROJECT), *selectors, "--output", str(target))) == 2
    stdout, stderr = capsys.readouterr()
    error = json.loads(stderr)["error"]
    assert not stdout and error["category"] == "usage" and diagnostic in error["message"]
    assert not target.exists()


def test_MamdaniResponseRejectsAModelWithoutItsCentroidWindow(tmpPath, capsys):
    """Require explicit project centroid settings before sampling a Mamdani response."""

    pytest.importorskip("jsonschema")
    document = json.loads(_PROJECT.read_bytes())
    del document["models"]["centroid"]["inference"]["centroid"]
    project = tmpPath / "missing-window.json"
    project.write_text(json.dumps(document), encoding="utf-8")
    target = tmpPath / "unbound.svg"
    assert Main((
        "plot", "--project", str(project), "--model", "centroid", "--response", "--axis", "risk=0:1:3",
        "--output", str(target),
    )) == 2
    stdout, stderr = capsys.readouterr()
    error = json.loads(stderr)["error"]
    assert not stdout and error["category"] == "usage" and "configured centroid domain" in error["message"]
    assert not target.exists()


@pytest.mark.parametrize(("method", "label"), (
    ("bisector", "Bisector: 0.40625"),
    ("som", "SOM: 0.125"),
    ("mom", "MOM: 0.3125"),
    ("lom", "LOM: 0.5"),
))
def test_RulePlotShowsConfiguredDefuzzifier(tmpPath, capsys, method, label):
    """Use each fully fired trapezoid's exact geometric result in the rule diagram."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    target = tmpPath / "rule.svg"
    assert Main((
        "plot", "--project", str(_DEFUZZIFICATION_PROJECT), "--model", method,
        "--rules", "--input", "load=0.5", "--output", str(target),
    )) == 0
    stdout, stderr = capsys.readouterr()
    assert not stderr and json.loads(stdout)["result"]["output"] == str(target)
    svg = ElementTree.parse(target).getroot()
    assert label in " ".join(svg.itertext())
    assert svg.find(f".//*[@id='{method}']") is not None


@pytest.mark.parametrize(("method", "halfFire", "fullFire"), (
    ("bisector", 29 / 64, 13 / 32),
    ("som", 1 / 16, 1 / 8),
    ("mom", 13 / 32, 5 / 16),
    ("lom", 3 / 4, 1 / 2),
))
def test_ResponseUsesConfiguredDefuzzifierAtEveryGridPoint(tmpPath, capsys, monkeypatch, method, halfFire, fullFire):
    """Compare to the exact trapezoid, whose half-fired plateau is $[1/16, 3/4]$."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    draw = responsePlots._DrawResponse
    observed = []

    def Observe(figure, axes, grids, samples, *arguments, **options):
        """Capture the numeric artist data while still writing the real figure."""

        observed.append((grids, tuple((sample.value, sample.status) for sample in samples)))
        draw(figure, axes, grids, samples, *arguments, **options)

    monkeypatch.setattr(responsePlots, "_DrawResponse", Observe)
    target = tmpPath / "response.svg"
    assert Main((
        "plot", "--project", str(_DEFUZZIFICATION_PROJECT), "--model", method,
        "--response", "--axis", "load=0:1:5", "--output", str(target),
    )) == 0
    stdout, stderr = capsys.readouterr()
    assert not stderr and json.loads(stdout)["result"]["output"] == str(target)
    assert observed == [(((0, 0.25, 0.5, 0.75, 1),), (
        (None, "undefined"), (halfFire, None), (fullFire, None), (halfFire, None), (None, "undefined"),
    ))]
    svg = ElementTree.parse(target).getroot()
    assert f"Method: {method}" in " ".join(svg.itertext())


def test_RulePlotUsesConfiguredWindowForAnUnboundedOutput(tmpPath, capsys):
    """Use a finite configured bisector window even when the output universe is unbounded."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    yaml = pytest.importorskip("yaml")
    document = json.loads(_DEFUZZIFICATION_PROJECT.read_bytes())
    model = document["models"]["bisector"]
    model["universes"]["unbounded"] = {
        "kind": "continuous", "left": None, "right": None, "leftClosed": False, "rightClosed": False,
    }
    model["scales"]["response"]["universe"] = "unbounded"
    model["inference"]["defuzzification"]["domain"] = {"left": 0.125, "right": 0.375}
    project = tmpPath / "unbounded.yaml"
    project.write_text(yaml.safe_dump(document), encoding="utf-8")
    target = tmpPath / "unbounded.svg"
    assert Main((
        "plot", "--project", str(project), "--model", "bisector",
        "--rules", "--input", "load=0.5", "--output", str(target),
    )) == 0
    stdout, stderr = capsys.readouterr()
    assert not stderr and json.loads(stdout)["result"]["output"] == str(target)
    svg = ElementTree.parse(target).getroot()
    assert "Bisector: 0.25" in " ".join(svg.itertext())
    assert svg.find(".//*[@id='bisector']") is not None


def test_TraceOverrideAndNoFireDiagnosticUseActualModelOutcome(tmpPath, capsys):
    """Apply an explicit scenario override and publish a true zero-firing diagnostic."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    base = ("plot", "--project", str(_PROJECT), "--rules")
    overridden = tmpPath / "override.svg"
    noFire = tmpPath / "no-fire.svg"
    assert Main((*base, "--evaluation", "quarter", "--input", "risk=0.5", "--output", str(overridden))) == 0
    assert Main((*base, "--model", "centroid", "--input", "risk=1", "--output", str(noFire))) == 0
    stdout, stderr = capsys.readouterr()
    assert not stderr and len(stdout.splitlines()) == 2
    text = " ".join(ElementTree.parse(overridden).getroot().itertext())
    assert "Inputs: Risk=0.5" in text and "Weighted average: 0.5" in text
    diagnosis = " ".join(ElementTree.parse(noFire).getroot().itertext())
    assert "Evaluation failed" in diagnosis and "UndefinedResultError" in diagnosis
    assert "respond (Respond)" in diagnosis and "Firing strength = 0" in diagnosis
    assert "Centroid:" not in diagnosis


def test_NumericalTraceFailureAndSampleMaskRemainDistinctFromNoFire(tmpPath, capsys):
    """Show an overflowing affine consequent as numerical failure in both plot modes."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    document = json.loads(_PROJECT.read_bytes())
    affine = document["models"]["weighted"]["inference"]["rules"][1]["consequent"]
    affine["intercept"] = affine["coefficients"][0]["value"] = 1e308
    project = tmpPath / "overflow.json"
    project.write_text(json.dumps(document), encoding="utf-8")
    trace = tmpPath / "overflow-trace.svg"
    response = tmpPath / "overflow-response.svg"
    base = ("plot", "--project", str(project))
    assert Main((*base, "--rules", "--input", "risk=1", "--output", str(trace))) == 0
    assert Main((*base, "--response", "--axis", "risk=0:1:2", "--output", str(response))) == 0
    stdout, stderr = capsys.readouterr()
    assert not stderr and len(stdout.splitlines()) == 2
    diagnostic = " ".join(ElementTree.parse(trace).getroot().itertext())
    assert "NumericalError" in diagnostic and "Firing evidence unavailable" in diagnostic
    assert "Firing strength = 0" not in diagnostic
    mask = " ".join(ElementTree.parse(response).getroot().itertext())
    assert "Numerical failure: 1" in mask and "Invalid input or output: 1" in mask and "No valid responses" in mask


@pytest.mark.parametrize(("activation", "label", "quarterGrade"), (
    ("logic", "Minimum clipping", 0.25),
    ("algebraic", "Product scaling", 0.21875),
))
def test_MamdaniRulePlotDrawsTheRecordedActivationAndAggregate(tmpPath, capsys, monkeypatch, activation, label, quarterGrade):
    """Compare each displayed curve with the independent clipped or scaled triangle."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    document = json.loads(_PROJECT.read_bytes())
    document["models"]["centroid"]["inference"]["activation"] = activation
    project = tmpPath / "activation.json"
    project.write_text(json.dumps(document), encoding="utf-8")
    actual = rulePlots.RenderMamdani
    seen = []

    def CaptureRender(panels, aggregate, result, *arguments):
        """Record the sampled artist coordinates without bypassing SVG encoding."""

        seen.append((panels, aggregate, result))

        return actual(panels, aggregate, result, *arguments)

    monkeypatch.setattr(rulePlots, "RenderMamdani", CaptureRender)
    target = tmpPath / "activation.svg"
    assert Main((
        "plot", "--project", str(project), "--model", "centroid", "--rules",
        "--input", "risk=0.25", "--output", str(target),
    )) == 0
    assert not capsys.readouterr().err
    (panels, aggregate, result), = seen
    panel, = panels
    assert panel.ruleId == "respond" and panel.trace.firingStrength == 0.875
    assert result.value == pytest.approx(0.5, rel=0, abs=1e-15)
    assert dict(panel.original.paths[0])[0.5] == 1
    assert dict(panel.activated.paths[0])[0.5] == 0.875
    assert dict(panel.activated.paths[0])[0.125] == quarterGrade
    assert dict(aggregate.paths[0])[0.125] == quarterGrade
    svg = ElementTree.parse(target).getroot()
    assert label in " ".join(svg.itertext())
    assert {"rule-0-consequent-path-0", "rule-0-activated-path-0", "aggregate-path-0", "centroid"} <= {
        element.get("id") for element in svg.iter()
    }


@pytest.mark.parametrize("mobile", (False, True))
def test_ResponseHeatmapKeepsAxisOrderFixedInputsUnitsAndFailedCells(tmpPath, capsys, monkeypatch, mobile):
    """Verify the rendered grid against a two-axis variant of the project fixture."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    image = pytest.importorskip("PIL.Image")
    document = json.loads(_PROJECT.read_bytes())
    weighted = document["models"]["weighted"]["inference"]
    weighted["inputs"].extend((
        {"id": "load", "name": "Load", "scale": "risk"},
        {"id": "offset", "name": "Offset", "scale": "risk"},
    ))
    weighted["rules"][1]["consequent"]["coefficients"].extend((
        {"input": "load", "value": 0.125}, {"input": "offset", "value": -0.125},
    ))
    document["evaluations"]["quarter"]["inputs"].update(load=0.5, offset=0.5)
    project = tmpPath / "surface.json"
    project.write_text(json.dumps(document), encoding="utf-8")
    original = responsePlots._DrawResponse
    drawn = []

    def CaptureDraw(figure, axes, grids, samples, label, title, notes, height, mobile):
        """Record the real artist input before continuing to encode the SVG."""

        drawn.append((tuple(axis.name for axis in axes), grids, tuple((sample.value, sample.status) for sample in samples)))
        original(figure, axes, grids, samples, label, title, notes, height, mobile)

    monkeypatch.setattr(responsePlots, "_DrawResponse", CaptureDraw)
    target = tmpPath / "response.svg"
    layout = ("--mobile",) if mobile else ()
    assert Main((
        "plot", "--project", str(project), "--response", "--axis", "risk=0:1:3",
        "--axis", "load=0:1:3", "--input", "offset=0.5", "--output", str(target), *layout,
    )) == 0
    stdout, stderr = capsys.readouterr()
    assert not stderr and json.loads(stdout)["result"]["output"] == str(target)
    assert drawn == [(("Risk", "Load"), ((0, 0.5, 1), (0, 0.5, 1)), (
        (0.25, None), (0.46875, None), (0.9375, None),
        (0.25, None), (0.5, None), (1, None),
        (0.25, None), (0.53125, None), (None, "invalid"),
    ))]
    svg = ElementTree.parse(target).getroot()
    assert float(svg.attrib["viewBox"].split()[2]) == (360 if mobile else 777.6)
    text = " ".join(element.text for element in svg.findall(".//svg:text", _SVG_NS) if element.text)
    assert all(label in text for label in (
        "Grid: 3 × 3 (9 samples)", "Risk (normalized ratio)", "Load (normalized ratio)",
        "Response (normalized ratio)", "Fixed inputs: Offset (normalized ratio) = 0.5", "Invalid input or output: 1",
    ))
    images = svg.findall(".//svg:image", _SVG_NS)
    assert images, "The response heatmap must contain a raster cell layer."
    maskColor = (229, 160, 84)
    rendered = []

    for embedded in images:
        uri = embedded.attrib["{http://www.w3.org/1999/xlink}href"]

        with image.open(BytesIO(b64decode(uri.split(",", 1)[1]))) as cells:
            rgb = cells.convert("RGB")
            width, height = rgb.size
            first = rgb.getpixel((7 * width // 8, height // 8))
            last = rgb.getpixel((7 * width // 8, 7 * height // 8))
            topRight, bottomRight = (last, first) if embedded.get("transform", "").startswith("scale(1 -1)") else (first, last)
            rendered.append((topRight, bottomRight))

    assert any(top == maskColor and bottom != maskColor for top, bottom in rendered), rendered


@pytest.mark.parametrize(
    ("selectors", "readableLabel"),
    (
        (("--rules", "--evaluation", "quarter"), "0.21875"),
        (("--rules", "--model", "centroid", "--input", "risk=0.25"), "Antecedent 0.875"),
        (("--rules", "--model", "centroid", "--input", "risk=1"), "Firing strength = 0"),
        (("--response", "--model", "centroid", "--axis", "risk=-0.25:1:6"), "Invalid input or output"),
    ),
)
def test_MobileInferencePlotUsesAThreeHundredSixtyPointCanvas(tmpPath, capsys, selectors, readableLabel):
    """Publish a narrow SVG with evidence labels sized for its native width."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    target = tmpPath / "mobile.svg"
    assert Main(("plot", "--project", str(_PROJECT), *selectors, "--mobile", "--output", str(target))) == 0
    assert not capsys.readouterr().err
    svg = ElementTree.parse(target).getroot()
    assert float(svg.attrib["viewBox"].split()[2]) == 360
    labels = [entry for entry in svg.findall(".//svg:text", _SVG_NS) if readableLabel in (entry.text or "")]
    assert any("11px" in label.get("style", "") for label in labels)


def test_MobileAdjacentInputBoundsUseInwardFacingTicks(tmpPath, capsys):
    """Keep the exact upper bound visible on the right edge of a 360-point SVG."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    target = tmpPath / "bounds.svg"
    upper = "0.5000000000000001"
    assert Main((
        "plot", "--project", str(_PROJECT), "--model", "weighted", "--response",
        "--axis", f"risk=0.5:{upper}:2", "--mobile", "--output", str(target),
    )) == 0
    assert not capsys.readouterr().err
    svg = ElementTree.parse(target).getroot()
    endpoint = next(element for element in svg.findall(".//svg:text", _SVG_NS) if element.text == upper)
    assert "text-anchor: end" in endpoint.attrib["style"]
    assert len(upper) * 8 < float(endpoint.attrib["x"]) < 360
