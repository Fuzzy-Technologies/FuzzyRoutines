<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Compare two rule observations

Use `ObserveRuleEvidence` to evaluate an input and retain its rule evidence.
Use `CompareRuleEvidence` to align two such observations from the same model
instance and model ID. Row IDs distinguish observations with repeated inputs.
The report preserves the model's scalar result and retains missing outcomes.

<https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/553>

## Equal outputs with different support

In this Sugeno example, the low-input rules contribute $-1/4$ and $1/4$
with a total effective weight of $1/2$. The high-input rules both support the
same zero consequent with a total effective weight of $2$. Both outputs are
zero. Only the low-input observation supports a declared opposing pair.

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
from fuzzyroutines.rule_evidence import (
    CompareRuleEvidence, ObserveRuleEvidence, RuleEvidence,
    RuleEvidenceComparison, RuleObservation, RuleSupport,
)

unit = ContinuousUniverse(0, 1, True, True)
low = LinguisticTerm("low", ScalarFuzzySet(unit, PiecewiseLinearMembership(((0, 1), (1, 0)))))
high = LinguisticTerm("high", ScalarFuzzySet(unit, PiecewiseLinearMembership(((0, 0), (1, 1)))))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = SugenoModel((FuzzyVariable("x", (low, high)),), (
    SugenoRule("negative", TermCondition("x", "low"), ConstantConsequent(Fraction(-1, 2)), Fraction(1, 4)),
    SugenoRule("positive", TermCondition("x", "low"), ConstantConsequent(Fraction(1, 2)), Fraction(1, 4)),
    SugenoRule("zero-a", TermCondition("x", "high"), ConstantConsequent(0)),
    SugenoRule("zero-b", TermCondition("x", "high"), ConstantConsequent(0)),
), policy, ContinuousUniverse(-1, 1, True, True))

left: RuleObservation = ObserveRuleEvidence(model, {"x": 0}, modelId="signed/v1", sampleId="low")
right: RuleObservation = ObserveRuleEvidence(model, {"x": 1}, modelId="signed/v1", sampleId="high")
assert left.rules is not None
negative: RuleEvidence = left.rules[0]
positive: RuleEvidence = left.rules[1]
assert (negative.contribution, positive.contribution) == (Fraction(-1, 4), Fraction(1, 4))
result: RuleEvidenceComparison = CompareRuleEvidence(
    left, right, weakSupportThreshold=Fraction(1, 2),
    opposingConsequents=((negative.consequentId, positive.consequentId),),
)
leftSupport: RuleSupport | None = result.leftSupport
rightSupport: RuleSupport | None = result.rightSupport
assert left.output == right.output == 0
assert result.similarOutput and result.masksDifferentEvidence
assert leftSupport is not None and leftSupport.weak and leftSupport.opposingConsequents
assert rightSupport is not None and rightSupport.opposingConsequents == ()
```

Sugeno snapshots keep the original normalized weights and their signed
contributions. A tie describes the largest effective weights. Membership and
firing describe evidence within the model and do not estimate causal influence.

## Mamdani geometry

Supply a closed `IntegrationDomain` and the same grid settings for both
observations. Each rule's activated set is sampled on the grid. Minimum
activation clips the consequent. The selected s-norm groups rules by consequent
and the model supplies the original aggregate. The maximum node difference is
in membership units. The trapezoidal area between the sampled aggregates is in
output-coordinate units. Narrow features can fall between sampled points.

For symmetric outer shoulders and a centered triangle, the following samples
share centroid $0$. The sampled area of their absolute difference is $1$ in
output-coordinate units. The maximum sampled grade difference is $1$.

| Coordinate        | -1   | -0.5 | 0    | 0.5  | 1    |
| ----------------- | ---: | ---: | ---: | ---: | ---: |
| Outer shoulders   | 1    | 0.5  | 0    | 0.5  | 1    |
| Centered triangle | 0    | 0.5  | 1    | 0.5  | 0    |

::: fuzzyroutines.rule_evidence
    options:
      members:
        - CompareRuleEvidence
        - ObserveRuleEvidence
        - RuleEvidence
        - RuleEvidenceComparison
        - RuleObservation
        - RuleSupport
