<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Inspect a draft rule base

Call `InspectRules(inputs, rules, output=output)` before constructing a
Mamdani model. For a Sugeno draft, omit `output`. Inspection reads rule
expressions and bindings without evaluating membership callbacks.

Errors identify missing input variables, input or output terms, affine
coefficient inputs, and repeated rule names. References are checked even
when a rule's weight is zero.

Warnings identify zero-weight rules, duplicate active rules, and potential
conflicts. A duplicate uses the same ordered antecedent, consequent record
and weight. A potential conflict uses the same ordered antecedent with a
different output term or Sugeno affine map. Coefficient order and explicit
zero coefficients leave the affine map unchanged. Different outputs may
represent an intentional blend. Coverage and partial overlap require a
separate review.

The [sampled rule conflict recipe](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/docs/recipes/rule-conflict.md)
checks where a potential conflict gives different evaluated consequences.

Each diagnostic has a stable `code`, `severity`, `message` and zero-based
`ruleIndex`. A paired warning also gives the first matching earlier rule
as `relatedRuleIndex`.

```python
from fuzzyroutines import ContinuousUniverse, LinguisticTerm, ScalarFuzzySet, Triangle
from fuzzyroutines.inference import FuzzyVariable, MamdaniRule, TermCondition
from fuzzyroutines.rule_diagnostics import InspectRules

universe = ContinuousUniverse(0, 1, leftClosed=True, rightClosed=True)
terms = (
    LinguisticTerm("low", ScalarFuzzySet(universe, Triangle(0, 0.25, 1))),
    LinguisticTerm("high", ScalarFuzzySet(universe, Triangle(0, 0.75, 1))),
)
risk = FuzzyVariable("risk", terms)
action = FuzzyVariable("action", terms)
highRisk = TermCondition("risk", "high")
rules = (
    MamdaniRule("review", highRisk, "high"),
    MamdaniRule("hold", highRisk, "low"),
    MamdaniRule("draft", TermCondition("risk", "medium"), "high", weight=0),
)
findings = InspectRules((risk,), rules, output=action)

assert [(item.code, item.severity, item.ruleIndex, item.relatedRuleIndex) for item in findings] == [
    ("potential_conflict", "warning", 1, 0),
    ("unknown_input_term", "error", 2, None),
    ("zero_weight", "warning", 2, None),
]
```

::: fuzzyroutines.rule_diagnostics
    options:
      members:
        - InspectRules
        - RuleDiagnostic
