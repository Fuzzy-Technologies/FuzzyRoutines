# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Generate or check the rule audit guide's deterministic, text-labelled SVGs.

Use the installed scalar API. No plotting backend, fonts or external data
files are needed to reproduce the coordinates, labels and colours.
"""

import argparse
import json
from fractions import Fraction
from itertools import product
from pathlib import Path

from fuzzyroutines import (
    ContinuousUniverse,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
)
from fuzzyroutines.inference import (
    AffineConsequent,
    AllOf,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.rule_audits import AuditRules

_UNIT = ContinuousUniverse(0, 1, True, True)
_AXIS = tuple(Fraction(index, 8) for index in range(9))
_INK = "#142e48"
_SCALE = ("#f0f5fa", "#d9eff5", "#b2e1ea", "#85cede", "#51b5cf", "#19718e", "#095571", "#063e61", "#112e50")
_PITCH = 40


def Square(family):
    """Run the four unit-weight rules in low-low through high-high order."""

    terms = tuple(LinguisticTerm(name, ScalarFuzzySet(_UNIT, grade)) for name, grade in (
        ("L", lambda x: 1 - x), ("H", lambda x: x),
    ))
    rules = tuple(
        SugenoRule(x + y, AllOf((TermCondition("x", x), TermCondition("y", y))), ConstantConsequent(value))
        for (x, y), value in zip(product("LH", repeat=2), (1, 1/8, 7/8, 0), strict=True)
    )
    policy = InferencePolicy(TNormPolicy(family), SNormPolicy("logic"), NegationPolicy("standard"))
    model = SugenoModel(tuple(FuzzyVariable(name, terms) for name in ("x", "y")), rules, policy, _UNIT)

    return AuditRules(model, grid={"x": _AXIS, "y": _AXIS}, directions={"x": "nonincreasing", "y": "nonincreasing"})


def GapReport():
    """Exercise an uncovered point, weighted underflow and an out-of-domain row."""

    def Grade(x):
        """Underflow on multiplication by the rule weight only at the fourth site."""

        return {1/8: 0, 3/8: 5e-324}.get(x, 1)

    term = LinguisticTerm("active", ScalarFuzzySet(_UNIT, Grade))
    policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
    rule = SugenoRule("track", TermCondition("x", "active"), AffineConsequent(0, (("x", 1),)), 0.5)
    model = SugenoModel((FuzzyVariable("x", (term,)),), (rule,), policy, _UNIT)

    return AuditRules(model, grid={"x": (0, 1/8, 2/8, 3/8, 4/8, 5/8, 9/8)}, directions={"x": "nonincreasing"})


def _Text(x, y, label, size=16, color=_INK):
    """Place a centred, selectable numeric or fixed legend label."""

    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{label}</text>'


def _Cell(key, x, y, label, fill, ink):
    """Identify the plotted site or pair independently of its fill."""

    return (
        f'<rect id="{key}" x="{x}" y="{y}" width="38" height="38" rx="3" fill="{fill}"/>'
        + _Text(x + 19, y + 24, label, 14, ink)
    )


def _Panel(report, key, heading, xShift, yShift, rule=None, steps=False):
    """Plot nodes or adjacent pairs with increasing y upwards and x to the right."""

    width = 8 if steps else 9
    start = 80 if steps else 60
    parts = [
        f'<g id="{key}" transform="translate({xShift} {yShift})">',
        _Text(238, 30, heading, 21), _Text(29, 48, "8y"), _Text(430, 437, "8x"),
    ]

    for i in range(width):
        parts.append(_Text(start + _PITCH * i + 19, 437, i))

    for j in range(9):
        y = 52 + _PITCH * (8 - j)
        parts.append(_Text(start - 22, y + 25, j))

        for i in range(width):
            site = 9 * i + j
            row = report.samples[site]
            name = f"{key}-{site}"

            if steps:
                other = report.samples[site + 9]
                name += f"-{site + 9}"

                if row.output is None or other.output is None:
                    label, fill, ink = "×", "#ffedc5", _INK

                else:
                    delta = other.output - row.output
                    label, fill, ink = (round(320 * delta), "#902840", "white") if delta > 0 else ("·", "#e7eff6", _INK)

            else:
                value = row.output if rule is None else row.firingStrengths[rule]
                index = round(8 * value)
                label = f"{value:.2f}" if rule is None else index
                fill, ink = _SCALE[index], "white" if index >= 5 else _INK

            parts.append(_Cell(name, start + _PITCH * i, y, label, fill, ink))

    return "".join(parts) + "</g>"


def _Gaps(report):
    """Show scalar zero and each unavailable status explicitly without interpolation."""

    parts = [_Text(59, 515, "8x"), _Text(59, 547, "z")]
    colors = {"no-firing": "#fff0bc", "numerical": "#eedffa", "invalid": "#fadce2", "ok": "#d9eff5"}

    for index, row in enumerate(report.samples):
        x = 96 + 110 * index
        value = row.status if row.output is None else str(Fraction(row.output))
        parts.append(_Text(x + 53, 515, int(row.inputs[0][1] * 8)))
        parts.append(f'<rect id="gap-{index}" x="{x}" y="523" width="106" height="36" rx="4" fill="{colors[row.status]}"/>')
        parts.append(_Text(x + 53, 547, value))

    return "".join(parts)


def _Svg(title, description, layers, height):
    """Give each shared diagram a title, description and stable source licence."""

    body = "\n".join(layers)

    return f"""<!-- SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0 -->
