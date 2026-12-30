# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Analytical and harness controls for the adaptive scalar row experiment, without timing."""

import json
from dataclasses import replace
from itertools import count
from types import SimpleNamespace

import pytest

from experiments import benchmark_mamdani as Experiment
from experiments import compare_clipped_profile as Profile


def test_DifferentialCorpusIncludesTrueZeroAndDistinctFailedOutcomes():
    """Compare the clipped shoulders, symmetric overlap and power curve to analytical centroids."""

    corpus = Experiment.Corpus()
    json.dumps(corpus, allow_nan=False)
    direct = {name: case["reference"] for name, case in corpus.items()}
    shoulder = direct["shoulders"]
    assert [row["rowId"] for row in shoulder] == ["right", "outside", "tie", "infinite", "missing", "boolean", "left"]
    assert [row["failure"] for row in shoulder] == [
        None, "InvalidDomainError", None, "InvalidParameterError", "InvalidParameterError", "InvalidParameterTypeError", None,
    ]
    assert [row["value"] for row in shoulder] == [2/3, None, 0, None, None, None, -2/3]
    assert [item[-1] for item in shoulder[0]["trace"]["firings"]] == [0, 0, 0, 1]
    assert [item[-1] for item in shoulder[-1]["trace"]["firings"]] == [1, 0, 0, 0]
    assert all(row["trace"] is None for row in shoulder[1:-1])
    tie, left, right = direct["narrow-overlap"]
    assert tie["value"] == 0 and [item[-1] for item in tie["trace"]["firings"]] == [0.5, 0.5]
    assert left["value"] == pytest.approx((-1 - 0.5 + 1/256)/3, abs=1e-12, rel=0)
    assert right["value"] == -left["value"]
    assert "no rule fires" in direct["empty-support"][0]["message"]
    assert "zero membership area" in direct["zero-area"][0]["message"]
    assert direct["nonconvergence"][0]["failure"] == "CentroidConvergenceError"
    assert direct["empty-support"][1]["value"] == pytest.approx(5/6, abs=1e-9, rel=0)

    for name in ("empty-support", "zero-area", "nonconvergence"):
        assert direct[name][0]["value"] is direct[name][0]["trace"] is None
        assert corpus[name]["checks"][1] == corpus[name]["checks"][8]


@pytest.mark.parametrize("rules", [4, 16])
def test_BoundedStreamMatchesPublicAdaptiveMethodForEachRowAndTrace(rules):
    """Check all row and chunk boundaries against direct independent scalar calls."""

    model = Experiment.Prepare(rules)
    assert len(model.rules) == rules
    source = Experiment.Rows()
    assert source == Experiment.Rows() and source != tuple(sorted(source))
    controls = tuple(model.Evaluate(dict(values), Experiment.DOMAIN, Experiment.POLICY) for _, values in source)

    for length in (0, 1, 7, 8, 9, 16, 19):
        rows = source[:length]
        selected = frozenset(key for key, _ in rows[:1] + rows[-1:])

        for chunk in (1, 8):
            results = Experiment.Bounded(model, iter(rows), selected, chunk)
            assert len(results) == length

            for (key, _), reference, actual in zip(rows, controls[:length], results, strict=True):
                assert actual.rowId == key and actual.failure is None and actual.value == reference.value
                assert reference.method == "adaptive-simpson" and reference.centroidPolicy == Experiment.POLICY

                if key in selected:
                    assert actual.trace["terms"] == tuple(
                        (term.variable, term.term, term.coordinate, term.grade) for term in reference.inputGrades
                    )
                    assert actual.trace["firings"] == tuple(
                        (trace.name, rule.consequent, trace.antecedentGrade, trace.weight, trace.firingStrength)
                        for rule, trace in zip(model.rules, reference.rules, strict=True)
                    )

                else:
                    assert actual.trace is None


