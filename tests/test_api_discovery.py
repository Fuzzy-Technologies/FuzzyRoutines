# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check pure extraction, random access and detection of discovery drift."""

import json

import pytest

from tools.build_api_discovery import (
    ENTRIES_FILENAME,
    GUIDE_BYTE_BUDGET,
    INDEX_FILENAME,
    BuildDiscovery,
    CheckDiscovery,
    JsonBytes,
    LoadExamples,
)


@pytest.fixture(name="tmpPath")
def TmpPath(request):
    """Provide pytest's isolated temporary directory to repository tests."""

    return request.getfixturevalue("tmp_path")


@pytest.fixture(scope="module", name="discovery")
def Discovery():
    """Derive the reference once for the independent mutation cases."""

    return BuildDiscovery()


def test_BuildsMatchAndExposeTypedContracts(discovery):
    """Read individual lookups and verify representative result contracts."""

    assert BuildDiscovery() == discovery
    index = json.loads(discovery[INDEX_FILENAME])

    def ReadEntry(name):
        """Read exactly one documented entry by its UTF-8 byte range."""

        start, size = index["symbols"][name]
        return json.loads(discovery[ENTRIES_FILENAME][start:start + size])

    assert ReadEntry("fuzzyroutines.Intersection")["canonical"] == "fuzzyroutines.fuzzysets.Intersection"
    fuzzify = ReadEntry("fuzzyroutines.linguistic.LinguisticScale.Fuzzify")
    assert "policy: FuzzificationPolicy | None=None" in fuzzify["signature"]
    fields = fuzzify["output"]["fields"]["fuzzyroutines.linguistic.FuzzificationResult"]
    assert set(fields) == {"memberships", "confidence", "policy", "tiedTerms", "selectedTerms", "isMatch", "isTie"}
    assert fuzzify["raises"]["ValueError"]
    assert fuzzify["noResult"]
    mamdani = ReadEntry("fuzzyroutines.inference.MamdaniModel.Evaluate")
    assert mamdani["import"] == "from fuzzyroutines.inference import MamdaniModel"
    assert mamdani["output"]["fields"]["fuzzyroutines.inference.MamdaniResult"]["value"]["type"] == "MembershipScalar | None"
    assert ReadEntry("fuzzyroutines.batches.FuzzifyBatch")["extras"] == ["numpy"]
    assert ReadEntry("fuzzyroutines.configuration.ScaleDefinition")["extras"] == []
    assert ReadEntry("fuzzyroutines.yaml_configuration.ConvertProjectYamlToJson")["extras"] == ["config", "yaml"]
    assert "importExtras" not in ReadEntry("fuzzyroutines.batches.FuzzifyBatch")
    for suffix in ("", ".fit", ".get_feature_names_out", ".set_params", ".transform"):
        entry = ReadEntry("fuzzyroutines.sklearn_integration.FuzzyTransformer" + suffix)
        assert entry["importExtras"] == entry["extras"] == ["sklearn"]
    legacy = ReadEntry("fuzzyroutines.FuzzyRoutines.SCoNormCompose")
    assert legacy["status"] == "compatibility" and legacy["modernAlternatives"] == []
    assert all("_legacy." not in name and ".research." not in name for name in index["symbols"])
    assert len(discovery["api-cheatsheet.en.md"]) <= GUIDE_BYTE_BUDGET
    assert len(discovery["api-cheatsheet.ru.md"]) <= GUIDE_BYTE_BUDGET


@pytest.mark.parametrize(("key", "replacement"), [
    ("schemaVersion", -1),
    ("packageVersion", "0.0.0"),
    ("symbols", {"fuzzyroutines.Obsolete": [0, 1]}),
    ("extras", {"numpy": ["torch"]}),
])
def test_RejectsChangedIndex(discovery, tmpPath, key, replacement):
    """Reject changes to independently meaningful index-level contracts."""

    for name, data in discovery.items():
        (tmpPath / name).write_bytes(data)

    index = json.loads(discovery[INDEX_FILENAME])
    index[key] = replacement
    (tmpPath / INDEX_FILENAME).write_bytes(JsonBytes(index))

    with pytest.raises(ValueError, match=key):
        CheckDiscovery(tmpPath, discovery)


@pytest.mark.parametrize(("symbol", "field", "replacement"), [
    ("fuzzyroutines.Intersection", "canonical", "fuzzyroutines.fuzzysets.Union"),
    ("fuzzyroutines.Intersection", "signature", "def Intersection(right, left)"),
    ("fuzzyroutines.linguistic.LinguisticScale.Fuzzify", "output", {"fields": ["probability"]}),
    ("fuzzyroutines.batches.FuzzifyBatch", "extras", ["torch"]),
    ("fuzzyroutines.Intersection", "examples", [{"page": "guides/alarm.md", "block": 99}]),
])
def test_RejectsChangedEntry(discovery, tmpPath, symbol, field, replacement):
    """Reject altered semantic fields even when the entry remains valid JSON."""

    for name, data in discovery.items():
        (tmpPath / name).write_bytes(data)

    index = json.loads(discovery[INDEX_FILENAME])
    start, size = index["symbols"][symbol]
    payload = discovery[ENTRIES_FILENAME]
    entry = json.loads(payload[start:start + size])
    entry[field] = replacement
    (tmpPath / ENTRIES_FILENAME).write_bytes(payload[:start] + JsonBytes(entry) + payload[start + size:])

    with pytest.raises(ValueError, match=ENTRIES_FILENAME):
        CheckDiscovery(tmpPath, discovery)


def test_RejectsMissingExampleFence(tmpPath):
    """Reject a well-formed link to a numbered block that does not exist."""

    guides = tmpPath / "guides"
    guides.mkdir()
    (guides / "alarm.md").write_text("```python\nprint(1)\n```\n", encoding="utf-8")
    (guides / "example-index.md").write_text(
        "| `fuzzyroutines.Intersection` | [alarm, block 2](alarm.md) |\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="missing example block"):
        LoadExamples(tmpPath)


def test_VerifyTaskLinksBeyondTheTwoPrintedExamples():
    """A valid third reference must still execute the exact documented operation."""

    from tools.build_api_discovery import CheckTaskExamples

    name = "fuzzyroutines.linguistic.LinguisticScale.Fuzzify"
    task = {"symbol": name, "example": "guides/results.md#classification", "block": 4}
    report = {
        "missing": [], "omittedOptionalPages": [], "omittedOptionalSymbols": [],
        "coverage": {name: ["canonical-api-modern-scale-builders-1",
                            "canonical-guides-linguistic-encoding-1", "canonical-guides-results-4"]},
    }
    CheckTaskExamples([task], report)
    with pytest.raises(ValueError, match="does not execute"):
        CheckTaskExamples([dict(task, block=3)], report)
    with pytest.raises(ValueError, match="complete"):
        CheckTaskExamples([task], dict(report, omittedOptionalPages=["guides/numpy-batches.md"]))
