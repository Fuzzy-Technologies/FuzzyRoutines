# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check both rule-audit narratives, rational controls and plotted SVG coordinates."""

import re
import runpy
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
TOOL = runpy.run_path(str(ROOT / "tools/generate_rule_audit_figures.py"))
CONTENT = ROOT / "docs/site/content"
FIGURES = CONTENT / "en/assets/figures"


def _Reference(i, j, minimum):
    """Use integer eighths and the product model's simplified affine output."""

    if minimum:
        weights = (8 - max(i, j), min(8 - i, j), min(i, 8 - j), min(i, j))
        value = Fraction(8 * weights[0] + weights[1] + 7 * weights[2], 8 * sum(weights))

        return tuple(Fraction(w, 8) for w in weights), value

    weights = ((8-i)*(8-j), (8-i)*j, i*(8-j), i*j)

    return tuple(Fraction(w, 64) for w in weights), Fraction(64 - i - 7*j, 64)


def _Cells(source):
    """Read each rectangle and the visible value printed at its centre."""

    tree = ElementTree.fromstring(source)
    assert tree.attrib["role"] == "img"

    for label in tree.attrib["aria-labelledby"].split():
        assert tree.find(f".//*[@id='{label}']").text

    result = {}

    for parent in tree.iter("{http://www.w3.org/2000/svg}g"):
        for cell, label in zip(parent, list(parent)[1:]):
            if cell.tag.endswith("}rect"):
                name = cell.attrib["id"]
                assert name not in result
                x, y = int(cell.attrib["x"]), int(cell.attrib["y"])
                assert int(label.attrib["x"]) == x + int(cell.attrib["width"]) // 2
                assert int(label.attrib["y"]) == y + 24
                result[name] = (x, y, label.text, cell.attrib["fill"])

    return result


def _CheckSquare(report, minimum, weights, outputs, steps):
    """Assert all plotted cells, traces, counts and both analytical maxima."""

    key = "min" if minimum else "product"
    xAxis, yAxis = report.inputSensitivity
    assert (xAxis.eligiblePairCount, yAxis.eligiblePairCount, yAxis.violatingPairCount) == (72, 72, 0)
    assert tuple(item.ruleId for item in report.ruleCoverage) == ("LL", "LH", "HL", "HH")
    assert all(item.firedSampleCount == 64 and item.evaluatedSampleCount == 81 for item in report.ruleCoverage)
    rises = []

    for j in range(9):
        for i in range(9):
            site = 9*i + j
            row = report.samples[site]
            grades, expected = _Reference(i, j, minimum)
            assert row.sampleId == site and row.inputs == (("x", Fraction(i, 8)), ("y", Fraction(j, 8)))
            assert row.firingStrengths == grades and abs(row.output - expected) < 3e-16
            x, y = 60 + i*40, 372 - j*40
            assert outputs[f"{key}-{site}"][:3] == (x, y, f"{row.output:.2f}")

            if minimum:
                for rule, value in zip(("LL", "LH", "HL", "HH"), grades, strict=True):
                    assert weights[f"{rule}-{site}"][:3] == (x, y, str(8 * value))

            if i < 8:
                delta = _Reference(i + 1, j, minimum)[1] - expected
                highlight = delta > 0

                if highlight:
                    rises.append((site, site + 9, delta))

                assert steps[f"{key}-{site}-{site + 9}"] == (
                    x + 20, y, str(320*delta) if highlight else "·", "#902840" if highlight else "#e7eff6",
                )

    assert xAxis.violatingPairCount == len(rises) == (6 if minimum else 0)

    if minimum:
        witness = xAxis.witness
        a, b = witness.leftSampleId, witness.rightSampleId
        assert (a, b) in {(64, 73), (7, 16)}
        assert (witness.leftOutput, witness.rightOutput) == (report.samples[a].output, report.samples[b].output)
        assert abs(witness.wrongWayStep - Fraction(13, 320)) < 3e-16

    else:
        assert xAxis.witness is None and xAxis.largestWrongWayStep == 0

    return rises


