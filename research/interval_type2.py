# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bounded interval type-2 singleton inference for an uncertain cooling threshold."""

from __future__ import annotations

import argparse
import json
import sys
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version
from itertools import product
from math import isclose
from pathlib import Path

from experiments.benchmark_vectorized_membership import GetEnvironment, MeasurePair
from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.exceptions import UndefinedResultError
from fuzzyroutines.fuzzysets import ScalarFuzzySet
from fuzzyroutines.inference import (
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.linguistic import LinguisticTerm
from fuzzyroutines.membership import Trapezoid
from fuzzyroutines.operators import NegationPolicy, SNormPolicy, TNormPolicy

type Rule = tuple[Fraction, Fraction, Fraction]
type Interval = tuple[Fraction, Fraction]

KNEE_WINDOW = (Fraction(3, 8), Fraction(5, 8))
KNEE = Fraction(1, 2)
HALF_RAMP = Fraction(1, 4)
OUTPUTS = (Fraction(1, 4), Fraction(3, 4))
REVIEW_LEVEL = Fraction(3, 5)
TOLERANCE = 1e-12


def Ramp(coordinate: Fraction, threshold: Fraction) -> Fraction:
    """Return one clipped linear membership grade for a proposed threshold."""

    return min(Fraction(1), max(Fraction(0), (coordinate - threshold + HALF_RAMP) / (2 * HALF_RAMP)))


def Scenario(coordinate: Fraction, window: Interval = KNEE_WINDOW) -> tuple[Rule, Rule]:
    """Enclose both independently uncertain activation curves at a known input."""

    left, right = window

    if not 0 <= coordinate <= 1 or not 0 <= left <= right <= 1:
        raise ValueError("input and ordered thresholds must lie in the closed unit interval")

    lower, upper = Ramp(coordinate, right), Ramp(coordinate, left)

    return (OUTPUTS[0], 1 - upper, 1 - lower), (OUTPUTS[1], lower, upper)


def Mean(rules: tuple[Rule, ...], strengths: tuple[Fraction, ...]) -> Fraction:
    """Compute one type-1 singleton weighted mean for a nonzero firing vector."""

    return sum(rule[0] * strength for rule, strength in zip(rules, strengths, strict=True)) / sum(strengths)


def Endpoint(sortedRules: list[Rule], left: bool) -> Fraction:
    """Scan every sorted switch corner, updating numerator and denominator once per rule."""

    start = 1 if left else 2
    numerator = sum(row[0] * row[start] for row in sortedRules)
    denominator = sum(row[start] for row in sortedRules)
    candidates = [numerator / denominator] if denominator else []

    for consequence, lower, upper in sortedRules:
        delta = upper - lower if left else lower - upper
        numerator += consequence * delta
        denominator += delta

        if denominator:
            candidates.append(numerator / denominator)

    return min(candidates) if left else max(candidates)


def Reduce(rules: tuple[Rule, ...]) -> Interval:
    """Type-reduce normalized singleton consequents over independent grade intervals.

    Matrix rows are (consequent, lower firing, upper firing). Exact rational
    arithmetic makes the small research oracle independent of rounding order.
    """

    rows = [(Fraction(value), Fraction(lower), Fraction(upper)) for value, lower, upper in rules]

    if any(not (0 <= value <= 1 and 0 <= lower <= upper <= 1) for value, lower, upper in rows):
        raise ValueError("consequents and ordered firing endpoints must lie in the closed unit interval")

    if not any(upper > 0 for _, _, upper in rows):
        raise UndefinedResultError("type reduction is undefined when all upper firings are zero")

    ordered = sorted(rows, key=lambda rule: rule[0])

    return Endpoint(ordered, True), Endpoint(ordered, False)


def VertexOracle(rules: tuple[Rule, ...]) -> Interval:
    """Enumerate all firing-box vertices as an independent tiny-case oracle."""

    ratios = [Mean(rules, strengths) for strengths in product(*(rule[1:] for rule in rules)) if any(strengths)]

    if not ratios:
        raise UndefinedResultError("the firing box has no positive vertex")

    return min(ratios), max(ratios)


def TypeOne() -> SugenoModel:
    """Build the nominal type-1 controller using supported public Sugeno rules."""

    unit = ContinuousUniverse(0, 1, True, True)
    low = LinguisticTerm("cool", ScalarFuzzySet(unit, Trapezoid(-1, -0.5, 0.25, 0.75)))
    high = LinguisticTerm("warm", ScalarFuzzySet(unit, Trapezoid(0.25, 0.75, 1.0, 2.0)))
    variable = FuzzyVariable("heat", (low, high))
    rules = tuple(
        SugenoRule(name, TermCondition("heat", name), ConstantConsequent(float(value)))
        for name, value in zip(("cool", "warm"), OUTPUTS, strict=True)
    )
    policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))

    return SugenoModel((variable,), rules, policy, unit)


def CheckReference(cases: tuple[tuple[Rule, ...], ...]) -> dict:
    """Compare eligible positive-firing scenarios to PyIT2FLS Karnik–Mendel."""

    import numpy as np
    import scipy
    from pyit2fls import KM_algorithm as KarnikMendel

    largest = 0.0

    for rules in cases:
        source = np.asarray([(value, value, lower, upper) for value, lower, upper in rules], dtype=np.float64)
        actual = tuple(map(float, KarnikMendel(source)))
        exact = Reduce(rules)
        largest = max(largest, *(abs(reference - float(expected)) for reference, expected in zip(actual, exact, strict=True)))

        if not all(isclose(reference, expected, rel_tol=0.0, abs_tol=TOLERANCE) for reference, expected in zip(actual, exact, strict=True)):
            raise ArithmeticError(f"PyIT2FLS endpoints disagree: {actual} versus {exact}")

    return {
        "algorithm": "PyIT2FLS KM_algorithm", "version": version("pyit2fls"),
        "numpy": np.__version__, "scipy": scipy.__version__, "cases": len(cases),
        "maximum_absolute_error": largest, "absolute_tolerance": TOLERANCE,
    }