def test_OnePassSourceIsNotReadAheadBeyondOneChunk():
    """Observe consumption order via a model wrapper and a non-rewindable generator."""

    model = Experiment.Prepare(4)
    seen = []

    def Source():
        """Record every requested input before producing it."""

        for key, values in Experiment.Rows()[:9]:
            seen.append(key)

            yield key, values

    def Evaluate(*args):
        """Record each scalar call between source pulls."""

        seen.append("evaluated")

        return model.Evaluate(*args)

    Experiment.Bounded(SimpleNamespace(Evaluate=Evaluate), Source(), frozenset(), 8)
    assert seen[8:16] == ["evaluated"] * 8 and seen[16:] == [Experiment.Rows()[8][0], "evaluated"]

    for chunk in (0, True, 9):
        with pytest.raises(ValueError):
            Experiment.Bounded(model, Source(), frozenset(), chunk)

    with pytest.raises(ValueError):
        Experiment.Bounded(model, Source(), {"a", "b", "c"}, 8)


def test_RejectChangedTraceOrderOrOutput():
    """Even a single lost grade, shuffled row or changed centroid must fail parity."""

    rows = Experiment.Rows()[:2]
    control = Experiment.Scalar(Experiment.Prepare(4), rows, {rows[0][0]})
    for other in (control[::-1], (replace(control[0], trace=None), control[1]), (replace(control[0], value=123), control[1])):
        with pytest.raises(ArithmeticError):
            Experiment.CheckParity(rows, control, other)


def test_SyntheticClockAndMemoryVerifyStagesAndInterleaving(monkeypatch):
    """Use simulated counters throughout. No hardware observation becomes test data."""

    ticks = count(0, 5)
    monkeypatch.setattr(Experiment, "Clock", lambda: next(ticks))
    monkeypatch.setattr(Experiment, "Allocations", lambda call: {"peak": 700, "retained": 300, "scratch": 400})
    order = []
    calls = {name: lambda name=name: order.append(name) for name in "abc"}
    values = Experiment.Interleaved(calls, Experiment.Timed, repeats=2, warmups=1)
    assert "".join(order) == "abcbcacab"
    assert all(samples == [5, 5] for samples in values.values())
    rows = Experiment.Rows()[:1]
    trial = Experiment.Trial(Experiment.Prepare(4), rows, {rows[0][0]}, repeats=7, warmups=1)
    assert trial["checks"]["chunk1"]["inputGrades"] == trial["checks"]["chunk8"]["firings"] == 4
    assert all(item["raw"] == [5]*7 for item in trial["kernelNs"].values())
    assert trial["bytes"]["chunk1"]["scratch"]["max"] == 400
    assert Experiment.Assess([trial])["limitFailures"] == []
    assert Experiment.Summary([2, 1, 9, 3, 5, 4, 7])["iqr"] == 3.5


def test_SyntheticGateBoundariesCoverTimeAndMemory():
    """Enforce inclusive budget boundaries and withhold any unsupported acceleration claim."""

    def Trial(rows, latency, scratch, retained):
        """Supply already summarized measurements for threshold tests."""

        return {
            "rows": rows, "rules": 16, "traceIds": [],
            "wallNs": {"scalar": {"median": 100, "iqr": 1}, "chunk8": {"median": latency, "iqr": 0}},
            "bytes": {name: {"scratch": {"max": temporary}, "retained": {"max": live}}
                      for name, temporary, live in (("scalar", 10, 10), ("chunk8", scratch, retained))},
        }

    unit = 1024**2
    exact = [Trial(1, 200, 7*unit, 131072+4096), Trial(16, 80, 8*unit, 131072+16*4096)]
    assert Experiment.Assess(exact)["limitFailures"] == []
    failed = Experiment.Assess([Trial(1, 201, 7*unit, 131072+4097), Trial(16, 81, 8*unit+1, 0)])
    assert {reason for _, reason in failed["limitFailures"]} == {"memory", "scratch growth", "singleton latency", "throughput"}
    assert failed["accelerationClaim"] is False


def test_ProfileReplayRejectsMismatchedProvenanceAndBooleanCoordinates():
    """Reject malformed producer records before a zero coordinate can alias false."""

    capture = {
        "profile": "relative-market-stress-v1", "producer": "2.3.311", "scalar": "2.1.0",
        "sourceSha256": "0"*64, "numpy": "2.3.5", "rows": [{"inputs": [False, 0]}],
    }

    with pytest.raises(ValueError, match="profile source"):
        Profile.CompareProfile(capture)

    capture["sourceSha256"] = Profile.PROFILE_SHA256

    with pytest.raises(ValueError, match="finite number"):
        Profile.CompareProfile(capture)
