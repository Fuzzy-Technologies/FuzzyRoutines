# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise the installed diagnostic command boundary and its explanatory plots."""

import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree

import pytest

from fuzzyroutines._cli import Main

_ROOT = Path(__file__).resolve().parents[1]
_PROJECT = _ROOT / "examples" / "rule_audit_project.json"
_CONFIG_PROJECT = _ROOT / "docs" / "schemas" / "config-v1" / "fixtures" / "valid-project.json"
_GRID = ("--axis", "x=0:1:9", "--axis", "y=0:1:9", "--direction", "x=nonincreasing", "--direction", "y=nonincreasing")


@pytest.mark.parametrize(("model", "count"), (("minimum", 6), ("product", 0)))
def test_ReferenceProjectViaShellJsonAndText(tmpPath, model, count):
    """Redirect JSON as callers do and check the same directional finding in text."""

    pytest.importorskip("jsonschema")
    args = (sys.executable, "-m", "fuzzyroutines", "diagnose", "--project", str(_PROJECT), "--model", model, *_GRID)
    path = tmpPath / "audit.json"

    with path.open("wb") as destination:
        run = subprocess.run(args, cwd=_ROOT, stdout=destination, stderr=subprocess.PIPE, check=False)

    assert run.returncode == 0 and not run.stderr, "Findings in a completed audit must remain data"
    report = json.loads(path.read_bytes())
    assert report.keys() == {"resultVersion", "command", "result"}, "Use the standard versioned calculator envelope"
    assert report["command"] == "diagnose" and report["resultVersion"] == 1, "Identify the report schema"
    assert report["result"]["structural"] == [], "The reference models contain no structural findings"
    sampled = report["result"]["sampled"]
    assert sampled["inputOrder"] == ["x", "y"], "Use stable input wire IDs instead of display names"
    assert sampled["ruleOrder"] == ["low-low", "low-high", "high-low", "high-high"], "Use stable rule wire IDs"
    assert sampled["sampleCounts"] == {"ok": 81, "no-firing": 0, "invalid": 0, "undefined": 0, "numerical": 0}, "Keep every outcome category"
    xAxis, yAxis = sampled["inputSensitivity"]
    assert [(axis["input"], axis["eligiblePairCount"], axis["violatingPairCount"]) for axis in (xAxis, yAxis)] == [
        ("x", 72, count), ("y", 72, 0),
    ], "Match the reference directional evidence"

    if count:
        witness = xAxis["witness"]
        assert witness is not None, "A violation requires its reproducible counterexample"
        assert Fraction(witness["wrongWayStep"]) == pytest.approx(Fraction(13, 320), rel=0, abs=3e-16), "Keep the exact recorded step, allowing binary64 output round-off"
        assert {sampled["samples"][witness["leftSampleId"]]["inputs"]["y"]} == {witness["fixedInputs"]["y"]}, "Keep witness inputs in wire coordinates"

    else:
        assert xAxis["witness"] is None, "A clean sampled direction has no violation witness"

    text = subprocess.run((*args, "--format", "text"), cwd=_ROOT, capture_output=True, check=True, text=True)
    assert not text.stderr and f"{count}/72 violating pairs" in text.stdout, "Human output must describe the same comparisons"


def test_DatasetPreservesRowsAndRetainsFailuresWithOutputPolicy(capsys, monkeypatch):
    """Read an identified CSV stdin dataset and retain out-of-domain and no-firing samples."""

    pytest.importorskip("jsonschema")
    from io import StringIO

    monkeypatch.setattr(sys, "stdin", StringIO("$id,risk\noutside,-0.25\nvalid,0.5\nno-match,1\n"))
    result = Main(("diagnose", "--project", str(_CONFIG_PROJECT), "--model", "centroid", "--dataset", "-",
                   "--dataset-format", "csv", "--direction", "risk=nondecreasing"))
    stdout, stderr = capsys.readouterr()
    sampled = json.loads(stdout)["result"]["sampled"]
    assert result == 0 and not stderr, "Known sample failures belong to the successful report"
    assert sampled["sampleKind"] == "dataset" and sampled["integrationDomain"] == {"left": 0, "right": 1}, "Retain the configured Mamdani output window"
    assert [(sample["id"], sample["status"]) for sample in sampled["samples"]] == [
        ("outside", "invalid"), ("valid", "ok"), ("no-match", "no-firing"),
    ], "Keep original source IDs and distinct failure kinds"
    assert sampled["inputSensitivity"][0]["status"] == "insufficient", "Failures cannot create an adjacent comparison"


