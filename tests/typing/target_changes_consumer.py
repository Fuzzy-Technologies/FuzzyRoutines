# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict installed-package consumer of finite target change rankings."""

from fractions import Fraction
from typing import assert_type as assertType

from fuzzyroutines.domain import IntegrationDomain
from fuzzyroutines.inference import MamdaniModel, SugenoModel
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.target_changes import RankTargetChanges, TargetChange, TargetChanges
from fuzzyroutines.target_queries import TargetQuery


def CheckTargetChangesConsumer(sugeno: SugenoModel, mamdani: MamdaniModel) -> None:
    """Use immutable alternatives, rational distances and both scalar models."""

    report = RankTargetChanges(sugeno, {"x": 0}, 0, 1, axisScales={"x": 2}, grid={"x": (-1, 1)})
    assertType(report, TargetChanges)
    assertType(report.query, TargetQuery | None)
    assertType(report.changes, tuple[TargetChange, ...])
    assertType(report.changes[0].deltas, tuple[tuple[str, Fraction], ...])
    assertType(report.changes[0].distance, Fraction)
    assertType(report.changes[0].output, MembershipScalar)
    report.changes[0].output = 1  # type: ignore[misc]
    RankTargetChanges(mamdani, {"x": 0}, 0, 1, axisScales={"x": 1}, grid={"x": (1,)}, integrationDomain=IntegrationDomain(0, 1))
    RankTargetChanges(sugeno, {"x": 0}, 0, 1, axisScales={"x": "bad"}, grid={"x": (1,)})  # type: ignore[dict-item]
