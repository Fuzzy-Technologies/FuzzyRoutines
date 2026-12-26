<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Аудит правил по выборке

`AuditRules` вычисляет модель на заданной сетке или наборе наблюдений,
используя скалярные операторы модели и выбранный способ получения выхода.
Отчёт показывает положительные степени срабатывания правил, случаи без
скалярного выхода и направленные изменения между соседями при фиксированных
остальных входах. Условия сравнения и контрольные значения приведены в
[руководстве по аудиту правил](../../guides/rule-audit.md).

```python
from fractions import Fraction

from fuzzyroutines import (
    ContinuousUniverse, LinguisticTerm, NegationPolicy, ScalarFuzzySet,
    SNormPolicy, TNormPolicy,
)
from fuzzyroutines.inference import (
    ConstantConsequent, FuzzyVariable, InferencePolicy, SugenoModel,
    SugenoRule, TermCondition,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.rule_audits import (
    AuditRules, InputSensitivity, MonotonicityWitness, RuleAudit,
    RuleCoverage, SampleObservation,
)

unit = ContinuousUniverse(0, 1, True, True)
low = LinguisticTerm("low", ScalarFuzzySet(unit, PiecewiseLinearMembership(((0, 1), (1, 0)))))
high = LinguisticTerm("high", ScalarFuzzySet(unit, PiecewiseLinearMembership(((0, 0), (1, 1)))))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = SugenoModel((FuzzyVariable("x", (low, high)),), (
    SugenoRule("low", TermCondition("x", "low"), ConstantConsequent(1)),
    SugenoRule("high", TermCondition("x", "high"), ConstantConsequent(0)),
), policy, unit)

report: RuleAudit = AuditRules(
    model, grid={"x": (0, Fraction(1, 2), 1)},
    directions={"x": "nondecreasing"}, absoluteTolerance=Fraction(1, 100),
)
first: SampleObservation = report.samples[0]
coverage: RuleCoverage = report.ruleCoverage[0]
axis: InputSensitivity = report.inputSensitivity[0]
witness: MonotonicityWitness | None = axis.witness
assert first.output == 1 and first.firingStrengths == (1, 0), "Retain the scalar result and rule strengths"
assert coverage.ruleId == "low" and coverage.firedSampleCount == 2, "Count observed positive firing"
assert (axis.eligiblePairCount, axis.violatingPairCount) == (2, 2), "Both sampled steps violate the requested direction"
assert witness is not None and witness.wrongWayStep == Fraction(1, 2), "Retain the largest violating step"
assert (witness.leftSampleId, witness.rightSampleId) == (0, 1), "Use the first sorted pair when sizes tie"
```

::: fuzzyroutines.rule_audits
    options:
      members:
        - AuditRules
        - InputSensitivity
        - MonotonicityWitness
        - RuleAudit
        - RuleCoverage
        - SampleObservation
