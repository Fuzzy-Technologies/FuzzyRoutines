# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Public CLI checks for scalar FIS and the compatible named-output profile."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import fuzzyroutines
from fuzzyroutines._cli import Main
from fuzzyroutines.fis import ParseFis

_ROOT = Path(__file__).resolve().parents[1]
_SUGENO = (_ROOT / "docs/adr/evidence/0028/weighted-response.fis").read_bytes()
_MAMDANI = b"""[System]
Name='Two response shapes'
Type='mamdani'
Version=2.0
NumInputs=1
NumOutputs=1
NumRules=2
AndMethod='min'
OrMethod='max'
ImpMethod='min'
AggMethod='max'
DefuzzMethod='centroid'
[Input1]
Name='Observation'
Range=[0 1]
NumMFs=2
MF1='low':'trimf',[-1 0 1]
MF2='high':'trimf',[0 1 2]
[Output1]
Name='Response'
Range=[0 1]
NumMFs=2
MF1='low':'trimf',[-1 0 1]
MF2='high':'trimf',[0 1 2]
[Rules]
1, 1 (1) : 1
2, 2 (1) : 1
"""
_TWO_OUTPUTS = (_ROOT / "tests/fixtures/fis/mamdani-two-outputs.fis").read_bytes()
_TWO_SUGENO_OUTPUTS = _SUGENO.replace(b"NumOutputs=1", b"NumOutputs=2").replace(
    b"[Rules]", b"[Output2]\nName='capacity'\nRange=[-2 12]\nNumMFs=1\nMF1='extra':'linear',[1 5]\n\n[Rules]",
).replace(b"1, 1 (1)", b"1, 1 0 (1)").replace(b"2, 2 (0.5)", b"2, 2 1 (0.5)")


def _Command(inputPath, outputPath, *options):
    """Assemble a conversion with its explicit metadata acknowledgement."""

    return ["fis", "convert", "--input", str(inputPath), "--output", str(outputPath), "--discard-metadata", *options]


def test_ModuleEntryPointValidatesNamedOutputsWithoutEvaluation(tmpPath):
    """Check that the public CLI validates bounded multi-output FIS documents."""

    source = tmpPath / "multiple.fis"
    source.write_bytes(_TWO_OUTPUTS)
    packageRoot = Path(fuzzyroutines.__file__).resolve().parents[1]
    run = subprocess.run(
        [sys.executable, "-m", "fuzzyroutines", "fis", "validate", "--input", str(source), "--no-firing", "raise"],
        cwd=tmpPath, env={**os.environ, "PYTHONPATH": str(packageRoot)}, check=True, capture_output=True, text=True,
    )
    assert not run.stderr
    result = json.loads(run.stdout)
    assert result["command"] == "fis" and result["resultVersion"] == 1
    assert result["result"] == {
        "operation": "validate", "format": "fis", "name": "Two response shapes", "modelType": "mamdani",
        "inputs": ["Observation"], "outputs": ["Response", "Other response"], "rules": 2, "noFiring": "raise",
    }


