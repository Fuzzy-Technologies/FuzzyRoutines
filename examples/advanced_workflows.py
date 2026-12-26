# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Compare fuzzy labels, inspect a fixed-input sweep, and replay a portable scenario."""

import argparse
import json
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from math import isclose
from pathlib import Path

from fuzzyroutines import LinguisticScale, LinguisticTerm, ScalarFuzzySet
from fuzzyroutines.configuration import SugenoBinding
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.project_configuration import DumpProject, LoadProject
from fuzzyroutines.rule_audits import AuditRules

from examples.neural.run import CreateCodec, EncodeFeatures, Observation, SelectedLabel, SyntheticScore
from examples.scale_design import BuildScales, PEAKS, WEAK_SCORE
from examples.workflows import Regulate
from research.factor_bounds import RunExperiment, Study

_ROOT = Path(__file__).resolve().parent
_TOLERANCE = 1e-12
_FIGURE_ROWS = {
    "historical": ("first", "second", "perturbed"),
    "linear": ("linear-tie",),
    "points": ("coverage-gap",),
}


def _BatchLabels(rows: tuple[tuple[str, float], ...], useNumpy: bool, figureDirectory: Path | None) -> dict:
    """Compare fuzzification and optionally plot representative rows from the same observations."""

    report = {}
    scores = tuple(score for _, score in rows)
    scales = BuildScales()
    linear, linearPolicy = scales["linear"]
    universe = linear.terms[0].fuzzySet.universe
    portableTerms = tuple(LinguisticTerm(
        name, ScalarFuzzySet(universe, PiecewiseLinearMembership(tuple(
            (peak, int(name == label)) for label, peak in PEAKS
        ))),
    ) for name, _ in PEAKS)
    scales["linear"] = LinguisticScale(portableTerms), linearPolicy

    for name, (scale, policy) in scales.items():
        results = tuple(scale.Fuzzify(score, policy) for score in scores)
        terms = tuple(term.name for term in scale.terms)
        labels = [{
            "id": rowId, "score": score, "grades": [float(item.grade) for item in result.memberships],
            "selected": [term.name for term in result.selectedTerms], "tied": [term.name for term in result.tiedTerms],
            "isMatch": result.isMatch,
        } for (rowId, score), result in zip(rows, results, strict=True)]

        if useNumpy:
            from fuzzyroutines.batches import FuzzifyBatch

            batch = FuzzifyBatch(scale, scores, policy, backend="numpy")

            if batch.termNames != terms or batch.memberships.shape != (len(rows), len(terms)):
                raise ArithmeticError(f"Batch lost term order or shape in {name}")

            for position, row in enumerate(labels):
                grades = batch.memberships[position]
                selected = [term for term, flag in zip(terms, batch.selected[position], strict=True) if flag]
                tied = [term for term, flag in zip(terms, batch.tied[position], strict=True) if flag]

                if not all(isclose(float(a), b, rel_tol=0, abs_tol=_TOLERANCE) for a, b in zip(grades, row["grades"], strict=True)):
                    raise ArithmeticError(f"Batch grades differ in {name} row {row['id']}")

                if (selected, tied, bool(selected)) != (row["selected"], row["tied"], row["isMatch"]):
                    raise ArithmeticError(f"Batch decisions differ in {name} row {row['id']}")

        if figureDirectory is not None:
            from fuzzyroutines.plotting import ExportMembershipPlot

            for row in labels:
                rowId = row["id"]

                if rowId in _FIGURE_ROWS[name]:
                    ExportMembershipPlot(
                        scale, figureDirectory / f"{rowId}.svg", observation=row["score"],
                        observationPolicy=policy, title=f"Workflow 7 / {name} / {rowId}",
                        coordinateLabel="Normalized score",
                    )

        report[name] = {"termOrder": terms, "rows": labels}

    return {"numpyVerified": useNumpy, "absoluteTolerance": _TOLERANCE, "scales": report}


def _FixedEncoding():
    """Encode a synthetic input and output target without a learned fuzzy partition."""

    severity, exposure = 0.25, 0.75
    score = SyntheticScore(severity, exposure)
    codec = CreateCodec()
    features, = EncodeFeatures((Observation(severity, exposure, score),), "memberships", codec)
    target = SelectedLabel(codec, score)

    return {
        "sampleId": "fixed-encoding", "inputs": {"severity": severity, "exposure": exposure},
        "termOrder": codec.termNames, "inputGrades": features, "targetScore": score,
        "targetTerm": target, "targetCentroid": float(codec.EncodeLabel(target)),
        "targetGrades": [float(value) for value in codec.EncodeMemberships(score)],
    }


