# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Read bounded tabular calculator inputs and retain ordered row outcomes."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import Literal, NoReturn, TextIO

from ._config_json import _MAX_BYTES, ConfigurationError, DecodeConfigJson, JsonNumber
from .configuration import ModelConfiguration, SugenoBinding
from .exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
    UndefinedResultError,
)

_MAX_ROWS = 4096
_CHUNK_SIZE = 64
_ID_COLUMN = "$id"

type _ScalarEvaluator = Callable[[dict[str, float | str]], dict[str, object]]
type _Outcome = dict[str, object] | _BatchError


class _BatchError(Exception):
    """Classify a batch failure and attach its source row when known."""

    def __init__(
        self, category: Literal["usage", "evaluation", "io", "capability"], detail: str, message: str,
    ) -> None:
        """Store the stable diagnostic categories separately from wording."""

        super().__init__(message)
        self.category = category
        self.detail = detail
        self.row: dict[str, object] | None = None

    def Diagnostic(self) -> dict[str, object]:
        """Render the common error payload for either output stream."""

        return {"category": self.category, "detailCategory": self.detail, "message": str(self)}


@dataclass(frozen=True, slots=True)
class _NumberToken:
    """Retain the JSON spelling until the owning row is validated."""

    token: str


@dataclass(frozen=True, slots=True)
class _InputRow:
    """Associate source identity with coordinates or a row-local failure."""

    identity: dict[str, object]
    coordinates: tuple[float, ...] | _BatchError


def _ReadSource(inputPath: str, stdin: TextIO) -> str:
    """Read at most the batch wire limit plus one byte from the selected source."""

    try:
        if inputPath == "-":
            buffer = getattr(stdin, "buffer", None)
            encoded = stdin.read(_MAX_BYTES + 1).encode("utf-8") if buffer is None else buffer.read(_MAX_BYTES + 1)

        else:
            with Path(inputPath).open("rb") as source:
                encoded = source.read(_MAX_BYTES + 1)

    except (OSError, ValueError) as error:
        raise _BatchError("io", "input-read", str(error)) from error

    if len(encoded) > _MAX_BYTES:
        raise _BatchError("usage", "input-limit", f"Batch input exceeds {_MAX_BYTES:,} bytes.")

    try:
        return encoded.decode("utf-8")

    except UnicodeDecodeError as error:
        raise _BatchError("usage", "malformed-input", "Batch input must be UTF-8.") from error


