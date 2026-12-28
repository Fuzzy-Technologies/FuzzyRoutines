# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Protect the Sugeno comparison workload without enforcing timing thresholds."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from experiments.benchmark_sugeno_batches import (
    BuildCase,
    BuildCases,
    RunComparison,
    SourceMetadata,
)

np = pytest.importorskip("numpy")

from experiments.sugeno_batch_workload import (
    DEFAULT_SEED,
    VARIANT_IDS,
    BuildModel,
    BuildObservations,
    CheckParity,
    EvaluateBatch,
    EvaluateScalar,
    ResultPayload,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("layout", ("list", "array"))
@pytest.mark.parametrize("trace", ("off", "summary", "full"))
def test_SugenoWorkloadPreservesOrderedRowsAndTraceEvidence(layout, trace):
    """Check all variants and the known error witnesses across a partial chunk."""

    source = BuildObservations(16, layout=layout)
    np.testing.assert_array_equal(source, BuildObservations(64)[:16])
    size = len(source)
    payload = {"off": 10 * size, "summary": 26 * size, "full": (26 + 8 * 4 + 41 * 3) * size + 8 * 3}

    for variant in VARIANT_IDS:
        model = BuildModel(variant)
        actual = EvaluateBatch(model, source, trace, 7)
        expected = EvaluateScalar(model, source, trace)
        evidence = CheckParity(model, actual, expected, trace)
        assert evidence["passed"], "scalar comparison must succeed before recording throughput"
        assert actual.status[:5].tolist() == [0, 1, 2, 3, 4 if variant.startswith("affine") else 0]
        assert ResultPayload(actual) == payload[trace], "retained array bytes must follow the ADR-0023 budget"


@pytest.mark.parametrize("order", ("constant", "affine"))
def test_VariantsChangeOnlyTheDesignatedParameterFamily(order):
    """Keep the repeated-call workload suitable for the reuse experiment."""

    source = BuildObservations(16)
    baseline = BuildModel(f"{order}-base")
    baseResult = EvaluateBatch(baseline, source, "full", 7)

    for change in ("consequent", "weight", "membership"):
        model = BuildModel(f"{order}-{change}")
        result = EvaluateBatch(model, source, "full", 7)
        assert tuple(rule.antecedent for rule in model.rules) == tuple(rule.antecedent for rule in baseline.rules)
        assert model.policy == baseline.policy
        assert result.ruleNames == baseResult.ruleNames and result.termNames == baseResult.termNames
        assert result.trace is not None and result.trace.full is not None
        assert baseResult.trace is not None and baseResult.trace.full is not None
        fields = {"consequent": "consequents", "weight": "ruleWeights", "membership": "inputGrades"}

        for family, field in fields.items():
            same = np.array_equal(getattr(result.trace.full, field), getattr(baseResult.trace.full, field), equal_nan=True)
            assert same == (change != family), f"{change} must change only its designated direct parameters or grades"

        assert not np.array_equal(result.values, baseResult.values, equal_nan=True), "each variant must produce a distinct output witness"


def test_ComparisonCallsEachVariantOnceWithTheSameSource():
    """Guard the independent-call reference used by the follow-up experiment."""

    case = next(case for case in BuildCases("full") if case.name == "small-variants")
    source, models = BuildCase(case, DEFAULT_SEED)

    with patch("experiments.sugeno_batch_workload.EvaluateBatch", wraps=EvaluateBatch) as evaluate:
        results, _ = RunComparison(case, source, models, "numpy")

    assert len(results) == evaluate.call_count == len(models)

    for call, model in zip(evaluate.call_args_list, models, strict=True):
        assert call.args[0] is model and call.args[1] is source, "variants must use the identical observation object in declaration order"
        assert call.args[2:] == (case.trace, case.chunkSize), "all variants must use the named case's trace and chunk policy"


@pytest.fixture(name="tmpPath")
def TemporaryPath(request):
    """Use the standard pytest fixture under the project naming convention."""

    return request.getfixturevalue("tmp_path")


def test_SugenoEnvironmentReportsUnavailablePhysicalMemory(monkeypatch):
    """Retain source provenance when the host does not provide sysconf."""

    monkeypatch.delattr(os, "sysconf", raising=False)
    environment = SourceMetadata(None)
    assert environment["physical_memory_bytes"] is None, "Unavailable physical memory must be reported as unknown."
    assert environment["engine_mode"] == "checkout", "The source engine must still be identified."


def test_SugenoBenchmarkCliWritesReportWithRawMeasurements(tmpPath):
    """Exercise the stdout boundary while checking only deterministic evidence."""

    output = tmpPath / "sugeno-report.json"

    with output.open("w", encoding="utf-8") as stdout:
        subprocess.run(
            [sys.executable, "-m", "experiments.benchmark_sugeno_batches", "--profile", "smoke",
             "--case", "single-row-control", "--no-memory"],
            cwd=ROOT, stdout=stdout, check=True,
        )

    report = json.loads(output.read_text(encoding="utf-8"))
    case, = report["results"]
    assert report["configuration"]["seed"] == DEFAULT_SEED
    assert case["shape"] == [1, 3] and case["parity"]["constant-base"]["status_counts"] == {"0": 1}

    for backend in ("scalar", "numpy"):
        data = case["timing"][backend]
        assert len(data["comparison_wall_ns"]["raw_samples"]) == 7
        assert len(data["per_variant"]["constant-base"]["full_call_wall_ns"]["raw_samples"]) == 7

    assert {"model_construction", "source_validation", "chunk_conversion", "trace_allocation",
            "kernel_including_trace_writes", "base_result_allocation_control"} <= case["diagnostic_ns"].keys()


def test_OptimizedPythonCannotWriteTimingEvidence(tmpPath):
    """Fail closed when the interpreter disables parity assertions."""

    output = tmpPath / "unverified-report.json"
    worker = subprocess.run(
        [sys.executable, "-O", "-m", "experiments.benchmark_sugeno_batches", "--profile", "smoke",
         "--case", "single-row-control", "--no-memory", "--output", str(output)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert worker.returncode != 0 and "parity requires unoptimized Python" in worker.stderr
    assert not output.exists(), "optimizing Python must not bypass a parity gate or publish a timing record"
