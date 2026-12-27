# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise the synthetic scale comparison and its generated data and figures."""

import json
import subprocess
import sys
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from xml.etree import ElementTree

import pytest

from examples import scale_fitting_comparison as comparison
from fuzzyroutines.project_configuration import LoadProject

ROOT = Path(__file__).resolve().parents[1]
COMMAND = (sys.executable, "-m", "examples.scale_fitting_comparison")


def test_OnlyTrainingReadingsCanChangeTheFittedPartition(monkeypatch) -> None:
    """Change held-out values while requiring the same independently derived fitted geometry."""

    expected = ((18.75, 1.0), (23.0, 0.0))
    before = comparison.BuildScales()["fitted"]
    monkeypatch.setattr(comparison, "HELD_OUT", {"other": 99})
    after = comparison.BuildScales()["fitted"]
    assert comparison.Memberships(before)["low"].knots == expected, "The low peak and next peak must match the training quartiles."
    assert comparison.Memberships(before) == comparison.Memberships(after), "Held-out readings must never change fitted knots."


def test_ComparisonWritesRepeatableHeldOutEvidenceToStdout(tmpPath) -> None:
    """Check independent fit, coverage, label and perturbation witnesses in the JSON report."""

    stdoutPath = tmpPath / "stdout.json"

    with stdoutPath.open("wb") as stream:
        subprocess.run(COMMAND, cwd=ROOT, stdout=stream, check=True, timeout=30)

    report = json.loads(stdoutPath.read_bytes())
    split = report["readings"]
    assert set(split["training"]).isdisjoint(split["heldOut"]), "Training and held-out readings have independent source IDs."
    assert all(split["shifted"][name] - load == 30 for name, load in split["heldOut"].items()), "Every shifted row pairs with its source ID."
    assert report["settings"]["minimumConfidence"] == 0.45, "All three scales share the declared threshold."
    fitted, expert, uniform = (report["scales"][name] for name in ("fitted", "expert", "uniform"))
    assert fitted["heldOut"]["outcomes"] == {"low": 1, "normal": 2, "high": 5, "abstained": 0, "outside": 0}, (
        "The held-out fitted counts must reflect the two training-derived crossover points."
    )
    assert fitted["shifted"]["outcomes"] == {"low": 0, "normal": 0, "high": 7, "abstained": 0, "outside": 1}, (
        "The high shoulder must saturate for all seven shifted values inside the universe."
    )
    assert expert["heldOut"]["rows"][4]["grades"][0] == 0.3, "The low grade at 39 is 6/20 on the expert ramp."
    assert expert["heldOut"]["rows"][4]["outcome"] == "abstained", "A weak in-range maximum triggers abstention."
    assert uniform["heldOut"]["rows"][2]["outcome"] == "low", "The first term wins an exact tie at load 25."
    assert uniform["heldOut"]["rows"][2]["perturbedOutcome"] == "normal", "A two-point increase crosses the uniform decision midpoint."
    assert [scale["heldOut"]["perturbationChanges"] for scale in (fitted, expert, uniform)] == [1, 0, 2], (
        "The report must capture paired local outcome changes by scale."
    )

    for scale in (fitted, expert, uniform):
        shifted = scale["shifted"]
        assert shifted["perturbationComparisons"] == 7, "The outside reading must not enter the stability denominator."
        assert shifted["rows"][-1]["outcome"] == "outside" and shifted["rows"][-1]["grades"] is None, (
            "The shifted sensor value at 104 is outside domain and has no grades."
        )


def test_ComparisonStillSupportsTextOnlyStreams(monkeypatch) -> None:
    """Keep the example callable when stdout is a text-only capture stream."""

    stream = StringIO()
    monkeypatch.setattr(sys, "stdout", stream)
    assert comparison.Main([]) == 0
    expected = comparison.CompareScales(comparison.BuildScales())
    assert stream.getvalue() == json.dumps(expected, indent=2, allow_nan=False) + "\n"


def test_ComparisonWritesLfJsonWhenStdoutTranslatesNewlines(monkeypatch) -> None:
    """Preserve the report bytes even with a CRLF-translating stdout text layer."""

    buffer = BytesIO()

    with TextIOWrapper(buffer, encoding="utf-8", newline="\r\n") as stdout, monkeypatch.context() as streamPatch:
        streamPatch.setattr(sys, "stdout", stdout)
        assert comparison.Main([]) == 0
        stdout.flush()
        encoded = buffer.getvalue()

    assert encoded.endswith(b"\n") and b"\r" not in encoded, "The report must use LF on every platform."
    assert json.loads(encoded)["settings"]["minimumConfidence"] == 0.45, "Stdout must contain the complete report."


def test_ComparisonArtifactsRoundTripAndReplotWithCalculator(tmpPath) -> None:
    """Write SVG and project artifacts to an isolated path and use the public plot command."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    destination = tmpPath / "load comparison"
    result = subprocess.run((*COMMAND, "--artifacts", str(destination)), cwd=ROOT, capture_output=True, check=True, timeout=30)
    files = {path.name for path in destination.iterdir()}
    assert files == {"comparison.json", "load-scales.json", "memberships.svg", "distribution-shift.svg"}, (
        "The artifact bundle must include the settings report, portable scales and both figures."
    )
    assert (destination / "comparison.json").read_bytes() == result.stdout, "Saved settings and stdout must describe the same run."
    projectPath = destination / "load-scales.json"
    project = LoadProject(projectPath.read_bytes())
    fitted = project.SelectModel("fitted").scales["load"]
    classification = fitted.scale.Fuzzify(77, fitted.fuzzification)
    assert classification.selectedTerms[0].name == "high" and classification.confidence == 1, (
        "The serialized fit must preserve the frozen high shoulder at shifted load 77."
    )

    xmlNamespace = {"svg": "http://www.w3.org/2000/svg"}
    witnesses = {"memberships.svg": {"Fitted", "Expert", "Uniform"}, "distribution-shift.svg": {"+30 pp", "outside", "abstained"}}

    for filename, requiredLabels in witnesses.items():
        figure = ElementTree.parse(destination / filename)
        labels = {node.text for node in figure.findall(".//svg:text", xmlNamespace)}
        assert requiredLabels <= labels, f"{filename} must expose its interpretive labels as SVG text."

    plot = destination / "fitted.svg"
    subprocess.run(
        (sys.executable, "-m", "fuzzyroutines", "plot", "--project", str(projectPath), "--plot", "fitted", "--output", str(plot)),
        cwd=ROOT, capture_output=True, check=True, timeout=30,
    )
    assert ElementTree.parse(plot).getroot().tag == "{http://www.w3.org/2000/svg}svg", "The calculator must plot the portable fitted scale."

    collision = subprocess.run((*COMMAND, "--artifacts", str(destination)), cwd=ROOT, capture_output=True, check=False, timeout=30)
    assert collision.returncode == 2, "An existing output directory must fail without overwriting artifacts."
    assert (destination / "comparison.json").read_bytes() == result.stdout, "An existing report must survive a rejected run."
