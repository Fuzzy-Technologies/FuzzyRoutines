# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Measure the public Sugeno batch operation and independent calls per variant."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import subprocess
import sys
import tracemalloc
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns as WallClock
from time import process_time_ns as CpuClock
from typing import Callable, Literal
from unittest.mock import patch

from experiments.benchmark_vectorized_membership import (
    GetEnvironment,
    GetRssBytes,
    Summarize,
    ValidateConfiguration,
)

ROOT = Path(__file__).resolve().parents[1]
MODULE = "experiments.benchmark_sugeno_batches"
BACKENDS = ("scalar", "numpy")


@dataclass(frozen=True, slots=True)
class Case:
    """One explicit size, source layout, result mode and ordered variant set."""

    name: str
    size: int
    layout: str
    trace: Literal["off", "summary", "full"]
    chunkSize: int
    variants: tuple[str, ...]


def BuildCases(profile: str) -> tuple[Case, ...]:
    """Cover dimensions with a bounded matrix and matched trace comparisons."""

    from experiments.sugeno_batch_workload import VARIANT_IDS

    single = ("constant-base",)
    affine = ("affine-base",)
    multiple = VARIANT_IDS
    small = (
        Case("single-row-control", 1, "list", "off", 4096, single),
        Case("small-variants", 16, "array", "full", 7, multiple),
        Case("small-list-variants", 16, "list", "full", 7, multiple),
    )

    if profile == "smoke":
        return small

    matrix = small + (
        Case("medium-control", 1024, "array", "off", 4096, single),
        Case("medium-affine-control", 1024, "list", "summary", 256, affine),
        Case("medium-variants-off", 1024, "array", "off", 256, multiple),
        Case("medium-variants-summary", 1024, "array", "summary", 256, multiple),
        Case("medium-variants-full", 1024, "array", "full", 256, multiple),
        Case("large-variants", 8192, "array", "off", 4096, multiple),
    )

    if profile == "practical":
        return matrix + (
            Case("10k-constant-list", 10000, "list", "summary", 256, single),
            Case("10k-affine-array", 10000, "array", "full", 4096, affine),
        )

    matrix += (Case("large-list-variants", 8192, "list", "off", 4096, multiple),)

    if profile == "matrix":
        return matrix

    return matrix + (
        Case("100k-constant-array", 100000, "array", "off", 256, single),
        Case("100k-affine-list", 100000, "list", "full", 4096, affine),
    )


def BuildCase(case: Case, seed: int):
    """Build the same owned observations and ordered models for every operation."""

    from experiments.sugeno_batch_workload import BuildModel, BuildObservations

    return BuildObservations(case.size, seed, case.layout), tuple(BuildModel(variant) for variant in case.variants)


def RunComparison(case: Case, source, models, backend: str, *, timeCalls: bool = False):
    """Retain every result, in variant order, using a single batch call per variant."""

    from experiments.sugeno_batch_workload import EvaluateBatch, EvaluateScalar

    results = []
    calls = []

    for model in models:
        started = WallClock() if timeCalls else None

        if backend == "numpy":
            result = EvaluateBatch(model, source, case.trace, case.chunkSize)

        else:
            result = EvaluateScalar(model, source, case.trace)

        if started is not None:
            calls.append(WallClock() - started)

        results.append(result)

    return results, calls


