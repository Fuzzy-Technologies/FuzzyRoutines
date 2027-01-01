# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Frozen hand controls, closed-prefix stability and the shared diagram for the temporal fixture."""

import json
import runpy
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "examples/temporal_phases.py"
EXAMPLE = runpy.run_path(str(SCRIPT))
FIXTURE = json.loads(SCRIPT.with_suffix(".json").read_bytes())
FIGURES = ROOT / "docs/site/content/en/assets/figures"


def test_FrozenObservationsAndScoresAgreeWithSensorCycle():
    """Confirm hand-calculated positive phase grades in eighths and exact sensor replay."""

    reports = EXAMPLE["Replay"]()
    positive = reports["positive"]
    sensor = reports["sensor"]
    assert tuple(sensor["windows"]) == ("idle", "load rising", "flow falling", "flow steady", "flow returning")
    assert tuple(sensor["windows"].values()) == tuple(positive["windows"].values())
    assert sensor["matches"] == positive["matches"] == [
        {"start": 0, "end": 9, "minutes": 9, "ids": list("ABCDEFGHIJ")},
    ]
    assert positive["runs"] == [{"ids": ["E", "F"], "minutes": 1}]
    assert positive["stress"]["share"] == Fraction(9, 20)
    assert positive["stress"]["score"] == 0
    expected = ((8, 7, 7), (8, 8, 8), (8, 6, 6), (8, 7, 7), (7, 6, 5))

    for (a, b, q), row in zip(expected, positive["windows"].values(), strict=True):
        assert row["grades"] == [Fraction(a, 8), Fraction(b, 8)]
        assert row["share"] == Fraction(a+b, 16) and row["score"] == Fraction(q, 8)
        assert row["support"] == 2 and row["coverage"] == 1

    backward = reports["reversed"]
    assert backward["stress"]["grades"] == positive["stress"]["grades"][::-1]
    assert backward["stress"]["share"] == positive["stress"]["share"] and backward["longestRun"] == 2
    assert backward["matches"] == [] and backward["status"] == "no-match"


def test_HighStressDoesNotSupplyDirectionOrContinuousDuration():
    """Hold high stress fixed and compare equal means with different run structures."""

    reports = EXAMPLE["Replay"]()
    up, down = reports["high-up"], reports["high-down"]
    assert up["stress"] == down["stress"] and up["stress"]["share"] == Fraction(7, 8)
    assert up["windows"]["decline"]["score"] == down["windows"]["recovery"]["score"] == 0
    assert up["windows"]["recovery"]["score"] == down["windows"]["decline"]["score"] == 1
    clustered, alternating = reports["clustered"], reports["alternating"]
    assert clustered["stress"]["share"] == alternating["stress"]["share"] == Fraction(13, 16)
    assert clustered["runs"] == [{"ids": list("ABCDE"), "minutes": 4}]
    assert alternating["runs"] == [{"ids": [key], "minutes": 0} for key in "ACEGI"]


def test_MissingSpanWarmupAndCoverageGateRemainVisible():
    """Verify support loss on required grades and the first valid difference after warm-up."""

    report = EXAMPLE["Replay"]()["incomplete"]
    stress = report["stress"]
    assert stress["share"] == Fraction(23, 48) and stress["coverage"] == Fraction(3, 5)
    assert (stress["masked"], stress["missing"], stress["support"]) == (2, 2, 6)
    assert stress["score"] is None and report["status"] == "insufficient" and not report["matches"]
    windows = list(report["windows"].values())
    assert [row["support"] for row in windows] == [0, 1, 1, 1, 2]
    assert [row["share"] for row in windows] == [None, 1, 1, Fraction(7, 8), Fraction(13, 16)]
    assert [row["score"] for row in windows] == [None, None, None, None, Fraction(5, 8)]
    assert [key for row in windows for key in row["ids"]] == list("ABCDEFGHIJ")
    assert windows[0]["masked"] == 2 and windows[1]["grades"] == [None, 1]
    assert report["runs"] == [{"ids": ["E"], "minutes": 0}]
    rows = EXAMPLE["Readings"](FIXTURE, "incomplete")
    boundary = EXAMPLE["Analyze"](rows[2:6])["stress"]
    assert boundary["coverage"] == Fraction(3, 4) and boundary["score"] == Fraction(1, 3)


def test_AppendingFutureReadingsDoesNotReviseCompletedEvidence():
    """Append a full second cycle and check every closed block and earlier completed match."""

    analyze = EXAMPLE["Analyze"]
    suffix = tuple((key.lower(), minute+10, *tail) for key, minute, *tail in EXAMPLE["Readings"](FIXTURE, "positive"))

    for name in FIXTURE["cases"]:
        rows = EXAMPLE["Readings"](FIXTURE, name)
        extended = analyze(rows + suffix)
        assert extended["matches"][-1] == {"start": 10, "end": 19, "minutes": 9, "ids": list("abcdefghij")}

        for end in range(1, 11):
            prefix = analyze(rows[:end])
            assert len(prefix["windows"]) == end // 2
            assert prefix["windows"].items() <= extended["windows"].items()
            assert prefix["matches"] == [entry for entry in extended["matches"] if entry["end"] < end]


def test_SharedTimelineReproducesTheSourceCoordinatesAndWindowCounts(tmpPath):
    """Check all plotted input nodes, support labels and the direct script verification mode."""

    reports = EXAMPLE["Replay"]()
    directory = tmpPath / "figures"
    output = str(directory)
    main = EXAMPLE["Main"]
    main(["--figures", output])
    main(["--figures", output, "--check"])

    name = "temporal-phases.svg"
    assert list(directory.iterdir()) == [directory / name]
    assert list(FIGURES.glob("temporal-phases*.svg")) == [FIGURES / name]
    blob = (FIGURES / name).read_bytes()
    assert blob == (directory / name).read_bytes() == EXAMPLE["Figure"](reports)
    diagram = ElementTree.fromstring(blob)
    namespace = "{http://www.w3.org/2000/svg}"
    assert diagram.attrib["role"] == "img" and diagram.findtext(namespace + "desc")
    sites = [(int(node.get("cx")), int(node.get("cy"))) for node in diagram.iter(namespace + "circle")]
    assert sites == [(181+78*i, 248-16*tick) for i, tick in enumerate((0, 1, 3, 5, 8, 7, 5, 4, 2, 1))]
    labels = {(node.get("x"), node.get("y")): node.text for node in diagram.iter(namespace + "text")}
    assert [labels[str(220+156*i), "351"] for i in range(5)] == ["0/2", "1/2", "1/2", "1/2", "2/2"]
    assert labels["71", "274"] == "Minute"

    for locale in ("en", "ru"):
        guide = ROOT / f"docs/site/content/{locale}/guides/temporal-phases.md"
        image = guide.read_text(encoding="utf-8").split("[![", 1)[1].splitlines()[0]
        source, target = image.split("](", 1)[1].split(")](")
        assert (guide.parent / source).resolve() == FIGURES / name
        assert target == source + ")"

    (directory / name).write_bytes(b"stale")

    with pytest.raises(SystemExit) as failure:
        main(["--figures", output, "--check"])

    assert failure.value.code == 2
