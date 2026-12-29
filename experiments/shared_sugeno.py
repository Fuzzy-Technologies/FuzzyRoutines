# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Offline, block-local reuse experiment for the #407 Sugeno workload."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from experiments.sugeno_batch_workload import TRACE_MODES, TraceMode
from fuzzyroutines._sugeno_antecedents import _EvaluateAntecedents, _PreparedAntecedents
from fuzzyroutines._sugeno_batch import _CombineConsequents, _ComputeFirings, _ReduceConsequents
from fuzzyroutines._sugeno_chunk import _ChunkState, _DomainMask, _InputGrades
from fuzzyroutines._sugeno_consequents import _EvaluateConsequents
from fuzzyroutines._sugeno_model import _PrepareModel, _PreparedModel
from fuzzyroutines._sugeno_runner import _AllocateTrace, _CopyCoordinates, _FreezeTrace
from fuzzyroutines.exceptions import InvalidParameterError
from fuzzyroutines.inference import SugenoModel, _FiniteSum
from fuzzyroutines.sugeno_batches import SugenoBatchResult, SugenoBatchTrace, _ValidateCoordinates

MIN_NORMAL = np.finfo(np.float64).tiny


@dataclass(frozen=True, slots=True)
class Variant:
    """One validated model and its immutable keys for chunk-local reuse."""

    plan: _PreparedModel
    gradeKey: tuple[Any, ...]
    antecedentKey: tuple[tuple[Any, ...], _PreparedAntecedents]
    firingKey: tuple[Any, ...]


def Prepare(models: tuple[SugenoModel, ...], featureNames: tuple[str, ...]) -> tuple[tuple[Variant, ...], tuple[int, ...]]:
    """Check eligibility and the fixed rule structure, then construct exact stage keys."""

    if type(models) is not tuple or not models:
        raise InvalidParameterError("an ordered nonempty tuple of standard Sugeno models is required")

    if type(featureNames) is not tuple or any(type(name) is not str for name in featureNames):
        raise InvalidParameterError("feature names must be an ordered tuple of strings")

    variants = []
    structure = None

    for model in models:
        plan = _PrepareModel(model)
        shape = (plan.featureNames, plan.termNames, plan.ruleNames, plan.antecedents.programs)

        if structure is None:
            structure = shape

        if structure != shape or len(featureNames) != len(plan.featureNames) or set(featureNames) != set(plan.featureNames):
            raise InvalidParameterError("variants require identical ordered features, term names and rule graphs")

        sources = tuple(
            (column, source.name, tuple(
                (name, value.hex() if type(value) is float else value) for name, value in source.parameterItems
            ))
            for column, source in plan.termSources
        )
        gradeKey = (plan.universes, sources)
        antecedentKey = (gradeKey, plan.antecedents)
        firingKey = (antecedentKey, tuple(weight.hex() for weight in plan.weights))
        variants.append(Variant(plan, gradeKey, antecedentKey, firingKey))

    return tuple(variants), tuple(featureNames.index(name) for name in variants[0].plan.featureNames)


def Normalize(firings: NDArray[np.float64]) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    """Compute each healthy row's normalized strengths and mark exact-ratio fallbacks."""

    normalized = np.empty_like(firings)
    exact = np.zeros(len(firings), dtype=bool)

    for index, row in enumerate(firings):
        strengths = tuple(map(float, row))
        maximum = max(strengths)
        scaled = tuple(strength / maximum for strength in strengths)
        denominator = _FiniteSum(scaled)
        ratios = tuple(strength / denominator for strength in scaled)
        normalized[index] = ratios
        exact[index] = any(strength > 0 and ratio < MIN_NORMAL for strength, ratio in zip(strengths, ratios, strict=True))

    return normalized, exact


def Reduce(
    fired: NDArray[np.float64], consequences: NDArray[np.float64], normalized: NDArray[np.float64],
    exact: NDArray[np.bool_], *, full: bool,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]:
    """Reduce ordinary rows with shared ratios and delegate exact rows to the canonical kernel."""

    values = np.empty(len(fired), dtype=np.float64)
    ordinary = np.flatnonzero(~exact)

    with np.errstate(under="ignore"):
        contributions = normalized * consequences

    exactRatios = np.zeros_like(fired, dtype=bool)

    for index in ordinary:
        values[index] = _CombineConsequents(
            tuple(map(float, fired[index])), tuple(map(float, consequences[index])),
            tuple(map(float, contributions[index])), None,
        )

    if exact.any():
        fallback, trace = _ReduceConsequents(fired[exact], consequences[exact], fullTrace=full)
        values[exact] = fallback

        if trace is not None:
            normalized[exact] = trace.normalized
            contributions[exact] = trace.contributions
            exactRatios[exact] = trace.exactRatio

    return values, normalized, contributions, exactRatios


