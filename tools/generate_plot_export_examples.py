# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Generate and verify scientific plot guide assets from the installed plot extra."""

import argparse
import os
import re
import sys
from collections.abc import Callable
from contextlib import ExitStack
from importlib import import_module as ImportModule
from importlib.metadata import version
from math import isclose, isnan
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

import fuzzyroutines
from fuzzyroutines import plotting as MembershipPlots
from fuzzyroutines import response_plots as ResponsePlots
from fuzzyroutines import rule_plots as RulePlots

_ROOT = Path(__file__).resolve().parents[1]
_ASSETS = {
    "membership.svg": "plot-export-scale.svg",
    "observation.svg": "plot-export-observation.svg",
    "rules.svg": "plot-export-rules.svg",
    "rules-mobile.svg": "plot-export-rules-mobile.svg",
    "curve.svg": "plot-export-curve.svg",
    "heatmap.png": "plot-export-heatmap.png",
}
_SVG_LICENSE = (
    b"<!--\nSPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies\n"
    b"SPDX-License-Identifier: Apache-2.0\n-->\n"
)


def _Recipes(locale: str) -> tuple[str, ...]:
    """Read the runnable Python blocks of the specified plot export guide."""

    page = _ROOT / f"docs/site/content/{locale}/guides/plot-export.md"

    return tuple(re.findall(r"^```python\n(.*?)^```\s*$", page.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL))


def _Svg(text: bytes, required: tuple[bytes, ...]) -> bytes:
    """Verify rendered labels and normalize source whitespace and license metadata."""

    if not text.startswith(b"<?xml") or any(item not in text for item in required):
        raise ValueError(f"SVG did not contain the expected rendered evidence: {required!r}")

    normalized = b"\n".join(line.rstrip() for line in text.splitlines()) + b"\n"
    firstLine = normalized.index(b"\n") + 1

    return normalized[:firstLine] + _SVG_LICENSE + normalized[firstLine:]


def _ValidateSeries(lines: list[dict[str, list[Any]]], heatmap: list[Any], scale: Any) -> None:
    """Compare rendered coordinates, grades and masks against the source examples."""

    scaleLines, observationLines, ruleLines, responseLines = lines

    for index, term in enumerate(scale.terms):
        path = scaleLines[f"series-{index}-path-0"][0]
        expected = tuple(term.fuzzySet.Membership(x) for x in path.get_xdata())
        _CheckValues(path.get_ydata(), expected)

    expectedCurves = ((0, 1, 0.5, 0, 0), (0, 0, 0.5, 1, 0))

    for index, expected in enumerate(expectedCurves):
        path = observationLines[f"series-{index}-path-0"][0]
        _CheckValues(path.get_xdata(), (0, 10, 20, 30, 40))
        _CheckValues(path.get_ydata(), expected)

    for artistId in ("rule-0-activated-path-0", "rule-1-activated-path-0", "aggregate-path-0"):
        standard, mobile = ruleLines[artistId]
        expected = tuple(
            0 if artistId.startswith("rule-1") else min(0.5, 1 - 2 * abs(x - 0.5))
            for x in standard.get_xdata()
        )
        _CheckValues(standard.get_ydata(), expected)
        _CheckValues(mobile.get_xdata(), standard.get_xdata())
        _CheckValues(mobile.get_ydata(), expected)

    curve = responseLines["response-curve"][0]
    expectedResponse = (float("nan"), *(0.75 * index / 20 + 0.25 * 0.25 for index in range(1, 21)))
    _CheckValues(curve.get_ydata(), expectedResponse)
    matrix, = heatmap
    expectedMatrix = tuple(
        (float("nan"), *(0.75 * column / 20 + 0.25 * row / 10 for column in range(1, 21)))
        for row in range(11)
    )

    for actual, expected in zip(matrix, expectedMatrix, strict=True):
        _CheckValues(actual, expected)


def _CheckValues(actual: Any, expected: Any) -> None:
    """Compare binary plotting coordinates with analytical values and exact masks."""

    for value, reference in zip(actual, expected, strict=True):
        if not (isnan(value) if isnan(reference) else isclose(value, reference, rel_tol=0, abs_tol=1e-12)):
            raise ValueError(f"rendered value {value!r} differs from source value {reference!r}")


