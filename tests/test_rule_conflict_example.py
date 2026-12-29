# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify the sampled conflict recipe from its standalone output."""

import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


def test_RuleConflictRecipeDistinguishesWarningAgreementAndDisagreement() -> None:
    """Check all rows, trace evidence and weighted outputs against exact values."""

    completed = subprocess.run(
        (sys.executable, "-m", "examples.rule_conflict"), cwd=Path(__file__).resolve().parents[1],
        capture_output=True, check=True, timeout=30,
    )
    report = json.loads(completed.stdout)
    assert not completed.stderr, "The recipe emits one report without diagnostics"
    assert report["grid"] == {"load": [0, 0.25, 0.75]}, "Retain the declared sample grid"
    assert report["ruleIds"] == ["steady", "load-adjusted", "upper-band"], "Retain rule order for the strength vectors"
    pair = ["steady", "load-adjusted"]
    assert report["potentialConflicts"] == [pair], "The overlapping upper antecedent adds no structural candidate"

    gap, agreement, disagreement = report["samples"]
    assert [(row["sampleId"], row["inputs"]) for row in report["samples"]] == [
        (0, {"load": 0}), (1, {"load": 0.25}), (2, {"load": 0.75}),
    ], "Keep the reproducible coordinates and zero-based sample IDs"
    assert gap["status"] == "no-firing" and gap["output"] is None, "A gap supplies no scalar output"
    assert gap["firingStrengths"] == [0, 0, 0] and gap["activeRules"] == {}, "The gap retains zero firing evidence"
    assert agreement["status"] == disagreement["status"] == "ok", "Both covered rows have scalar outputs"
    assert gap["disagreements"] == agreement["disagreements"] == [], "Neither a gap nor exact agreement yields a witness"
    assert disagreement["disagreements"] == [pair], "Only the co-firing candidate with unequal consequents disagrees"

    half, threeQuarters, sevenEighths = Fraction(1, 2), Fraction(3, 4), Fraction(7, 8)
    assert agreement["firingStrengths"] == [half, half, 0], "Only mid rules fire at a quarter load"
    assert disagreement["firingStrengths"] == [half, half, 1], "Both input terms cover three quarters load"
    assert agreement["activeRules"] == {
        "steady": {"firingStrength": half, "consequentValue": half},
        "load-adjusted": {"firingStrength": half, "consequentValue": half},
    }, "The constant and the affine consequence meet at a quarter load"
    assert disagreement["activeRules"] == {
        "steady": {"firingStrength": half, "consequentValue": half},
        "load-adjusted": {"firingStrength": half, "consequentValue": threeQuarters},
        "upper-band": {"firingStrength": 1, "consequentValue": sevenEighths},
    }, "The scalar trace retains both candidate values and the overlapping rule"
    assert agreement["output"] == (half * half + half * half) / (half + half), "The two matching outputs blend to one half"
    assert disagreement["output"] == (half * half + half * threeQuarters + sevenEighths) / (half + half + 1), (
        "All three active rules blend to three quarters"
    )
