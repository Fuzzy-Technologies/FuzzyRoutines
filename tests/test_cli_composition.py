# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify portable named outputs, strict configuration loading, and labelled figures."""

import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree

import pytest

from fuzzyroutines._cli import Main
from fuzzyroutines._config_composition import _DecodeComposition
from fuzzyroutines.exceptions import InvalidParameterError
from fuzzyroutines.project_configuration import LoadProject

_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLE = _ROOT / "examples" / "fan_alert_composition.json"
_OBSERVATION = ("--input", "load=0.75", "--input", "thermal=0.25")
_SVG = {"s": "http://www.w3.org/2000/svg"}


def _Run(*options):
    """Use a fresh calculator process and preserve both streams."""

    return subprocess.run((sys.executable, "-m", "fuzzyroutines", *options), cwd=_ROOT, capture_output=True, check=True)


def test_ExportAndReloadPreserveTheFullCompositionAndScalarTraces(tmpPath):
    """Round-trip the whole envelope and compare every trace with direct CLI inference."""

    pytest.importorskip("jsonschema")
    exported = tmpPath / "portable composition.json"
    fresh = tmpPath / "scalar project.json"
    initial = _Run("compose", "--project", str(_EXAMPLE), *_OBSERVATION)
    with exported.open("wb") as destination:
        command = (sys.executable, "-m", "fuzzyroutines", "compose", "--project", str(_EXAMPLE), "--export")
        exportedResult = subprocess.run(command, cwd=_ROOT, stdout=destination, stderr=subprocess.PIPE, check=True)

    assert not initial.stderr and not exportedResult.stderr, "Evaluate and export without unrelated diagnostics"
    encoded = exported.read_bytes()
    document = json.loads(encoded)
    assert (document["kind"], document["schemaVersion"]) == ("composition", 1), "Export the complete independently versioned envelope"
    assert document["outputs"] == json.loads(_EXAMPLE.read_bytes())["outputs"], "Preserve ordered wire bindings"
    restored = _Run("compose", "--project", str(exported), *_OBSERVATION)
    assert json.loads(restored.stdout) == json.loads(initial.stdout), "Replay the same named outputs, values and full traces"
    assert _Run("compose", "--project", str(exported), "--export").stdout == encoded, "Repeated canonical exports must be byte-stable"

    report = json.loads(restored.stdout)["result"]
    assert report["inputOrder"] == ["thermal", "load"] and report["failurePolicy"] == "per-output", "Retain first-appearance order and policy"
    fan, alert = report["outputs"]
    assert (fan["id"], fan["model"], alert["id"], alert["model"]) == ("fanDuty", "fan", "alertScore", "alert"), "Sources must remain linked to output IDs"
    assert fan["inputBindings"] == {"demand": "thermal"} and alert["inputBindings"] == {"risk": "thermal", "load": "load"}, "Expose shared and independent inputs"
    assert fan["value"] == pytest.approx(Fraction(37, 96), rel=0, abs=1e-10), "Match the configured centroid within quadrature tolerance"
    assert alert["value"] == pytest.approx(Fraction(37, 100), rel=0, abs=1e-12), "Match the independent Sugeno weighted score"
    assert [row["firingStrength"] for row in fan["trace"]["rules"]] == [0.75, 0.25], "Preserve Mamdani firing evidence"
    assert [row["firingStrength"] for row in alert["trace"]["rules"]] == [0.375, 0.25], "Preserve Sugeno firing evidence"
    assert [row["contribution"] for row in alert["trace"]["rules"]] == pytest.approx([0.12, 0.25], rel=0, abs=1e-12), "Match the independent normalized contributions"
    fresh.write_text(json.dumps(document["project"]), encoding="utf-8")

    for output, options in ((fan, ("demand=0.25",)), (alert, ("risk=0.25", "load=0.75"))):
        inputs = tuple(token for item in options for token in ("--input", item))
        scalar = _Run("infer", "--project", str(fresh), "--model", output["model"], *inputs, "--explain")
        expected = json.loads(scalar.stdout)["result"]
        assert all(output[key] == expected[key] for key in ("kind", "method", "value", "trace")), "Standalone inference must give the original scalar results"


