# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict consumer contracts for paired audit evidence."""

from fractions import Fraction
from typing import assert_type as assertType

from fuzzyroutines.inference import MamdaniModel, SugenoModel
from fuzzyroutines.rule_audits import RuleAudit, SampleObservation
from fuzzyroutines.rule_evidence import RuleEvidenceComparison
from fuzzyroutines.similar_outputs import FindSimilarOutputs, SimilarOutputReport


def CheckSimilarOutputs(sugeno: SugenoModel, mamdani: MamdaniModel, audit: RuleAudit) -> None:
    """Check both model signatures, immutable comparisons and unavailable rows."""

    result = FindSimilarOutputs(sugeno, audit, modelId="a", maxComparisons=5)
    assertType(result, SimilarOutputReport)
    assertType(result.matches, tuple[RuleEvidenceComparison, ...])
    assertType(result.matches[0].outputDistance, Fraction | None)
    assertType(result.unavailable, tuple[SampleObservation, ...])
    paired = FindSimilarOutputs(mamdani, audit, modelId="b", opposingConsequents=(("low", "high"),))
    assertType(paired.scanTruncated, bool)
    FindSimilarOutputs(sugeno, audit, modelId=42)  # type: ignore[arg-type]
    FindSimilarOutputs(mamdani, audit, modelId="c", maxMatches=0.5)  # type: ignore[arg-type]
    paired.matches = ()  # type: ignore[misc]
