# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Evaluate the bounded Torch Sugeno graph on two packaged regression benchmarks."""

import argparse
import hashlib
import importlib.metadata
import json
import math
import platform
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import numpy as np
import sklearn
import torch
from numpy.typing import NDArray
from sklearn.datasets import load_diabetes as LoadDiabetes
from sklearn.datasets import load_linnerud as LoadLinnerud
from torch import Tensor

from examples.neural.run import SplitIndices, TrainModel
from research.differentiable_sugeno import DifferentiableSugeno, EvaluateSugeno

ROOT = Path(__file__).resolve().parents[1]
SEEDS = (428, 1428, 2428)
DATASETS = ("diabetes", "linnerud")
PARITY_TOLERANCE = 1e-12
PROMOTION_MARGIN = 0.05
SOURCE_FILES = (
    "research/run_sugeno_benchmarks.py", "research/differentiable_sugeno.py",
    "examples/neural/run.py", "fuzzyroutines/inference.py",
)


@dataclass(frozen=True, slots=True)
class Benchmark:
    """Two selected features, a single scalar target and local loader provenance."""

    name: str
    data: NDArray[np.float64]
    target: NDArray[np.float64]
    featureNames: tuple[str, str]
    targetName: str
    loader: str
    source: str


@dataclass(frozen=True, slots=True)
class RuleVariant:
    """Declared Sugeno order, trainable blocks and fixed rule mask."""

    name: str
    order: int
    trainMembership: bool
    trainConsequences: bool
    sparse: bool = False


VARIANTS = (
    RuleVariant("fixedRules", 0, False, False),
    RuleVariant("membershipOnly", 0, True, False),
    RuleVariant("zeroConsequencesOnly", 0, False, True),
    RuleVariant("jointZero", 0, True, True),
    RuleVariant("affineConsequencesOnly", 1, False, True),
    RuleVariant("jointAffine", 1, True, True),
    RuleVariant("sparseJointAffine", 1, True, True, sparse=True),
)


def LoadBenchmark(name: str) -> Benchmark:
    """Use bundled scikit-learn data and select columns by documented names."""

    if name == "diabetes":
        data = LoadDiabetes(scaled=False)
        names = ("bmi", "bp")
        columns = tuple(data.feature_names.index(feature) for feature in names)

        return Benchmark(name, data.data[:, columns], data.target, names, "one-year progression score",
                         "sklearn.datasets.load_diabetes(scaled=False)",
                         "https://scikit-learn.org/1.8/modules/generated/sklearn.datasets.load_diabetes.html")

    if name == "linnerud":
        data = LoadLinnerud()
        names = ("Chins", "Situps")
        columns = tuple(data.feature_names.index(feature) for feature in names)
        pulse = data.target[:, data.target_names.index("Pulse")]

        return Benchmark(name, data.data[:, columns], pulse, names, "Pulse", "sklearn.datasets.load_linnerud()",
                         "https://scikit-learn.org/1.8/modules/generated/sklearn.datasets.load_linnerud.html")

    raise ValueError(f"unknown packaged dataset: {name}")


def NormalizeFromTraining(benchmark: Benchmark, train: tuple[int, ...]) -> tuple[Tensor, Tensor, float]:
    """Fit a bounded feature map and target scale using training indices only."""

    trainInputs = benchmark.data[list(train)]
    centers, widths = trainInputs.mean(axis=0), trainInputs.std(axis=0)
    trainTargets = benchmark.target[list(train)]
    minimum = float(trainTargets.min())
    span = float(trainTargets.max() - minimum)

    if not np.isfinite(trainInputs).all() or np.any(widths <= 0) or not math.isfinite(span) or span <= 0:
        raise ValueError("benchmark training features and target require nonzero finite variation")

    inputs = 0.5 + np.arctan((benchmark.data - centers) / widths) / math.pi
    targets = (benchmark.target - minimum) / span

    return torch.as_tensor(inputs, dtype=torch.float64), torch.as_tensor(targets, dtype=torch.float64), span


def NewRuleModel(variant: RuleVariant) -> DifferentiableSugeno:
    """Reuse prototype initialization and disable the two off-diagonal sparse rules."""

    model = DifferentiableSugeno(variant.order, variant.trainMembership, variant.trainConsequences)

    if variant.sparse:
        model.ruleWeights = torch.tensor((1, 0, 0, 1), dtype=torch.float64)

    return model


def CheckGradients() -> dict[str, bool]:
    """Check input, membership and consequence derivatives in dense and sparse graphs."""

    result = {}

    for order, sparse in ((0, False), (1, False), (1, True)):
        name = f"order{order}-{'sparse' if sparse else 'dense'}"
        model = NewRuleModel(RuleVariant(name, order, True, True, sparse))
        inputs = torch.tensor(((0.31, 0.57), (0.62, 0.23)), dtype=torch.float64, requires_grad=True)

        forward = partial(EvaluateSugeno, ruleWeights=model.ruleWeights)
        result[name] = bool(torch.autograd.gradcheck(
            forward, (inputs, model.rawGaps, model.rawWidths, model.consequences), eps=1e-6, atol=1e-7, rtol=1e-5,
        ))

    return result


