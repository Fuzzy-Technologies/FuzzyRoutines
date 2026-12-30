# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Ordered Mamdani row evaluation with bounded buffering and optional scalar traces.

Each row uses the public adaptive scalar evaluator. Importing this module
requires no numerical extra and changes no inference policy.
"""

from collections.abc import Iterable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import cast

from fuzzyroutines.defuzzification import CentroidPolicy
from fuzzyroutines.domain import ContinuousUniverse, IntegrationDomain
from fuzzyroutines.exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
)
from fuzzyroutines.inference import MamdaniModel, MamdaniResult
from fuzzyroutines.membership import MembershipScalar

__all__ = ["EvaluateMamdaniBatch", "MamdaniBatchRow"]

type _Row = tuple[str | int, Mapping[str, MembershipScalar]]


@dataclass(frozen=True, slots=True)
class MamdaniBatchRow:
    """Immutable outcome of one identified scalar observation.

    Attributes:
        index: Zero-based position in the entire source, including failures.
        sampleId: Original ID. Positions distinguish repeated IDs.
        value: Adaptive centroid in output units, or `None` on failure.
        failure: Scalar exception class name, or `None` on success.
        message: Scalar diagnostic on failure. No exception object is retained.
        trace: Original scalar result for a selected successful row, otherwise
            `None`. Membership callbacks retain their original ownership.
    """

    index: int
    sampleId: str | int
    value: MembershipScalar | None
    failure: str | None
    message: str | None
    trace: MamdaniResult | None


def _CheckId(sampleId: object) -> None:
    """Reject ambiguous identities before attaching evidence to a row."""

    if type(sampleId) not in (str, int):
        raise InvalidParameterTypeError("sample IDs must be built-in strings or integers")

    if isinstance(sampleId, str) and not sampleId.strip():
        raise InvalidParameterError("sample IDs must contain a non-whitespace character")


def _EvaluateRow(
    model: MamdaniModel,
    index: int,
    row: _Row,
    domain: IntegrationDomain,
    policy: CentroidPolicy,
    selected: frozenset[str | int],
) -> MamdaniBatchRow:
    """Preserve stream errors and record only the scalar evaluation failures."""

    if type(row) is not tuple or len(row) != 2 or not isinstance(row[1], Mapping):
        raise InvalidParameterTypeError(f"row {index} must be a (sampleId, inputs) tuple with a mapping")

    sampleId, inputs = row
    _CheckId(sampleId)

    try:
        result = model.Evaluate(inputs, domain, policy)

    except (InvalidParameterError, InvalidParameterTypeError, NumericalError) as error:
        return MamdaniBatchRow(index, sampleId, None, type(error).__name__, str(error), None)

    return MamdaniBatchRow(index, sampleId, result.value, None, None, result if sampleId in selected else None)


def _Chunks(
    model: MamdaniModel,
    rows: Iterable[_Row],
    domain: IntegrationDomain,
    policy: CentroidPolicy,
    chunkSize: int,
    selected: frozenset[str | int],
) -> Iterator[tuple[MamdaniBatchRow, ...]]:
    """Evaluate before advancing the source, which may reuse its input mapping."""

    chunk = []

    for index, row in enumerate(rows):
        chunk.append(_EvaluateRow(model, index, row, domain, policy, selected))

        if len(chunk) == chunkSize:
            yield tuple(chunk)
            chunk.clear()

    if chunk:
        yield tuple(chunk)


def EvaluateMamdaniBatch(
    model: MamdaniModel,
    rows: Iterable[_Row],
    *,
    integrationDomain: IntegrationDomain,
    centroidPolicy: CentroidPolicy | None = None,
    chunkSize: int = 8,
    traceIds: tuple[str | int, ...] = (),
) -> Iterator[tuple[MamdaniBatchRow, ...]]:
    """Evaluate an ordered stream using the scalar adaptive centroid for every row.

    Args:
        model: Scalar Mamdani model. Custom membership functions must be pure.
        rows: Ordered iterable of plain `(sampleId, inputs)` tuples. IDs are
            nonblank built-in strings or built-in integers excluding booleans.
            Each mapping must supply exactly the model's named coordinates.
        integrationDomain: Closed interval within the output universe.
        centroidPolicy: Shared integration settings, defaulting to the scalar policy.
        chunkSize: Positive built-in integer limiting rows per returned tuple.
        traceIds: Tuple of IDs selecting all matching successful rows. Unknown
            IDs select nothing. Integer and string IDs are distinct.

    Returns:
        One-pass iterator of nonempty tuples in source order. The final tuple
        may be short. An empty stream yields nothing. Reading stops at each
        chunk boundary until the caller requests the next tuple.

    Raises:
        InvalidParameterTypeError: Invalid model, stream, settings, row layout
            or ID type. Row layout and ID errors stop iteration.
        InvalidParameterError: A nonpositive chunk size or blank ID.
        InvalidDomainError: The integration interval exceeds the output universe.

    Notes:
        Settings are checked before reading rows. Malformed rows and source
        errors abort the pending chunk. During scalar evaluation only
        `InvalidParameterError`, `InvalidParameterTypeError`, `NumericalError`
        and their subclasses become row failures. Other exceptions propagate.
    """

    if not isinstance(model, MamdaniModel):
        raise InvalidParameterTypeError("model must be a MamdaniModel")

    if not isinstance(integrationDomain, IntegrationDomain):
        raise InvalidParameterTypeError("integrationDomain must be an IntegrationDomain")

    integrationDomain.ValidateWithin(cast(ContinuousUniverse, model.output.terms[0].fuzzySet.universe))

    if centroidPolicy is None:
        centroidPolicy = CentroidPolicy()

    elif not isinstance(centroidPolicy, CentroidPolicy):
        raise InvalidParameterTypeError("centroidPolicy must be a CentroidPolicy")

    if type(chunkSize) is not int:
        raise InvalidParameterTypeError("chunkSize must be a built-in integer")

    if chunkSize <= 0:
        raise InvalidParameterError("chunkSize must be positive")

    if not isinstance(rows, Iterable) or isinstance(rows, (Mapping, AbstractSet, str, bytes, bytearray)):
        raise InvalidParameterTypeError("rows must be an ordered iterable of identified observations")

    if type(traceIds) is not tuple:
        raise InvalidParameterTypeError("traceIds must be a tuple")

    for sampleId in traceIds:
        _CheckId(sampleId)

    return _Chunks(model, rows, integrationDomain, centroidPolicy, chunkSize, frozenset(traceIds))
