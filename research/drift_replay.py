# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Measure replay, old-regime retention and the combined prequential loop."""

import json
import math
import statistics
import time
import tracemalloc
from dataclasses import asdict

from research.controlled_drift import (
    CHALLENGE_DRIFT_AT,
    GenerateChallengeStream,
    OFFSET_CAP,
    REFIT_PERIOD,
    SAMPLE_COUNT,
    SEED,
    UPDATE_CAP,
    _Baseline,
    _Resume,
    _State,
)
from tools.benchmark_membership_operators import GetEnvironment

_PROFILE = "gradual-offset-v1"


def Snapshot(state):
    """Serialize a checkpoint for the fixed seeded research challenge."""

    return json.dumps({"profile": _PROFILE, "seed": SEED, **asdict(state)}, sort_keys=True, allow_nan=False)


def Restore(payload, expectedIndex):
    """Check the profile, cursor and bounded state before resuming the challenge."""

    data = json.loads(payload)
    if type(data) is not dict or set(data) != {"profile", "seed", "processed", "residuals", "periodic", "adaptive"}:
        raise ValueError("Incomplete checkpoint")
    if data["profile"] != _PROFILE or type(data["seed"]) is not int or data["seed"] != SEED:
        raise ValueError("Wrong challenge")
    index = data["processed"]
    if type(expectedIndex) is not int or type(index) is not int or not 0 <= index <= SAMPLE_COUNT or index != expectedIndex:
        raise ValueError("Wrong stream cursor")
    window = data["residuals"]
    if type(window) is not list or len(window) != min(REFIT_PERIOD, index):
        raise ValueError("Wrong residual window")
    for value in (data["periodic"], data["adaptive"], *window):
        if type(value) not in (int, float) or not -OFFSET_CAP <= value <= OFFSET_CAP:
            raise ValueError("Invalid challenge offset or residual")
    if index < REFIT_PERIOD and data["periodic"] != 0:
        raise ValueError("Periodic adjustment before the first refit")
    if index and index % REFIT_PERIOD == 0 and data["periodic"] != statistics.fmean(window):
        raise ValueError("Periodic adjustment disagrees with last refit")
    if abs(data["adaptive"]) > index * UPDATE_CAP:
        raise ValueError("Adaptive adjustment exceeds elapsed update budget")
    return _State(index, tuple(window), data["periodic"], data["adaptive"])


def RunReplay():
    """Compare frozen intercepts on untouched probes from the old deterministic response."""

    stream = tuple(GenerateChallengeStream())
    model = _Baseline()
    rows = tuple(_Resume(stream, model, _State()))
    pivot = CHALLENGE_DRIFT_AT + 17
    encoded = Snapshot(rows[pivot - 1][1])
    restored = Restore(encoded, pivot)
    if tuple(_Resume(stream[pivot:], _Baseline(), restored)) != rows[pivot:]:
        raise RuntimeError("Chronological replay failed")

    probes = tuple(i / 32 for i in range(33))
    fixed = tuple(model.Evaluate({"x": x}).value for x in probes)
    targets = tuple(0.2 + 0.4 * x for x in probes)

    def Probe(offset):
        """Freeze both consequent shifts and measure old-regime absolute error."""

        return statistics.fmean(abs(y + offset - target) for y, target in zip(fixed, targets, strict=True))

    before = rows[CHALLENGE_DRIFT_AT - 1][1]
    after = rows[-1][1]
    rollback = Restore(Snapshot(_State()), 0)
    if tuple(_Resume(stream, _Baseline(), rollback)) != rows:
        raise RuntimeError("Initial-state rollback failed")
    return {
        "seed": SEED, "rows": len(rows), "probeCount": len(probes), "checkpoint": json.loads(encoded),
        "snapshotBytes": len(encoded.encode()), "replayedRows": len(rows) - pivot,
        "fixed": Probe(0), "periodic": [Probe(before.periodic), Probe(after.periodic), Probe(rollback.periodic)],
        "adaptive": [Probe(before.adaptive), Probe(after.adaptive), Probe(rollback.adaptive)],
    }


def Measure():
    """Time one shared inference plus both updates, separately tracing Python allocation."""

    stream = tuple(GenerateChallengeStream())
    model = _Baseline()

    def Run():
        """Consume the stream without retaining per-row history."""

        return sum(row.fixed + row.adaptive + row.periodic for row, _ in _Resume(stream, model, _State()))

    reference = Run()
    samples = []
    for _ in range(7):
        start = time.perf_counter_ns()
        value = Run()
        samples.append((time.perf_counter_ns() - start) / len(stream))
        if not math.isfinite(value) or value != reference:
            raise RuntimeError("Unexpected change in prediction checksum")
    tracemalloc.start()

    try:
        Run()
        peak = tracemalloc.get_traced_memory()[1]

    finally:
        tracemalloc.stop()

    low, _, high = statistics.quantiles(samples, n=4, method="inclusive")
    return {
        "environment": GetEnvironment(), "peakTracedBytes": peak, "rawNsPerRow": samples, "warmups": 1,
        "median": statistics.median(samples), "minimum": min(samples), "iqr": high - low,
    }


if __name__ == "__main__":
    print(json.dumps({"replay": RunReplay(), "cost": Measure()}, indent=2, allow_nan=False))
