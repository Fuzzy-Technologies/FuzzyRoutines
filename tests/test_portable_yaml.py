# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Execute both localized YAML tutorials with a disposable edit and invalid inputs."""

import json
import re
from pathlib import Path

import pytest

from fuzzyroutines._cli import Main
from fuzzyroutines.project_configuration import DumpProject, LoadProject

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("suffix", (".md", ".ru.md"))
def test_PortableTutorial(suffix, request, monkeypatch, capsys):
    """Check all tutorial commands, edited centroid and error categories."""

    pytest.importorskip("yaml")
    pytest.importorskip("jsonschema")
    monkeypatch.chdir(request.getfixturevalue("tmp_path"))
    original = (ROOT / "examples/calculator.yaml").read_bytes()
    source = Path("calculator.yaml")
    source.write_bytes(original)
    guide = (ROOT / f"docs/recipes/portable-yaml{suffix}").read_text(encoding="utf-8")
    commands, = re.findall(r"```sh\n(.*?)```", guide, re.S)
    code, = re.findall(r"```python\n(.*?)```", guide, re.S)
    results = []
    for line in commands.splitlines():
        command, *args = line.split()
        assert command == "fuzzyroutines" and Main(tuple(args)) == 0
        results.append(json.loads(capsys.readouterr().out)["result"])
    valid, membership, scale, fan, score = results
    assert valid == {"kind": "project", "schemaVersion": 1}
    assert membership["grade"] == 1 and scale["selectedTerms"] == ["med"]
    assert fan["value"] == pytest.approx(37 / 96, abs=1e-10)
    assert score["value"] == pytest.approx(37 / 100, abs=1e-12)
    assert [r["contribution"] for r in score["trace"]["rules"]] == pytest.approx((0.12, 0.25))

    exec(compile(code, "portable-yaml" + suffix, "exec"), {})
    assert source.read_bytes() == original
    assert Main(("infer", "--project", "edited.yaml", "--evaluation", "fan")) == 0
    assert json.loads(capsys.readouterr().out)["result"]["value"] == pytest.approx(0.5, abs=1e-10)
    before, after = (
        json.loads(DumpProject(LoadProject(path.read_bytes(), formatName="yaml")))
        for path in (source, Path("edited.yaml"))
    )
    before["evaluations"]["fan"]["inputs"]["demand"] = 0.5
    assert before == after
    assert Main(("fuzzify", "--project", source.name, "--model", "historical", "--scale", "universal", "--x", "2")) == 4
    invalid = capsys.readouterr()
    assert not invalid.out and json.loads(invalid.err)["error"]["category"] == "evaluation"
    source.write_bytes(original.replace(b"schemaVersion: 1", b"schemaVersion: 99", 1))
    assert Main(("validate", "--project", source.name)) == 3
    invalid = capsys.readouterr()
    assert not invalid.out and json.loads(invalid.err)["error"]["category"] == "configuration"
