# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Strict consumer of typed native and source-preserving FIS export."""

from pathlib import Path
from typing import assert_type as assertType

from fuzzyroutines.composition import ModelComposition
from fuzzyroutines.domain import IntegrationDomain
from fuzzyroutines.fis import FisDocument
from fuzzyroutines.fis_writer import DumpFis, WriteFis
from fuzzyroutines.inference import MamdaniModel, SugenoModel


def CheckFisWriter(
    destination: Path, document: FisDocument, mamdani: MamdaniModel, sugeno: SugenoModel, pair: ModelComposition,
) -> None:
    """Check result types, explicit metadata loss and ordered row identities."""

    assertType(DumpFis(document, discardMetadata=True), bytes)
    assertType(DumpFis(mamdani, name="fan", integrationDomain=IntegrationDomain(0, 1), discardMetadata=True), bytes)
    assertType(DumpFis(sugeno, name="power", outputName="demand", discardMetadata=True), bytes)
    assertType(WriteFis(destination, pair, name="pair", ruleOrder=("base", "high"), discardMetadata=True), Path)
    assertType(WriteFis(destination, document, discardMetadata=True, overwrite=True), Path)

    DumpFis(document, discardMetadata=False)  # type: ignore[arg-type]
    DumpFis(sugeno, name="power", outputName="demand")  # type: ignore[call-arg]
    DumpFis(pair, ruleOrder=["r1"], discardMetadata=True)  # type: ignore[arg-type]
    WriteFis("power.fis", document, discardMetadata=True)  # type: ignore[arg-type]