def FitRules(
    model: DifferentiableSugeno, trainInputs: Tensor, trainTargets: Tensor,
    validationInputs: Tensor, validationTargets: Tensor, epochs: int,
) -> tuple[int | None, float]:
    """Use full-batch Adam and select a checkpoint from validation MSE only."""

    parameters = model.Parameters()

    if not parameters:
        with torch.no_grad():
            return None, float(torch.nn.functional.mse_loss(model.Evaluate(validationInputs), validationTargets))

    optimizer = torch.optim.Adam(parameters, lr=0.01)
    bestLoss = math.inf
    bestValues = tuple(parameter.detach().clone() for parameter in parameters)
    bestEpoch = 0

    for epoch in range(1, epochs + 1):
        optimizer.zero_grad(set_to_none=True)
        loss = torch.nn.functional.mse_loss(model.Evaluate(trainInputs), trainTargets)
        loss.backward()
        optimizer.step()

        with torch.no_grad():
            validationLoss = float(torch.nn.functional.mse_loss(model.Evaluate(validationInputs), validationTargets))

        if not math.isfinite(validationLoss):
            raise ArithmeticError("non-finite checkpoint validation loss")

        if validationLoss < bestLoss:
            bestLoss, bestEpoch = validationLoss, epoch
            bestValues = tuple(parameter.detach().clone() for parameter in parameters)

    with torch.no_grad():
        for parameter, best in zip(parameters, bestValues, strict=True):
            parameter.copy_(best)

    return bestEpoch, bestLoss


def CheckScalarParity(model: DifferentiableSugeno, inputs: Tensor, predictions: Tensor) -> float:
    """Check every frozen prediction against an independently evaluated scalar model."""

    scalar = model.ScalarReference()
    error = max(abs(float(value) - float(scalar.Evaluate({"input0": row[0], "input1": row[1]}).value))
                for row, value in zip(inputs.tolist(), predictions, strict=True))

    if error > PARITY_TOLERANCE:
        raise ArithmeticError(f"frozen scalar parity exceeded {PARITY_TOLERANCE}: {error}")

    return error


def Errors(predictions: Tensor, targets: Tensor, span: float) -> dict:
    """Measure errors in original target units without clipping any prediction."""

    if not bool(torch.isfinite(predictions).all()):
        raise ArithmeticError("benchmark predictions must be finite")

    errors = (predictions - targets) * span

    return {"mae": float(errors.abs().mean()), "rmse": float(errors.square().mean().sqrt()),
            "outsideTrainingTargetRange": int(((predictions < 0) | (predictions > 1)).sum())}


def EvaluateTrial(benchmark: Benchmark, seed: int, epochs: int) -> dict:
    """Evaluate one reproducible split with shared normalization and held-out rows."""

    split = SplitIndices(len(benchmark.target), seed)
    inputs, targets, span = NormalizeFromTraining(benchmark, split["train"])
    train, validation, heldOut = (list(split[name]) for name in ("train", "validation", "heldOut"))
    trainInputs, validationInputs, heldInputs = inputs[train], inputs[validation], inputs[heldOut]
    trainTargets, validationTargets, heldTargets = targets[train], targets[validation], targets[heldOut]
    models = {}
    mean = trainTargets.mean()
    models["trainingMean"] = {**Errors(mean.expand_as(heldTargets), heldTargets, span), "trainableParameters": 0}

    for variant in VARIANTS:
        start = time.perf_counter()
        model = NewRuleModel(variant)
        epoch, loss = FitRules(model, trainInputs, trainTargets, validationInputs, validationTargets, epochs)
        trainingSeconds = time.perf_counter() - start
        start = time.perf_counter()

        with torch.no_grad():
            prediction = model.Evaluate(heldInputs)

        predictionSeconds = time.perf_counter() - start
        models[variant.name] = {
            **Errors(prediction, heldTargets, span), "bestEpoch": epoch, "validationMseNormalized": loss,
            "activeRules": int((model.ruleWeights > 0).sum()), "trainableParameters": sum(parameter.numel() for parameter in model.Parameters()),
            "trainingSeconds": trainingSeconds, "predictionSeconds": predictionSeconds,
            "scalarParityMaxAbsoluteNormalizedError": CheckScalarParity(model, heldInputs, prediction),
        }

    start = time.perf_counter()
    mlp = TrainModel(inputs.tolist(), targets[:, None].tolist(), split, seed=seed, epochs=epochs)
    trainingSeconds = time.perf_counter() - start
    start = time.perf_counter()
    with torch.no_grad():
        prediction = mlp.model(heldInputs)[:, 0]

    predictionSeconds = time.perf_counter() - start
    models["rawMlp"] = {
        **Errors(prediction, heldTargets, span), "trainableParameters": mlp.parameterCount,
        "bestEpoch": mlp.bestEpoch, "validationMseNormalized": mlp.validationMse,
        "trainingSeconds": trainingSeconds, "predictionSeconds": predictionSeconds,
    }

    return {"dataset": benchmark.name, "seed": seed, "splitSizes": {name: len(indices) for name, indices in split.items()},
            "splitSha256": hashlib.sha256(json.dumps(split, sort_keys=True).encode()).hexdigest(),
            "testTargetsOutsideTrainingRange": int(((heldTargets < 0) | (heldTargets > 1)).sum()), "models": models}


