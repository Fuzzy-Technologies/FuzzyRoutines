<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Rank observed inputs that enter a target band

`RankTargetChanges` uses [finite target queries](target-queries.md) to find
verified results among declared candidates. It ranks the matches by weighted
absolute input change. Assign each input a positive scale in its own units
and a nonnegative cost for a change of one scale unit. A zero cost keeps the
input in the trace and gives its change zero distance. The output residual
remains in model output units.

## A slice with two equally close alternatives

With the baseline at `x = 0`, either endpoint enters the original target
of `0.75`. A signed input change of magnitude `1`, divided by scale `2`
and multiplied by cost `3`, yields distance `1.5` for either endpoint.

| Observation     | Signed change | Scalar output | Target residual | Distance |
| --------------- | ------------: | ------------: | --------------: | -------: |
| Left candidate  | -1            | 0.75          | 0               | 1.5      |
| Baseline        | 0             | 0.25          | 0.5             | 0        |
| Right candidate | +1            | 0.75          | 0               | 1.5      |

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
from fuzzyroutines.target_changes import RankTargetChanges, TargetChange, TargetChanges

signed = ContinuousUniverse(-1, 1, True, True)
center = LinguisticTerm("center", ScalarFuzzySet(signed, PiecewiseLinearMembership(((-1, 0), (0, 1), (1, 0)))))
outer = LinguisticTerm("outer", ScalarFuzzySet(signed, PiecewiseLinearMembership(((-1, 1), (0, 0), (1, 1)))))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = SugenoModel((FuzzyVariable("x", (center, outer)),), (
    SugenoRule("low", TermCondition("x", "center"), ConstantConsequent(Fraction(1, 4))),
    SugenoRule("high", TermCondition("x", "outer"), ConstantConsequent(Fraction(3, 4))),
), policy, ContinuousUniverse(0, 1, True, True))

report: TargetChanges = RankTargetChanges(
    model, {"x": 0}, Fraction(3, 4), Fraction(3, 4), axisScales={"x": 2}, axisCosts={"x": 3},
    dataset=(("right", {"x": 1}), ("left", {"x": -1}), ("same", {"x": 0})),
)
first: TargetChange = report.changes[0]
assert report.status == "ranked" and report.nearestTieCount == 2
assert tuple(change.sampleId for change in report.changes) == ("right", "left")
assert report.baselineResidual == Fraction(1, 2) and first.residual == 0
assert first.distance == Fraction(3, 2) and first.outputDelta == Fraction(1, 2)
assert first.enteredInterval and first.changedRuleIds == ("high", "low")
```

Feasible datasets preserve correlations across inputs. The ranking uses only
the given rows or grid points. An incomplete scan may miss a closer row,
including a row with an undefined output. The report preserves that distinction
from an exhausted search that found the target unattained. Rule changes describe
the recorded evidence at the two observations. Entry into the tolerance band
and entry into the original closed interval are reported separately.

::: fuzzyroutines.target_changes
    options:
      members:
        - RankTargetChanges
        - TargetChange
        - TargetChanges
