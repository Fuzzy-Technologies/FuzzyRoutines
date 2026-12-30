# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict consumer of the public paired rule evidence surface."""

from fractions import Fraction
from typing import assert_type as assertType

from fuzzyroutines.domain import IntegrationDomain
from fuzzyroutines.inference import MamdaniModel, SugenoModel
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.rule_evidence import (
    CompareRuleEvidence,
    ObserveRuleEvidence,
    RuleEvidence,
    RuleEvidenceComparison,
    RuleObservation,
    RuleSupport,
)


def CheckRuleEvidenceConsumer(mamdani: MamdaniModel, sugeno: SugenoModel) -> None:
    """Use named observations, optional geometry, and immutable rule evidence."""

    left = ObserveRuleEvidence(mamdani, {"x": 0}, modelId="mamdani/v1", sampleId="left", integrationDomain=IntegrationDomain(-1, 1))
    right = ObserveRuleEvidence(mamdani, {"x": 1}, modelId="mamdani/v1", sampleId="right", integrationDomain=IntegrationDomain(-1, 1))
    assertType(left, RuleObservation)
    assertType(right.rules, tuple[RuleEvidence, ...] | None)
    result = CompareRuleEvidence(left, right, absoluteTolerance=Fraction(1, 10), opposingConsequents=(("low", "high"),))
    assertType(result, RuleEvidenceComparison)
    assertType(result.changedRuleIds, tuple[str, ...] | None)
    assertType(result.sampledAggregateL1, Fraction | None)
    assertType(result.leftSupport, RuleSupport | None)
    trace = ObserveRuleEvidence(sugeno, {"x": Fraction(1, 2)}, modelId="sugeno/v1", sampleId=1)

    if trace.rules is not None:
        assertType(trace.rules[0].contribution, MembershipScalar | None)
        trace.rules[0].contribution = 1  # type: ignore[misc]

    ObserveRuleEvidence(sugeno, {"x": "low"}, modelId="sugeno/v1", sampleId=2)  # type: ignore[dict-item]
    CompareRuleEvidence(left, sugeno)  # type: ignore[arg-type]