def DatasetEvidence(benchmark: Benchmark) -> dict:
    """Record public loader provenance and a hash of the selected columns without publishing rows."""

    table = np.ascontiguousarray(np.column_stack((benchmark.data, benchmark.target)), dtype="<f8")

    return {"loader": benchmark.loader, "source": benchmark.source, "features": benchmark.featureNames,
            "target": benchmark.targetName, "rows": len(table), "selectedColumnsSha256": hashlib.sha256(table.tobytes()).hexdigest()}


def PeakRssBytes() -> int | None:
    """Report process peak resident memory when the host exposes the resource counter."""

    try:
        import resource

    except ImportError:
        return None

    counter = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    return int(counter) if platform.system() == "Darwin" else int(counter * 1024)


def DistributionBytes(name: str) -> int:
    """Count installed files for one distribution, excluding its dependencies."""

    distribution = importlib.metadata.distribution(name)
    files = (distribution.locate_file(path) for path in distribution.files or ())

    return sum(path.stat().st_size for path in files if path.is_file())


def Run(datasets: tuple[str, ...], seeds: tuple[int, ...], epochs: int) -> dict:
    """Run the bounded benchmark and apply its stated research promotion criterion."""

    if len(datasets) != len(set(datasets)) or not datasets:
        raise ValueError("select one or two distinct packaged datasets")

    if not 1 <= len(seeds) <= 8 or len(seeds) != len(set(seeds)) or not 1 <= epochs <= 400:
        raise ValueError("use 1–8 distinct seeds and 1–400 training epochs")

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    start = time.perf_counter()
    gradients = CheckGradients()
    benchmarks = tuple(LoadBenchmark(name) for name in datasets)
    trials = [EvaluateTrial(benchmark, seed, epochs) for benchmark in benchmarks for seed in seeds]
    improvements = []

    for trial in trials:
        models = trial["models"]
        reference = min(models[name]["rmse"] for name in ("affineConsequencesOnly", "rawMlp", "trainingMean"))
        improvements.append(reference > 0 and models["jointAffine"]["rmse"] <= (1 - PROMOTION_MARGIN) * reference)

    complete = set(datasets) == set(DATASETS) and len(seeds) >= 3

    return {
        "schemaVersion": 1,
        "configuration": {"seeds": seeds, "epochs": epochs, "split": "shuffled 60/20/20", "threads": 1,
                          "dtype": "float64", "device": "cpu", "learningRate": 0.01, "scalarParityTolerance": PARITY_TOLERANCE,
                          "featureMap": "0.5 + atan((x - trainingMean) / trainingStd) / pi",
                          "outputPolicy": "finite unconstrained; count predictions outside normalized training target range [0,1]"},
        "environment": {"python": platform.python_version(), "platform": platform.platform(), "torch": torch.__version__,
                        "scikitLearn": sklearn.__version__, "numpy": np.__version__},
        "sourceSha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE_FILES},
        "datasets": {benchmark.name: DatasetEvidence(benchmark) for benchmark in benchmarks},
        "gradcheck": gradients, "trials": trials,
        "resources": {"experimentSeconds": time.perf_counter() - start, "processPeakRssBytes": PeakRssBytes(),
                      "torchDistributionBytes": DistributionBytes("torch"), "scikitLearnDistributionBytes": DistributionBytes("scikit-learn")},
        "promotion": {"requiredRmseImprovementFraction": PROMOTION_MARGIN, "winningTrials": sum(improvements),
                      "trialCount": len(trials), "completeBenchmark": complete,
                      "result": "consider-further-research" if complete and all(improvements) else "no-go"},
    }


def Main(arguments: list[str] | None = None) -> int:
    """Emit aggregate benchmark evidence as JSON on stdout or to an explicit file."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=DATASETS, action="append")
    parser.add_argument("--seed", type=int, action="append")
    parser.add_argument("--epochs", type=int, default=160)
    parser.add_argument("--output", type=Path)
    options = parser.parse_args(arguments)
    report = Run(tuple(options.dataset or DATASETS), tuple(options.seed or SEEDS), options.epochs)
    payload = json.dumps(report, indent=2, allow_nan=False) + "\n"

    if options.output is None:
        print(payload, end="")

    else:
        with options.output.open("x", encoding="utf-8") as destination:
            destination.write(payload)

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
