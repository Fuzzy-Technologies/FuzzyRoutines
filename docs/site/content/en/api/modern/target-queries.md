<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Find inputs that reach an output interval

`QueryTargets` scans a grid or a dataset of feasible observations with
[the scalar audit](rule-audits.md). A match lies in the closed interval
or within `absoluteTolerance` of either endpoint, in model output units.
The residual measures distance to the original interval. Choose a tolerance
that accounts for your numerical requirements. In a Mamdani search, specify
the centroid integration window separately from the target.

The declaration must fit `maxEvaluations` (up to 10,000 rows). Use
`scanLimit` for a shorter prefix. A separate budget of `maxMatches` bounds
both stored witnesses and additional scalar replays. In the example, two
observations reach the same target. Keeping one witness still lets the
scan count both. The last row fires no rule and lowers coverage.

```python
from fractions import Fraction

from fuzzyroutines import (
    ContinuousUniverse, LinguisticTerm, NegationPolicy, ScalarFuzzySet,
    SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.inference import (
    AffineConsequent, FuzzyVariable, InferencePolicy, SugenoModel,
    SugenoRule, TermCondition,
)
from fuzzyroutines.target_queries import QueryTargets, TargetMatch, TargetQuery

unit = ContinuousUniverse(0, 1, True, True)
active = LinguisticTerm("active", ScalarFuzzySet(unit, Triangle(0, 0.5, 1)))
rule = SugenoRule("track", TermCondition("x", "active"), AffineConsequent(0, (("x", 1),)))
logic = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = SugenoModel((FuzzyVariable("x", (active,)),), (rule,), logic, unit)
rows = (("west", {"x": 0.5}), ("east", {"x": 0.5}), ("idle", {"x": 0}))
report: TargetQuery = QueryTargets(model, 0.5, 0.5, dataset=rows, maxEvaluations=3, maxMatches=1)
hit: TargetMatch = report.matches[0]
assert hit.sampleId == "west" and hit.residual == 0, "Keep the first matching ID"
assert report.exhausted and report.matchCount == 2 and report.matchesTruncated, "Count both hits"
assert report.coverage == Fraction(2, 3) and report.failures[0].status == "no-firing", "Expose the gap"
assert model.Evaluate(dict(hit.inputs)).value == hit.output, "Reproduce the witness"
```

::: fuzzyroutines.target_queries
    options:
      members:
        - QueryTargets
        - TargetMatch
        - TargetQuery
