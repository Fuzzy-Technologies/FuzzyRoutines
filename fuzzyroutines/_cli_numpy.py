# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bind the calculator to the optional, separately type-checked NumPy backend."""

from collections.abc import Iterable

from ._cli_batch import _BatchError, _Outcome
from .configuration import SugenoBinding
from .exceptions import InvalidParameterError, InvalidParameterTypeError


def EvaluateRows(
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
