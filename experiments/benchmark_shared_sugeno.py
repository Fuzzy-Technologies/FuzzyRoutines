# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Compare block-local Sugeno reuse with the independent #407 control."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tracemalloc
from dataclasses import asdict, fields
from hashlib import sha256
from pathlib import Path

import numpy as np

from experiments.benchmark_sugeno_batches import (
    Case,
    MeasureOperations,
    RunComparison,
    SourceMetadata,
    WorkersCommand,
)
from experiments.benchmark_vectorized_membership import GetRssBytes, MeasurePair, ValidateConfiguration
from experiments.shared_sugeno import EvaluateShared, Prepare
from experiments.sugeno_batch_workload import (
    DEFAULT_SEED,
    FEATURE_NAMES,
    ON_ERROR,
    VARIANT_IDS,
    WORKLOAD_ID,
    BuildModel,
    BuildObservations,
    CheckParity,
    EvaluateScalar,
    RequireUnoptimizedPython,
    ResultPayload,
)
from fuzzyroutines.sugeno_batches import SugenoBatchResult, _ValidateCoordinates

MODULE = "experiments.benchmark_shared_sugeno"
ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    "constant-consequent": ("constant-base", "constant-consequent"),
    "affine-consequent": ("affine-base", "affine-consequent"),
    "weight": ("constant-base", "constant-weight"),
    "membership": ("constant-base", "constant-membership"),
}


def BuildCases(profile: str) -> tuple[Case, ...]:
    """Cover single-variant and independent parameter changes over the #407 rows."""

    cases = (
        Case("singleton", 1, "list", "off", 4096, ("constant-base",)),
        *(Case(f"{family}-16", 16, "array", "full", 256, variants) for family, variants in GROUPS.items()),
    )

    if profile == "smoke":
        return cases

    return cases + (
        *(Case(f"{family}-1024", 1024, "array", "full", 256, variants) for family, variants in GROUPS.items()),
        Case("mixed-1024", 1024, "array", "full", 256, VARIANT_IDS),
        Case("mixed-1024-list", 1024, "list", "off", 256, VARIANT_IDS),
        Case("constant-consequent-8192", 8192, "array", "full", 256, GROUPS["constant-consequent"]),
        Case("affine-consequent-8192", 8192, "array", "full", 256, GROUPS["affine-consequent"]),
        Case("weight-8192", 8192, "array", "full", 256, GROUPS["weight"]),
        Case("membership-8192", 8192, "array", "full", 256, GROUPS["membership"]),
    )


def BuildOperations(case: Case, seed: int, variantChunk: int):
    """Bind the same source, model objects, traces and result retention to both paths."""

    source = BuildObservations(case.size, seed, case.layout)
    models = tuple(BuildModel(variant) for variant in case.variants)

    def Independent():
        """Use one unmodified public batch call per variant in declared order."""

        return RunComparison(case, source, models, "numpy")[0]

    def Shared():
        """Run the one-shot private prototype with the same mask policy."""

        return EvaluateShared(
            models, source, featureNames=FEATURE_NAMES, rowChunk=case.chunkSize,
            variantChunk=variantChunk, trace=case.trace,
        )

    return source, models, Independent, Shared


def AssertBatchEqual(actual: SugenoBatchResult, reference: SugenoBatchResult) -> None:
    """Check original row positions, metadata, trace presence and every dense field."""

    assert actual.featureNames == reference.featureNames, "feature declaration order changed"
    assert actual.termNames == reference.termNames, "term declaration order changed"
    assert actual.ruleNames == reference.ruleNames, "rule declaration order changed"
    np.testing.assert_array_equal(actual.values, reference.values, strict=True)
    np.testing.assert_array_equal(actual.status, reference.status, strict=True)
    np.testing.assert_array_equal(actual.validMask, reference.validMask, strict=True)
    assert (actual.trace is None) == (reference.trace is None), "trace scope changed"

    if actual.trace is not None and reference.trace is not None:
        np.testing.assert_array_equal(actual.trace.firedRuleCount, reference.trace.firedRuleCount, strict=True)
        np.testing.assert_array_equal(actual.trace.maxFiringStrength, reference.trace.maxFiringStrength, strict=True)
        assert (actual.trace.full is None) == (reference.trace.full is None), "full trace selection changed"

        if actual.trace.full is not None and reference.trace.full is not None:
            for field in fields(actual.trace.full):
                np.testing.assert_array_equal(getattr(actual.trace.full, field.name), getattr(reference.trace.full, field.name), strict=True)


def ResourceRecord(operation) -> dict:
    """Measure separate RSS and traced peaks while retaining all returned variants."""

    before = GetRssBytes()
    result = operation()
    peak = GetRssBytes()
    payload = sum(ResultPayload(item) for item in result)
    del result
    tracemalloc.start()

    try:
        result = operation()
        retained, tracedPeak = tracemalloc.get_traced_memory()

    finally:
        tracemalloc.stop()

    return {
        "rss_peak_bytes": peak, "rss_high_water_before_bytes": before,
        "rss_high_water_increase_bytes": max(0, peak - before),
        "traced_peak_bytes": tracedPeak, "traced_retained_bytes": retained,
        "traced_peak_minus_retained_bytes": tracedPeak - retained, "retained_array_payload_bytes": payload,
    }


