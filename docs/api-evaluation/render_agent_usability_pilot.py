# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Render the sanitized paired pilot timings as a deterministic SVG on stdout."""

import json
from pathlib import Path

_DATA = Path(__file__).with_name("agent-usability-pilot-data.json")
_STYLES = {
    "base": ("#254e73", "Baseline 2.1.0"),
    "new": ("#007b72", "2.2.0 candidate"),
}


def _X(seconds: float) -> float:
    """Map one duration to a common zero-based time axis."""

    return 102 + 10 * seconds


def _Point(version: str, x: float, y: int) -> str:
    """Use distinct shapes as well as color to identify the wheel."""

    color, _ = _STYLES[version]

    if version == "base":
        return f'<circle cx="{x:.2f}" cy="{y}" r="6" fill="{color}"/>'

    return f'<path d="M {x:.2f} {y - 7} l 7 7 -7 7 -7 -7 z" fill="{color}"/>'


def Render(data: dict) -> str:
    """Plot time to the numerical endpoint while displaying the rubric outcome."""

    rows = data["rows"]
    pairs = tuple(dict.fromkeys(row["pair"] for row in rows))
    required = data["requiredScore"]
    passingPairs = sum(all(row["score"] == required for row in rows if row["pair"] == pair) for pair in pairs)
    observedScores = ", ".join(f"{score}/{required}" for score in sorted({row["score"] for row in rows}))
    axisEnd = _X(65)
    lines = [
        '<!-- SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies -->',
        '<!-- SPDX-License-Identifier: Apache-2.0 -->',
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 784 287" role="img" aria-labelledby="title description">',
        '<title id="title">Time to verified calculation in the FuzzyRoutines pilot</title>',
        f'<desc id="description">{len(pairs)} pairs of self-reported numerical timings. Observed scores: {observedScores}.</desc>',
        '<rect width="784" height="287" fill="#fff"/>',
        '<g font-family="system-ui, sans-serif" fill="#172a3a" font-size="13">',
        '<text x="24" y="36" font-size="22" font-weight="700">Time to verified calculation</text>',
    ]

    for version, x in (("base", 34), ("new", 180)):
        lines.append(_Point(version, x, 63))
        lines.append(f'<text x="{x + 12}" y="68">{_STYLES[version][1]}</text>')

    for tick in range(0, 61, 10):
        x = _X(tick)
        lines.append(f'<path d="M {x:.0f} 84 V 202" stroke="#dce4e9"/>')
        lines.append(f'<text x="{x:.0f}" y="222" text-anchor="middle">{tick}</text>')

    for pair, y in zip(pairs, (109, 172), strict=True):
        selected = sorted((row for row in rows if row["pair"] == pair), key=lambda row: row["version"])
        baseline, candidate = selected
        start, end = (_X(row["verifiedCalculationSeconds"]) for row in selected)
        lines.append(f'<text x="24" y="{y + 5}" font-weight="700">Pair {pair}</text>')
        lines.append(f'<path d="M {start:.2f} {y} H {end:.2f}" stroke="#627581" stroke-width="2"/>')

        for row, x, labelY in ((baseline, start, y - 11), (candidate, end, y + 22)):
            seconds = row["verifiedCalculationSeconds"]
            lines.append(_Point(row["version"], x, y))
            lines.append(f'<text x="{x:.2f}" y="{labelY}" text-anchor="middle">{seconds:.2f} s</text>')

    lines.extend((
        f'<path d="M 102 202 H {axisEnd:.0f}" stroke="#627581"/>',
        '<text x="427" y="245" text-anchor="middle">Seconds from first probe (self-reported)</text>',
        f'<text x="24" y="269" fill="#425663">Both sessions reached {required}/{required} in {passingPairs} of {len(pairs)} pairs.</text>',
        '</g>', '</svg>',
    ))

    return "\n".join(lines) + "\n"


def Main() -> None:
    """Load adjacent published measurements and emit one SVG document."""

    print(Render(json.loads(_DATA.read_text(encoding="utf-8"))), end="")


if __name__ == "__main__":
    Main()
