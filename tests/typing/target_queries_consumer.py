# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict types for finite target searches and their retained evidence."""

from fractions import Fraction
from typing import assert_type as assertType

from fuzzyroutines import IntegrationDomain, MembershipScalar
from fuzzyroutines.inference import MamdaniModel, SugenoModel
from fuzzyroutines.rule_audits import SampleObservation
from fuzzyroutines.target_queries import QueryTargets, TargetMatch, TargetQuery


def CheckTargetQueries(sugeno: SugenoModel, mamdani: MamdaniModel) -> None:
    """Check both model signatures, failure rows and immutable match types."""

    report = QueryTargets(sugeno, 0, 1, dataset=(("a", {"x": 1}),))
    assertType(report, TargetQuery)
    assertType(report.matches, tuple[TargetMatch, ...])
    assertType(report.matches[0].output, MembershipScalar)
    assertType(report.matches[0].residual, Fraction)
    assertType(report.failures, tuple[SampleObservation, ...])
    assertType(report.residuals, tuple[tuple[str | int, Fraction | None], ...])
    grid = QueryTargets(mamdani, 0, 1, grid={"x": (0, 1)}, integrationDomain=IntegrationDomain(0, 1))
    assertType(grid.coverage, Fraction)
    QueryTargets(sugeno, 0, 1, grid={"x": 1})  # type: ignore[dict-item]
    QueryTargets(sugeno, "low", 1, grid={"x": (1,)})  # type: ignore[arg-type]
    grid.matches = ()  # type: ignore[misc]
