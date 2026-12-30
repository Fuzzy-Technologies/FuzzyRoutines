# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check one fixed two-input max-min profile in two independent environments.

The downstream kernel is version-specific research instrumentation. No
application packages or inferred output values become library dependencies.
"""

import argparse
import json
import math
import statistics
import sys
from hashlib import sha256
from importlib.metadata import version
from itertools import product
from pathlib import Path
from time import perf_counter_ns as Clock

from fuzzyroutines import (
    ContinuousUniverse,
    IntegrationDomain,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
    Trapezoid,
    Triangle,
)
from fuzzyroutines.inference import (
    AllOf,
    FuzzyVariable,
    InferencePolicy,
    MamdaniModel,
    MamdaniRule,
    TermCondition,
)

GRID = (0, 0.5, 1, 1.125, 1.25, 1.5, 1.75, 1.875, 2)
POINTS = tuple(product(GRID, repeat=2))
RULE_IDS = ("both-ordinary", "activity-elevated", "volatility-elevated", "both-elevated")
OUTPUTS = ("calm", "watch", "watch", "stress")
PROFILE_SHA256 = "ae0b4f9b54b24abf0265a365e50d47883372042e63562ad535af38f2982e1914"


def _Number(value: object) -> float:
    """Reject booleans and non-finite or nonnumeric fields in the saved capture."""

    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"expected a finite number, received {value!r}")

    return float(value)


def Model() -> MamdaniModel:
    """Build the four-rule oracle directly from public scalar contracts."""

    inputs = ContinuousUniverse(0, 2, True, True)
    outputs = ContinuousUniverse(0, 1, True, True)
    grades = (
        LinguisticTerm("ordinary", ScalarFuzzySet(inputs, Trapezoid(-1, 0, 1, 2))),
        LinguisticTerm("elevated", ScalarFuzzySet(inputs, Trapezoid(1, 2, 3, 4))),
    )
    terms = tuple(
        LinguisticTerm(name, ScalarFuzzySet(outputs, Triangle(i / 4, (i + 1) / 4, (i + 2) / 4)))
        for i, name in enumerate(("calm", "watch", "stress"))
    )
    variables = (FuzzyVariable("volatility", grades), FuzzyVariable("activity", grades))
    rules = tuple(
        MamdaniRule(RULE_IDS[i], AllOf((TermCondition("volatility", a.name), TermCondition("activity", b.name))), OUTPUTS[i])
        for i, (a, b) in enumerate(product(grades, repeat=2))
    )
    policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))

    return MamdaniModel(variables, FuzzyVariable("stress_index", terms), rules, policy, TNormPolicy("logic"), SNormPolicy("logic"))


def CaptureProfile() -> dict:
    """Collect downstream diagnostics and the isolated analytical kernel on identical rows."""

    import numpy as np
    from pricegenerator import fuzzy_diagnostics as profile

    if version("PriceGenerator") != "2.3.311" or version("FuzzyRoutines") != "2.1.0":
        raise RuntimeError("require the downstream release with its original scalar pin")

    digest = sha256(Path(profile.__file__).read_bytes()).hexdigest()

    if digest != PROFILE_SHA256 or version("numpy") != "2.3.5":
        raise RuntimeError("require the measured PriceGenerator source and NumPy build")

    ratios = np.asarray(POINTS, dtype=np.float64)
    scores = profile._BatchCentroid(ratios[:, 0], ratios[:, 1])
    rows = []

    for point, score in zip(POINTS, scores, strict=True):
        diagnostic = profile.DiagnoseRegime(*point)
        rows.append({
            "inputs": point, "analytical": float(score), "scalar": diagnostic.score,
            "grades": [(item.variable, item.term, item.grade) for item in diagnostic.input_grades],
            "rules": [(rule.name, rule.consequent, rule.firing_strength) for rule in diagnostic.rules],
        })

    return {
        "profile": profile.PROFILE_ID, "producer": version("PriceGenerator"), "numpy": version("numpy"),
        "scalar": version("FuzzyRoutines"), "sourceSha256": digest,
        "rows": rows,
    }


def CompareProfile(capture: dict) -> dict:
    """Verify every grade, firing identity and score against the current installed scalar model."""

    if (capture["profile"], capture["producer"], capture["scalar"]) != ("relative-market-stress-v1", "2.3.311", "2.1.0"):
        raise ValueError("unexpected producer profile")

    if capture.get("sourceSha256") != PROFILE_SHA256 or capture.get("numpy") != "2.3.5":
        raise ValueError("unexpected profile source or NumPy version")

    model = Model()
    domain = IntegrationDomain(0, 1)
    witnesses = []

    for point, row in zip(POINTS, capture["rows"], strict=True):
        if tuple(_Number(value) for value in row["inputs"]) != point:
            raise ValueError(f"misaligned input {point}")

        result = model.Evaluate({"volatility": point[0], "activity": point[1]}, domain)
        grades = [(item.variable, item.term, float(item.grade)) for item in result.inputGrades]
        rules = [(item.name, name, float(item.firingStrength)) for item, name in zip(result.rules, OUTPUTS, strict=True)]

        for expected, observed in ((grades, row["grades"]), (rules, row["rules"])):
            for reference, candidate in zip(expected, observed, strict=True):
                if tuple(candidate[:2]) != reference[:2] or len(candidate) != 3 or not math.isclose(
                    reference[2], _Number(candidate[2]), rel_tol=0, abs_tol=1e-12,
                ):
                    raise ValueError(f"grade or firing mismatch at {point}")

        if result.value is None:
            raise ValueError(f"undefined centroid at {point}")

        for method in ("scalar", "analytical"):
            value = float(result.value)
            error = abs(_Number(row[method]) - value)

            if not math.isfinite(error) or error > 1e-9:
                raise ValueError(f"{method} error at {point}: {error}")

            witnesses.append({
                "absoluteError": error, "inputs": point, "current": value, "reference": row[method], "method": method,
            })

    return {
        "version": version("FuzzyRoutines"), "profileSha256": capture["sourceSha256"],
        "rows": len(POINTS), "comparisons": len(witnesses), "worst": max(witnesses, key=lambda record: record["absoluteError"]),
    }


def MeasureScores(capture: dict, *, analytical: bool) -> dict:
    """Time complete ordered score delivery after validation of the fixed, trace-free profile."""

    if analytical:
        import numpy as np
        from pricegenerator import fuzzy_diagnostics as profile

        def Scores():
            """Include array conversion and materialize ordinary Python floats."""

            ratios = np.asarray(POINTS, dtype=np.float64)
            return tuple(map(float, profile._BatchCentroid(ratios[:, 0], ratios[:, 1])))

    else:
        model = Model()
        domain = IntegrationDomain(0, 1)

        def Scores():
            """Include input mappings and materialize the corresponding scalar values."""

            return tuple(float(model.Evaluate({"volatility": x, "activity": y}, domain).value) for x, y in POINTS)

    reference = tuple(row["analytical"] for row in capture["rows"])
    samples = []

    for run in range(8):
        start = Clock()
        scores = Scores()
        elapsed = Clock() - start

        if any(not math.isclose(x, y, rel_tol=0, abs_tol=1e-9) for x, y in zip(scores, reference, strict=True)):
            raise ValueError("timed scores diverged from the validated capture")

        if run:
            samples.append(elapsed)

    lower, _, upper = statistics.quantiles(samples, method="inclusive")

    return {
        "raw": samples, "min": min(samples), "median": statistics.median(samples),
        "max": max(samples), "iqr": upper - lower,
    }


def Main() -> None:
    """Write a capture or replay a previously saved capture without loading the other installation."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--timings", action="store_true", help="time seven score-only calls after a warm-up")
    options = parser.parse_args()

    if not sys.flags.isolated:
        parser.error("invoke the installed-environment probe with python -I")

    analytical = options.replay is None
    capture = CaptureProfile() if analytical else json.loads(options.replay.read_bytes())
    result = capture if analytical else CompareProfile(capture)

    if options.timings:
        result["scoreNs"] = MeasureScores(capture, analytical=analytical)

    print(json.dumps(result, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    Main()
