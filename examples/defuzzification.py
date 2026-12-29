# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Compare public defuzzification methods and reproduce a portable project."""

import argparse
import json
from collections.abc import Sequence
from fractions import Fraction
from math import isclose
from pathlib import Path
from typing import Literal

from fuzzyroutines import ContinuousUniverse, DiscreteUniverse, IntegrationDomain, LinguisticScale, LinguisticTerm
from fuzzyroutines import ScalarFuzzySet, Trapezoid
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.point_membership import DiscreteMembershipTable, PiecewiseLinearMembership

type _Method = Literal["centroid", "bisector", "som", "mom", "lom"]

_METHODS: tuple[_Method, ...] = ("centroid", "bisector", "som", "mom", "lom")
_TITLES = {"asymmetric": "Asymmetric output", "tied": "Separated equal peaks"}
_TRAPEZOID = (0, 0.125, 0.5, 1)
_TIED_TRIANGLES = ((0, 0.125, 0.375), (0.625, 0.875, 1))
_KNOTS = tuple(knot for left, peak, right in _TIED_TRIANGLES for knot in ((left, 0), (peak, 1), (right, 0)))
_DISCRETE = ((0, 0.25), (2, 1), (10, 1))
_BOUNDS = (0, 1)
_WINDOW = IntegrationDomain(*_BOUNDS)
_TOLERANCE = 1e-12
_EXPECTED = {
    "asymmetric": (Fraction(37, 88), Fraction(13, 32), Fraction(1, 8), Fraction(5, 16), Fraction(1, 2)),
    "tied": (Fraction(1, 2), Fraction(3, 8), Fraction(1, 8), Fraction(1, 2), Fraction(7, 8)),
    "discrete": (Fraction(16, 3), Fraction(2), Fraction(2), Fraction(6), Fraction(10)),
}
_SVG_HEADER = (
    "<!--\n"
    "SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies\n"
    "SPDX-License-Identifier: Apache-2.0\n"
    "-->\n"
)


def BuildProfiles() -> dict[str, ScalarFuzzySet]:
    """Declare two continuous outputs and one finite atomic output."""
    universe = ContinuousUniverse(*_BOUNDS, leftClosed=True, rightClosed=True)
    table = DiscreteMembershipTable(_DISCRETE)
    return {
        "asymmetric": ScalarFuzzySet(universe, Trapezoid(*_TRAPEZOID)),
        "tied": ScalarFuzzySet(universe, PiecewiseLinearMembership(_KNOTS)),
        "discrete": ScalarFuzzySet(table.universe, table),
    }


def Run() -> dict[str, dict[_Method, float]]:
    """Check each explicit result against a hand-derived reference."""
    comparisons = {}
    for name, profile in BuildProfiles().items():
        domain = None if name == "discrete" else _WINDOW
        methods = {}
        for method, expected in zip(_METHODS, _EXPECTED[name], strict=True):
            value = float(Defuzzify(profile, method, domain))
            assert isclose(value, float(expected), rel_tol=0, abs_tol=_TOLERANCE), (name, method, value, expected)
            methods[method] = value
        comparisons[name] = methods

    return comparisons


def ExportFigures(directory: Path, *, overwrite: bool = False) -> tuple[Path, ...]:
    """Render the actual membership curves and the five computed coordinates."""
    from fuzzyroutines.plotting import ExportMembershipPlot

    profiles = BuildProfiles()
    results = Run()
    figures = []
    for name, title in _TITLES.items():
        profile = profiles[name]
        labels: dict[float, list[str]] = {}
        for method, position in results[name].items():
            labels.setdefault(position, []).append(method if method in ("centroid", "bisector") else method.upper())

        terms = [LinguisticTerm("Membership", profile)]
        for position, methods in labels.items():
            point = DiscreteUniverse((position,))
            marker = DiscreteMembershipTable(((position, profile.Membership(position)),))
            label = f"{' / '.join(methods)}: {position:.6g}"
            terms.append(LinguisticTerm(label, ScalarFuzzySet(point, marker)))

        destination = ExportMembershipPlot(
            LinguisticScale(tuple(terms)), directory / f"defuzzification-{name}.svg",
            displayWindow=_BOUNDS, title=title, coordinateLabel="Output coordinate",
            overwrite=overwrite,
        )
        xml, *body = destination.read_text(encoding="utf-8").splitlines()
        content = "".join(f"{line.rstrip()}\n" for line in body)
        destination.write_text(f"{xml}\n{_SVG_HEADER}{content}", encoding="utf-8", newline="\n")
        figures.append(destination)

    return tuple(figures)


