# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Deterministic type-1 text FIS export for the local exchange profile.

The text represents the mathematical system. Keep the native project for
routing IDs, numerical settings, presentation, comments and rule names.
A vendor's numeric fallback for undefined inference is outside this profile.
Independent MATLAB qualification remains pending.
"""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from unicodedata import category as UnicodeCategory

from ._config_json import _MAX_BYTES
from ._fis_export import _Bound, _Number, _Project, _Table, _Unsupported, _Variable
from .composition import ModelComposition
from .domain import IntegrationDomain
from .fis import FisDocument, FisError, FisVariable, ParseFis
from .inference import MamdaniModel, SugenoModel

__all__ = ["DumpFis", "WriteFis"]


def _FromDocument(source: FisDocument) -> _Table:
    """Preserve positional references and display names from parsed source data."""

    system = source.system

    for size, field, limit, key in (
        (len(source.inputs), system.numInputs, 256, "NumInputs"),
        (len(source.outputs), system.numOutputs, 64, "NumOutputs"),
        (len(source.rules), system.numRules, 4096, "NumRules"),
    ):
        _Bound(size, limit, "System." + key)

        if type(field.value) is not int or field.value != size:
            raise _Unsupported("System." + key, "The declared count must match the records.")

    if _Number(system.version.value, "System.Version") != 2.0:
        raise _Unsupported("System.Version", "Only the 2.0 text profile is supported.")

    def Extract(variable: FisVariable) -> _Variable:
        """Read the ordered source terms, including unused declarations."""

        return variable.name.value, variable.range.value, variable.memberships

    return _Table(
        system.name.value, system.kind.value,
        (system.andMethod.value, system.orMethod.value, system.impMethod.value, system.aggMethod.value,
         system.defuzzMethod.value),
        tuple(map(Extract, source.inputs)), tuple(map(Extract, source.outputs)), source.rules,
    )


def _Quote(label: str, path: str) -> str:
    """Quote one printable label without assuming an escaping convention."""

    if (
        type(label) is not str or len(label) > 256 or not label.strip()
        or any(UnicodeCategory(char) in ("Cc", "Cf", "Cs", "Zl", "Zp") for char in label)
        or "'" in label or '"' in label
    ):
        raise _Unsupported(path, "Expected 1 to 256 printable characters without quotes and a nonblank name.")

    return f"'{label}'"


def _Decimal(value: object, path: str) -> str:
    """Retain the shortest round-trip decimal spelling with an optional exponent."""

    return repr(_Number(value, path)).removesuffix(".0")


def _Vector(values: tuple[float, ...], path: str) -> str:
    """Render a bounded numeric vector without locale-sensitive formatting."""

    _Bound(len(values), 257, path)

    return "[" + " ".join(_Decimal(value, path) for value in values) + "]"


def _Indices(values: tuple[int, ...], path: str) -> str:
    """Allow only small signed integers in index and connector positions."""

    _Bound(len(values), 256, path)

    if any(type(value) is not int or abs(value) > 256 for value in values):
        raise FisError("Invalid rule index.", category="bad_reference", path=path)

    return " ".join(map(str, values))


def _Encode(table: _Table) -> bytes:
    """Bound the output as each field is appended and validate the final text."""

    buffer = bytearray()

    def Emit(line: str) -> None:
        """Stop before exceeding the shared byte or line-length limits."""

        encoded = line.encode("utf-8")

        if len(line) > 8192 or len(buffer) + len(encoded) + 1 > _MAX_BYTES:
            raise FisError("FIS text exceeds profile bounds.", category="limit_exceeded", path="System")

        buffer.extend(encoded)
        buffer.append(10)

    Emit("[System]")
    Emit("Name=" + _Quote(table.name, "System.Name"))
    Emit("Type=" + _Quote(table.kind, "System.Type"))
    Emit("Version=2.0")
    Emit(f"NumInputs={len(table.inputs)}")
    Emit(f"NumOutputs={len(table.outputs)}")
    Emit(f"NumRules={len(table.rows)}")

    for key, value in zip(("AndMethod", "OrMethod", "ImpMethod", "AggMethod", "DefuzzMethod"), table.methods, strict=True):
        Emit(key + "=" + _Quote(value, "System." + key))

    for prefix, variables in (("Input", table.inputs), ("Output", table.outputs)):
        for i, (name, interval, terms) in enumerate(variables, 1):
            section = f"{prefix}{i}"
            _Bound(len(terms), 256, section + ".NumMFs")
            Emit("")
            Emit(f"[{section}]")
            Emit("Name=" + _Quote(name, section + ".Name"))
            Emit("Range=" + _Vector(interval, section + ".Range"))
            Emit(f"NumMFs={len(terms)}")

            for j, term in enumerate(terms, 1):
                path = f"{section}.MF{j}"
                label = _Quote(term.name, path)
                family = _Quote(term.family, path)
                Emit(f"MF{j}={label}:{family},{_Vector(term.parameters, path)}")

    Emit("")
    Emit("[Rules]")

    for index, row in enumerate(table.rows, 1):
        path = f"Rules[{index}]"
        inputs = _Indices(row.antecedents, path)
        outputs = _Indices(row.consequents, path)
        weight = _Decimal(row.weight, path + ".Weight")
        Emit(f"{inputs}, {outputs} ({weight}) : {_Indices((row.connector,), path)}")

    data = bytes(buffer)
    ParseFis(data)

    return data


def DumpFis(
    source: MamdaniModel | SugenoModel | ModelComposition | FisDocument,
    *,
    discardMetadata: Literal[True],
    name: str | None = None,
    outputName: str | None = None,
    integrationDomain: IntegrationDomain | None = None,
    ruleOrder: tuple[str, ...] | None = None,
) -> bytes:
    """Validate a complete type-1 system and return canonical UTF-8 bytes.

    Args:
        source: Native scalar, fail-fast composition or parsed document.
            Mamdani outputs retain the variable name. A named Sugeno output
            uses its binding ID and one term per rule. Use a document to
            retain original display names and unused Sugeno terms.
        discardMetadata: Explicit acknowledgement that source layout,
            rule IDs, routing IDs and presentation metadata are omitted.
        name: Required system name for native models. A document has its own.
        outputName: Required output name for a scalar Sugeno model.
        integrationDomain: Explicit matching centroid interval for scalar Mamdani.
        ruleOrder: Complete ordered union of rule names for a composition.
            Each component must be a subsequence with matching shared rows.
            An omitted component contributes a zero consequence index.

    Returns:
        Self-contained LF-terminated text with exact binary64 parameters.

    Raises:
        FisError: A field, option or combination cannot be represented.
    """

    if discardMetadata is not True:
        raise _Unsupported("System", "Acknowledge omission of presentation metadata explicitly.")

    if isinstance(source, FisDocument):
        if any(value is not None for value in (name, outputName, integrationDomain, ruleOrder)):
            raise _Unsupported("System", "A document already declares names, ranges and row order.")

        return _Encode(_FromDocument(source))

    if name is None:
        raise _Unsupported("System.Name", "Declare the native system name.")

    return _Encode(_Project(source, name, outputName, integrationDomain, ruleOrder))


def WriteFis(
    destination: Path,
    source: MamdaniModel | SugenoModel | ModelComposition | FisDocument,
    *,
    discardMetadata: Literal[True],
    name: str | None = None,
    outputName: str | None = None,
    integrationDomain: IntegrationDomain | None = None,
    ruleOrder: tuple[str, ...] | None = None,
    overwrite: bool = False,
) -> Path:
    """Publish a validated text FIS atomically in an existing directory.

    Args:
        destination: Explicit file path with a .fis suffix.
        source: Complete native model or parsed document.
        discardMetadata: Acknowledge omission of non-FIS metadata as in DumpFis.
        name: System name for native models.
        outputName: Output name for scalar Sugeno.
        integrationDomain: Matching centroid interval for scalar Mamdani.
        ruleOrder: Shared ordered row identities for named outputs.
        overwrite: Allow atomic replacement of an existing destination entry.

    Returns:
        Absolute destination of the complete file.

    Raises:
        FisError: The model or options are unsupported.
        OSError: Staging, publication or cleanup failed. If the destination
            was already published, the message identifies it and the
            remaining temporary link.
    """

    if destination.suffix.lower() != ".fis":
        raise _Unsupported("Destination", "Use a .fis suffix.")

    data = DumpFis(
        source, discardMetadata=discardMetadata, name=name, outputName=outputName,
        integrationDomain=integrationDomain, ruleOrder=ruleOrder,
    )

    return _PublishExchange(destination, data, overwrite=overwrite)


def _PublishExchange(destination: Path, data: bytes, *, overwrite: bool) -> Path:
    """Stage complete validated FIS or project bytes before atomic publication."""

    if type(overwrite) is not bool:
        raise _Unsupported("Destination", "Use an explicit boolean overwrite option.")

    target = destination.absolute()
    staged: Path | None = None

    try:
        with NamedTemporaryFile(dir=target.parent, prefix=".fuzzy-fis-", delete=False) as stream:
            staged = Path(stream.name)

            if stream.write(data) != len(data):
                raise OSError(f"Incomplete write to temporary file {staged}.")

        if overwrite:
            staged.replace(target)

            return target

        os.link(staged, target)

    except BaseException as failure:
        # A cleanup error must not mask a collision or another publication failure.
        if staged is not None:
            try:
                staged.unlink(missing_ok=True)

            except OSError as cleanup:
                failure.add_note(f"Could not remove temporary file {staged}. {cleanup}")

        raise

    try:
        staged.unlink(missing_ok=True)

    except OSError as error:
        raise OSError(f"Target {target} already published. Could not remove temporary link {staged}. {error}") from error

    return target
