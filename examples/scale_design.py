# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Compare three scale designs and explain the historical weak winner."""

import argparse
import json
from collections.abc import Sequence
from fractions import Fraction
from math import fsum
from numbers import Rational
from pathlib import Path

from fuzzyroutines import (
    ContinuousUniverse,
    CreateUniversalFuzzyScale,
    FuzzificationPolicy,
    FuzzificationResult,
    IntegrationDomain,
    LinguisticScale,
    LinguisticTerm,
    ScalarFuzzySet,
    ScaleDiagnosticsPolicy,
    UniversalFuzzyScalePolicy,
)
from fuzzyroutines.linguistic import TermMembership
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.scale_builders import BuildLinearScale

WEAK_SCORE = 0.17136488563972438
PROBES = (0, WEAK_SCORE, 0.375, 0.5, 0.875, 1)
PEAKS = (("Min", 0), ("Low", 0.25), ("Med", 0.5), ("High", 0.75), ("Max", 1))
COVERAGE_WARNING = 0.1
MARGIN_WARNING = 0.01
_SVG_LICENSE_LINES = (
    "<!--",
    "SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies",
    "SPDX-License-Identifier: Apache-2.0",
    "-->",
)


def BuildScales() -> dict[str, tuple[LinguisticScale, FuzzificationPolicy]]:
    """Build three explicit alternatives on the same closed unit universe."""

    universe = ContinuousUniverse(0, 1, leftClosed=True, rightClosed=True)
    pointTerms = (
        ("Low", PiecewiseLinearMembership(((0, 1), (0.125, 0)), boundary="zero")),
        ("Med", PiecewiseLinearMembership(((0.25, 0), (0.5, 0.8), (0.75, 0)), boundary="zero")),
        ("High", PiecewiseLinearMembership(((0.625, 0), (0.875, 1), (1, 1)), boundary="zero")),
    )
    points = LinguisticScale(tuple(
        LinguisticTerm(label, ScalarFuzzySet(universe, membership)) for label, membership in pointTerms
    ))

    return {
        "historical": (CreateUniversalFuzzyScale(), UniversalFuzzyScalePolicy()),
        "linear": (BuildLinearScale(PEAKS, 0, 1), FuzzificationPolicy()),
        "points": (points, FuzzificationPolicy()),
    }


def Explain(result: FuzzificationResult) -> dict[str, object]:
    """Explain ordered grades and policy decisions without changing the result."""

    def GradeRatio(item: TermMembership) -> Fraction:
        """Compare rational grades with the exact values represented by floats."""

        grade = item.grade

        return Fraction(grade) if isinstance(grade, (float, Rational)) else Fraction(float(grade))

    ranked = sorted(result.memberships, key=GradeRatio, reverse=True)
    winner, *remaining = ranked
    runnerUp = remaining[0] if remaining else None
    confidence = GradeRatio(winner)
    margin = None if runnerUp is None else confidence - GradeRatio(runnerUp)
    policy = result.policy

    return {
        "memberships": [{"term": item.term.name, "grade": float(item.grade)} for item in result.memberships],
        "membershipSum": fsum(float(item.grade) for item in result.memberships),
        "highestGrade": {"term": winner.term.name, "grade": float(winner.grade)},
        "runnerUp": None if runnerUp is None else {"term": runnerUp.term.name, "grade": float(runnerUp.grade)},
        "margin": None if margin is None else float(margin),
        "confidence": float(confidence),
        "isMatch": result.isMatch,
        "isTie": result.isTie,
        "tiedTerms": [term.name for term in result.tiedTerms],
        "selectedTerms": [term.name for term in result.selectedTerms],
        "policy": {
            "tiePolicy": policy.tiePolicy,
            "tieTolerance": float(policy.tieTolerance),
            "minimumConfidence": float(policy.minimumConfidence),
        },
        "warnings": {
            "coverageThreshold": COVERAGE_WARNING,
            "marginThreshold": MARGIN_WARNING,
            "weakCoverage": 0 < confidence < COVERAGE_WARNING,
            "zeroCoverage": confidence == 0,
            "smallMargin": confidence > 0 and margin is not None and margin < MARGIN_WARNING,
            "thresholdAbstention": confidence > 0 and not result.isMatch,
        },
    }


def Run() -> dict[str, object]:
    """Return the three-scale comparison and explicit policy witnesses."""

    scales = BuildScales()
    historical, historicalPolicy = scales["historical"]
    baseline = historical.Fuzzify(WEAK_SCORE, historicalPolicy)
    maximum = float(baseline.confidence)
    diagnostic = historical.Diagnose(IntegrationDomain(0, 1), ScaleDiagnosticsPolicy(sampleCount=101))
    policies = {
        "historical": historicalPolicy,
        "cutoff": FuzzificationPolicy(tiePolicy="last", minimumConfidence=0.1),
        "equalCutoff": FuzzificationPolicy(tiePolicy="last", minimumConfidence=maximum),
        "toleranceTie": FuzzificationPolicy(tiePolicy="last", tieTolerance=0.001),
    }

    return {
        "weakScore": WEAK_SCORE,
        "historicalPolicies": {
            name: Explain(historical.Fuzzify(WEAK_SCORE, policy)) for name, policy in policies.items()
        },
        "sampledDiagnostic": {
            "sampleCount": diagnostic.policy.sampleCount,
            "containsWeakScore": any(point.coordinate == WEAK_SCORE for point in diagnostic.points),
        },
        "comparison": [
            {"coordinate": coordinate, "scales": {
                name: Explain(scale.Fuzzify(coordinate, policy)) for name, (scale, policy) in scales.items()
            }}
            for coordinate in PROBES
        ],
    }


def ExportFigures(directory: Path, *, overwrite: bool = False) -> tuple[Path, ...]:
    """Render all three scales with the same window and sampling policy."""

    from fuzzyroutines.plotting import ExportMembershipPlot

    titles = {
        "historical": "Historical Universal Fuzzy Scale",
        "linear": "Linear Ruspini partition",
        "points": "Point-defined scale",
    }

    figures = tuple(
        ExportMembershipPlot(
            scale, directory / f"scale-design-{name}.svg", displayWindow=(0, 1), sampleCount=121,
            title=titles[name], coordinateLabel="Normalized score", overwrite=overwrite,
        )
        for name, (scale, _) in BuildScales().items()
    )

    for figure in figures:
        # SVG path data treats both spaces and line feeds as separators.
        lines = figure.read_text(encoding="utf-8").splitlines()
        lines[1:1] = _SVG_LICENSE_LINES
        figure.write_text("".join(f"{line.rstrip()}\n" for line in lines), encoding="utf-8", newline="\n")

    return figures


def Main(arguments: Sequence[str] | None = None) -> int:
    """Print JSON evidence and optionally render SVGs into an existing directory."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figures", type=Path, help="existing directory for three SVG figures")
    parser.add_argument("--overwrite", action="store_true", help="replace existing figure files")
    options = parser.parse_args(arguments)

    if options.figures is not None:
        ExportFigures(options.figures, overwrite=options.overwrite)

    print(json.dumps(Run(), allow_nan=False, sort_keys=True))

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
