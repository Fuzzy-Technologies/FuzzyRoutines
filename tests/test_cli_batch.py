# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise bounded calculator tables and both public inference paths."""

import csv
import json
from io import BytesIO, TextIOWrapper
from pathlib import Path
from subprocess import PIPE
from subprocess import run as RunProcess
from sys import executable
from unittest.mock import patch

import pytest

from fuzzyroutines._cli import Main
from fuzzyroutines.configuration import LoadModel

_FIXTURE = Path(__file__).resolve().parents[1] / "docs" / "schemas" / "config-v1" / "fixtures" / "valid-project.json"


def _RunBatch(capsys, data, *options, project=_FIXTURE, formatName="json", inputPath="-"):
    """Use a real UTF-8 byte stream and capture the calculator's two outputs."""

    pytest.importorskip("jsonschema", reason="CLI evaluation validates the configuration envelope")

    with TextIOWrapper(BytesIO(data), encoding="ascii") as stream, patch("sys.stdin", stream):
        code = Main((
            "infer-batch", "--project", str(project), "--input", str(inputPath), "--format", formatName, *options,
        ))

    captured = capsys.readouterr()

    return code, tuple(json.loads(line) for line in captured.out.splitlines()), captured.err


def test_JsonStdinPreservesRowsAndExplicitFailures(capsys):
    """Keep logical row order, repeated IDs and every explicit failure reason."""

    data = (
        '{"columns":["$id","risk"],"rows":[["α",0.25],["α",null],["domain",1.1],'
        '["overflow",1e999],["underflow",1e-999],["type",true],["quoted","0.25"],'
        '["width"],["ok",0.5],["",0.25],["\\ud800",0.25]]}'
    ).encode()
    code, records, stderr = _RunBatch(capsys, data, "--on-error", "row")

    assert (code, stderr) == (0, ""), "Row mode reports outcomes on stdout only"
    assert [record["row"]["index"] for record in records] == list(range(11)), "Source row indices must be consecutive"
    assert [record["row"].get("id") for record in records] == [
        "α", "α", "domain", "overflow", "underflow", "type", "quoted", "width", "ok", None, None,
    ], "Row labels are preserved independently of position and evaluation"
    assert [record.get("error", {}).get("detailCategory") for record in records] == [
        None, "missing-value", "outside-domain", "invalid-number", "invalid-number", "invalid-number",
        "invalid-number", "row-width", None, "row-id", "row-id",
    ], "Every rejected row has its stable reason"
    assert records[0]["result"]["value"] == 0.296875 and records[8]["result"]["value"] == 0.5, (
        "Results follow each observation even when a project has a default evaluation"
    )


@pytest.mark.parametrize(("coordinate", "exitCode", "detail"), (
    ("", 2, "missing-value"), ("0.25 ", 2, "invalid-number"), ("1.1", 4, "outside-domain"),
))
def test_FailFastReportsFirstBadRowAndLeavesStdoutEmpty(capsys, coordinate, exitCode, detail):
    """Discard preceding results and stop at the earliest rejected record."""

    data = f'$id,risk\r\n"good",0.25\r\n"multiline\nID",{coordinate}\r\nlater,2\r\n'.encode()
    code, records, stderr = _RunBatch(capsys, data, formatName="csv")

    assert (code, records) == (exitCode, ()), "Fail-fast mode must not commit earlier successes"
    error = json.loads(stderr)
    assert error["row"] == {"index": 1, "id": "multiline\nID"}, "CSV identity uses logical records, not physical lines"
    assert error["error"]["detailCategory"] == detail, "The earliest error supplies the exit status and diagnostic"


