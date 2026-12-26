# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise the shared batch, sensitivity and portable replay recipe."""

import json
import subprocess
import sys
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import pytest

from examples.advanced_workflows import Replay

_ROOT = Path(__file__).resolve().parents[1]
_RECIPE = (sys.executable, "-m", "examples.advanced_workflows")


def _Run(*options):
    """Use a fresh interpreter to check the single JSON stdout document."""

    completed = subprocess.run((*_RECIPE, *options), cwd=_ROOT, check=True, capture_output=True)
    assert not completed.stderr, "The recipe must produce its report without diagnostics"

    return json.loads(completed.stdout)


def test_ExportAndFreshReplayPreserveIdentityAndExactFanOracle(tmpPath):
    """Save the v1 project and verify every explanatory contribution after replay."""

    pytest.importorskip("jsonschema")
    folder = tmpPath / "portable recipe"
    first = _Run("--export", str(folder))["replay"]
    restored = _Run("--replay", str(folder))["replay"]
    assert first == restored, "A fresh process must reproduce the replay report from saved files"
    encoded = (folder / "project.json").read_bytes()
    metadata = json.loads((folder / "scenario.json").read_bytes())
    assert metadata == restored["identity"] and metadata["sampleId"] == "fan-baseline", "Keep original versioned input identity"
    assert metadata["projectSchemaVersion"] == json.loads(encoded)["schemaVersion"] == 1, "Keep the existing project schema"
    assert metadata["projectSha256"] == sha256(encoded).hexdigest(), "Bind the sidecar to the actual project bytes"
    assert restored["inputOrder"] == ["heat", "humidity"] and restored["inputs"] == {"heat": 0.75, "humidity": 0.25}, "Retain the named evaluation input order and values"
    assert restored["units"] == {"unit": "fraction of full scale"} and restored["ruleWeights"] == [1, 1, 1, 1], "Retain units and all rule weights"
    assert restored["operators"] == {"conjunction": "algebraic", "disjunction": "logic", "negation": "standard"}, "Retain configured operator families"

    heat, humidity = Fraction(3, 4), Fraction(1, 4)
    strengths = ((1 - heat) * (1 - humidity), (1 - heat) * humidity, heat * (1 - humidity), heat * humidity)
    consequences = (0, Fraction(1, 4), Fraction(3, 4), 1)
    contributions = tuple(weight * consequent / sum(strengths) for weight, consequent in zip(strengths, consequences, strict=True))
    decision = restored["decision"]
    trace = decision["rules"]
    assert tuple(item["id"] for item in trace) == ("lowLow", "lowHigh", "highLow", "highHigh"), "Rule IDs are declaration ordered"
    assert tuple(item["firing"] for item in trace) == strengths, "Match independently calculated dyadic product firings"
    assert tuple(item["normalized"] for item in trace) == strengths, "Fixture firing strengths sum exactly to one"
    assert tuple(item["consequent"] for item in trace) == consequences, "Retain the portable rule constants"
    assert tuple(item["contribution"] for item in trace) == contributions, "Match all exact normalized contributions"
    assert decision["raw"] == sum(contributions) == Fraction(5, 8), "Reconstruct the scalar output"
    assert decision["command"] == min(sum(contributions), Fraction(1, 2)) and decision["constraint"] == "capacity", "Apply the named external limit only at the final decision"

    with pytest.raises(ValueError, match="do not match"):
        Replay(encoded + b" ", metadata)


