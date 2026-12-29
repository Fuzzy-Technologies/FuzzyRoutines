# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Combine independent measurements and constrain a synthetic fan request."""

import json
import runpy
from pathlib import Path

from fuzzyroutines import TNormPolicy
from fuzzyroutines.exceptions import UndefinedResultError
from fuzzyroutines.project_configuration import LoadProject

HERE = Path(__file__).resolve().parent


def Regulate(binding, heat, humidity, capacity, minimum=0):
    """Apply external duty limits to a normalized Sugeno request, retaining its trace."""

    decision = {"command": None, "minimum": minimum, "capacity": capacity, "constraint": None}
    values = (heat, humidity, capacity, minimum)
    if any(type(x) not in (int, float) or not 0 <= x <= 1 for x in values if x is not None):
        raise ValueError("Expected finite fractions in [0, 1]")
    if None in values:
        return {**decision, "reason": "missing"}
    try:
        result = binding.model.Evaluate({"heat": heat, "humidity": humidity})

    except UndefinedResultError:
        return {**decision, "reason": "no-activation"}

    decision.update(raw=result.value, rules=[
        {"id": key, "firing": rule.firingStrength, "normalized": rule.normalizedStrength,
         "consequent": rule.consequentValue, "contribution": rule.contribution}
        for key, rule in zip(binding.ruleIds, result.rules, strict=True)
    ])
    if minimum > capacity:
        return {**decision, "reason": "infeasible"}
    if result.value > capacity:
        decision["constraint"] = "capacity"

    elif result.value < minimum:
        decision["constraint"] = "minimum"
    return {**decision, "command": min(capacity, max(minimum, result.value)), "reason": "available"}


def RunWorkflows(formatName="json"):
    """Read the companion project, combine measured grades and compare policies."""

    source = (HERE / f"workflows.{formatName}").read_bytes()
    project = LoadProject(source, formatName=formatName)
    scales = project.SelectModel("measure").scales
    warning, critical = (item.grade for item in scales["alarm"].scale.Fuzzify(100).memberships)
    hot = scales["alarm"].scale.Fuzzify(80).memberships[0].grade
    vibration = scales["sensor"].scale.Fuzzify(10).memberships[0].grade
    binding = project.SelectModel("vent").inference
    experiment = runpy.run_path(str(HERE.parent / "research" / "factor_bounds.py"))
    study = experiment["Study"]
    scenarios = experiment["RunExperiment"]()
    scenarios.update(
        tie=study((0.5,) * 4), boundary=study((0,) * 4),
        reweighted=study(scenarios["second"]["values"], (1, 1, 1, 1)),
        abstention=study((0.8, None, 0.5, 0.2), missing="abstain"),
    )
    return {
        "residual": TNormPolicy("logic").Evaluate(warning, 1 - critical),
        "sensor": {op: TNormPolicy(op).Evaluate(hot, vibration) for op in ("logic", "algebraic")},
        "factors": scenarios,
        "bounded": Regulate(binding, 0.75, 0.25, 0.5),
        "stages": Regulate(binding, scenarios["cooling"]["score"], 0.4, 0.8, 0.35),
    }


if __name__ == "__main__":
    print(json.dumps(RunWorkflows(), allow_nan=False, indent=2))
