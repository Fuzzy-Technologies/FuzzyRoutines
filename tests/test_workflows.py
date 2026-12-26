# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Recompute the portable examples from arithmetic control values."""

import json
from dataclasses import replace
from itertools import product

import pytest

from examples.workflows import HERE, Regulate, RunWorkflows
from fuzzyroutines._cli import Main
from fuzzyroutines.project_configuration import DumpProject, LoadProject


@pytest.fixture(name="project", params=("json", "yaml"))
def Project(request):
    """Use the same assertions for both codecs and allow core-only runs."""

    pytest.importorskip("jsonschema")
    if request.param == "yaml":
        pytest.importorskip("yaml")
    path = HERE / f"workflows.{request.param}"
    config = LoadProject(path.read_bytes(), formatName=request.param)
    assert DumpProject(config) == DumpProject(LoadProject((HERE / "workflows.json").read_bytes()))
    return path, config


def test_SixRecipes(project, capsys):
    """Read CLI envelopes and verify independent analytic checks, including abstention."""

    path, _ = project

    def Run(command, *args):
        """Return the successful JSON result for this portable project."""

        assert Main((command, "--project", str(path), *args)) == 0
        return json.loads(capsys.readouterr().out)["result"]

    def Grades(scale, x):
        """Read all measurement grades in declaration order."""

        return Run("fuzzify", "--model", "measure", "--scale", scale, "--x", str(x))

    room = Grades("room", 24)
    assert room["selectedTerms"] == ["comfort"]
    assert [m["grade"] for m in room["memberships"]] == pytest.approx((2 / 3, 1 / 8))
    assert not Grades("room", 0)["match"]
    result = Grades("severity", 65)
    assert not result["match"] and result["selectedTerms"] == []
    assert [m["grade"] for m in result["memberships"]] == pytest.approx((0, 0.4, 9 / 32))
    assert Grades("severity", 50)["selectedTerms"] == ["moderate"]
    assert [m["grade"] for m in Grades("alarm", 100)["memberships"]] == [1, 0.5]
    assert Grades("alarm", 80)["memberships"][0]["grade"] == 0.5
    assert Grades("sensor", 10)["memberships"][0]["grade"] == 0.75
    fan = Run("infer", "--evaluation", "fan")
    assert fan["value"] == pytest.approx(37 / 96, abs=1e-10)
    score = Run("infer", "--evaluation", "score")
    assert score["value"] == pytest.approx((3 * 0.2 + 2 * 0.625) / 5, abs=1e-14)
    assert [r["contribution"] for r in score["trace"]["rules"]] == pytest.approx([0.12, 0.25])
    assert Run("infer", "--evaluation", "vent")["value"] == 5 / 8


def test_TwoStages(project):
    """Separate the input score, raw duty and external operating limits."""

    path, _ = project
    report = RunWorkflows(path.suffix[1:])
    assert report == RunWorkflows()
    assert report["residual"] == 0.5
    assert report["sensor"] == {"logic": 0.5, "algebraic": 0.375}
    assert report["factors"]["reweighted"]["score"] == pytest.approx(0.5)
    assert report["factors"]["cooling"]["score"] == pytest.approx(0.9)
    assert report["stages"]["command"] == pytest.approx(0.775)
    decision = report["bounded"]
    assert decision["raw"] == 5 / 8 and decision["command"] == 0.5
    assert decision["constraint"] == "capacity"
    rules = decision["rules"]
    assert [r["id"] for r in rules] == ["lowLow", "lowHigh", "highLow", "highHigh"]
    assert [r["firing"] for r in rules] == [3 / 16, 1 / 16, 9 / 16, 3 / 16]
    assert [r["contribution"] for r in rules] == [0, 1 / 64, 27 / 64, 3 / 16]
    assert sum(r["normalized"] * r["consequent"] for r in rules) == decision["raw"]


def test_BoundsAndRawDirection(project):
    """Test 81 raw requests and five limits independently of saturation."""

    binding = project[1].SelectModel("vent").inference
    seen = {}
    for i, j in product(range(9), repeat=2):
        expected = (3 * i + j) / 32
        for limit in (0, 0.5, 5 / 8, 0.75, 1):
            decision = Regulate(binding, i / 8, j / 8, limit)
            assert decision["raw"] == pytest.approx(expected, abs=1e-14)
            assert decision["command"] == pytest.approx(min(limit, expected), abs=1e-14)
            assert 0 <= decision["command"] <= limit
        seen[i, j] = decision["raw"]
        if i:
            assert seen[i - 1, j] < seen[i, j]
        if j:
            assert seen[i, j - 1] < seen[i, j]
    assert Regulate(binding, 0.75, 0.25, 5 / 8)["constraint"] is None
    assert Regulate(binding, 0, 0, 1, 0.25)["constraint"] == "minimum"


def test_Unavailable(project):
    """A missing observation, disabled model and infeasible request are distinct."""

    binding = project[1].SelectModel("vent").inference
    rules = tuple(replace(rule, weight=0) for rule in binding.model.rules)
    disabled = replace(binding, model=replace(binding.model, rules=rules))
    assert Regulate(binding, 0, 0, 1)["command"] == 0
    for reason, result in (
        ("missing", Regulate(binding, None, 0, 1)),
        ("missing", Regulate(binding, 0, 0, None)),
        ("no-activation", Regulate(disabled, 0, 0, 1)),
        ("infeasible", Regulate(binding, 0.75, 0.25, 0.25, 0.5)),
    ):
        assert result["command"] is None and result["reason"] == reason
    for value in (True, "0", -1, 1.01, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            Regulate(binding, 0, value, 1)


def test_HeadlessPlots(project, request):
    """Export a measurement scale, two traces and a response surface offline."""

    pytest.importorskip("matplotlib")
    for model, options in (
        ("measure", ("--scale", "room")), ("fan", ("--rules", "--evaluation", "fan")),
        ("score", ("--rules", "--evaluation", "score")),
        ("vent", ("--response", "--axis", "heat=0:1:9", "--axis", "humidity=0:1:9")),
    ):
        output = request.getfixturevalue("tmp_path") / f"{model}.svg"
        assert Main(("plot", "--project", str(project[0]), "--model", model, *options, "--output", str(output))) == 0
        assert "<svg" in output.read_text(encoding="utf-8")
