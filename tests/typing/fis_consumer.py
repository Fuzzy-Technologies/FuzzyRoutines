# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict consumer of the bounded FIS source records and native Sugeno binding."""

from typing import Literal
from typing import assert_type as assertType

from fuzzyroutines.composition import ModelComposition
from fuzzyroutines.fis import (
    BuildSugenoFis,
    FisDocument,
    FisError,
    FisLocation,
    FisMembership,
    FisRule,
    FisVariable,
    LoadSugenoFis,
    ParseFis,
    SugenoFisImport,
)
from fuzzyroutines.inference import SugenoModel


def CheckFisConsumer(encoded: bytes) -> None:
    """Inspect precise source types before narrowing an imported model."""

    document = ParseFis(encoded)
    assertType(document, FisDocument)
    assertType(document.system.name.value, str)
    assertType(document.system.kind.value, Literal["mamdani", "sugeno"])
    assertType(document.system.version.value, float)
    assertType(document.system.numInputs.value, int)
    assertType(document.system.andMethod.value, str)
    assertType(document.system.name.location, FisLocation)
    assertType(document.system.name.location.path, str)
    assertType(document.system.name.location.line, int | None)
    assertType(document.inputs, tuple[FisVariable, ...])
    assertType(document.outputs[0].range.value, tuple[float, float])
    assertType(document.inputs[0].memberships, tuple[FisMembership, ...])
    assertType(document.inputs[0].memberships[0].parameters, tuple[float, ...])
    assertType(document.rules, tuple[FisRule, ...])
    assertType(document.rules[0].antecedents, tuple[int, ...])
    assertType(document.rules[0].consequents, tuple[int, ...])
    assertType(document.rules[0].weight, float)
    assertType(document.rules[0].connector, int)
    assertType(document.rules[0].location.line, int | None)

    importResult = BuildSugenoFis(document, noFiring="raise")
    assertType(importResult, SugenoFisImport)
    assertType(importResult.document, FisDocument)
    assertType(importResult.model, SugenoModel | ModelComposition)
    assertType(LoadSugenoFis(encoded, noFiring="raise"), SugenoFisImport)

    try:
        ParseFis(encoded)

    except FisError as error:
        assertType(error.category, str)
        assertType(error.path, str)
        assertType(error.line, int | None)

    ParseFis("filename.fis")  # type: ignore[arg-type]
    LoadSugenoFis(encoded, noFiring="midpoint")  # type: ignore[arg-type]
    document.rules[0].weight = 0.5  # type: ignore[misc]