@pytest.mark.parametrize("malformed", (False, True))
def test_CsvLongIdentifiersHonorTheBatchLimitAndRestoreTheCallerLimit(capsys, malformed):
    """Preserve a large quoted ID and restore the active CSV limit after either outcome."""

    rowId = "a" * 131_069 + '",\nα'
    quotedId = rowId.replace('"', '""')
    data = f'$id,risk\n"{quotedId}",0.25\n'.encode()

    if malformed:
        data += b'"unterminated'

    callerLimit = 65_536
    previousLimit = csv.field_size_limit(callerLimit)

    try:
        code, records, stderr = _RunBatch(capsys, data, formatName="csv")
        restoredLimit = csv.field_size_limit()

    finally:
        csv.field_size_limit(previousLimit)

    assert restoredLimit == callerLimit, "The command must restore the process CSV field limit"

    if malformed:
        assert (code, records) == (2, ()), "A genuinely malformed record still fails the whole input"
        assert json.loads(stderr)["error"]["detailCategory"] == "malformed-input"

    else:
        table = {"columns": ["$id", "risk"], "rows": [[rowId, 0.25]]}
        jsonResult = _RunBatch(capsys, json.dumps(table, ensure_ascii=False).encode())
        assert (code, stderr) == (0, ""), "A valid field within the byte limit must be accepted"
        assert records[0]["row"] == {"id": rowId, "index": 0}, "Preserve every character of the large ID"
        assert (code, records, stderr) == jsonResult, "CSV and JSON must preserve the same tabular input"


@pytest.mark.parametrize(("data", "formatName", "detail"), (
    (b'{"columns":["risk","risk"],"rows":[]}', "json", "schema"),
    (b'{"columns":["risk"],"columns":["risk"],"rows":[]}', "json", "malformed-input"),
    (b'{"columns":["risk"],"rows":[[NaN]]}', "json", "malformed-input"),
    (b'{"columns":["Risk"],"rows":[]}', "json", "schema"),
    (b'{"columns":[["risk"]],"rows":[]}', "json", "schema"),
    (b'risk\n0.25\n"bad', "csv", "malformed-input"),
    (b'risk\n\xff', "csv", "malformed-input"),
    (b'risk\n' + b'0.25\n' * 4097, "csv", "input-limit"),
    (b' ' * 1_048_577, "json", "input-limit"),
))
def test_InvalidSchemaAndInputLimitsFailTheWholeInvocation(capsys, data, formatName, detail):
    """Reject malformed or oversized input even when row errors are allowed."""

    code, records, stderr = _RunBatch(capsys, data, "--on-error", "row", formatName=formatName)

    assert (code, records) == (2, ()), "Stream failures must not produce row results"
    assert json.loads(stderr)["error"]["detailCategory"] == detail, "Schema, syntax and resource errors remain distinguishable"


def test_CsvFileUsesSelectedMamdaniModel(capsys, tmpPath):
    """Use a named standalone file and match the actual scalar Mamdani result."""

    path = tmpPath / "observations α.csv"
    path.write_text('$id,risk\n"case, one",0.25\nno-fire,1\n', encoding="utf-8")
    code, records, stderr = _RunBatch(capsys, b"ignored", "--model", "centroid", "--on-error", "row", formatName="csv", inputPath=path)
    scalarStatus = Main(("infer", "--project", str(_FIXTURE), "--model", "centroid", "--input", "risk=0.25"))
    scalarStream = capsys.readouterr()

    assert (scalarStatus, scalarStream.err, code, stderr) == (0, "", 0, ""), "Both scalar paths must succeed"
    assert records[0] == {
        "command": "infer-batch", "resultVersion": 1, "row": {"index": 0, "id": "case, one"},
        "result": json.loads(scalarStream.out)["result"],
    }, "The batch result uses the selected model and the scalar result contract"
    assert records[1]["error"]["detailCategory"] == "undefined-result", "Zero firing is a row failure"


