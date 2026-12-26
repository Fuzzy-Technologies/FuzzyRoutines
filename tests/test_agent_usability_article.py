# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check the editorial pilot figure, summary tables and independent public example."""

import json
import random
import re
import runpy
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

_ARTICLE = Path(__file__).resolve().parents[1] / "docs" / "api-evaluation"
_SVG = {"s": "http://www.w3.org/2000/svg"}


def test_BilingualPilotTablesAndSvgMatchSanitizedEvidence() -> None:
    """Keep the shared timings, balanced order, scores and figure in agreement."""

    report = json.loads((_ARTICLE / "agent-usability-pilot-data.json").read_bytes())
    rows = report["rows"]
    firstPair = random.Random(report["pairOrderSeed"]).sample(["base", "new"], 2)
    assert [row["version"] for row in rows] == firstPair + firstPair[::-1], "Replay the reported block reversal"
    assert len(rows) == 4 and all(row["score"] == 5 < report["requiredScore"] for row in rows), "No session met the rubric"
    assert report["totalModelTokens"] is None and report["secondsToPassingSolution"] is None, "Missing measurements remain unknown"
    assert [(row["failedImports"], row["attempts"], row["reportedImplementationReads"]) for row in rows] == [
        (0, 1, 0), (0, 1, 0), (0, 1, 0), (1, 1, 0),
    ], "Preserve the reported exception and exploration counts"

    for locale, names in (("en", {"base": "Baseline", "new": "Candidate"}), ("ru", {"base": "Базовая", "new": "Кандидат"})):
        article = (_ARTICLE / f"agent-usability-pilot.{locale}.md").read_text(encoding="utf-8")
        actual = [[cell.strip() for cell in row.strip("|").split("|")] for row in article.splitlines() if re.match(r"^\| [AB] +\|", row)]
        expected = [[
            row["pair"], names[row["version"]], str(row["order"]), f"{row['discoverySeconds']:.2f}",
            f"{row['verifiedCalculationSeconds']:.2f}", str(row["failedImports"]), str(row["toolOutputTokens"]),
            str(row["attempts"]), str(row["reportedImplementationReads"]), f"{row['score']}/{report['requiredScore']}",
        ] for row in rows]
        assert actual == expected, f"The {locale} article must reproduce the shared table"

    completed = subprocess.run(
        (sys.executable, "-I", str(_ARTICLE / "render_agent_usability_pilot.py")),
        check=True, capture_output=True, text=True, timeout=30,
    )
    assert not completed.stderr and completed.stdout == (_ARTICLE / "agent-usability-pilot.svg").read_text(encoding="utf-8"), (
        "Regenerate the checked-in figure with an isolated standard-library interpreter"
    )
    figure = ElementTree.fromstring(completed.stdout)
    labels = {item.text for item in figure.findall(".//s:text", _SVG)}
    assert {f"{row['verifiedCalculationSeconds']:.2f} s" for row in rows} <= labels, "Plot every observed numerical endpoint"
    assert "Both sessions reached 6/6 in 0 of 2 pairs." in labels, "Identify the absence of qualifying paired timings"


def test_PublicGlossExampleChecksHandCalculatedGrades(capsys) -> None:
    """Run the unrelated public example and verify its exact fractions and abstention."""

    runpy.run_path(str(_ARTICLE / "agent_usability_example.py"), run_name="__main__")
    out, err = capsys.readouterr()
    assert not err and json.loads(out) == {
        "abstained": True, "gloss": 18, "grades": ["1/2", "1/3"], "selected": ["matte"],
        "threshold": "1/2", "zeroCoverageAt": 0,
    }, "The publication example must remain independent of private pilot material"