def MeasureComparison(case: Case, source, models, repeats: int, warmups: int) -> dict:
    """Measure whole retained loops and per-model call time in alternating order."""

    samples = {
        backend: {"wall": [], "cpu": [], "calls": {variant: [] for variant in case.variants}}
        for backend in BACKENDS
    }
    iterations = min(32, max(1, 128 // (case.size * len(models))))

    for backend in BACKENDS:
        for _ in range(warmups):
            RunComparison(case, source, models, backend)

    for repeat in range(repeats):
        order = BACKENDS if repeat % 2 == 0 else BACKENDS[::-1]

        for backend in order:
            durations = dict.fromkeys(case.variants, 0)
            wallStart = WallClock()
            cpuStart = CpuClock()

            for _ in range(iterations):
                results, calls = RunComparison(case, source, models, backend, timeCalls=True)

                for variant, elapsed in zip(case.variants, calls, strict=True):
                    durations[variant] += elapsed

                del results

            samples[backend]["cpu"].append((CpuClock() - cpuStart) / iterations)
            samples[backend]["wall"].append((WallClock() - wallStart) / iterations)

            for variant, elapsed in durations.items():
                samples[backend]["calls"][variant].append(elapsed / iterations)

    timing = {"loops_per_sample": iterations, "alternating_order": BACKENDS}

    for backend, data in samples.items():
        wall = Summarize(data["wall"])
        timing[backend] = {
            "comparison_wall_ns": wall,
            "comparison_cpu_ns": Summarize(data["cpu"]),
            "variant_rows_per_second": 1e9 * case.size * len(models) / wall["median"],
            "per_variant": {
                variant: {"full_call_wall_ns": Summarize(values), "rows_per_second": 1e9 * case.size / Summarize(values)["median"]}
                for variant, values in data["calls"].items()
            },
        }

    return timing


def MeasureOperations(operations: dict[str, Callable], repeats: int, warmups: int) -> dict:
    """Retain raw samples for separate diagnostic workloads."""

    measurements = {}

    for name, operation in operations.items():
        for _ in range(warmups):
            operation()

        samples = []

        for _ in range(repeats):
            started = WallClock()
            result = operation()
            samples.append(WallClock() - started)
            del result

        measurements[name] = Summarize(samples)

    return measurements


def StageTimings(case: Case, source, models, seed: int, repeats: int, warmups: int) -> dict:
    """Measure observed stage boundaries separately from headline timings.

    Diagnostic wrappers call the original functions. Allocation of base
    output arrays uses a separate shape-equivalent control; trace allocation
    is timed inside the actual runner. The traced kernel includes retention.
    """

    import numpy as np

    from experiments.sugeno_batch_workload import BuildModel, BuildObservations
    from fuzzyroutines import _sugeno_runner as batchRunner
    from fuzzyroutines import sugeno_batches as batchModule

    hooks = (
        ("model_preparation", batchModule, "_PrepareModel"),
        ("source_validation", batchModule, "_ValidateCoordinates"),
        ("chunk_conversion", batchRunner, "_CopyCoordinates"),
        ("kernel_including_trace_writes", batchRunner, "_EvaluateChunk"),
        ("trace_allocation", batchRunner, "_AllocateTrace"),
        ("trace_freeze", batchRunner, "_FreezeTrace"),
    )
    durations = dict.fromkeys((name for name, _, _ in hooks), 0)

    def Clock(name: str, original: Callable) -> Callable:
        """Observe one internal boundary without altering its outputs."""

        def Measure(*args, **kwargs):
            """Record the original invocation and return its result."""

            started = WallClock()
            result = original(*args, **kwargs)
            durations[name] += WallClock() - started

            return result

        return Measure

    def AllocateBaseResults():
        """Allocate shape-equivalent uninitialized values, status and mask arrays."""

        return [
            (np.empty(case.size, dtype=np.float64), np.empty(case.size, dtype=np.uint8), np.empty(case.size, dtype=bool))
            for _ in models
        ]

    measurements = MeasureOperations(
        {
            "model_construction": lambda: tuple(BuildModel(variant) for variant in case.variants),
            "input_generation_and_layout": lambda: BuildObservations(case.size, seed, case.layout),
            "base_result_allocation_control": AllocateBaseResults,
        }, repeats, warmups,
    )
    samples = {name: [] for name in durations}

    with ExitStack() as stack:
        for name, owner, attribute in hooks:
            stack.enter_context(patch.object(owner, attribute, Clock(name, getattr(owner, attribute))))

        for repeat in range(warmups + repeats):
            for name in durations:
                durations[name] = 0

            RunComparison(case, source, models, "numpy")

            if repeat >= warmups:
                for name, value in durations.items():
                    samples[name].append(value)

    return measurements | {name: Summarize(values) for name, values in samples.items()}


def MemoryWorker(case: Case, seed: int, backend: str) -> dict:
    """Isolate process high water from a separate traced allocation sample."""

    from experiments.sugeno_batch_workload import ResultPayload

    source, models = BuildCase(case, seed)
    before = GetRssBytes()
    results, _ = RunComparison(case, source, models, backend)
    peak = GetRssBytes()
    payload = sum(ResultPayload(result) for result in results) if backend == "numpy" else None
    del results
    record = {
        "rss_before_high_water_bytes": before, "rss_with_retained_results_high_water_bytes": peak,
        "rss_increase_high_water_bytes": max(0, peak - before),
        "retained_ndarray_payload_bytes": payload,
        "source_ndarray_payload_bytes": getattr(source, "nbytes", None),
    }

    if backend == "numpy":
        tracemalloc.start()

        try:
            results, _ = RunComparison(case, source, models, backend)
            current, tracedPeak = tracemalloc.get_traced_memory()

        finally:
            tracemalloc.stop()

        record.update({
            "traced_peak_bytes": tracedPeak, "traced_retained_bytes": current,
            "traced_peak_minus_retained_bytes": tracedPeak - current,
        })

    return record


def WorkersCommand(*arguments: str) -> list[str]:
    """Use the same interpreter and explicit import-path mode in the worker."""

    return [sys.executable, *(["-P"] if sys.flags.safe_path else []), *arguments]


def RunMemory(case: Case, seed: int, backend: str) -> dict:
    """Decode a fresh-process memory measurement for a single backend."""

    worker = subprocess.run(
        WorkersCommand("-m", MODULE, "--memory-worker", json.dumps(asdict(case)), str(seed), backend),
        cwd=ROOT, check=True, capture_output=True, text=True,
    )

    return json.loads(worker.stdout)


def ImportCosts(repeats: int, distributionRoot: Path | None) -> dict:
    """Measure private process startup, cold module imports and optional installation size."""

    importCode = """
import importlib, importlib.util, json, sys, time
start = time.perf_counter_ns()
for name in sys.argv[1:]:
    importlib.import_module(name)
elapsed = time.perf_counter_ns() - start
print(json.dumps({"import_ns": elapsed, "numpy_loaded": "numpy" in sys.modules,
                  "numpy_available": importlib.util.find_spec("numpy") is not None}))
"""
    workloads = [
        ("interpreter_startup_and_probe", (), False),
        ("core_with_numpy_available", ("fuzzyroutines", "fuzzyroutines.sugeno_batches"), False),
        ("numpy_direct", ("numpy",), False),
    ]

    if distributionRoot is not None:
        workloads.append(("core_with_numpy_absent", ("fuzzyroutines", "fuzzyroutines.sugeno_batches"), True))

    imports = {}

    for name, modules, withoutExtra in workloads:
        flags = ["-S", "-P"] if withoutExtra else []
        environment = os.environ.copy()

        if withoutExtra:
            environment["PYTHONPATH"] = str(distributionRoot)

        process = []
        moduleTime = []

        for _ in range(repeats):
            started = WallClock()
            worker = subprocess.run(
                WorkersCommand(*flags, "-c", importCode, *modules),
                env=environment, cwd=ROOT, check=True, capture_output=True, text=True,
            )
            process.append(WallClock() - started)
            result = json.loads(worker.stdout)
            moduleTime.append(result["import_ns"])
            assert result["numpy_loaded"] == (name == "numpy_direct"), "lazy import boundary changed"
            assert result["numpy_available"] == (not withoutExtra), "import worker does not match the requested extra"

        imports[name] = {"process_wall_ns": Summarize(process), "import_wall_ns": Summarize(moduleTime)}

    numpy = importlib.metadata.distribution("numpy")

    return {
        "timings": imports, "numpy_version": numpy.version,
        "numpy_installed_record_bytes": sum(
            located.stat().st_size
            for file in numpy.files or ()
            if (located := numpy.locate_file(file)).is_file()
        ),
    }


def SourceMetadata(distributionRoot: Path | None) -> dict:
    """Identify the measured engine, checkout and workload source separately."""

    import fuzzyroutines

    environment = GetEnvironment()
    engineRoot = Path(fuzzyroutines.__file__).resolve().parent
    mode = "checkout"

    if distributionRoot is not None:
        if not engineRoot.is_relative_to(distributionRoot.resolve()):
            raise ValueError(f"expected installed engine from {distributionRoot}, imported from {engineRoot}")

        mode = "installed"
        environment["package_version"] = importlib.metadata.version("fuzzyroutines")

    engineFiles = [*engineRoot.glob("_sugeno*.py"), engineRoot / "sugeno_batches.py", engineRoot / "inference.py"]
    experimentFiles = [
        Path(__file__), ROOT / "experiments/sugeno_batch_workload.py",
        ROOT / "experiments/benchmark_vectorized_membership.py",
    ]
    environment["source_sha256"] = {
        str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in experimentFiles
    }
    environment["engine_sha256"] = {path.name: sha256(path.read_bytes()).hexdigest() for path in sorted(engineFiles)}
    environment["engine_mode"] = mode
    environment["engine_path"] = str(engineRoot)
    environment["pythonpath"] = os.environ.get("PYTHONPATH")

    return environment


def BuildReport(cases: tuple[Case, ...], seed: int, repeats: int, warmups: int, *, memory: bool,
                distributionRoot: Path | None = None, installCommand: str | None = None) -> dict:
    """Check all variant rows before recording timing and memory for each case."""

    from experiments.sugeno_batch_workload import (
        FEATURE_NAMES,
        GRADE_TOLERANCE,
        ON_ERROR,
        ROUNDING_ULPS,
        WORKLOAD_ID,
        CheckParity,
        EvaluateBatch,
        EvaluateScalar,
        RequireUnoptimizedPython,
    )

    RequireUnoptimizedPython()
    ValidateConfiguration([case.size for case in cases], repeats, warmups, 1)
    environment = SourceMetadata(distributionRoot)
    records = []

    for case in cases:
        print(f"Measuring {case.name} ({case.size} rows, {len(case.variants)} variants)", file=sys.stderr, flush=True)
        source, models = BuildCase(case, seed)
        parity = {}

        for variant, model in zip(case.variants, models, strict=True):
            parity[variant] = CheckParity(
                model, EvaluateBatch(model, source, case.trace, case.chunkSize),
                EvaluateScalar(model, source, case.trace), case.trace,
            )

        records.append({
            "case": asdict(case), "shape": [case.size, len(FEATURE_NAMES)],
            "parity": parity,
            "timing": MeasureComparison(case, source, models, repeats, warmups),
            "diagnostic_ns": StageTimings(case, source, models, seed, repeats, warmups),
            "memory": {backend: RunMemory(case, seed, backend) for backend in BACKENDS} if memory else None,
        })

    traceTimings = {}

    for record in records:
        case = record["case"]
        key = (case["size"], case["layout"], case["chunkSize"], case["variants"])
        traceTimings.setdefault(key, {})[case["trace"]] = record

    retentionComparisons = []

    for comparable in traceTimings.values():
        if "off" not in comparable or len(comparable) < 2:
            continue

        baseline = comparable["off"]
        baseWall = baseline["timing"]["numpy"]["comparison_wall_ns"]["median"]

        for mode, record in comparable.items():
            if mode != "off":
                retentionComparisons.append({
                    "off_case": baseline["case"]["name"], "trace_case": record["case"]["name"],
                    "net_trace_retention_wall_ns": record["timing"]["numpy"]["comparison_wall_ns"]["median"] - baseWall,
                })

    return {
        "schema_version": 1, "benchmark": "public-sugeno-batch-shared-input-baseline",
        "environment": environment, "dependency_import_and_startup": ImportCosts(repeats, distributionRoot),
        "configuration": {
            "workload": WORKLOAD_ID, "input_generator": "experiments.sugeno_batch_workload.BuildObservations",
            "seed": seed, "feature_names": FEATURE_NAMES, "error_policy": ON_ERROR,
            "warmups": warmups, "repeats": repeats, "timer": "perf_counter_ns / process_time_ns",
            "invocation": [sys.executable, *sys.orig_argv[1:]], "cwd": str(Path.cwd()),
            "installation_command": installCommand,
            "reference": "SugenoModel.Evaluate using binary64 source coordinates in original row order",
            "grade_absolute_tolerance": GRADE_TOLERANCE, "relative_tolerance": 0.0,
            "value_consequent_contribution_absolute_tolerance": f"max({GRADE_TOLERANCE}, {ROUNDING_ULPS} * ulp(reference))",
        },
        "matched_trace_retention": retentionComparisons, "results": records,
    }


def Main() -> None:
    """Write a reproducibility record to stdout or the requested output path."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "practical", "matrix", "full"), default="practical")
    parser.add_argument("--case", action="append", help="select one or more named cases from the profile")
    parser.add_argument("--seed", type=int, default=407494)
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--no-memory", action="store_true", help="skip separate memory workers")
    parser.add_argument("--distribution-root", type=Path, help="verify the exact installed package location")
    parser.add_argument("--install-command", help="record how this environment was provisioned")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--memory-worker", nargs=3, help=argparse.SUPPRESS)
    options = vars(parser.parse_args())
    memoryWorker = options["memory_worker"]

    if memoryWorker is not None:
        definition, seed, backend = memoryWorker
        report = MemoryWorker(Case(**json.loads(definition)), int(seed), backend)

    else:
        cases = BuildCases(options["profile"])

        if options["case"]:
            unknown = set(options["case"]) - {case.name for case in cases}

            if unknown:
                parser.error(f"unknown case names: {', '.join(sorted(unknown))}")

            cases = tuple(case for case in cases if case.name in options["case"])

        report = BuildReport(
            cases, options["seed"], options["repeats"], options["warmups"], memory=not options["no_memory"],
            distributionRoot=options["distribution_root"], installCommand=options["install_command"],
        )

    content = json.dumps(report, indent=2, allow_nan=False) + "\n"

    if options["output"] is None:
        print(content, end="")

    else:
        options["output"].write_text(content, encoding="utf-8")


if __name__ == "__main__":
    Main()