def test_NumpyParityKeepsWireNamePermutationAcrossChunks(capsys, tmpPath):
    """Compare a mixed-order rule model against scalar and public NumPy APIs."""

    pytest.importorskip("numpy", reason="The NumPy backend is explicit")
    from fuzzyroutines.sugeno_batches import EvaluateSugenoBatch

    modelData = json.loads(_FIXTURE.read_bytes())["models"]["weighted"]
    inference = modelData["inference"]
    inference["inputs"].append({"id": "exposure", "name": "Exposure", "scale": "risk"})
    consequent = inference["rules"][1]["consequent"]
    consequent["intercept"] = 0.125
    consequent["coefficients"].append({"input": "exposure", "value": 0.125})
    path = tmpPath / "mixed.json"
    path.write_text(json.dumps(modelData), encoding="utf-8")
    source = [(0.75, 0.25), (0.25, 0.75)] * 33
    source[64] = (1.25, 0.5)
    table = {"columns": ["$id", "exposure", "risk"], "rows": [(str(index), *row) for index, row in enumerate(source)]}
    data = json.dumps(table).encode()
    scalarStatus, scalarRecords, scalarStderr = _RunBatch(capsys, data, "--on-error", "row", project=path)
    numpyStatus, numpyRecords, numpyStderr = _RunBatch(capsys, data, "--on-error", "row", "--backend", "numpy", project=path)
    model = LoadModel(path.read_bytes()).inference.model
    reference = EvaluateSugenoBatch(model, source, featureNames=("Exposure", "Risk"), onError="mask", chunkSize=5)

    assert (scalarStatus, scalarStderr, numpyStatus, numpyStderr) == (0, "", 0, ""), "Both CLI modes must complete"
    assert len(scalarRecords) == len(numpyRecords) == len(source), "Batch packing must retain all source observations"

    for index, (scalar, vector) in enumerate(zip(scalarRecords, numpyRecords, strict=True)):
        assert scalar["row"] == vector["row"] == {"index": index, "id": str(index)}, "Packed rows retain source identity"

        if reference.validMask[index]:
            assert scalar["result"]["value"] == pytest.approx(reference.values[index], abs=1e-12, rel=0)
            assert vector["result"]["value"] == pytest.approx(reference.values[index], abs=1e-12, rel=0)

        else:
            assert scalar["error"]["detailCategory"] == vector["error"]["detailCategory"] == "outside-domain"

    code, records, stderr = _RunBatch(capsys, data, "--backend", "numpy", project=path)
    assert (code, records, json.loads(stderr)["row"]) == (4, (), {"index": 64, "id": "64"}), (
        "A NumPy failure after the first chunk must withhold earlier results and report the source index"
    )


def test_EmptyBatchValidatesItsBackend(capsys):
    """Use no data rows and distinguish a missing extra from successful emptiness."""

    data = b'{"columns":["risk"],"rows":[]}'
    assert _RunBatch(capsys, data) == (0, (), ""), "An empty batch needs a schema and emits zero lines"

    with patch.dict("sys.modules", {"numpy": None}):
        code, records, stderr = _RunBatch(capsys, data, "--backend", "numpy")

    assert (code, records) == (6, ()), "The explicit NumPy backend requires its extra for empty input"
    assert json.loads(stderr)["error"]["category"] == "capability"
    code, records, stderr = _RunBatch(capsys, data, "--model", "centroid", "--backend", "numpy")
    assert (code, records, json.loads(stderr)["error"]["detailCategory"]) == (2, (), "unsupported-model")


def test_ModuleEntryPointReadsUtf8StdinAndWritesJsonLines():
    """Check the supported command in a fresh process with a real pipe."""

    pytest.importorskip("jsonschema", reason="CLI evaluation validates the configuration envelope")
    result = RunProcess(
        (executable, "-m", "fuzzyroutines", "infer-batch", "--project", str(_FIXTURE), "--input", "-", "--format", "csv"),
        input='$id,risk\nα,0.25\nβ,0.5\n'.encode(), capture_output=True, check=False,
    )

    assert (result.returncode, result.stderr) == (0, b""), "The module command exits successfully with real stdin"
    assert result.stdout == (
        b'{"command":"infer-batch","result":{"kind":"sugeno","method":"normalized-weighted-average","value":0.296875},'
        b'"resultVersion":1,"row":{"id":"\\u03b1","index":0}}\n'
        b'{"command":"infer-batch","result":{"kind":"sugeno","method":"normalized-weighted-average","value":0.5},'
        b'"resultVersion":1,"row":{"id":"\\u03b2","index":1}}\n'
    ), "JSON Lines retain UTF-8 identities, sorted keys, and one LF per record"


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="This test needs a deterministic failing stdout device")
def test_OutputWriteFailureReturnsOnlyTheIoDiagnostic():
    """Make a flush failure observable as the calculator's documented exit status."""

    pytest.importorskip("jsonschema", reason="CLI evaluation validates the configuration envelope")

    with Path("/dev/full").open("wb") as target:
        result = RunProcess(
            (executable, "-m", "fuzzyroutines", "infer-batch", "--project", str(_FIXTURE), "--input", "-", "--format", "csv"),
            input=b"risk\n0.25\n", stdout=target, stderr=PIPE, check=False,
        )

    assert result.returncode == 5, "A failed stdout flush must retain the calculator I/O exit status"
    assert json.loads(result.stderr)["error"]["detailCategory"] == "output-write", "Stderr carries one JSON diagnostic"
