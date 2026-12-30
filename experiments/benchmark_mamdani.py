# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Compare scalar Mamdani calls with bounded ordered row evaluation.

Run this script under an isolated installed interpreter. Only Main collects
performance data. The differential corpus and row prototype can run separately.
See docs/performance/mamdani-batch-protocol.md for the pre-registered gates.
"""

import argparse
import gc
import importlib.metadata
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tracemalloc
from dataclasses import asdict, dataclass, replace
from functools import lru_cache as Cache
from hashlib import sha256
from itertools import batched, product
from pathlib import Path
from time import perf_counter_ns as Clock

import fuzzyroutines
from fuzzyroutines import (
    Centroid,
    CentroidPolicy,
    ContinuousUniverse,
    IntegrationDomain,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
    Triangle,
)
from fuzzyroutines.exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
)
from fuzzyroutines.inference import (
    AllOf,
    FuzzyVariable,
    InferencePolicy,
    MamdaniModel,
    MamdaniRule,
    TermCondition,
)

ROOT = Path(__file__).resolve().parents[1]
SEED = 565
SIZES = (1, 16, 19)
CHUNKS = (1, 8)
RULE_COUNTS = (4, 16)
UNIT = ContinuousUniverse(0, 1, True, True)
SIGNED = ContinuousUniverse(-1, 1, True, True)
DOMAIN = IntegrationDomain(-1, 1)
POLICY = CentroidPolicy()


@dataclass(frozen=True, slots=True)
class Outcome:
    """A retained scalar row or explicit failure, optionally with a selected trace."""

    rowId: str
    value: float | None
    failure: str | None
    message: str | None
    trace: dict | None


def Term(name, universe, function):
    """Build a named scalar term without changing membership semantics."""

    return LinguisticTerm(name, ScalarFuzzySet(universe, function))


@Cache(maxsize=2)
def Prepare(ruleCount):
    """Build a square bank of rules with clipped shoulders and a central triangle."""

    if ruleCount not in RULE_COUNTS:
        raise ValueError("the protocol defines four or sixteen rules")

    peaks = (0, 1) if ruleCount == 4 else (0, 0.25, 0.75, 1)
    radius = 1 if ruleCount == 4 else 0.5
    terms = tuple(Term(str(i), UNIT, Triangle(x-radius, x, x+radius)) for i, x in enumerate(peaks))
    inputs = tuple(FuzzyVariable(name, terms) for name in ("x", "y"))
    shape = ("left", "middle", "right")
    output = FuzzyVariable("z", tuple(Term(name, SIGNED, Triangle(i-2, i-1, i)) for i, name in enumerate(shape)))
    logic = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
    rules = []

    for i, j in product(range(len(peaks)), repeat=2):
        condition = AllOf((TermCondition("x", str(i)), TermCondition("y", str(j))))
        index = 0 if i+j < len(peaks)-1 else 1 if i+j == len(peaks)-1 else 2
        rules.append(MamdaniRule(f"r{i}{j}", condition, shape[index]))

    return MamdaniModel(inputs, output, tuple(rules), logic, logic.conjunction, logic.disjunction)


def Rows():
    """Shuffle unique source IDs once and take nested prefixes for each row count."""

    grid = (0.0, 0.25, 0.5, 0.75, 1.0)
    items = [(f"sample-{k}", (("x", x), ("y", y))) for k, (x, y) in enumerate(product(grid, repeat=2))]
    random.Random(SEED).shuffle(items)

    return tuple(items)


def Snapshot(model, result):
    """Project input terms, grades, rule IDs and effective firings into portable tuples."""

    return {
        "terms": tuple((item.variable, item.term, item.coordinate, item.grade) for item in result.inputGrades),
        "firings": tuple(
            (trace.name, rule.consequent, trace.antecedentGrade, trace.weight, trace.firingStrength)
            for rule, trace in zip(model.rules, result.rules, strict=True)
        ),
    }


def _One(model, row, selected, domain, policy):
    """Evaluate the original adaptive path and keep failures distinct from numeric zero."""

    key, coordinates = row

    try:
        result = model.Evaluate(dict(coordinates), domain, policy)

    except (InvalidParameterError, InvalidParameterTypeError, NumericalError) as error:
        return Outcome(key, None, type(error).__name__, str(error), None)

    return Outcome(key, result.value, None, None, Snapshot(model, result) if key in selected else None)


def Scalar(model, rows, selected, domain=DOMAIN, policy=POLICY):
    """Retain the same compact and selected data in a direct scalar loop."""

    return tuple(_One(model, row, selected, domain, policy) for row in rows)


def Bounded(model, rows, selected, chunkSize, domain=DOMAIN, policy=POLICY):
    """Process a one-pass source in bounded chunks and retain only requested evidence."""

    if type(chunkSize) is not int or chunkSize not in CHUNKS:
        raise ValueError("this prototype supports chunks of one or eight rows")

    if len(selected) > 2:
        raise ValueError("select at most two trace IDs")

    return tuple(
        _One(model, row, selected, domain, policy)
        for block in batched(rows, chunkSize) for row in block
    )


def CheckParity(rows, control, candidate):
    """Compare every ID, failure, trace and scalar exactly, retaining the worst witness."""

    largest = None
    count = 0
    terms = 0
    firings = 0
    firstGrade = None

    for (key, coordinates), expected, actual in zip(rows, control, candidate, strict=True):
        if actual != expected or actual.rowId != key:
            raise ArithmeticError(f"mismatch at {key!r}: {expected!r}, {actual!r}")

        if expected.trace:
            terms += len(expected.trace["terms"])
            firings += len(expected.trace["firings"])

            if firstGrade is None:
                variable, term, _, grade = expected.trace["terms"][0]
                firstGrade = {"id": key, "variable": variable, "term": term, "inputs": dict(coordinates),
                              "scalar": grade, "candidate": actual.trace["terms"][0][-1], "error": 0}

        if expected.value is not None:
            count += 1
            error = abs(expected.value - actual.value)

            if largest is None or error > largest["error"]:
                largest = {"id": key, "inputs": dict(coordinates), "scalar": expected.value, "candidate": actual.value, "error": error}

    return {
        "rows": len(control), "numeric": count, "worstCentroid": largest,
        "inputGrades": terms, "firings": firings, "worstInputGrade": firstGrade,
        "failureIds": [entry.rowId for entry in control if entry.failure],
        "traceIds": [entry.rowId for entry in control if entry.trace is not None],
    }


def Corpus():
    """Exercise numerical and failure cases separately from performance workloads."""

    basic = Prepare(4)
    corner = ("left", (("x", 0), ("y", 0)))
    opposite = ("right", (("x", 1), ("y", 1)))
    tied = ("tie", (("x", 0.5), ("y", 0.5)))
    malformed = (
        ("outside", (("x", -1), ("y", 0))),
        ("infinite", (("x", float("inf")), ("y", 0))),
        ("missing", (("x", 0),)),
        ("boolean", (("x", True), ("y", 1))),
    )
    narrow = 1/256
    overlap = replace(basic, output=FuzzyVariable("z", (
        Term("left", SIGNED, Triangle(-1, -0.5, narrow)),
        Term("right", SIGNED, Triangle(-narrow, 0.5, 1)),
    )), rules=(basic.rules[0], basic.rules[-1]))
    curve = replace(basic, output=FuzzyVariable("z", (Term("left", UNIT, lambda z: z**4),)), rules=basic.rules[:1])
    positive = IntegrationDomain(0, 1)
    cases = (
        ("shoulders", basic, DOMAIN, POLICY, (opposite, malformed[0], tied, *malformed[1:], corner)),
        ("narrow-overlap", overlap, DOMAIN, POLICY, (tied, corner, opposite)),
        ("empty-support", curve, positive, POLICY, (opposite, corner)),
        ("zero-area", basic, positive, POLICY, (corner, opposite)),
        ("nonconvergence", curve, positive, CentroidPolicy(maximumDepth=0), (corner,)),
    )
    reports = {}

    for name, model, domain, policy, rows in cases:
        selected = frozenset((rows[0][0], rows[-1][0]))
        expected = Scalar(model, rows, selected, domain, policy)
        reports[name] = {
            "domain": [domain.left, domain.right], "policy": asdict(policy),
            "reference": [asdict(item) for item in expected],
            "checks": {
                chunk: CheckParity(rows, expected, Bounded(model, iter(rows), selected, chunk, domain, policy))
                for chunk in CHUNKS
            },
        }

    return reports


def Summary(samples):
    """Report raw observations and inclusive quartiles, preserving the measurement unit."""

    lower, _, upper = statistics.quantiles(samples, n=4, method="inclusive")

    return {
        "raw": samples, "min": min(samples), "median": statistics.median(samples),
        "max": max(samples), "iqr": upper - lower,
    }


def Timed(operation):
    """Stop the wall clock while the returned output is still live."""

    start = Clock()
    result = operation()
    elapsed = Clock() - start
    del result

    return elapsed


def Allocations(operation):
    """Measure live output bytes and peak Python allocations outside the timing pass."""

    if tracemalloc.is_tracing():
        raise RuntimeError("an active allocation tracer would invalidate the memory baseline")

    gc.collect()
    tracemalloc.start()

    try:
        retained = operation()
        _, peak = tracemalloc.get_traced_memory()
        gc.collect()
        live, _ = tracemalloc.get_traced_memory()
        del retained

    finally:
        tracemalloc.stop()

    return {"peak": peak, "retained": live, "scratch": max(0, peak-live)}


def Interleaved(operations, measure, repeats, warmups):
    """Rotate the first alternative on every round to distribute order effects."""

    names = tuple(operations)
    results = {name: [] for name in names}

    for index in range(warmups + repeats):
        offset = index % len(names)

        for name in (*names[offset:], *names[:offset]):
            sample = measure(operations[name])

            if index >= warmups:
                results[name].append(sample)

    return results


def Stages(model, rows, selected):
    """Instrument the common public kernel separately, checking the reconstructed output."""

    samples = {"conversion": 0, "aggregation": 0, "quadrature": 0, "materialization": 0}
    outcomes = []

    for key, coordinates in rows:
        start = Clock()
        values = dict(coordinates)
        converted = Clock()
        result = model.Evaluate(values)
        aggregated = Clock()
        value = Centroid(result.outputSet, DOMAIN, POLICY)
        integrated = Clock()
        outcomes.append(Outcome(key, value, None, None, Snapshot(model, result) if key in selected else None))
        projected = Clock()
        samples["conversion"] += converted - start
        samples["aggregation"] += aggregated - converted
        samples["quadrature"] += integrated - aggregated
        samples["materialization"] += projected - integrated

    return tuple(outcomes), samples


def Trial(model, rows, selected, repeats, warmups):
    """Compare whole calls before collecting the overlapping public stage diagnostics."""

    operations = {"scalar": lambda: Scalar(model, rows, selected)}
    operations.update({f"chunk{size}": lambda size=size: Bounded(model, rows, selected, size) for size in CHUNKS})
    control = operations["scalar"]()

    if any(entry.failure for entry in control):
        raise ArithmeticError("the timed workload must contain successful scalar rows only")

    parity = {name: CheckParity(rows, control, operation()) for name, operation in operations.items()}
    wall = Interleaved(operations, Timed, repeats, warmups)
    stages = []

    for index in range(repeats + warmups):
        projected, observed = Stages(model, rows, selected)
        CheckParity(rows, control, projected)

        if index >= warmups:
            stages.append(observed)

    memory = Interleaved(operations, Allocations, repeats, warmups)
    medians = {name: statistics.median(values) for name, values in wall.items()}

    return {
        "rules": len(model.rules), "rows": len(rows), "traceIds": sorted(selected),
        "speedup": {name: medians["scalar"] / value for name, value in medians.items()},
        "medianRowsPerSecond": {name: len(rows)*1e9/value for name, value in medians.items()},
        "checks": parity, "wallNs": {key: Summary(values) for key, values in wall.items()},
        "kernelNs": {key: Summary([row[key] for row in stages]) for key in stages[0]},
        "bytes": {name: {key: Summary([row[key] for row in samples]) for key in samples[0]}
                  for name, samples in memory.items()},
    }


def Assess(trials):
    """Apply the registered speed and memory limits to comparable complete calls."""

    failures = []
    noisy = []
    scratch = {}

    for trial in trials:
        count = trial["rows"]
        traces = len(trial["traceIds"])
        baseline = trial["wallNs"]["scalar"]["median"]

        for name, timing in trial["wallNs"].items():
            key = (trial["rules"], traces, name)
            label = f"{count} rows / {key}"
            usage = trial["bytes"][name]
            temporary = usage["scratch"]["max"]
            scratch.setdefault(key, []).append((count, temporary))

            if temporary > 8 * 2**20 or usage["retained"]["max"] > 4096*count + 262144*traces + 131072:
                failures.append([label, "memory"])

            if timing["iqr"] > timing["median"] / 4:
                noisy.append(label)

            if name == "scalar":
                continue

            if count >= 16 and 5*timing["median"] > 4*baseline:
                failures.append([label, "throughput"])

            if count == 1 and timing["median"] > 2*baseline:
                failures.append([label, "singleton latency"])

    for key, sizes in scratch.items():
        ordered = sorted(sizes)

        if any(later-earlier > 2**20 for index, (_, earlier) in enumerate(ordered) for _, later in ordered[index+1:]):
            failures.append([str(key), "scratch growth"])

    return {"limitFailures": failures, "iqrOverQuarterMedian": noisy, "accelerationClaim": False}


def Environment(installCommand):
    """Identify the installed package, local harness and host without changing affinity."""

    def Git(*args):
        """Read repository state without contacting a remote."""

        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    package = Path(fuzzyroutines.__file__).resolve().parent

    if not sys.flags.isolated or package.is_relative_to(ROOT) or not package.is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError("run with -I using a separate installed distribution")

    digests = {}

    for name in ("inference.py", "defuzzification.py", "operators.py", "numeric.py", "fuzzysets.py", "membership.py"):
        source = (package / name).read_bytes()

        if source != (ROOT / "fuzzyroutines" / name).read_bytes():
            raise RuntimeError(f"installed scalar source differs from the benchmark revision: {name}")

        digests[name] = sha256(source).hexdigest()

    cpu = Path("/proc/cpuinfo")
    model = platform.processor()

    if cpu.is_file():
        model = next((line.split(":", 1)[1].strip() for line in cpu.read_text().splitlines() if line.startswith("model name")), model)

    try:
        physical = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")

    except (AttributeError, OSError, ValueError):
        physical = None

    return {
        "gitCommit": Git("rev-parse", "HEAD"), "dirty": bool(Git("status", "--porcelain")),
        "command": sys.orig_argv, "cwd": os.getcwd(), "installCommand": installCommand,
        "package": str(package), "version": importlib.metadata.version("fuzzyroutines"), "scalarSha256": digests,
        "dependencies": {item.name: item.version for item in importlib.metadata.distributions()},
        "python": sys.version, "implementation": platform.python_implementation(), "os": platform.platform(),
        "cpu": model, "logicalCpus": os.cpu_count(), "physicalMemoryBytes": physical,
        "affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "cgroup": {name: path.read_text().strip() for name in ("cpu.max", "memory.max")
                   if (path := Path("/sys/fs/cgroup") / name).is_file()},
        "variables": {key: os.environ.get(key) for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "PYTHONHASHSEED")},
    }


def Startup(repeats, warmups):
    """Time bare interpreter startup and cold package import in separate subprocesses."""

    command = [sys.executable, "-I", "-B", "-c"]
    probe = "from time import perf_counter_ns as now; t=now(); import fuzzyroutines.inference; print(now()-t)"
    bare = []
    imports = []

    for index in range(repeats + warmups):
        elapsed = Timed(lambda: subprocess.run([*command, "pass"], check=True))
        imported = int(subprocess.check_output([*command, probe]))

        if index >= warmups:
            bare.append(elapsed)
            imports.append(imported)

    return {"emptyProcess": Summary(bare), "packageImport": Summary(imports)}


def Preparation(ruleCount, repeats, warmups):
    """Compare constructing a fresh model to fetching the same immutable cached model."""

    cold = []
    warm = []

    for index in range(repeats + warmups):
        Prepare.cache_clear()
        elapsed = Timed(lambda: Prepare(ruleCount))
        reused = Timed(lambda: Prepare(ruleCount))

        if index >= warmups:
            cold.append(elapsed)
            warm.append(reused)

    return {"coldConstruction": Summary(cold), "warmCacheLookup": Summary(warm)}


def Main(arguments=None):
    """Write machine-readable evidence to a new file outside the repository."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install-command", dest="installCommand", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=7)
    options = parser.parse_args(arguments)

    if options.repeats < 7 or options.warmups < 1:
        parser.error("require at least one warm-up and seven measured repetitions")

    if options.output.resolve().is_relative_to(ROOT) or options.output.exists() or not options.output.parent.is_dir():
        parser.error("provide a new file in an existing directory outside the checkout")

    rows = Rows()
    report = {
        "environment": Environment(options.installCommand),
        "protocol": {
            "seed": SEED, "input": rows[:max(SIZES)], "ruleCounts": RULE_COUNTS, "sizes": SIZES, "chunks": CHUNKS,
            "operators": "minimum conjunction and activation, maximum aggregation",
            "domain": [DOMAIN.left, DOMAIN.right], "adaptiveSimpson": asdict(POLICY),
            "clock": "perf_counter_ns", "warmups": options.warmups, "repeats": options.repeats,
            "order": "rotate scalar, chunk1, chunk8 each round",
            "reference": "MamdaniModel.Evaluate, identical values and selected numeric trace projections, zero tolerance",
            "stages": "Separate diagnostics. Set-only evaluation includes native traces. Materialization includes retained row and optional projection. Do not sum.",
            "memory": "tracemalloc peak, retained live allocations after collection, scratch estimated as peak minus retained. No native arrays.",
        },
        "corpus": Corpus(),
        "startupNs": Startup(options.repeats, options.warmups),
    }
    preparation = {}
    trials = []

    for count in RULE_COUNTS:
        preparation[count] = Preparation(count, options.repeats, options.warmups)
        model = Prepare(count)

        for size in SIZES:
            source = rows[:size]

            for selected in (frozenset(), frozenset((source[0][0], source[-1][0]))):
                trials.append(Trial(model, source, selected, options.repeats, options.warmups))

    report.update(preparationNs=preparation, trials=trials, assessment=Assess(trials))

    with options.output.open("x", encoding="utf-8") as destination:
        json.dump(report, destination, allow_nan=False, indent=2)
        destination.write("\n")


if __name__ == "__main__":
    Main()
