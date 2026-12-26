# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify isolation, parity and aggregate-only reports from the optional benchmarks."""

import json
from dataclasses import replace as Replace
from pathlib import Path
from subprocess import run
from sys import executable

import pytest

pytest.importorskip("torch")
pytest.importorskip("sklearn")

import torch

from examples.neural.run import SplitIndices
from research.run_sugeno_benchmarks import (
    Errors,
    FitRules,
    LoadBenchmark,
    NewRuleModel,
    NormalizeFromTraining,
    RuleVariant,
)

ROOT = Path(__file__).resolve().parents[1]


def test_SourceFeatureScalingAndTrainingIgnorePerturbedHeldOutRows() -> None:
    """Change held-out inputs and targets without changing preprocessing or the selected fit."""

    source = LoadBenchmark("linnerud")
    splits = SplitIndices(len(source.target), 428)
    train, validation, heldOut = (list(splits[name]) for name in ("train", "validation", "heldOut"))
    changedData, changedTarget = source.data.copy(), source.target.copy()
    changedData[heldOut] *= 2
    changedTarget[heldOut] += 20
    changed = Replace(source, data=changedData, target=changedTarget)
    x, y, span = NormalizeFromTraining(source, splits["train"])
    changedX, changedY, changedSpan = NormalizeFromTraining(changed, splits["train"])
    assert changedSpan == span and torch.equal(changedX[train], x[train]) and torch.equal(changedY[train], y[train]), (
        "The input and target normalizers must use the training split only."
    )
    assert torch.equal(changedX[validation], x[validation]) and torch.equal(changedY[validation], y[validation]), (
        "Held-out changes must leave the entire checkpoint-selection split unchanged."
    )
    assert not torch.equal(changedX[heldOut], x[heldOut]) and not torch.equal(changedY[heldOut], y[heldOut]), (
        "The probe must change the test inputs and targets under the same training transform."
    )
    variant = RuleVariant("check", 1, True, True, sparse=True)
    first, second = NewRuleModel(variant), NewRuleModel(variant)
    left = FitRules(first, x[train], y[train], x[validation], y[validation], 2)
    right = FitRules(second, changedX[train], changedY[train], changedX[validation], changedY[validation], 2)
    assert left == right, "The selected validation epoch and loss must be independent of held-out rows."
    assert all(torch.equal(one, two) for one, two in zip(first.Parameters(), second.Parameters(), strict=True)), (
        "A held-out perturbation must not change any learned rule parameter."
    )


def test_OutputRangeEvidenceUsesTheUnclippedPredictions() -> None:
    """Rescale prediction errors to original units and count both boundary excursions."""

    prediction = torch.tensor((-0.5, 1.5), dtype=torch.float64)
    target = torch.tensor((0, 1), dtype=torch.float64)
    assert Errors(prediction, target, 10.0) == {"mae": 5.0, "rmse": 5.0, "outsideTrainingTargetRange": 2}, (
        "Clipping at the normalized endpoints would incorrectly erase both observed errors."
    )


def test_BenchmarkSmokeWritesAggregateEvidenceWithDenseAndSparseChecks(tmpPath) -> None:
    """Run the optional report command and check its scientific and privacy boundaries."""

    destination = tmpPath / "benchmark aggregate.json"
    result = run(
        (executable, "-m", "research.run_sugeno_benchmarks", "--dataset", "linnerud", "--seed", "428", "--epochs", "2",
         "--output", str(destination)),
        cwd=ROOT, capture_output=True, check=True, timeout=60,
    )
    assert not result.stdout, "The explicit report path should receive the only copy of the JSON."
    report = json.loads(destination.read_bytes())
    assert report["gradcheck"] == {"order0-dense": True, "order1-dense": True, "order1-sparse": True}, (
        "Dense zero/first order and sparse affine must all pass numerical Jacobian checks."
    )
    assert report["datasets"]["linnerud"]["rows"] == 20, "The smoke must use the bundled sourced dataset."
    trial, = report["trials"]
    assert trial["splitSizes"] == {"train": 12, "validation": 4, "heldOut": 4}, "Preserve the declared split sizes."
    assert trial["models"]["sparseJointAffine"]["activeRules"] == 2, "The sparse model must disable exactly two rules."
    assert trial["models"]["membershipOnly"]["trainableParameters"] == 10, "The isolated membership ablation must freeze its consequences."
    assert trial["models"]["affineConsequencesOnly"]["trainableParameters"] == 12, "The affine ablation must freeze its memberships."

    for name, result in trial["models"].items():
        if name not in {"trainingMean", "rawMlp"}:
            assert result["scalarParityMaxAbsoluteNormalizedError"] <= 1e-12, "The frozen tensor must match the scalar engine on every held-out row."

        assert not {"predictions", "rows", "targets", "inputs"} & result.keys(), "Reports must retain metrics without per-row values."

    assert report["promotion"]["result"] == "no-go" and not report["promotion"]["completeBenchmark"], (
        "A one-split smoke cannot meet the minimum evidence for promotion."
    )
