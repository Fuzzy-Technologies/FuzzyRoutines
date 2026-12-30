# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict consumer of sampled runs, adjacent changes and ordered phase evidence."""

from collections.abc import Iterator
from fractions import Fraction
from typing import assert_type as assertType

from fuzzyroutines.persistence import (
    GradeTransition,
    MatchPhases,
    MeasurePersistence,
    ObservationSpan,
    PersistenceResult,
    Phase,
    PhaseMatch,
)
from fuzzyroutines.temporal import GradeObservation


def CheckPersistence() -> None:
    """Check exact elapsed times, immutable outputs and phase iterator types."""

    rows = (GradeObservation("unit", 0), GradeObservation("unit", 1))
    report = MeasurePersistence(rows, timestamps=(0, 1), threshold=Fraction(1, 2), maxGap=1)
    assertType(report, PersistenceResult)
    assertType(report.transitions, tuple[GradeTransition, ...])
    assertType(report.transitions[0].delta, Fraction)
    assertType(report.runs, tuple[ObservationSpan, ...])
    assertType(report.longestDuration, Fraction | None)
    phase = Phase("peak", rows, 0.5, 1)
    matches = MatchPhases([phase], timestamps=(0, 1), maxGap=1)
    assertType(matches, Iterator[PhaseMatch])
    assertType(next(matches).phases, tuple[tuple[str, ObservationSpan], ...])
    MatchPhases(rows, timestamps=(0, 1), maxGap=1)  # type: ignore[arg-type]
    Phase("peak", rows, 0.5, 1.5)  # type: ignore[arg-type]
    report.runs = ()  # type: ignore[misc]