def test_ScalarRecipeControlsFixedEncodingAndDirectionalSlice():
    """Trace the original #417 vectors and independently reconstruct all observed steps."""

    pytest.importorskip("jsonschema")
    report = _Run()
    batch = report["batchLabels"]
    assert batch["numpyVerified"] is False, "The default path must be scalar"
    historical = batch["scales"]["historical"]["rows"]
    assert [(row["id"], row["selected"]) for row in historical[:3]] == [
        ("first", ["High"]), ("second", ["Med"]), ("perturbed", ["High"]),
    ], "Reuse the original factor vectors in declaration order"
    assert [row["score"] for row in historical[:3]] == pytest.approx((0.8, 0.46, 0.75), rel=0, abs=1e-12), "Allow operator round-off in the original synthetic scores"
    linear = batch["scales"]["linear"]["rows"][3]
    assert (linear["grades"], linear["tied"], linear["selected"]) == ([0, 0.5, 0.5, 0, 0], ["Low", "Med"], ["Low"]), "An exact tie uses first-term policy"
    gap = batch["scales"]["points"]["rows"][4]
    assert gap["grades"] == [0, 0, 0] and not gap["isMatch"] and not gap["tied"], "A genuine gap remains unmatched"
    sensitivity = report["sensitivity"]
    assert sensitivity["fixedGrades"] == {"a": 0.8, "c": 0.5, "d": 0.2}, "Only B changes in the sensitivity slice"

    for row in sensitivity["factorSweep"]:
        b = row["b"]
        weighted = 0.45 + 0.25 * b
        critical = min(0.8, 0.5 + 0.5 * b)
        assert (row["weighted"], row["critical"], row["score"], row["delta"]) == pytest.approx(
            (weighted, critical, max(weighted, critical), max(weighted, critical) - 0.8), rel=0, abs=1e-12,
        ), "Match the independent arithmetic oracle for the fixed slice"
        assert row["active"] == "critical", "Record the winning branch on each sampled row"

    raw = sensitivity["rawFan"]
    assert raw["fixedInputs"] == {"humidity": 0.25} and raw["eligiblePairs"] == 4 and raw["violations"] == 0, "Check the raw fan response before applying limits"
    assert [row["raw"] for row in raw["samples"]] == [1 / 16, 1 / 4, 7 / 16, 5 / 8, 13 / 16], "Match the analytical heat response"
    encoding = report["fixedEncoding"]
    assert len(encoding["inputGrades"]) == 10 and (encoding["inputGrades"][1], encoding["inputGrades"][8]) == (1, 1), "Preserve the two ordered historical grade vectors"
    assert encoding["targetTerm"] == "Med" and encoding["targetScore"] == Fraction(7, 16), "Encode the independent target coordinate"
    assert encoding["targetCentroid"] == pytest.approx(0.5, rel=0, abs=1e-12), "Allow centroid quadrature round-off"


def test_OptionalPublicBatchMatchesEveryScalarRow():
    """Exercise NumPy parity while the recipe preserves source order and all decisions."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("numpy")
    optional = _Run("--numpy")["batchLabels"]
    scalar = _Run()["batchLabels"]
    assert optional["numpyVerified"] is True and not scalar["numpyVerified"], "Exercise both explicit execution paths"
    assert optional["scales"] == scalar["scales"], "Successful comparison must preserve all scalar rows and ordered outcomes"


def test_InstalledReplayRejectsWrongMetadataAndMismatchedTrace(tmpPath):
    """The release gate must catch independent changes to the report or reloaded trace."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("numpy")
    from tools.verify_installed_platform import ValidateReplay

    destination = tmpPath / "saved request"
    report = _Run("--numpy", "--export", str(destination))
    replay = _Run("--replay", str(destination))["replay"]
    version = replay["runtimeVersion"]
    assert ValidateReplay(report, replay, version)["command"] == 0.5
    with pytest.raises(ValueError, match="Wrong installation"):
        ValidateReplay(report, replay, version + ".invalid")
    replay["decision"]["rules"][0]["contribution"] = 1e-7
    with pytest.raises(ValueError, match="trace"):
        ValidateReplay(report, replay, version)
    report["batchLabels"]["numpyVerified"] = False
    with pytest.raises(ValueError, match="batch comparison"):
        ValidateReplay(report, replay, version)