def _JsonMembers(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate members before the decoder discards their identities."""

    members: dict[str, object] = {}

    for key, value in pairs:
        if key in members:
            raise _BatchError("usage", "malformed-input", f"Duplicate JSON member: {key!r}.")

        members[key] = value

    return members


def _RejectConstant(token: str) -> NoReturn:
    """Reject Python's nonstandard extensions to the JSON number grammar."""

    raise _BatchError("usage", "malformed-input", f"Invalid JSON constant: {token!r}.")


def _ReadTable(source: str, formatName: Literal["json", "csv"]) -> tuple[Sequence[object], list[object]]:
    """Read one ordered schema and its bounded sequence of records."""

    if formatName == "json":
        try:
            table = json.loads(
                source, object_pairs_hook=_JsonMembers, parse_int=_NumberToken, parse_float=_NumberToken,
                parse_constant=_RejectConstant,
            )

        except (json.JSONDecodeError, RecursionError) as error:
            raise _BatchError("usage", "malformed-input", "Expected a UTF-8 JSON batch document.") from error

        if (
            not isinstance(table, dict) or table.keys() != {"columns", "rows"}
            or not isinstance(table["columns"], list) or not isinstance(table["rows"], list)
        ):
            raise _BatchError("usage", "schema", "Expected a JSON object with columns and rows arrays.")

        columns, rows = table["columns"], table["rows"]

    else:
        reader = csv.reader(io.StringIO(source, newline=""), strict=True)

        try:
            columns = next(reader, [])
            rows = []

            for row in reader:
                rows.append(row)

                if len(rows) > _MAX_ROWS:
                    break

        except csv.Error as error:
            raise _BatchError("usage", "malformed-input", f"Malformed CSV record: {error}.") from error

    if len(rows) > _MAX_ROWS:
        raise _BatchError("usage", "input-limit", f"Batch input exceeds {_MAX_ROWS:,} rows.")

    return columns, rows


def _Number(cell: object, column: str, formatName: Literal["json", "csv"]) -> float:
    """Apply the scalar command's finite JSON-number policy to one coordinate."""

    if cell is None or (formatName == "csv" and cell == ""):
        raise _BatchError("usage", "missing-value", f"Missing a value for column {column!r}.")

    token = cell.token if isinstance(cell, _NumberToken) else cell if formatName == "csv" else None
    message = f"Expected a finite JSON number for column {column!r}."

    if not isinstance(token, str):
        raise _BatchError("usage", "invalid-number", message)

    try:
        decoded = DecodeConfigJson(token.encode("ascii"))

    except (ConfigurationError, UnicodeEncodeError) as error:
        raise _BatchError("usage", "invalid-number", message) from error

    if not isinstance(decoded, JsonNumber) or decoded.token != token:
        raise _BatchError("usage", "invalid-number", message)

    return decoded.binary64


def _BindRow(
    index: int, row: object, columns: tuple[str, ...], hasId: bool, formatName: Literal["json", "csv"],
) -> _InputRow:
    """Retain the source index and optional ID even on invalid coordinates."""

    identity: dict[str, object] = {"index": index}

    try:
        if not isinstance(row, list):
            raise _BatchError("usage", "row-width", "Expected an array of cells for this row.")

        if hasId:
            if not row or not isinstance(row[0], str) or not row[0]:
                raise _BatchError("usage", "row-id", "Expected a nonempty string in the $id column.")

            try:
                row[0].encode("utf-8")

            except UnicodeEncodeError as error:
                raise _BatchError("usage", "row-id", "The $id column must contain valid Unicode.") from error

            identity["id"] = row[0]

        values = row[int(hasId):]

        if len(values) != len(columns):
            raise _BatchError("usage", "row-width", "The row width must match the declared columns.")

        coordinates = tuple(_Number(cell, name, formatName) for name, cell in zip(columns, values, strict=True))

    except _BatchError as error:
        return _InputRow(identity, error)

    return _InputRow(identity, coordinates)


def _ScalarResult(columns: tuple[str, ...], coordinates: tuple[float, ...], evaluate: _ScalarEvaluator) -> _Outcome:
    """Delegate numeric inference to the scalar command's existing formatter."""

    values: dict[str, float | str] = dict(zip(columns, coordinates, strict=True))

    try:
        return evaluate(values)

    except InvalidDomainError as error:
        return _BatchError("evaluation", "outside-domain", str(error))

    except UndefinedResultError as error:
        return _BatchError("evaluation", "undefined-result", str(error))

    except NumericalError as error:
        return _BatchError("evaluation", "numerical", str(error))


def _NumpyResults(
    binding: SugenoBinding, featureNames: tuple[str, ...], coordinates: list[tuple[float, ...]],
) -> Iterable[_Outcome]:
    """Delegate numeric Sugeno inference and translate the public row statuses."""

    from .sugeno_batches import EvaluateSugenoBatch

    try:
        result = EvaluateSugenoBatch(binding.model, coordinates, featureNames=featureNames, onError="mask")

    except ImportError as error:
        raise _BatchError("capability", "numpy", str(error)) from error

    except (InvalidParameterError, InvalidParameterTypeError) as error:
        raise _BatchError("usage", "unsupported-model", str(error)) from error

    failures = {
        1: ("invalid-number", "An input coordinate is not finite."),
        2: ("outside-domain", "An input coordinate is outside its universe."),
        3: ("undefined-result", "No rule fired for this observation."),
        4: ("outside-domain", "A consequent or output is outside its universe."),
        5: ("numerical", "Numerical failure during rule evaluation."),
    }

    for status, value in zip(result.status, result.values, strict=True):
        if status == 0:
            yield {"kind": "sugeno", "method": "normalized-weighted-average", "value": float(value)}

        else:
            detail, message = failures[int(status)]

            yield _BatchError("evaluation", detail, message)


def EvaluateBatch(
    model: ModelConfiguration,
    inputPath: str,
    formatName: Literal["json", "csv"],
    onError: Literal["fail-fast", "row"],
    backend: Literal["scalar", "numpy"],
    stdin: TextIO,
    evaluateScalar: _ScalarEvaluator,
) -> list[dict[str, object]]:
    """Validate tabular input and prepare a bounded atomic stream of row records."""

    binding = model.inference

    if binding is None:
        raise _BatchError("usage", "unsupported-model", "The selected model has no inference rules.")

    if backend == "numpy" and not isinstance(binding, SugenoBinding):
        raise _BatchError("usage", "unsupported-model", "The NumPy backend requires an eligible Sugeno model.")

    wireColumns, rows = _ReadTable(_ReadSource(inputPath, stdin), formatName)
    hasId = bool(wireColumns) and wireColumns[0] == _ID_COLUMN
    columns = tuple(column for column in wireColumns[int(hasId):] if isinstance(column, str))
    inputs = {
        inputId: variable.name
        for (inputId, _), variable in zip(binding.inputs, binding.model.inputs, strict=True)
    }

    if len(columns) + int(hasId) != len(wireColumns) or len(columns) != len(inputs) or set(columns) != inputs.keys():
        raise _BatchError("usage", "schema", f"Columns must contain each input ID once: {list(inputs)!r}.")

    featureNames = tuple(inputs[column] for column in columns)
    records: list[dict[str, object]] = []

    for rawChunk in batched(enumerate(rows), _CHUNK_SIZE):
        chunk = [_BindRow(index, row, columns, hasId, formatName) for index, row in rawChunk]
        results: Iterable[_Outcome] = ()

        if backend == "numpy" and isinstance(binding, SugenoBinding):
            numeric = [row.coordinates for row in chunk if isinstance(row.coordinates, tuple)]
            results = list(_NumpyResults(binding, featureNames, numeric))

        numpyRows = iter(results)

        for row in chunk:
            if isinstance(row.coordinates, _BatchError):
                outcome: _Outcome = row.coordinates

            elif backend == "numpy":
                outcome = next(numpyRows)

            else:
                outcome = _ScalarResult(columns, row.coordinates, evaluateScalar)

            if isinstance(outcome, _BatchError):
                if onError == "fail-fast":
                    outcome.row = row.identity

                    raise outcome

                records.append({"row": row.identity, "error": outcome.Diagnostic()})

            else:
                records.append({"row": row.identity, "result": outcome})

    if not rows and backend == "numpy" and isinstance(binding, SugenoBinding):
        # An empty batch still validates model eligibility and backend availability.
        list(_NumpyResults(binding, featureNames, []))

    return records