<svg xmlns="http://www.w3.org/2000/svg" width="920" height="{height}" viewBox="0 0 920 {height}"
 role="img" aria-labelledby="title description">
<title id="title">{title}</title>
<desc id="description">{description}</desc>
<rect width="920" height="{height}" fill="white"/>
<g font-family="sans-serif" text-anchor="middle">
{body}
</g></svg>
""".encode()


def RenderFigures(minimum, algebraic, gaps):
    """Use the recorded weights and outputs of the two audits for all three maps."""

    pairs = (("min", minimum), ("product", algebraic))
    weights = [
        _Panel(minimum, item.ruleId, f"{item.ruleId} · 8w · min", 460 * (k % 2), 455 * (k // 2), rule=k)
        for k, item in enumerate(minimum.ruleCoverage)
    ]
    outputs = [_Panel(report, key, f"{key} · z", 460 * k, 0) for k, (key, report) in enumerate(pairs)]
    steps = []

    for k, (key, report) in enumerate(pairs):
        axis = report.inputSensitivity[0]
        heading = f"{key} · 320Δz · {axis.violatingPairCount}/{axis.eligiblePairCount}"
        steps.append(_Panel(report, key, heading, 460 * k, 0, steps=True))

    steps.extend((_Text(460, 483, "Δz > 0   /   ·   Δz ≤ 0   /   ×   unavailable", 17), _Gaps(gaps)))

    return {
        "rule-audit-firing": _Svg("LL, LH, HL, HH · min", "8w > 0: 64/81 per rule. Axes: 8x, 8y.", weights, 910),
        "rule-audit-output": _Svg("Sugeno · min, product", "z in [0,1]. Both reach zero at (1,1).", outputs, 455),
        "rule-audit-steps": _Svg("Δz > 0 · min, product", "Six increases versus none. Gaps interrupt comparisons.", steps, 582),
    }


def Main(arguments=None):
    """Write all SVGs to a chosen directory or check existing bytes without writing."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, dest="outputDirectory", required=True)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args(arguments)
    figures = RenderFigures(Square("logic"), Square("algebraic"), GapReport())

    if not options.check:
        options.outputDirectory.mkdir(parents=True, exist_ok=True)

    for name, data in figures.items():
        path = options.outputDirectory / f"{name}.svg"

        if options.check:
            if not path.is_file() or path.read_bytes() != data:
                raise RuntimeError(f"stale or missing figure: {path}")

        else:
            path.write_bytes(data)

    print(json.dumps({"checked": options.check, "svgBytes": {name: len(data) for name, data in figures.items()}}))

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
