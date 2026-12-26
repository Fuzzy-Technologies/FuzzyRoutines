# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Protect experiment bounds, reuse identity and original #407 results."""

from dataclasses import replace
from unittest.mock import patch

import pytest

np = pytest.importorskip("numpy")

from experiments import shared_sugeno as prototype  # noqa: E402
from experiments.benchmark_shared_sugeno import AssertBatchEqual  # noqa: E402
from experiments.sugeno_batch_workload import (  # noqa: E402
    FEATURE_NAMES,
    VARIANT_IDS,
    BuildModel,
    BuildObservations,
    CheckParity,
    EvaluateBatch,
    EvaluateScalar,
)
from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError  # noqa: E402
from fuzzyroutines.operators import TNormPolicy  # noqa: E402
from fuzzyroutines.sugeno_batches import EvaluateSugenoBatch  # noqa: E402


@pytest.mark.parametrize("trace", ("off", "summary", "full"))
@pytest.mark.parametrize("layout", ("list", "array"))
def test_SharedExperimentPreservesResultsAcrossChunksAndVariantOrder(trace, layout):
    """Match scalar and independent public calls at explicit row and variant positions."""

    names = (*VARIANT_IDS[::-1], VARIANT_IDS[1], VARIANT_IDS[4])
    source = BuildObservations(16, layout=layout)
    models = tuple(map(BuildModel, names))
    references = tuple(EvaluateBatch(model, source, trace, 7) for model in models)

    for rowChunk, variantChunk in ((1, 1), (7, 3), (64, 20)):
        actual = prototype.EvaluateShared(
            models, source, featureNames=FEATURE_NAMES, rowChunk=rowChunk, variantChunk=variantChunk, trace=trace,
        )

        for model, result, reference in zip(models, actual, references, strict=True):
            AssertBatchEqual(result, reference)
            assert CheckParity(model, result, EvaluateScalar(model, source, trace), trace)["passed"]


def test_OneBlockReusesOnlyStagesWithMatchingDependencies():
    """Count work for parameter and operator changes within an actual evaluation."""

    models = tuple(map(BuildModel, VARIANT_IDS[:4]))
    changed = replace(models[0], policy=replace(models[0].policy, conjunction=TNormPolicy("logic")))
    models = (*models, changed)
    source = BuildObservations(16)

    with (
        patch.object(prototype, "_InputGrades", wraps=prototype._InputGrades) as grades,
        patch.object(prototype, "_EvaluateAntecedents", wraps=prototype._EvaluateAntecedents) as antecedents,
        patch.object(prototype, "Normalize", wraps=prototype.Normalize) as ratios,
    ):
        actual = prototype.EvaluateShared(models, source, featureNames=FEATURE_NAMES, rowChunk=16, variantChunk=5, trace="full")

    assert (grades.call_count, antecedents.call_count, ratios.call_count) == (2, 3, 4)

    for model, result in zip(models, actual, strict=True):
        AssertBatchEqual(result, EvaluateBatch(model, source, "full", 16))

    assert not np.array_equal(actual[0].values, actual[-1].values, equal_nan=True), "changed operator must recompute rule evidence"


def test_ChangingCoordinatesOrBindingCannotReusePreviousIntermediates():
    """Verify a one-shot prototype has no cache across changed inputs and column names."""

    model = BuildModel("affine-base")
    source = BuildObservations(16).copy()

    def Run(names):
        """Compare a fresh prototype call with independent column binding."""

        actual, = prototype.EvaluateShared((model,), source, featureNames=names, rowChunk=7, variantChunk=1, trace="full")
        reference = EvaluateSugenoBatch(model, source, featureNames=names, chunkSize=7, onError="mask", trace="full")
        AssertBatchEqual(actual, reference)

        return actual.values

    first = Run(FEATURE_NAMES)
    source[0, 2] = 0.375
    changed = Run(FEATURE_NAMES)
    remapped = Run(("gate", "a", "b"))
    assert first[0] != changed[0] != remapped[0]


def test_InvalidExperimentShapesAndModelsFailExplicitly():
    """Reject malformed bounds and structure before processing rows."""

    model = BuildModel("constant-base")
    source = BuildObservations(16)

    for rowChunk, variantChunk, names in ((True, 1, FEATURE_NAMES), (8, 0, FEATURE_NAMES), (8, 1, ("a", "a", "b"))):
        with pytest.raises(InvalidParameterError):
            prototype.EvaluateShared((model,), source, featureNames=names, rowChunk=rowChunk, variantChunk=variantChunk, trace="off")

    renamed = replace(model, rules=(replace(model.rules[0], name="renamed"), *model.rules[1:]))

    with pytest.raises(InvalidParameterError, match="identical"):
        prototype.EvaluateShared((model, renamed), source, featureNames=FEATURE_NAMES, rowChunk=8, variantChunk=2, trace="off")

    with pytest.raises(InvalidParameterTypeError):
        prototype.EvaluateShared((object(),), source, featureNames=FEATURE_NAMES, rowChunk=8, variantChunk=1, trace="off")


@pytest.mark.parametrize("weight", (1e-310, float.fromhex("0x0.0000000000001p-1022")))
def test_SharedNormalizationPreservesExactRatiosAndUnderflowClassification(weight):
    """Reuse ordinary denominators without changing the engine's exact fallback."""

    baseline = BuildModel("constant-base")
    model = replace(baseline, rules=(replace(baseline.rules[0], weight=weight), *baseline.rules[1:]))
    source = BuildObservations(16)
    actual, duplicate = prototype.EvaluateShared(
        (model, model), source, featureNames=FEATURE_NAMES, rowChunk=7, variantChunk=2, trace="full",
    )
    reference = EvaluateBatch(model, source, "full", 7)
    AssertBatchEqual(actual, reference)
    AssertBatchEqual(duplicate, reference)

    if weight == 1e-310:
        assert actual.trace is not None and actual.trace.full is not None
        assert actual.trace.full.exactRatios.any(), "the witness must enter the exact ratio fallback"

    else:
        assert (actual.status == 5).any(), "positive firing underflow must be a numerical row failure"