@pytest.mark.parametrize(("encoded", "suffix", "coordinate", "expected", "outputName"), (
    (_MAMDANI, ".json", "0.25", 37 / 96, None),
    (_SUGENO, ".json", "2", 4, "response"),
    (_SUGENO.replace(b"'constant',[8]", b"'linear',[1 5]"), ".yaml", "2", 11 / 3, "response"),
))
def test_ScalarConversionReloadsThroughTheOrdinaryV1Cli(tmpPath, capsys, encoded, suffix, coordinate, expected, outputName):
    """Verify both directions without replacing the existing v1 reader or inference."""

    pytest.importorskip("jsonschema")

    if suffix == ".yaml":
        pytest.importorskip("yaml")

    source = tmpPath / "source.fis"
    representation = tmpPath / f"canonical{suffix}"
    roundTrip = tmpPath / "returned.fis"
    source.write_bytes(encoded)
    assert Main(_Command(source, representation, "--no-firing", "raise")) == 0
    converted = capsys.readouterr()
    assert not converted.err
    assert json.loads(converted.out)["result"]["output"] == str(representation)
    assert Main(["validate", "--project", str(representation)]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["kind"] == "project"
    assert Main(["infer", "--project", str(representation), "--input", f"input1={coordinate}", "--explain"]) == 0
    first = json.loads(capsys.readouterr().out)["result"]
    assert first["value"] == pytest.approx(expected, abs=1e-10, rel=0)

    naming = [] if outputName is None else ["--output-name", outputName]
    nativeSource = representation
    selector = ["--model", "fisModel"]

    if outputName is None:
        nativeSource = tmpPath / "standalone.json"
        project = json.loads(representation.read_bytes())
        nativeSource.write_text(json.dumps(project["models"]["fisModel"]), encoding="utf-8")
        selector = []

    assert Main(_Command(nativeSource, roundTrip, *selector, "--name", "Round trip", *naming)) == 0
    capsys.readouterr()

    original, returned = (ParseFis(path.read_bytes()) for path in (source, roundTrip))
    assert returned.system.name.value == "Round trip"
    assert original.system.kind.value == returned.system.kind.value
    assert [row.antecedents for row in original.rules] == [row.antecedents for row in returned.rules]
    assert [row.weight for row in original.rules] == [row.weight for row in returned.rules]
    assert original.outputs[0].range.value == returned.outputs[0].range.value
    assert [term.parameters for term in original.outputs[0].memberships] == [
        term.parameters for term in returned.outputs[0].memberships
    ]

    again = tmpPath / "reimported.json"
    assert Main(_Command(roundTrip, again, "--no-firing", "raise")) == 0
    capsys.readouterr()
    assert Main(["infer", "--project", str(again), "--input", f"input1={coordinate}", "--explain"]) == 0
    second = json.loads(capsys.readouterr().out)["result"]
    assert first == second


def test_OutputCollisionAndRejectedConversionPreserveExistingBytes(tmpPath, capsys):
    """Only overwrite the complete file after validation and explicit authorization."""

    pytest.importorskip("jsonschema")
    exchange = tmpPath / "exchange"
    exchange.mkdir()
    source = exchange / "input.fis"
    target = exchange / "project.json"
    source.write_bytes(_MAMDANI)
    target.write_bytes(b"existing file")
    command = _Command(source, target, "--no-firing", "raise")
    assert Main(command) == 5
    failed = capsys.readouterr()
    assert not failed.out and json.loads(failed.err)["error"]["category"] == "io"
    assert target.read_bytes() == b"existing file"
    assert Main([*command, "--overwrite"]) == 0
    capsys.readouterr()
    validBytes = target.read_bytes()

    source.write_bytes(_MAMDANI.replace(b"DefuzzMethod='centroid'", b"DefuzzMethod='bisector'"))
    assert Main([*command, "--overwrite"]) == 3
    failed = capsys.readouterr()
    assert not failed.out
    error = json.loads(failed.err)["error"]
    assert (error["category"], error["detailCategory"], error["path"], error["line"]) == (
        "configuration", "unsupported_operator", "System.DefuzzMethod", 12,
    )
    assert target.read_bytes() == validBytes
    assert sorted(item.name for item in exchange.iterdir()) == ["input.fis", "project.json"]


@pytest.mark.parametrize(("setting", "path"), (
    ("units", "System.Units"),
    ("custom-centroid", "System.DefuzzMethod"),
))
def test_UnsupportedV1SettingsAreNotDiscarded(tmpPath, capsys, setting, path):
    """Do not drop units or change the centroid policy during format conversion."""

    pytest.importorskip("jsonschema")
    source = tmpPath / "input.fis"
    native = tmpPath / "project.json"
    target = tmpPath / "output.fis"
    source.write_bytes(_MAMDANI)
    assert Main(_Command(source, native, "--no-firing", "raise")) == 0
    capsys.readouterr()
    document = json.loads(native.read_bytes())

    if setting == "units":
        document["presentation"] = {"units": {"fisModel": {"range1": "percent"}}}

    else:
        document["models"]["fisModel"]["inference"]["centroid"]["policy"]["maximumDepth"] = 10

    native.write_text(json.dumps(document), encoding="utf-8")
    assert Main(_Command(native, target, "--name", "Converted")) == 3
    failure = capsys.readouterr()
    assert not failure.out and not target.exists()
    error = json.loads(failure.err)["error"]
    assert error["detailCategory"] == "unsupported_semantics" and error["path"] == path


def test_RejectsMultiOutputYamlWithoutChangingTheV1Envelope(tmpPath, capsys):
    """Keep the named-output format on the existing JSON composition codec."""

    source = tmpPath / "multiple.fis"
    target = tmpPath / "output.yaml"
    source.write_bytes(_TWO_OUTPUTS)
    assert Main(_Command(source, target, "--no-firing", "raise")) == 3
    failed = capsys.readouterr()
    assert not failed.out
    error = json.loads(failed.err)["error"]
    assert error["detailCategory"] == "unsupported_semantics" and error["path"] == "System.NumOutputs"
    assert not target.exists()


@pytest.mark.parametrize(("encoded", "coordinate", "off", "values", "outputIds"), (
    (_TWO_OUTPUTS, "0.25", "0", (527 / 1464, 11), ("output1", "output2")),
    (_TWO_SUGENO_OUTPUTS, "2", "1", (4, 7), ("response", "capacity")),
))
def test_JsonCompositionRoundTripKeepsTheExplicitSharedRuleOrder(tmpPath, capsys, encoded, coordinate, off, values, outputIds):
    """Use existing composition v1 for two outputs without collapsing rule slots."""

    pytest.importorskip("jsonschema")
    source = tmpPath / "source.fis"
    native = tmpPath / "composition.json"
    restored = tmpPath / "restored.fis"
    secondNative = tmpPath / "second.json"
    source.write_bytes(encoded)
    assert Main(_Command(source, native, "--no-firing", "raise")) == 0
    capsys.readouterr()
    wire = json.loads(native.read_bytes())
    assert wire["kind"] == "composition" and wire["schemaVersion"] == 1 and wire["failurePolicy"] == "fail-fast"
    assert tuple(record["id"] for record in wire["outputs"]) == outputIds

    assert Main(["compose", "--project", str(native), "--input", f"input1={coordinate}"]) == 0
    initial = json.loads(capsys.readouterr().out)["result"]["outputs"]
    assert tuple(item["value"] for item in initial) == pytest.approx(values, abs=1e-9, rel=0)
    assert Main(["compose", "--project", str(native), "--input", f"input1={off}"]) == 4
    error = json.loads(capsys.readouterr().err)["error"]
    assert (error["output"], error["detailCategory"]) == (outputIds[1], "undefined")

    command = _Command(native, restored, "--name", "Round trip")
    assert Main(command) == 2
    assert json.loads(capsys.readouterr().err)["error"]["category"] == "usage" and not restored.exists()
    assert Main([*command, "--rule-order", "rule1", "--rule-order", "rule2"]) == 0
    capsys.readouterr()
    before, returned = (ParseFis(path.read_bytes()) for path in (source, restored))
    assert [row.consequents for row in returned.rules] == [row.consequents for row in before.rules] == [(1, 0), (2, 1)]
    assert [row.antecedents for row in returned.rules] == [row.antecedents for row in before.rules]
    assert [row.weight for row in returned.rules] == [row.weight for row in before.rules]
    assert returned.system.name.value == "Round trip"
    assert [(item.name.value, item.range.value) for item in returned.inputs] == [
        (item.name.value, item.range.value) for item in before.inputs
    ]
    assert [(item.name.value, item.range.value) for item in returned.outputs] == [
        (item.name.value, item.range.value) for item in before.outputs
    ]

    assert Main(_Command(restored, secondNative, "--no-firing", "raise")) == 0
    capsys.readouterr()
    assert Main(["compose", "--project", str(secondNative), "--input", f"input1={coordinate}"]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["outputs"] == initial

    saved = restored.read_bytes()
    assert Main([*command, "--rule-order", "rule2", "--rule-order", "rule1", "--overwrite"]) == 3
    assert json.loads(capsys.readouterr().err)["error"]["detailCategory"] == "unsupported_semantics"
    assert restored.read_bytes() == saved


def test_RejectsCompositionPoliciesAndUnrepresentableNames(tmpPath, capsys):
    """Decline failure substitution and output names absent from the v1 grammar."""

    pytest.importorskip("jsonschema")
    source = tmpPath / "source.fis"
    native = tmpPath / "composition.json"
    restored = tmpPath / "restored.fis"
    source.write_bytes(_TWO_SUGENO_OUTPUTS.replace(b"Name='capacity'", b"Name='Flow rate'"))
    assert Main(_Command(source, native, "--no-firing", "raise")) == 3
    error = json.loads(capsys.readouterr().err)["error"]
    assert (error["detailCategory"], error["path"]) == ("unsupported_semantics", "Output2.Name")
    assert not native.exists()

    source.write_bytes(_TWO_OUTPUTS)
    assert Main(_Command(source, native, "--no-firing", "raise")) == 0
    capsys.readouterr()
    wire = json.loads(native.read_bytes())
    wire["failurePolicy"] = "per-output"
    native.write_text(json.dumps(wire), encoding="utf-8")
    assert Main(_Command(native, restored, "--name", "Unsupported", "--rule-order", "rule1", "--rule-order", "rule2")) == 3
    error = json.loads(capsys.readouterr().err)["error"]
    assert error["path"] == "System.FailurePolicy" and not restored.exists()


def test_RejectsYamlCompositionAtTheExportBoundary(tmpPath, capsys):
    """Keep YAML projects supported without implying a YAML composition format."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("yaml")
    source = tmpPath / "source.fis"
    native = tmpPath / "composition.json"
    unsupported = tmpPath / "composition.yaml"
    target = tmpPath / "output.fis"
    source.write_bytes(_TWO_OUTPUTS)
    assert Main(_Command(source, native, "--no-firing", "raise")) == 0
    capsys.readouterr()
    unsupported.write_bytes(native.read_bytes())
    assert Main(_Command(unsupported, target, "--name", "Missing codec", "--rule-order", "rule1", "--rule-order", "rule2")) == 3
    error = json.loads(capsys.readouterr().err)["error"]
    assert error["detailCategory"] == "unsupported_semantics" and "JSON composition" in error["message"]
    assert not target.exists()


def test_RejectsMissingAcknowledgementsBeforeWriting(tmpPath, capsys):
    """Require the chosen undefined behavior and explicit metadata acknowledgement."""

    source = tmpPath / "input.fis"
    target = tmpPath / "output.json"
    source.write_bytes(_MAMDANI)
    assert Main(_Command(source, target)) == 2
    assert json.loads(capsys.readouterr().err)["error"]["category"] == "usage"
    assert Main(["fis", "convert", "--input", str(source), "--output", str(target), "--no-firing", "raise"]) == 2
    assert json.loads(capsys.readouterr().err)["error"]["category"] == "usage"
    assert not target.exists()


def test_RejectsAliasesOfTheSourceEvenWithOverwrite(tmpPath, capsys):
    """Make sure different filename suffixes cannot hide the same source file."""

    source = tmpPath / "input.fis"
    target = tmpPath / "same-file.json"
    source.write_bytes(_MAMDANI)
    assert Main(_Command(source, source, "--no-firing", "raise", "--overwrite")) == 2
    assert json.loads(capsys.readouterr().err)["error"]["category"] == "usage"

    try:
        os.link(source, target)

    except OSError:
        pytest.skip("This filesystem cannot create a hard link")

    assert Main(_Command(source, target, "--no-firing", "raise", "--overwrite")) == 2
    result = capsys.readouterr()
    assert not result.out and json.loads(result.err)["error"]["category"] == "usage"
    assert target.samefile(source) and target.read_bytes() == source.read_bytes() == _MAMDANI


def test_ReportsPublishedOutputWhenTemporaryLinkRemovalFails(tmpPath, capsys, monkeypatch):
    """Distinguish a valid new output from a failed publication on an I/O exit."""

    pytest.importorskip("jsonschema")
    source = tmpPath / "sample.fis"
    target = tmpPath / "output.json"
    source.write_bytes(_SUGENO)
    links = []

    def KeepLink(path, **options):
        """Simulate a temporary file still held by another process."""

        assert options == {"missing_ok": True}
        links.append(path)

        raise PermissionError("busy")

    with monkeypatch.context() as context:
        context.setattr(Path, "unlink", KeepLink)
        assert Main(_Command(source, target, "--no-firing", "raise")) == 5

    result = capsys.readouterr()
    assert not result.out
    error = json.loads(result.err)["error"]
    link, = links
    assert error["category"] == "io" and "already published" in error["message"]
    assert str(target.absolute()) in error["message"] and str(link) in error["message"]
    assert link.samefile(target) and json.loads(target.read_bytes())["kind"] == "project"
    assert source.read_bytes() == _SUGENO


def test_YamlRemainsOptInAndMissingExtraDoesNotPublish(tmpPath, capsys, monkeypatch):
    """Use the core reader and JSON without checking the optional YAML package."""

    pytest.importorskip("jsonschema")
    source = tmpPath / "input.fis"
    jsonTarget = tmpPath / "project.json"
    yamlTarget = tmpPath / "project.yaml"
    source.write_bytes(_MAMDANI)
    yamlTarget.write_text("existing", encoding="utf-8")
    lookedUp = []

    def NoYaml(package):
        """Record optional dependency discovery and report the package missing."""

        lookedUp.append(package)

    monkeypatch.setattr("fuzzyroutines.yaml_configuration.FindSpec", NoYaml)
    assert Main(["fis", "validate", "--input", str(source), "--no-firing", "raise"]) == 0
    assert Main(_Command(source, jsonTarget, "--no-firing", "raise")) == 0
    assert lookedUp == []
    capsys.readouterr()
    assert Main(_Command(source, yamlTarget, "--no-firing", "raise", "--overwrite")) == 6
    failure = capsys.readouterr()
    assert not failure.out and json.loads(failure.err)["error"]["category"] == "capability"
    assert lookedUp == ["yaml"] and yamlTarget.read_text(encoding="utf-8") == "existing"


@pytest.mark.parametrize(("section", "old", "new", "expected"), (
    (b"[Input1]", b"[-1 0 1]", b"[0 1 2]", "no rule fires"),
    (b"[Output1]", b"[-1 0 1]", b"[2 3 4]", "zero membership area"),
))
def test_EmptySupportRemainsUndefinedAfterConversion(tmpPath, capsys, section, old, new, expected):
    """A valid declaration can still have no firing or no area at an endpoint."""

    pytest.importorskip("jsonschema")
    source = tmpPath / "input.fis"
    target = tmpPath / "project.json"
    before, after = _MAMDANI.split(section, 1)
    source.write_bytes(before + section + after.replace(old, new, 1))
    assert Main(["fis", "validate", "--input", str(source), "--no-firing", "raise"]) == 0
    assert Main(_Command(source, target, "--no-firing", "raise")) == 0
    capsys.readouterr()
    assert Main(["infer", "--project", str(target), "--input", "input1=0"]) == 4
    failure = capsys.readouterr()
    assert not failure.out
    error = json.loads(failure.err)["error"]
    assert error["category"] == "evaluation" and expected in error["message"]
