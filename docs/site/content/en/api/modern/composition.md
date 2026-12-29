<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Named model composition

`ModelComposition` runs independent [scalar models](inference.md) for one
observation and returns their results and traces in output declaration order.
The order of keys in the observation is irrelevant.

Each `OutputBinding` maps every scalar input name, in model declaration order,
to a case-sensitive external ID matching `[A-Za-z][A-Za-z0-9_-]{0,63}`.
Bindings explicitly share a coordinate by using the same external input ID.
Output IDs follow the same grammar and must be unique. Input and output IDs
occupy separate namespaces. The required input set is available as
`composition.inputIds`, in first appearance order.

Evaluation checks the complete input key set and finite real coordinates before
calling any component. The component then applies its own universe checks.
With `"fail-fast"`, a scalar failure raises `CompositionEvaluationError` with
the output ID and the original exception as its cause. With `"per-output"`,
the failed record contains an `OutputFailure` and later outputs still run.
Unexpected callback exceptions propagate under both policies.
Each composition accepts 1–64 outputs, at most 256 distinct external input IDs
and at most 4,096 input binding pairs.

For a Mamdani binding, an explicit `IntegrationDomain` requests a centroid.
Omit it to receive the aggregate and its trace. For supported aggregate geometry,
apply another method to `outcome.outputSet` via
[`Defuzzify`](defuzzification.md).

## Shared risk input

The same risk observation drives a Mamdani response and a Sugeno score.

```python
from fractions import Fraction
from math import isclose as IsClose

from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy,
)
from fuzzyroutines.composition import (
    CompositionEvaluationError, FailureCategory, FailurePolicy,
    ModelComposition, OutputBinding, OutputFailure,
)
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.inference import (
    ConstantConsequent, FuzzyVariable, InferencePolicy, MamdaniModel,
    MamdaniResult, MamdaniRule, SugenoModel, SugenoResult, SugenoRule,
    TermCondition,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership

universe = ContinuousUniverse(0, 1, True, True)
terms = (
    LinguisticTerm("low", ScalarFuzzySet(universe, PiecewiseLinearMembership(((0, 1), (1, 0))))),
    LinguisticTerm("high", ScalarFuzzySet(universe, PiecewiseLinearMembership(((0, 0), (1, 1))))),
)
variables = (FuzzyVariable("risk", terms),)
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
low = TermCondition("risk", "low")
high = TermCondition("risk", "high")
mamdani = MamdaniModel(
    variables, FuzzyVariable("response", terms),
    (MamdaniRule("low", low, "low"), MamdaniRule("high", high, "high")),
    policy, TNormPolicy("logic"), SNormPolicy("logic"),
)
sugeno = SugenoModel(
    variables,
    (SugenoRule("low", low, ConstantConsequent(0.2)), SugenoRule("high", high, ConstantConsequent(0.8))),
    policy, universe,
)

domain = IntegrationDomain(0, 1)
routes = (("risk", "riskScore"),)
failurePolicy: FailurePolicy = "fail-fast"
composition = ModelComposition((
    OutputBinding("response", mamdani, routes, domain),
    OutputBinding("score", sugeno, routes),
), failurePolicy)
observation = {"riskScore": Fraction(1, 4)}
response, score = composition.Evaluate(observation)

assert (response.outputId, score.outputId) == ("response", "score"), "Preserve output order"
assert isinstance(response.outcome, MamdaniResult), "Keep the original Mamdani result"
assert isinstance(score.outcome, SugenoResult), "Keep the original Sugeno result"
value = response.outcome.value
assert value is not None and IsClose(value, 37 / 96, rel_tol=0, abs_tol=1e-12), "Match the analytical centroid at quadrature precision"
assert IsClose(score.outcome.value, 7 / 20, rel_tol=0, abs_tol=1e-15), "Match the weighted score within binary64 round-off"
assert tuple(rule.firingStrength for rule in response.outcome.rules) == (0.75, 0.25), "Keep the Mamdani trace"
assert Defuzzify(response.outcome.outputSet, "mom", domain) == Fraction(1, 8), "Find the mean of the maximizing interval"

try:
    composition.Evaluate({"riskScore": 2})
except CompositionEvaluationError as error:
    assert error.outputId == "response", "Stop on the first invalid output"
else:
    raise AssertionError("Out-of-domain values must be rejected")

independent = ModelComposition((
    OutputBinding("response", mamdani, (("risk", "otherRisk"),), domain),
    composition.outputs[1],
), "per-output")
failed, valid = independent.Evaluate({**observation, "otherRisk": 2})
assert isinstance(failed.outcome, OutputFailure), "Record the local failure"
category: FailureCategory = failed.outcome.category
assert category == "domain", "Distinguish a domain violation"
assert valid == score, "Keep the independent score and its trace"
```

::: fuzzyroutines.composition
    options:
      members:
        - CompositionEvaluationError
        - FailureCategory
        - FailurePolicy
        - ModelComposition
        - OutputBinding
        - OutputFailure
        - OutputRecord