def SaveVariant(
    variant: Variant, coordinates: NDArray[np.float64], grades: NDArray[np.float64], gradeStatus: NDArray[np.uint8],
    antecedents: NDArray[np.float64], firings: NDArray[np.float64], firingStatus: NDArray[np.uint8],
    normalized: NDArray[np.float64], exact: NDArray[np.bool_], offset: int,
    values: NDArray[np.float64], status: NDArray[np.uint8], trace: SugenoBatchTrace | None,
) -> None:
    """Retain one chunk's outputs only after that variant's output-domain checks."""

    termRows = np.flatnonzero(gradeStatus == 0)
    status[:] = gradeStatus
    status[termRows] = firingStatus
    validFiring = firingStatus == 0
    firedRows = termRows[validFiring]
    consequences, consequentStatus, _ = _EvaluateConsequents(variant.plan.consequents, coordinates[firedRows])
    status[firedRows] = consequentStatus
    accepted = consequentStatus == 0
    rows = firedRows[accepted]
    goodFirings = firings[validFiring][accepted]
    selectedConsequences = consequences[accepted]
    full = trace.full if trace is not None else None
    reduced, ratios, contributions, exactRatios = Reduce(
        goodFirings, selectedConsequences, normalized[accepted], exact[accepted], full=full is not None,
    )
    finite = np.isfinite(reduced)
    inside = finite.copy()
    inside[finite] = _DomainMask(np, variant.plan.consequents.outputUniverse, reduced[finite])
    status[rows[~finite]] = 5
    status[rows[finite & ~inside]] = 4
    values[rows[inside]] = reduced[inside]

    if trace is not None:
        noFire = np.flatnonzero(status == 3) + offset
        valid = rows[inside] + offset
        strengths = goodFirings[inside]
        trace.firedRuleCount[noFire] = 0
        trace.maxFiringStrength[noFire] = 0.0
        trace.firedRuleCount[valid] = np.count_nonzero(strengths > 0, axis=1)
        trace.maxFiringStrength[valid] = strengths.max(axis=1)

        if full is not None:
            full.inputGrades[valid] = grades[rows[inside]]
            full.antecedents[valid] = antecedents[validFiring][accepted][inside]
            full.firings[valid] = strengths
            full.consequents[valid] = selectedConsequences[inside]
            full.normalized[valid] = ratios[inside]
            full.contributions[valid] = contributions[inside]
            full.exactRatios[valid] = exactRatios[inside]


def EvaluatePrepared(source, variants: tuple[Variant, ...], columns: tuple[int, ...], *,
                     rowChunk: int, variantChunk: int, trace: TraceMode) -> tuple[SugenoBatchResult, ...]:
    """Evaluate prepared variants while keeping intermediates within one row/variant block."""

    results = []
    rows = len(source)

    for variantStart in range(0, len(variants), variantChunk):
        group = variants[variantStart:variantStart + variantChunk]
        outputs = [
            (np.full(rows, np.nan), np.empty(rows, dtype=np.uint8), _AllocateTrace(np, variant.plan, rows, trace))
            for variant in group
        ]

        for offset in range(0, rows, rowChunk):
            end = min(offset + rowChunk, rows)
            coordinates = _CopyCoordinates(np, source, columns, offset, end)
            byGrade = {}
            byAntecedent = {}
            byFiring = {}

            for variant, (values, status, retained) in zip(group, outputs, strict=True):
                if variant.gradeKey not in byGrade:
                    state = _ChunkState(np.zeros(end - offset, dtype=np.uint8))
                    grades = _InputGrades(np, variant.plan, coordinates, state)
                    byGrade[variant.gradeKey] = (grades, state.status)

                grades, gradeStatus = byGrade[variant.gradeKey]

                if variant.antecedentKey not in byAntecedent:
                    byAntecedent[variant.antecedentKey] = _EvaluateAntecedents(variant.plan.antecedents, grades[gradeStatus == 0])

                antecedents = byAntecedent[variant.antecedentKey]

                if variant.firingKey not in byFiring:
                    firing, firingStatus = _ComputeFirings(antecedents, np.asarray(variant.plan.weights))
                    normalized, exact = Normalize(firing[firingStatus == 0])
                    byFiring[variant.firingKey] = (firing, firingStatus, normalized, exact)

                firing, firingStatus, normalized, exact = byFiring[variant.firingKey]
                SaveVariant(
                    variant, coordinates, grades, gradeStatus, antecedents, firing, firingStatus, normalized, exact,
                    offset, values[offset:end], status[offset:end], retained,
                )

        for variant, (values, status, retained) in zip(group, outputs, strict=True):
            valid = status == 0

            for array in (values, status, valid):
                array.setflags(write=False)

            _FreezeTrace(retained)
            plan = variant.plan
            results.append(SugenoBatchResult(values, status, valid, plan.featureNames, plan.termNames, plan.ruleNames, retained))

    return tuple(results)


def EvaluateShared(
    models: tuple[SugenoModel, ...], values: object, *, featureNames: tuple[str, ...],
    rowChunk: int, variantChunk: int, trace: TraceMode,
) -> tuple[SugenoBatchResult, ...]:
    """Validate a one-shot mask-mode experiment and retain outputs in supplied order."""

    if type(rowChunk) is not int or rowChunk < 1 or type(variantChunk) is not int or variantChunk < 1:
        raise InvalidParameterError("row and variant chunks must be positive integers")

    if type(trace) is not str or trace not in TRACE_MODES:
        raise InvalidParameterError("unsupported experiment trace mode")

    variants, columns = Prepare(models, featureNames)
    source = _ValidateCoordinates(np, values, len(featureNames))

    return EvaluatePrepared(source, variants, columns, rowChunk=rowChunk, variantChunk=variantChunk, trace=trace)