def _ProjectMember(method: _Method, *, tied: bool = False) -> dict[str, object]:
    """Build a full-strength Mamdani model matching one output in the comparison."""
    domain = {"left": _BOUNDS[0], "right": _BOUNDS[1]}
    selection = (
        {"centroid": {
            "domain": domain, "policy": {"absoluteTolerance": 1e-12, "relativeTolerance": 1e-12, "maximumDepth": 24},
        }}
        if method == "centroid" else {"defuzzification": {"method": method, "domain": domain}}
    )
    if tied:
        memberships = {
            name: {"family": "triangle", "parameters": dict(zip(("left", "peak", "right"), coordinates, strict=True))}
            for name, coordinates in zip(("left-peak", "right-peak"), _TIED_TRIANGLES, strict=True)
        }

    else:
        names = ("left", "plateauStart", "plateauEnd", "right")
        memberships = {"profile": {"family": "trapezoid", "parameters": dict(zip(names, _TRAPEZOID, strict=True))}}

    return {
        "kind": "model",
        "schemaVersion": 1,
        "universes": {"unit": {"kind": "continuous", **domain, "leftClosed": True, "rightClosed": True}},
        "memberships": {
            "ready": {"family": "triangle", "parameters": {"left": 0, "peak": 0.5, "right": 1}},
            **memberships,
        },
        "scales": {
            "load": {"universe": "unit", "terms": [{"id": "ready", "name": "Ready", "membership": "ready"}]},
            "response": {"universe": "unit", "terms": [
                {"id": name, "name": name.replace("-", " ").capitalize(), "membership": name}
                for name in memberships
            ]},
        },
        "inference": {
            "kind": "mamdani",
            "inputs": [{"id": "load", "name": "Load", "scale": "load"}],
            "output": {"id": "response", "name": "Response", "scale": "response"},
            "rules": [
                {"id": name, "name": name.replace("-", " ").capitalize(),
                 "antecedent": {"kind": "term", "input": "load", "term": "ready"},
                 "consequent": name, "weight": 1}
                for name in memberships
            ],
            "policy": {"conjunction": "logic", "disjunction": "logic", "negation": {"family": "standard"}},
            "activation": "logic",
            "aggregation": "logic",
            **selection,
        },
    }


def ProjectDocument() -> dict[str, object]:
    """Select each method on the common output and add a tied-MOM case."""
    return {
        "kind": "project",
        "schemaVersion": 1,
        "defaults": {"model": "centroid"},
        "models": {
            **{method: _ProjectMember(method) for method in _METHODS},
            "tied-mom": _ProjectMember("mom", tied=True),
        },
    }


def Main(arguments: Sequence[str] | None = None) -> int:
    """Print the reproducible comparison and optionally regenerate its artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figures", type=Path, help="existing directory for the two SVG figures")
    parser.add_argument("--project", type=Path, help="write the portable JSON project")
    parser.add_argument("--overwrite", action="store_true", help="replace existing artifacts")
    options = parser.parse_args(arguments)
    results = Run()

    if options.figures is not None:
        ExportFigures(options.figures, overwrite=options.overwrite)

    if options.project is not None:
        with options.project.open("w" if options.overwrite else "x", encoding="utf-8", newline="\n") as destination:
            destination.write(json.dumps(ProjectDocument(), indent=2) + "\n")

    print(json.dumps(results, sort_keys=True, allow_nan=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
