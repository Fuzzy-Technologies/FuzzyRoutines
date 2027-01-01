<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Average grades by descending rank

`EvaluateOwa` implements [ordered weighted averaging](https://doi.org/10.1109/21.87068)
for complete, named grades. Give one nonnegative weight per rank. The first
weight applies to the highest grade, the second to the next grade, and so on.
Named weights follow factors. Rank weights follow the ordered values as factors
change position. Sorting costs $O(n\log n)$ comparisons and the trace uses
$O(n)$ records. Arithmetic costs also depend on ratio sizes.

For rational weights the supplied mass must equal one exactly. If any weight
is a floating real, the exact sum of the supplied values may differ from one
by at most $2^{-52}$. Effective weights divide each supplied weight by that sum.
Comparisons, products and sums use exact ratios. Use `Fraction` inputs for
exact decimal expectations and explicitly convert the result if binary64
rounding is desired.

The trace keeps input order within exact ties and records the original ID and
position at each one-based rank. Reordering tied inputs can assign different
rank weights to their IDs. The tie group retains the joint weight and
contribution independent of that assignment, so the scalar result is invariant.
Use group evidence to describe the contribution of tied grades.

The declared factor set must be nonempty and complete, including grades at
zero-weight ranks. Before evaluating a different set, give it its own rank
weights.

To reproduce the value, preserve the input order and ID types. Store each grade
and each rank's `effectiveWeight` as an integer numerator and a positive
denominator. The effective weights sum to one exactly.

To reproduce the full trace, also save the original numeric type and exact
ratio of each supplied weight. Restore those types before calling
`EvaluateOwa`. For example, the Python floats 0.1 and 0.9 have an exact sum
of $1 + 2^{-55}$. Passing their ratios as two `Fraction` values fails the
strict unit-mass check for rational inputs.

```python
from fractions import Fraction

from fuzzyroutines.owa import EvaluateOwa, OwaRank, OwaResult, OwaTieGroup

grades = (
    ("temperature", Fraction(1, 10)),
    ("vibration", Fraction(19, 20)),
    ("current", Fraction(1, 10)),
    ("pressure", Fraction(1, 10)),
)
weights = (Fraction(3, 5), Fraction(1, 4), Fraction(1, 10), Fraction(1, 20))
result: OwaResult = EvaluateOwa(grades, weights)
uniform = EvaluateOwa(grades, (Fraction(1, 4),) * 4)
first: OwaRank = result.ranks[0]
low: OwaTieGroup = result.tieGroups[1]

assert result.value == Fraction(61, 100), "Higher rank weight favors the peak"
assert uniform.value == Fraction(5, 16), "Uniform rank weights give the arithmetic mean"
assert (first.factorId, first.rank, first.effectiveWeight) == ("vibration", 1, Fraction(3, 5))
assert (low.firstRank, low.lastRank, low.contribution) == (2, 4, Fraction(1, 25))
assert EvaluateOwa(grades[::-1], weights).tieGroups == result.tieGroups
```

::: fuzzyroutines.owa
    options:
      members:
        - EvaluateOwa
        - OwaRank
        - OwaResult
        - OwaTieGroup