def Measure() -> list[dict]:
    """Record protocol samples for switch and exhaustive reduction on fixed firing boxes."""

    records = []

    for size in (2, 4, 8):
        rules = tuple(
            (Fraction(index, size - 1), Fraction(index + 1, 4 * size), Fraction(index + 1, 2 * size))
            for index in reversed(range(size))
        )
        iterations = max(1, 32 // size)
        samples = MeasurePair({"scalar": lambda: VertexOracle(rules), "numpy": lambda: Reduce(rules)}, iterations, 7, 1)
        records.append({
            "rules": size, "iterations_per_sample": iterations, "repeats": 7, "warmups": 1,
            "vertex_oracle": samples["scalar"], "ordered_switch": samples["numpy"],
            "definition": [list(map(str, rule)) for rule in rules],
        })

    return records


def BuildReport(external: bool, timing: bool) -> dict:
    """Verify each point against exact enumeration and the nominal public scalar model."""

    model = TypeOne()
    rows = []
    cases = []

    for index in range(33):
        coordinate = Fraction(index, 32)
        rules = Scenario(coordinate)
        lower, upper = Reduce(rules)
        nominal = Reduce(Scenario(coordinate, (KNEE, KNEE)))
        scalar = float(model.Evaluate({"heat": float(coordinate)}).value)

        if (lower, upper) != VertexOracle(rules) or nominal[0] != nominal[1] or not lower <= nominal[0] <= upper:
            raise ArithmeticError(f"exact type reduction parity failed at {coordinate}")

        if not isclose(scalar, nominal[0], rel_tol=0, abs_tol=TOLERANCE):
            raise ArithmeticError(f"nominal scalar Sugeno parity failed at {coordinate}")

        if all(high > 0 for _, _, high in rules):
            cases.append(rules)

        rows.append({
            "heat": float(coordinate), "grade_intervals": [[float(lo), float(hi)] for _, lo, hi in rules],
            "request_interval": [float(lower), float(upper)], "type_one_request": scalar,
            "straddles_review_level": lower < REVIEW_LEVEL < upper,
        })

    environment = GetEnvironment()
    environment["source_sha256"][str(Path(__file__).relative_to(Path(__file__).parents[1]))] = sha256(Path(__file__).read_bytes()).hexdigest()

    return {
        "experiment": "independent cooling-threshold envelopes",
        "environment": environment, "invocation": [sys.executable, *sys.orig_argv[1:]],
        "grid": {"size": 33, "step": "1/32", "seed": None},
        "threshold_window": list(map(str, KNEE_WINDOW)), "review_level": float(REVIEW_LEVEL),
        "rows": rows, "vertex_oracle": {"cases": len(rows), "exact": True},
        "type_one": {"cases": len(rows), "absolute_tolerance": TOLERANCE},
        "pyit2fls": CheckReference(tuple(cases)) if external else None,
        "cost": Measure() if timing else None,
    }


def Plot(rows: list[dict]) -> bytes:
    """Plot exact sampled membership bounds above corresponding output intervals."""

    from tools.generate_guide_figures import COLORS, ConfigureStyle, RenderSvg, plt

    ConfigureStyle()
    figure, (grades, outputs) = plt.subplots(2, 1, figsize=(7.4, 5.4), sharex=True, layout="constrained")

    try:
        heat = [row["heat"] for row in rows]

        for index, name in enumerate(("Cool", "Warm")):
            lower, upper = zip(*(row["grade_intervals"][index] for row in rows), strict=True)
            grades.fill_between(heat, lower, upper, alpha=0.22, color=COLORS[index], label=name)
            grades.plot(heat, lower, color=COLORS[index], linewidth=1)
            grades.plot(heat, upper, color=COLORS[index], linewidth=1)

        grades.set(ylabel="Activation grade")
        grades.legend(frameon=False, loc="upper center", ncols=2)
        lower, upper = zip(*(row["request_interval"] for row in rows), strict=True)
        outputs.fill_between(heat, lower, upper, alpha=0.30, color=COLORS[2], label="Type-reduced interval")
        outputs.plot(heat, [row["type_one_request"] for row in rows], color=COLORS[0], label="Nominal type-1")
        outputs.axhline(float(REVIEW_LEVEL), color=COLORS[1], linestyle="--", linewidth=1, label="Review level")
        outputs.set(xlabel="Normalized heat", ylabel="Requested cooling")
        outputs.legend(frameon=False, loc="upper left")

        return RenderSvg(figure, "interval-type2-thresholds")

    finally:
        plt.close(figure)


def Main() -> None:
    """Emit the research report and optionally compare PyIT2FLS or render SVG."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-pyit2fls", action="store_true", dest="external")
    parser.add_argument("--no-timing", action="store_true", dest="noTiming")
    parser.add_argument("--plot", type=Path)
    options = parser.parse_args()
    report = BuildReport(options.external, not options.noTiming)

    if options.plot is not None:
        options.plot.write_bytes(Plot(report["rows"]))

    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    Main()