def test_FailurePolicyPreservesPerOutputCategoryAndFailFastExit(tmpPath, capsys):
    """Keep a successful alert when fan inference is undefined only under per-output."""

    pytest.importorskip("jsonschema")
    payload = json.loads(_EXAMPLE.read_bytes())

    for rule in payload["project"]["models"]["fan"]["inference"]["rules"]:
        rule["weight"] = 0

    path = tmpPath / "failure.json"
    args = ("compose", "--project", str(path), *_OBSERVATION)
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert Main(args) == 0, "Per-output failures belong in the completed report"
    out, err = capsys.readouterr()
    failure, success = json.loads(out)["result"]["outputs"]
    assert not err and failure["id"] == "fanDuty" and failure["error"]["category"] == "undefined", "Identify the failed component and cause"
    assert "trace" not in failure and "value" not in failure, "A failure has no fabricated scalar evidence"
    assert success["id"] == "alertScore" and success["value"] == pytest.approx(0.37), "Preserve the independent succeeding output"
    payload["failurePolicy"] = "fail-fast"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert Main(args) == 4, "Fail-fast must use the existing evaluation exit code"
    out, err = capsys.readouterr()
    diagnostic = json.loads(err)["error"]
    assert not out and diagnostic["output"] == "fanDuty" and diagnostic["detailCategory"] == "undefined", "Report the first failure without partial output"


def test_AggregateWithoutCentroidRetainsTraceWithNullValue(tmpPath, capsys):
    """Represent the existing fuzzy-set mode without creating a scalar value."""

    pytest.importorskip("jsonschema")
    data = json.loads(_EXAMPLE.read_bytes())
    del data["project"]["models"]["fan"]["inference"]["centroid"]
    path = tmpPath / "aggregate.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert Main(("compose", "--project", str(path), *_OBSERVATION)) == 0, "The existing aggregate-only mode is supported"
    stdout, stderr = capsys.readouterr()
    fan = json.loads(stdout)["result"]["outputs"][0]
    assert not stderr and fan["method"] == "fuzzy-set" and fan["value"] is None, "Keep the unselected scalar result explicit"
    assert len(fan["trace"]["rules"]) == 2, "Aggregate mode retains the original rule trace"


@pytest.mark.parametrize(("change", "pointer"), (
    ("version", "/schemaVersion"), ("nested", "/project/kind"),
    ("route", "/outputs/0/inputs/unknown"), ("reference", "/outputs/0/model"),
    ("duplicate", "/outputs/1/id"), ("shape", "/outputs"),
    ("unknown-key", "/source"), ("geometry", "/outputs/0/model"),
))
def test_WireErrorsKeepStablePointers(tmpPath, capsys, change, pointer):
    """Reject wrong versions, external references, nested envelopes and ambiguous routes."""

    pytest.importorskip("jsonschema")
    data = json.loads(_EXAMPLE.read_bytes())

    if change == "version":
        data["schemaVersion"] = 2

    elif change == "nested":
        data["project"]["kind"] = "composition"

    elif change == "route":
        data["outputs"][0]["inputs"]["unknown"] = "missing"

    elif change == "reference":
        data["outputs"][0]["model"] = "external"

    elif change == "duplicate":
        data["outputs"][1]["id"] = data["outputs"][0]["id"]

    elif change == "shape":
        data["outputs"] = (data["outputs"] * 33)[:65]

    elif change == "geometry":
        fan = data["project"]["models"]["fan"]["inference"]
        del fan["centroid"]
        fan["defuzzification"] = {"method": "mom", "domain": {"left": 0, "right": 1}}

    else:
        data["source"] = "outside.json"

    path = tmpPath / "invalid composition.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert Main(("compose", "--project", str(path), "--export")) == 3, "Reject malformed composition before execution or export"
    out, err = capsys.readouterr()
    error = json.loads(err)["error"]
    assert not out and error["pointer"] == pointer, "Point at the exact rejected field"