def RunMemory(case: Case, seed: int, variantChunk: int, backend: str) -> dict:
    """Run each backend's memory measurement in its own process."""

    command = WorkersCommand("-m", MODULE, "--memory-worker", json.dumps(asdict(case)), str(seed), str(variantChunk), backend)
    worker = subprocess.run(command, cwd=ROOT, capture_output=True, check=True, text=True)

    return json.loads(worker.stdout)


def BuildReport(cases: tuple[Case, ...], seed: int, variantChunk: int, repeats: int, warmups: int, *,
                memory: bool, distributionRoot: Path | None, installCommand: str | None) -> dict:
    """Require exact prototype/public parity and scalar parity before measurements."""

    RequireUnoptimizedPython()
    ValidateConfiguration([case.size for case in cases], repeats, warmups, variantChunk)
    environment = SourceMetadata(distributionRoot)
    environment["source_sha256"].update({
        str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
        for path in (Path(__file__), ROOT / "experiments/shared_sugeno.py")
    })
    records = []

    for case in cases:
        print(f"Comparing {case.name} ({case.size} rows, {len(case.variants)} variants)", file=sys.stderr, flush=True)
        source, models, independent, shared = BuildOperations(case, seed, variantChunk)
        expected = independent()
        actual = shared()
        parity = {}

        for name, model, reference, result in zip(case.variants, models, expected, actual, strict=True):
            AssertBatchEqual(result, reference)
            parity[name] = CheckParity(model, result, EvaluateScalar(model, source, case.trace), case.trace)

        del expected, actual, result, reference
        iterations = max(1, min(32, 128 // (case.size * len(models))))
        samples = MeasurePair({"scalar": independent, "numpy": shared}, iterations, repeats, warmups)
        times = {"independent": samples["scalar"], "prototype": samples["numpy"]}
        setup = MeasureOperations(
            {
                "construct_models": lambda: tuple(BuildModel(name) for name in case.variants),
                "prototype_model_and_key_preparation": lambda: Prepare(models, FEATURE_NAMES),
                "source_validation": lambda: _ValidateCoordinates(np, source, len(FEATURE_NAMES)),
            }, repeats, warmups,
        )
        records.append({
            "case": asdict(case), "shape": [case.size, len(FEATURE_NAMES)], "pairs_per_sample": iterations,
            "variant_chunk": variantChunk, "parity": parity, "exact_public_parity": True,
            "wall_speedup": times["independent"]["wall_ns"]["median"] / times["prototype"]["wall_ns"]["median"],
            "comparison_timings": times, "setup_diagnostic_ns": setup,
            "memory": {backend: RunMemory(case, seed, variantChunk, backend) for backend in times} if memory else None,
        })

    observations = {}

    for name in GROUPS:
        matched = [record for record in records if record["case"]["name"].rsplit("-", 1)[0] == name]
        matched.sort(key=lambda record: record["case"]["size"])

        if matched:
            observations[name] = {
                "measured_rows_and_median_speedups": [
                    (record["case"]["size"], record["wall_speedup"]) for record in matched
                ],
                "first_measured_median_win_rows": next((
                    record["case"]["size"] for record in matched if record["wall_speedup"] > 1
                ), None),
            }

    return {
        "schema_version": 1, "benchmark": "bounded-shared-sugeno-prototype",
        "environment": environment,
        "configuration": {
            "workload": WORKLOAD_ID, "input_generator": "experiments.sugeno_batch_workload.BuildObservations",
            "seed": seed, "feature_names": FEATURE_NAMES, "error_policy": ON_ERROR, "warmups": warmups, "repeats": repeats,
            "timer": "perf_counter_ns / process_time_ns", "invocation": [sys.executable, *sys.orig_argv[1:]], "cwd": str(Path.cwd()),
            "installation_command": installCommand, "scalar_tolerance": "ADR-0023, 1e-12 grades, max(1e-12, 8 ulps) values",
            "independent_control": "experiments.benchmark_sugeno_batches.RunComparison",
        },
        "break_even_observations": observations, "results": records,
    }


def Main() -> None:
    """Write all measurements and reference parity to JSON."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "full"), default="full")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--variant-chunk", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--no-memory", action="store_true")
    parser.add_argument("--distribution-root", type=Path)
    parser.add_argument("--install-command")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--memory-worker", nargs=4, help=argparse.SUPPRESS)
    options = vars(parser.parse_args())
    memoryWorker = options["memory_worker"]

    if memoryWorker is not None:
        definition, seed, variantChunk, backend = memoryWorker
        _, _, independent, prototype = BuildOperations(Case(**json.loads(definition)), int(seed), int(variantChunk))
        report = ResourceRecord(independent if backend == "independent" else prototype)

    else:
        report = BuildReport(
            BuildCases(options["profile"]), options["seed"], options["variant_chunk"], options["repeats"], options["warmups"],
            memory=not options["no_memory"], distributionRoot=options["distribution_root"], installCommand=options["install_command"],
        )

    payload = json.dumps(report, indent=2, allow_nan=False) + "\n"

    if options["output"] is None:
        print(payload, end="")

    else:
        options["output"].write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    Main()