def _CaptureExports() -> dict[str, bytes]:
    """Execute the guide and retain the actual exports before temporary cleanup."""

    recipes = _Recipes("en")

    if len(recipes) != 4 or recipes != _Recipes("ru"):
        raise ValueError("The four EN/RU plot export recipes must agree")

    published: dict[str, bytes] = {}
    plots: list[dict[str, list[Any]]] = [{} for _ in recipes]
    heatmap: list[Any] = []
    scopes: list[dict[str, Any]] = []
    axesClass = ImportModule("matplotlib.axes").Axes
    originalPlot = axesClass.plot
    originalImage = axesClass.imshow

    def Capture(exporter: Callable[..., Path]) -> Callable[..., Path]:
        """Read each actual exported file while its documented path exists."""

        def Save(*arguments: Any, **options: Any) -> Path:
            """Run the installed exporter and capture its returned bytes."""

            output = exporter(*arguments, **options)

            if output.name in published or output.name not in _ASSETS:
                raise ValueError(f"unexpected documentation export: {output.name}")

            published[output.name] = output.read_bytes()

            return output

        return Save

    def Plot(axis: Any, *arguments: Any, **options: Any) -> Any:
        """Record tagged data series from the real Matplotlib artists."""

        artists = originalPlot(axis, *arguments, **options)
        artistId = options.get("gid")

        if artistId:
            plots[len(scopes) - 1].setdefault(artistId, []).extend(artists)

        return artists

    def Image(axis: Any, values: Any, *arguments: Any, **options: Any) -> Any:
        """Capture the numeric response grid before Matplotlib maps cells to colors."""

        if options.get("gid") == "response-heatmap":
            heatmap.append(values)

        return originalImage(axis, values, *arguments, **options)

    with ExitStack() as stack:
        stack.enter_context(patch.object(MembershipPlots, "ExportMembershipPlot", Capture(MembershipPlots.ExportMembershipPlot)))
        stack.enter_context(patch.object(RulePlots, "ExportRulePlot", Capture(RulePlots.ExportRulePlot)))
        stack.enter_context(patch.object(ResponsePlots, "ExportResponsePlot", Capture(ResponsePlots.ExportResponsePlot)))
        stack.enter_context(patch.object(axesClass, "plot", Plot))
        stack.enter_context(patch.object(axesClass, "imshow", Image))

        for blockNumber, recipe in enumerate(recipes, 1):
            scope: dict[str, Any] = {}
            scopes.append(scope)
            exec(compile(recipe, f"plot-export.md Python block {blockNumber}", "exec"), scope)  # noqa: S102

    if published.keys() != _ASSETS.keys():
        raise ValueError("The guide did not produce the expected set of exports")

    _ValidateSeries(plots, heatmap, scopes[0]["scale"])

    return published


def Main(arguments: list[str] | None = None) -> int:
    """Write or verify the exact set of displayed plot assets from an installed package."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare generated assets without writing files")
    options = parser.parse_args(arguments)
    packageOrigin = Path(fuzzyroutines.__file__).resolve()

    if not __debug__ or not packageOrigin.is_relative_to(Path(sys.prefix).resolve()):
        parser.exit(1, "Use an installed FuzzyRoutines package and enable assertions.\n")

    with TemporaryDirectory() as configuration, patch.dict(os.environ, {"MPLCONFIGDIR": configuration}):
        figures = _CaptureExports()

    checks = {
        "membership.svg": (b"Normalized coordinate x", b"Membership grade"),
        "observation.svg": (b"No match", b"5 samples", b'id="observation-line"', b'id="alpha-threshold"'),
        "rules.svg": (b"adjust (Adjust)", b"reserve (Reserve)", b'id="centroid"'),
        "rules-mobile.svg": (b"adjust (Adjust)", b"reserve (Reserve)", b'id="centroid"'),
        "curve.svg": (b"Signal (mV)", b"Response (mA)", b'id="response-undefined"'),
    }
    destination = _ROOT / "docs/site/content/en/assets/figures"

    for name, fileName in _ASSETS.items():
        data = _Svg(figures[name], checks[name]) if name.endswith(".svg") else figures[name]
        target = destination / fileName

        if options.check:
            if not target.is_file() or target.read_bytes() != data:
                parser.exit(1, f"Plot guide asset is missing or stale: {target}\n")

        else:
            target.write_bytes(data)

    print(f"Verified {len(_ASSETS)} plots with FuzzyRoutines {version('FuzzyRoutines')} and Matplotlib {version('matplotlib')}.")

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