def test_EmbeddedProjectUsesAntecedentBudgetAndScalarV1StaysStrict(tmpPath, capsys):
    """A nested project has the same antecedent limit as a standalone v1 project."""

    pytest.importorskip("jsonschema")
    composition = json.loads(_EXAMPLE.read_bytes())
    rule = composition["project"]["models"]["fan"]["inference"]["rules"][0]
    leaf = rule["antecedent"]

    for _ in range(63):
        leaf = {"kind": "not", "operand": leaf}

    rule["antecedent"] = leaf
    assert _DecodeComposition(json.dumps(composition).encode()).composition.inputIds == ("thermal", "load"), "Allow the last legal antecedent depth"
    rule["antecedent"] = {"kind": "not", "operand": leaf}
    path = tmpPath / "depth.json"
    path.write_text(json.dumps(composition), encoding="utf-8")
    assert Main(("compose", "--project", str(path), "--export")) == 3, "Reject the first excessive depth before constructing a model"
    out, err = capsys.readouterr()
    assert not out and "64-node antecedent" in json.loads(err)["error"]["message"], "Retain the underlying bounded parser diagnostic"
    assert Main(("validate", "--project", str(_EXAMPLE))) == 3, "The existing v1 validation command stays strict"
    out, err = capsys.readouterr()
    assert not out and json.loads(err)["error"]["pointer"] == "/kind", "The ordinary loader never accepts a composition as a project"

    with pytest.raises(ValueError):
        LoadProject(_EXAMPLE.read_bytes())

    snapshot = _DecodeComposition(_EXAMPLE.read_bytes())
    with pytest.raises(InvalidParameterError, match="exactly"):
        snapshot.composition.Evaluate({"thermal": 0.25})


@pytest.mark.parametrize(("outputId", "modelId"), (("fanDuty", "fan"), ("alertScore", "alert")))
def test_LabelledComponentPlotPublishesOnlyTheExplicitPath(tmpPath, capsys, outputId, modelId):
    """Label the selected source model and output in an actual renderer result."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    dest = tmpPath / "named diagram.svg"
    args = ("compose", "--project", str(_EXAMPLE), *_OBSERVATION, "--plot-output", outputId, "--output", str(dest))
    assert Main(args) == 0, "Write the requested component plot"
    out, err = capsys.readouterr()
    assert not err and json.loads(out)["result"] == {"id": outputId, "model": modelId, "output": str(dest), "format": "svg"}, "Return plot provenance and path"
    labels = ElementTree.parse(dest).findall(".//s:text", _SVG)
    assert any(label.text == f"Output {outputId} · model {modelId}" for label in labels), "Identify the named output and source model in visible SVG text"
    original = dest.read_bytes()
    assert Main(args) == 5, "Require the ordinary overwrite opt-in for existing figure paths"
    out, err = capsys.readouterr()
    assert not out and json.loads(err)["error"]["category"] == "io" and dest.read_bytes() == original, "Preserve the prior output on a collision"


def test_ComposeRequiresExactInputsAndExplicitDiagramDestination(tmpPath, capsys):
    """Require both plot selectors and reject incomplete or unexpected observations."""

    pytest.importorskip("jsonschema")
    args = ("compose", "--project", str(_EXAMPLE))

    for options in ((), ("--input", "thermal=0.25"), (*_OBSERVATION, "--input", "other=0"),
                    (*_OBSERVATION, "--plot-output", "fanDuty"), (*_OBSERVATION, "--plot-output", ""),
                    (*_OBSERVATION, "--export")):
        assert Main((*args, *options)) == 2, "Each malformed user command must be rejected"
        out, err = capsys.readouterr()
        assert not out and json.loads(err)["error"]["category"] == "usage", "Report a usage failure without a partial result"

    assert Main(("compose", "--project", str(tmpPath / "data.yaml"), "--export")) == 3, "Disallow YAML composition before opening its path"
