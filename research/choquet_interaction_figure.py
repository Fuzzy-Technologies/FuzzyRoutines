# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Generate or check the shared Choquet interaction SVG from exact scores."""

import argparse
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape as Escape

from fuzzyroutines.capacities import TwoAdditiveCapacity
from fuzzyroutines.choquet import EvaluateChoquet, EvaluateTwoAdditiveChoquet

_ROOT = Path(__file__).resolve().parents[1]
_LABELS = (
    "Choquet score as the pair coefficient changes", "Pair coefficient", "Choquet score",
    "Inputs stay at 0.8 and 0.2. The normalized score falls from 0.62 to 0.44 as the pair coefficient rises from −0.30 to 0.30.",
)


def ComputePoints() -> tuple[tuple[Fraction, Fraction], ...]:
    """Verify five exact points against both implementations and the reference line."""

    criteria = ("a", "b")
    grades = {"a": Fraction(4, 5), "b": Fraction(1, 5)}
    points = []

    for interaction in (Fraction(-3, 10), Fraction(-3, 20), Fraction(), Fraction(3, 20), Fraction(3, 10)):
        capacity = TwoAdditiveCapacity(criteria, {
            "a": Fraction(11, 20) - interaction / 2, "b": Fraction(9, 20) - interaction / 2,
        }, (("a", "b", interaction),))
        direct = EvaluateTwoAdditiveChoquet(capacity, grades)
        level = EvaluateChoquet(capacity, grades)
        expected = Fraction(53, 100) - Fraction(3, 10) * interaction

        if direct.value != expected or level.value != expected:
            raise ArithmeticError(f"interaction {interaction} does not match the analytical score")

        points.append((interaction, expected))

    return tuple(points)


def _Label(value: Fraction, digits: int = 2) -> str:
    """Format the shared chart ticks with a decimal point and a minus sign."""

    return f"{float(value):.{digits}f}".replace("-", "−")


def RenderFigure(points: tuple[tuple[Fraction, Fraction], ...]) -> str:
    """Render exact plot points to an accessible, deterministic text SVG."""

    title, xLabel, yLabel, description = (Escape(label) for label in _LABELS)
    xStart, yBottom = 100, 278
    plotWidth, plotHeight = 560, 204
    xMin, xSpan = Fraction(-3, 10), Fraction(3, 5)
    yMin, ySpan = Fraction(2, 5), Fraction(3, 10)
    grid: list[str] = []

    for tick in (Fraction(2, 5), Fraction(1, 2), Fraction(3, 5), Fraction(7, 10)):
        y = yBottom - round(plotHeight * (tick - yMin) / ySpan)
        grid.extend((f'  <path d="M{xStart} {y}h{plotWidth}" stroke="#d8e2ee"/>',
                     f'  <text x="88" y="{y + 5}" text-anchor="end">{_Label(tick, 1)}</text>'))

    marks: list[str] = []
    coordinates = []

    for interaction, score in points:
        x = xStart + round(plotWidth * (interaction - xMin) / xSpan)
        y = yBottom - round(plotHeight * (score - yMin) / ySpan)
        labelX = max(x, xStart + 28)
        coordinates.append(f"{x},{y}")
        marks.extend((
            f'  <circle cx="{x}" cy="{y}" r="5" fill="#125997"/>',
            f'  <text x="{labelX}" y="{y - 14}" text-anchor="middle">{_Label(score, 3)}</text>',
            f'  <text x="{x}" y="{yBottom + 25}" text-anchor="middle">{_Label(interaction)}</text>',
        ))

    return "\n".join((
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 352" role="img" aria-labelledby="title description">',
        '  <!-- SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies -->',
        '  <!-- SPDX-License-Identifier: Apache-2.0 -->',
        f'  <title id="title">{title}</title>',
        f'  <desc id="description">{description}</desc>',
        '  <rect width="720" height="352" fill="#ffffff"/>',
        '  <g font-family="system-ui, sans-serif" font-size="15" fill="#162c42">',
        f'  <text x="360" y="39" text-anchor="middle" font-size="21" font-weight="600">{title}</text>',
        *grid,
        f'  <path d="M{xStart} {yBottom - plotHeight}v{plotHeight}h{plotWidth}" stroke="#486078" fill="none"/>',
        f'  <polyline points="{" ".join(coordinates)}" fill="none" stroke="#125997" stroke-width="3"/>',
        *marks,
        f'  <text x="380" y="333" text-anchor="middle">{xLabel}</text>',
        f'  <text transform="translate(32 176) rotate(-90)" text-anchor="middle">{yLabel}</text>',
        '  </g>',
        '</svg>',
        '',
    ))


def Main(arguments: list[str] | None = None) -> int:
    """Generate one SVG from exact data or compare the committed bytes."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare the generated SVG bytes without writing files")
    options = parser.parse_args(arguments)
    points = ComputePoints()

    target = _ROOT / "docs/site/content/en/assets/figures/choquet-interaction.svg"
    rendered = RenderFigure(points).encode("utf-8")

    if options.check:
        if not target.is_file() or target.read_bytes() != rendered:
            parser.exit(1, f"SVG is missing or stale: {target}\n")

    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(rendered)

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
