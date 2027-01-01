<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Named capacities

A capacity assigns a grade to every subset of named criteria. Its empty-set
value is zero, its full-set value is one, and adding a criterion can only
maintain or increase the grade. Subset order is immaterial. The declared
criterion order determines how singleton and pair records are returned.

## Explicit and two-additive representations

`ExplicitCapacity` checks the complete table on at most 12 criteria. It
checks every adjacent inclusion in the subset lattice. `TwoAdditiveCapacity`
stores singletons and up to 100,000 pair rows on at most 10,000 criteria.
Omitted interactions are zero. Positive and negative coefficients describe
the modeled change in subset value associated with a pair.

```python
from fractions import Fraction

from fuzzyroutines.capacities import ExplicitCapacity, TwoAdditiveCapacity

criteria = ("air", "heat")
explicit = ExplicitCapacity(criteria, {
    (): 0, ("air",): Fraction(2, 5), ("heat",): Fraction(3, 10), criteria: 1,
})
sparse = TwoAdditiveCapacity(
    criteria, {"air": Fraction(2, 5), "heat": Fraction(3, 10)},
    (("heat", "air", Fraction(3, 10)),),
)
assert sparse.pairs == (("air", "heat", Fraction(3, 10)),)
assert sparse.ToExplicit() == explicit
assert sparse.Value(("heat", "air")) == explicit.Value(criteria) == 1
assert sparse.Value(("air",)) == explicit.Value(("air",)) == Fraction(2, 5)
```

The sparse monotonicity check adds each singleton coefficient to the sum
of its negative incident pairs. This is the smallest possible increase
from adding that criterion. A zero increase is permitted. Checks and values
use exact ratios, including the exact binary value of a float.

By default the sparse coefficients must sum to one exactly. An explicit
`normalizationTolerance` can admit a small absolute mass difference. All
accepted coefficients are then divided by the recorded mass to obtain exact
normalization. A tolerance does not relax monotonicity. Conversion to a
complete table expands the subsets only within the 12-criterion limit.

::: fuzzyroutines.capacities
    options:
      members:
        - ExplicitCapacity
        - TwoAdditiveCapacity
