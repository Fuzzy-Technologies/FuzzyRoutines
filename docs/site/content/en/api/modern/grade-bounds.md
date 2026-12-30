<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Bound a monotone combination of grades

`EvaluateGradeBounds` evaluates a declared expression at the lower and upper
corners of the admissible grade intervals. A reference can select any
applicable factor, including one with zero mean weight. The weighted mean
uses the original applicable weights. Binary combinations support min, max,
product and probabilistic sum $x+y-xy$.

All supported nodes are continuous and nondecreasing in their arguments on the
unit interval. Increasing an argument by $\delta\ge 0$ increases product by
$\delta y$ and probabilistic sum by $\delta(1-y)$ when the other argument is
$y$. Min and max preserve order, and weights of the mean are nonnegative.
These properties carry through the expression tree. A Cartesian product of
intervals gives attainable extrema and all intermediate values. For a
constrained set, the box provides outer bounds and its corners can be
infeasible. For example, $4x(1-x)$ has an interior maximum of one at $x=1/2$
and endpoint values of zero. It falls outside the supported node set.

Observed grades remain fixed. Other applicable grades use the declared
interval or $[0,1]$ by default. A caller can use a singleton interval to
declare an assumed value while retaining the original observed coverage.
Select `abstain` to require observations for every referenced factor and
each positive-weight applicable factor used in a mean. Unavailable results
carry a reason. For the inclusive threshold predicate $x\ge t$, a lower
endpoint with $\ell\ge t$ certifies `at-or-above`. An upper endpoint with
$u<t$ certifies `below`. All other cases remain `undecided`.

```python
from fractions import Fraction

from fuzzyroutines.factor_evidence import FactorEvidence
from fuzzyroutines.grade_bounds import (
    EvaluateGradeBounds, GradeBoundTrace, GradeBoundWitness, GradeBounds, GradeCombination,
    GradeInterval, GradeReference, WeightedGradeMean,
)

factors = (
    FactorEvidence("flow", Fraction(4, 5), 40, "observed"),
    FactorEvidence("load", None, 25, "missing"),
    FactorEvidence("heat", Fraction(1, 2), 20, "observed"),
    FactorEvidence("ambient", Fraction(1, 5), 15, "observed"),
)
interaction = GradeCombination("probabilistic-sum", GradeReference("load"), GradeReference("heat"))
critical = GradeCombination("min", GradeReference("flow"), interaction)
expression = GradeCombination("max", WeightedGradeMean(), critical)
result: GradeBounds = EvaluateGradeBounds(
    factors, expression, policy="bounds", dependence="independent", threshold=Fraction(7, 10),
)
assert result.observedEvidence.coverage == Fraction(3, 4), "Use the original applicable mass"
assert result.observedEvidence.value == Fraction(3, 5), "Observed-only mean uses measured mass"
assert result.bounds == GradeInterval(Fraction(1, 2), Fraction(4, 5))
assert result.thresholdStatus == "undecided"
lower: GradeBoundWitness | None = result.lowerWitness
assert lower is not None
trace: GradeBoundTrace = lower.trace
assert trace.branches[0].denominator == 100, "Complete corner mean uses all applicable weights"
assert trace.branches[1].value == Fraction(1, 2), "Retain the critical branch at the lower corner"
```

::: fuzzyroutines.grade_bounds
    options:
      members:
        - EvaluateGradeBounds
        - GradeBoundTrace
        - GradeBoundWitness
        - GradeBounds
        - GradeCombination
        - GradeInterval
        - GradeReference
        - WeightedGradeMean
