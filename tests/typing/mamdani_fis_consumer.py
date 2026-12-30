# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Typed use of scalar and named-output results from the Mamdani FIS loader."""

from typing import assert_type as assertType

from fuzzyroutines.composition import ModelComposition, OutputRecord
from fuzzyroutines.domain import IntegrationDomain
from fuzzyroutines.fis import FisDocument, ParseFis
from fuzzyroutines.inference import MamdaniModel, MamdaniResult
from fuzzyroutines.mamdani_fis import BuildMamdaniFis, LoadMamdaniFis, MamdaniFisImport


def CheckMamdaniFisConsumer(encoded: bytes) -> None:
    """Keep source fields, output domains and native result variants visible."""

    document = ParseFis(encoded)
    assertType(document, FisDocument)
    imported = BuildMamdaniFis(document, noFiring="raise")
    assertType(imported, MamdaniFisImport)
    assertType(LoadMamdaniFis(encoded, noFiring="raise"), MamdaniFisImport)
    assertType(imported.document, FisDocument)
    assertType(imported.model, MamdaniModel | ModelComposition)
    assertType(imported.integrationDomain, IntegrationDomain | None)
    result = imported.Evaluate({"input1": 0.5})
    assertType(result, MamdaniResult | tuple[OutputRecord, ...])

    if isinstance(result, tuple):
        assertType(result[0].outputId, str)

    else:
        assertType(result.integrationDomain, IntegrationDomain | None)

    LoadMamdaniFis(encoded, noFiring="midpoint")  # type: ignore[arg-type]