def _Sensitivity(controls, binding):
    """Trace the winning branch over a fixed factor slice and audit the raw fan response."""

    a, _, c, d = controls["first"]["values"]
    bValues = (0, 0.25, 0.5, 0.6, 0.75, 1)
    baseline = controls["first"]["score"]
    rows = []

    for b in bValues:
        result = Study((a, b, c, d))
        rows.append({**result, "b": b, "delta": result["score"] - baseline})

    raw = AuditRules(binding.model, grid={"heat": (0, 0.25, 0.5, 0.75, 1)}, fixedInputs={"humidity": 0.25},
                     directions={"heat": "nondecreasing"})
    heat, _ = raw.inputSensitivity

    return {
        "fixedGrades": {"a": a, "c": c, "d": d}, "baselineB": 0.6, "perturbedB": 0.5,
        "baselineScore": baseline, "factorSweep": rows,
        "rawFan": {
            "fixedInputs": dict(raw.fixedInputs), "ruleOrder": binding.ruleIds,
            "status": heat.status, "eligiblePairs": heat.eligiblePairCount, "violations": heat.violatingPairCount,
            "samples": [{"id": sample.sampleId, "inputs": dict(sample.inputs), "raw": sample.output,
                         "firing": sample.firingStrengths} for sample in raw.samples],
        },
    }


def _ProjectVersion():
    """Identify the installed package when the example runs from a prepared environment."""

    try:
        return version("fuzzyroutines")

    except PackageNotFoundError:
        return "source-checkout"


def _PrepareReplay():
    """Serialize the existing controller and its explicit reporting unit in v1."""

    source = json.loads((_ROOT / "workflows.json").read_bytes())
    source.setdefault("presentation", {}).setdefault("units", {})["vent"] = {"unit": "fraction of full scale"}
    project = DumpProject(LoadProject(json.dumps(source).encode("utf-8")))
    scenario = {
        "recipeVersion": 1, "projectSchemaVersion": source["schemaVersion"], "packageVersion": _ProjectVersion(),
        "projectSha256": sha256(project).hexdigest(), "evaluation": "vent", "sampleId": "fan-baseline",
        "application": {"minimum": 0, "capacity": 0.5},
    }

    return project, scenario


def _Binding(project, evaluationId):
    """Resolve an exact named evaluation and its supported scalar model."""

    evaluation = project.evaluations[evaluationId]
    binding = project.models[evaluation.modelId].inference

    if not isinstance(binding, SugenoBinding):
        raise ValueError("The replay scenario needs a Sugeno model")

    return evaluation, binding


def Replay(encoded: bytes, scenario: dict) -> dict:
    """Evaluate the saved source identity, static policy and external capacity settings."""

    if (scenario["recipeVersion"] != 1 or scenario["projectSchemaVersion"] != 1
        or sha256(encoded).hexdigest() != scenario["projectSha256"]):
        raise ValueError("Replay settings do not match the saved project")

    project = LoadProject(encoded)
    evaluation, binding = _Binding(project, scenario["evaluation"])
    model = binding.model
    inputs = dict(evaluation.inputs)
    decision = Regulate(binding, inputs["heat"], inputs["humidity"], **scenario["application"])

    return {
        "identity": scenario, "runtimeVersion": _ProjectVersion(), "model": evaluation.modelId,
        "inputOrder": [inputId for inputId, _ in binding.inputs], "inputs": inputs,
        "units": dict(project.units[evaluation.modelId]), "ruleWeights": [float(rule.weight) for rule in model.rules],
        "operators": {"conjunction": model.policy.conjunction.family, "disjunction": model.policy.disjunction.family,
                      "negation": model.policy.negation.family},
        "decision": decision,
    }


def Main(arguments: list[str] | None = None) -> int:
    """Print the canonical recipe and optionally plot labels or save or replay portable files."""

    parser = argparse.ArgumentParser(description=__doc__)
    paths = parser.add_mutually_exclusive_group()
    paths.add_argument("--export", type=Path, help="new directory for v1 project and application settings")
    paths.add_argument("--replay", type=Path, help="directory containing saved project and application settings")
    paths.add_argument("--label-figures", type=Path, help="new directory for workflow 7 SVGs (requires plot)")
    parser.add_argument("--numpy", action="store_true", help="compare the optional NumPy fuzzification to scalar results")
    options = vars(parser.parse_args(arguments))
    exportDirectory, replayDirectory, useNumpy = options["export"], options["replay"], options["numpy"]

    if replayDirectory is not None:
        if useNumpy:
            parser.error("--numpy requires the batch comparison run")

        encoded = (replayDirectory / "project.json").read_bytes()
        scenario = json.loads((replayDirectory / "scenario.json").read_bytes())
        report = {"replay": Replay(encoded, scenario)}

    else:
        encoded, scenario = _PrepareReplay()
        controls = RunExperiment()
        scoreRows = tuple((name, controls[name]["score"]) for name in ("first", "second", "perturbed"))
        scoreRows += (("linear-tie", 0.375), ("coverage-gap", WEAK_SCORE))
        project = LoadProject(encoded)
        _, binding = _Binding(project, scenario["evaluation"])
        figureDirectory = options["label_figures"]

        if figureDirectory is not None:
            figureDirectory.mkdir()

        report = {"batchLabels": _BatchLabels(scoreRows, useNumpy, figureDirectory), "fixedEncoding": _FixedEncoding(),
                  "sensitivity": _Sensitivity(controls, binding), "replay": Replay(encoded, scenario)}

        if exportDirectory is not None:
            exportDirectory.mkdir()
            (exportDirectory / "project.json").write_bytes(encoded)
            (exportDirectory / "scenario.json").write_text(json.dumps(scenario, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    print(json.dumps(report, indent=2, allow_nan=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
