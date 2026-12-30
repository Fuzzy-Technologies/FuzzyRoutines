# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict type checks for named factor evidence and exact coverage."""

from fractions import Fraction
from typing import assert_type as assertType

from fuzzyroutines.factor_evidence import (
    FactorContribution,
    FactorEvidence,
    FactorSummary,
    SummarizeFactors,
)


def CheckFactorEvidence() -> None:
    """Keep optional values, immutable traces and policy names visible to consumers."""

    rows = (FactorEvidence("load", Fraction(3, 5), 2, "observed"), FactorEvidence(8, None, 1, "missing"))
    report = SummarizeFactors(rows, policy="observed")
    assertType(report, FactorSummary)
    assertType(report.value, Fraction | None)
    assertType(report.coverage, Fraction | None)
    assertType(report.applicableWeight, Fraction)
    assertType(report.contributions, tuple[FactorContribution, ...])
    assertType(report.contributions[0].factor, FactorEvidence)
    assertType(report.contributions[0].contribution, Fraction | None)
    SummarizeFactors(rows, policy="auto")  # type: ignore[arg-type]
    FactorEvidence(9, 0, 1, "unknown")  # type: ignore[arg-type]
    report.value = Fraction(1)  # type: ignore[misc]
