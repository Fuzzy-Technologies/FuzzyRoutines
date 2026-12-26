# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check a structural rule candidate against scalar Sugeno traces on a fixed grid."""

import json

from fuzzyroutines import ContinuousUniverse, LinguisticTerm, NegationPolicy, SNormPolicy, ScalarFuzzySet, TNormPolicy, Triangle
from fuzzyroutines.inference import (
    AffineConsequent, ConstantConsequent, FuzzyVariable, InferencePolicy, SugenoModel, SugenoRule, TermCondition,
)
from fuzzyroutines.rule_audits import AuditRules
from fuzzyroutines.rule_diagnostics import InspectRules


def RunConflictExample() -> dict[str, object]:
    """Report which structural candidates have differing active consequences at each sample."""

    unitInterval = ContinuousUniverse(0, 1, leftClosed=True, rightClosed=True)
    inputs = (FuzzyVariable("load", (
        LinguisticTerm("mid", ScalarFuzzySet(unitInterval, Triangle(0, 0.5, 1))),
        LinguisticTerm("upper", ScalarFuzzySet(unitInterval, Triangle(0.5, 0.75, 1))),
    )),)
    midLoad = TermCondition("load", "mid")
    rules = (
        SugenoRule("steady", midLoad, ConstantConsequent(0.5)),
        SugenoRule("load-adjusted", midLoad, AffineConsequent(0.375, (("load", 0.5),))),
        SugenoRule("upper-band", TermCondition("load", "upper"), ConstantConsequent(0.875)),
    )
    candidates = [
        (rules[finding.relatedRuleIndex].name, rules[finding.ruleIndex].name)
        for finding in InspectRules(inputs, rules)
        if finding.code == "potential_conflict" and finding.relatedRuleIndex is not None
    ]

    policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
    model = SugenoModel(inputs, rules, policy, unitInterval)
    grid = {"load": (0, 0.25, 0.75)}
    audit = AuditRules(model, grid=grid, maxEvaluations=3)
    samples = []

    for sample in audit.samples:
        coordinates = dict(sample.inputs)
        activeRules = {}
        if sample.status == "ok":
            result = model.Evaluate(coordinates)
            activeRules = {
                trace.name: {"firingStrength": trace.firingStrength, "consequentValue": trace.consequentValue}
                for trace in result.rules if trace.firingStrength > 0
            }

        disagreements = [
            (first, second)
            for first, second in candidates
            if first in activeRules and second in activeRules
            and activeRules[first]["consequentValue"] != activeRules[second]["consequentValue"]
        ]
        samples.append({
            "sampleId": sample.sampleId, "inputs": coordinates, "status": sample.status,
            "firingStrengths": sample.firingStrengths, "output": sample.output,
            "activeRules": activeRules, "disagreements": disagreements,
        })

    return {"grid": grid, "ruleIds": [rule.name for rule in rules], "potentialConflicts": candidates, "samples": samples}


if __name__ == "__main__":
    print(json.dumps(RunConflictExample(), allow_nan=False, indent=2))
