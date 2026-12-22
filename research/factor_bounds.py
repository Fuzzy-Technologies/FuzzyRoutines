# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Study independent normalized factors with a monotone critical condition."""

import json
import math
from fractions import Fraction

from fuzzyroutines import CreateUniversalFuzzyScale, SNormPolicy, TNormPolicy, UniversalFuzzyScalePolicy

WEIGHTS = (0.40, 0.25, 0.20, 0.15)


def _Validate(values, weights):
    """Require four finite grades or explicit unknowns and a positive weight sum."""

    if len(values) != 4 or len(weights) != 4:
        raise ValueError("Expected four factors and weights")
    for value in (*weights, *(item for item in values if item is not None)):
        if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)) or value < 0:
            raise ValueError("Expected finite nonnegative numbers")
    if any(value is not None and value > 1 for value in values) or not any(weights):
        raise ValueError("Invalid grade or zero total weight")


def _Complete(values, weights):
    """Compute the arithmetic and critical branches without rounding."""

    a, b, c, _ = values
    contributions = tuple(w * Fraction(x) for w, x in zip(weights, values, strict=True))
    weighted = float(sum(contributions))
    interaction = SNormPolicy("algebraic").Evaluate(b, c)
    critical = TNormPolicy("logic").Evaluate(a, interaction)
    score = SNormPolicy("logic").Evaluate(weighted, critical)
    return {
        "contributions": tuple(map(float, contributions)), "weighted": weighted, "interaction": interaction,
        "critical": critical, "score": score,
        "active": "tie" if weighted == critical else "weighted" if weighted > critical else "critical",
    }


def Study(values, weights=WEIGHTS, *, missing="bounds"):
    """Compare policies without assigning a crisp label to an interval.

    Renormalization describes the observed weighted component only. The
    unknown grade may still be required by the critical condition.
    """

    _Validate(values, weights)
    if missing not in ("reject", "abstain", "observed", "bounds"):
        raise ValueError("Unknown missing-data policy")

    # A sum of rounded weights can exceed one at the upper endpoint or
    # hide a positive observed weight. Divide before converting to floats.
    exact = tuple(map(Fraction, weights))
    total = sum(exact)
    normalized = tuple(w / total for w in exact)
    known = [(Fraction(x), w) for x, w in zip(values, normalized, strict=True) if x is not None]
    coverage = sum(w for _, w in known)
    result = {
        "values": values, "weights": tuple(map(float, normalized)),
        "coverage": float(coverage), "policy": missing,
    }

    if len(known) == 4:
        result.update(_Complete(values, normalized))
        label = CreateUniversalFuzzyScale().Fuzzify(result["score"], UniversalFuzzyScalePolicy())
        result["terms"] = tuple(term.name for term in label.selectedTerms)
        result["grades"] = tuple(item.grade for item in label.memberships)
        return result
    if missing == "reject":
        raise ValueError("Missing factor")
    if missing == "observed":
        result["observedMean"] = float(sum(x * w for x, w in known) / coverage) if coverage else None
    if missing == "bounds":
        low, high = (_Complete(tuple(x if x is not None else edge for x in values), normalized) for edge in (0, 1))
        result["endpoints"] = (low, high)
        result["bounds"] = {field: (low[field], high[field]) for field in ("weighted", "critical", "score")}
    return result


def RunExperiment():
    """Compare one changed input and feed a cooling score into a second stage."""

    # Cooling factors in order: temperature, humidity, load and occupancy.
    cooling = Study((0.9, 0.4, 0.9, 0.25), (3, 1, 4, 2))
    return {
        "first": Study((0.8, 0.6, 0.5, 0.2)), "perturbed": Study((0.8, 0.5, 0.5, 0.2)),
        "second": Study((0.2, 0.8, 0.6, 0.4)), "incomplete": Study((0.8, None, 0.5, 0.2)),
        "cooling": cooling, "fanFraction": SNormPolicy("logic").Evaluate(cooling["score"], 0.35),
    }


if __name__ == "__main__":
    print(json.dumps(RunExperiment(), sort_keys=True, indent=2))