def _CheckTable(page, rises):
    """Check all six pairs against the exact bilingual non-visual alternative."""

    rows = [line.strip("|").split("|") for line in page.splitlines() if line.startswith("| ") and "→" in line]

    for columns, (a, b, delta) in zip(rows, rises, strict=True):
        i, j = divmod(a, 9)
        left, first = _Reference(i, j, True)
        right, second = _Reference(i + 1, j, True)
        vectors = " → ".join(",".join(str(8*w) for w in grades) for grades in (left, right))
        assert [value.strip() for value in columns] == [
            str(j), f"{i} → {i+1}", f"{a} → {b}", vectors, f"{first} → {second}", str(delta),
        ]


def test_RuleAuditGuidesReproduceExactCellsAndTraces():
    """Execute both language examples and reproduce every diagram using their reports."""

    gaps = TOOL["GapReport"]()
    expected = TOOL["RenderFigures"](TOOL["Square"]("logic"), TOOL["Square"]("algebraic"), gaps)

    for language in ("en", "ru"):
        guide = CONTENT / language / "guides/rule-audit.md"
        page = guide.read_text(encoding="utf-8")
        code = page.split("```python\n", 1)[1].split("```", 1)[0]
        scope = {}
        exec(compile(code, str(guide), "exec"), scope)  # noqa: S102 - Execute the two repository-owned guide examples.
        minimum, algebraic = scope["minimum"], scope["algebraic"]
        generated = TOOL["RenderFigures"](minimum, algebraic, gaps)
        assert generated == expected

        for name, data in generated.items():
            path = FIGURES / f"{name}.svg"
            assert path.read_bytes() == data
            links = re.findall(rf"\]\(([^)]+/{name}\.svg)\)", page)
            assert len(links) == 2 and all((guide.parent / link).resolve() == path for link in links)

        weights, outputs, steps = (_Cells(generated[f"rule-audit-{kind}"]) for kind in ("firing", "output", "steps"))
        assert (len(weights), len(outputs), len(steps)) == (324, 162, 151)
        rises = _CheckSquare(minimum, True, weights, outputs, steps)
        assert [(a.sampleId, b.sampleId) for a, b in scope["steps"]] == [(a, b) for a, b, _ in rises]
        _CheckSquare(algebraic, False, weights, outputs, steps)
        _CheckTable(page, rises)
        assert "/issues/409" in page and "advanced-workflows" in page and "examples/rule_audit_project.json" in page


def test_GapStripUsesRealRowsAndMissingOutputsBlockBothEdges():
    """Retain numerical underflow and zero separately and never draw across a missing site."""

    gaps = TOOL["GapReport"]()
    assert [row.status for row in gaps.samples] == ["ok", "no-firing", "ok", "numerical", "ok", "ok", "invalid"]
    axis, = gaps.inputSensitivity
    assert axis.eligiblePairCount == axis.violatingPairCount == 1
    assert (axis.witness.leftSampleId, axis.witness.rightSampleId) == (4, 5)
    minimum = TOOL["Square"]("logic")
    samples = list(minimum.samples)
    samples[15] = replace(samples[15], status="numerical", output=None)
    withGap = replace(minimum, samples=tuple(samples))
    rendered = TOOL["RenderFigures"](minimum, TOOL["Square"]("algebraic"), gaps)
    steps = _Cells(rendered["rule-audit-steps"])

    for index, value in enumerate(("0", "no-firing", "1/4", "numerical", "1/2", "5/8", "invalid")):
        assert steps[f"gap-{index}"][:3] == (96 + 110*index, 523, value)

    panel = TOOL["_Panel"](withGap, "min", "gap", 0, 0, steps=True)
    assert panel.count(">×</text>") == 2
    assert all(f'id="min-{a}-{b}"' in panel for a, b in ((6, 15), (15, 24)))
