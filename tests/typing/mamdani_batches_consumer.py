# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict scalar batch consumer with optional trace narrowing."""

from collections.abc import Iterator
from typing import assert_type as assertType

from fuzzyroutines import IntegrationDomain, MembershipScalar
from fuzzyroutines.inference import MamdaniModel, MamdaniResult, SugenoModel
from fuzzyroutines.mamdani_batches import EvaluateMamdaniBatch, MamdaniBatchRow


def CheckMamdaniBatches(model: MamdaniModel, other: SugenoModel, domain: IntegrationDomain) -> None:
    """Check one-pass typed outcomes and reject mixed model and selector types."""

    stream = EvaluateMamdaniBatch(model, ((3, {"x": 0.5}),), integrationDomain=domain, traceIds=(3, "3"))
    assertType(stream, Iterator[tuple[MamdaniBatchRow, ...]])
    row = next(stream)[0]
    assertType(row.sampleId, str | int)
    assertType(row.value, MembershipScalar | None)
    assertType(row.failure, str | None)
    assertType(row.trace, MamdaniResult | None)

    if row.trace is not None:
        assertType(row.trace.rules[0].firingStrength, MembershipScalar)

    EvaluateMamdaniBatch(other, (), integrationDomain=domain)  # type: ignore[arg-type]
    EvaluateMamdaniBatch(model, (), integrationDomain=domain, traceIds=(1.5,))  # type: ignore[arg-type]
    row.index = 3  # type: ignore[misc]