def test_StructuralOnlyUsesWireIdsAndKeepsSourceUntouched(tmpPath, capsys):
    """Find duplicate and disabled rules without needing a scalar sampling window."""

    pytest.importorskip("jsonschema")
    data = json.loads(_CONFIG_PROJECT.read_bytes())["models"]["centroid"]
    del data["inference"]["centroid"]
    rule = data["inference"]["rules"][0]
    data["inference"]["rules"].extend((dict(rule, id="copy", name="Duplicate"), dict(rule, id="disabled", name="Disabled", weight=0)))
    path = tmpPath / "diagnose.json"
    original = json.dumps(data).encode()
    path.write_bytes(original)

    assert Main(("diagnose", "--project", str(path))) == 0, "Structural findings must not require a scalar output policy"
    stdout, stderr = capsys.readouterr()
    result = json.loads(stdout)["result"]
    assert not stderr and result["sampled"] is None, "Run only structural diagnostics by default"
    assert [(item["rule"], item["code"], item["relatedRule"]) for item in result["structural"]] == [
        ("copy", "duplicate_rule", "respond"), ("disabled", "zero_weight", None),
    ], "Identify both finding types with exact wire IDs"
    assert path.read_bytes() == original, "Diagnostic inspection is read-only"


@pytest.mark.parametrize(("options", "status"), (
    (("--axis", "x=0:1:101", "--axis", "y=0:1:100"), 2),
    (("--direction", "x=nonincreasing"), 2),
    (("--axis", "x=0:1:10", "--max-evaluations", "9"), 2),
    (("--dataset-format", "csv"), 2),
    (("--format", "text"), 5),
))
def test_BadSamplingOptionsAndIoUseStandardExitPolicy(tmpPath, capsys, options, status):
    """Syntax and product bounds are enforced before opening a missing project."""

    result = Main(("diagnose", "--project", str(tmpPath / "absent.json"), *options))
    stdout, stderr = capsys.readouterr()
    assert result == status and not stdout, "Failed invocations must leave stdout empty"
    assert json.loads(stderr)["error"]["category"] == {2: "usage", 5: "io"}[status], "Preserve the calculator failure schema"


def test_DatasetRejectsMissingCoordinateOrDuplicateId(tmpPath, capsys):
    """Reject malformed dataset declarations before emitting a partial report."""

    pytest.importorskip("jsonschema")
    dataset = tmpPath / "dataset.json"
    base = ("diagnose", "--project", str(_PROJECT), "--model", "minimum", "--dataset", str(dataset), "--input", "y=0.25")
    dataset.write_text('{"columns":["$id","x"],"rows":[["left",0],["incomplete"]]}')
    assert Main(base) == 2, "A missing coordinate cannot be placed on a slice"
    out, err = capsys.readouterr()
    assert not out and json.loads(err)["row"] == {"index": 1, "id": "incomplete"}, "Keep the malformed row's identity"
    dataset.write_text('{"columns":["$id","x"],"rows":[["duplicate",0],["duplicate",1]]}')
    assert Main(base) == 2, "Sample witness IDs must identify unique source rows"
    out, err = capsys.readouterr()
    assert not out and "unique" in json.loads(err)["error"]["message"], "Explain the duplicate identity"


def test_WitnessInputsDriveExistingPlotCommands(tmpPath, capsys):
    """Reproduce sampled evidence through the real SVG rule and response entry points."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    args = ("--project", str(_PROJECT), "--model", "minimum")
    assert Main(("diagnose", *args, *_GRID)) == 0, "Obtain the witness through the CLI"
    report = json.loads(capsys.readouterr().out)["result"]["sampled"]
    witness = report["inputSensitivity"][0]["witness"]
    response = tmpPath / "response.svg"
    rule = tmpPath / "rule.svg"
    tiedInputs = tuple(option for key, value in witness["fixedInputs"].items() for option in ("--input", f"{key}={value}"))
    assert Main(("plot", *args, "--response", "--axis", "x=0:1:9", *tiedInputs, "--output", str(response))) == 0, "Render the witness's fixed-input slice"
    assert Main(("plot", *args, "--rules", "--input", f"x={witness['rightCoordinate']}", *tiedInputs, "--output", str(rule))) == 0, "Render contributions at the upper witness endpoint"
    capture = capsys.readouterr()
    assert not capture.err and all(json.loads(line)["command"] == "plot" for line in capture.out.splitlines()), "Use the established figure command"
    svgResponse, svgRule = (ElementTree.parse(path).getroot() for path in (response, rule))
    assert "response-curve" in {element.get("id") for element in svgResponse.iter()}, "Write a response curve to the requested file"
    assert "rule-0-firing" in {element.get("id") for element in svgRule.iter()}, "Write rule contributions to the requested file"
