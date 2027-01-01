<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Evaluate a discrete Choquet integral

`EvaluateChoquet` integrates one finite grade in $[0,1]$ for every declared
criterion. Its descending levels group exact ties in capacity order. Each
record names the criteria that enter at that level. Take the union through
that record to recover its full upper level set. The evaluator multiplies
the set capacity by the drop to the next lower grade and adds the products.

For `TwoAdditiveCapacity`, `EvaluateTwoAdditiveChoquet` instead sums singleton
coefficients times grades and pair coefficients times pair minima. Both paths
use exact ratios. With grades $(0.8,0.2)$ and singleton coefficients
$(0.4,0.3)$, normalization gives a pair coefficient of $0.3$. The direct
contributions sum to $0.38+0.06=0.44$, and the level contributions sum to
$0.24+0.20=0.44$.

Additive capacities give an ordinary weighted mean. Symmetric capacities give
ordered weighted averaging with weights obtained from consecutive cardinality
values. An additive capacity can use the interval bounds for a nonnegative
weighted mean when the applicable criteria, weights and interval assumptions
match. Complete the grade mapping using a separately declared evidence policy.

## Varying a signed pair coefficient

![As the pair coefficient rises from −0.30 to 0.30, the Choquet score falls from 0.62 to 0.44 across five points.](../../assets/figures/choquet-interaction.svg)

Hold the grades at $(0.8,0.2)$. Set the pair coefficient to $p$, and use
singleton coefficients $0.55-p/2$ and $0.45-p/2$ to keep unit mass. The five
checked points follow $0.53-0.30p$. The isolated pair term grows with $p$.
The score falls because this family also reduces the singleton weights.
Run `python -m research.choquet_interaction_figure` to reproduce the shared figure.
Add `--check` to compare it byte for byte with the saved SVG.

Elicit capacity values from documented judgments about coalitions of criteria.
A positive pair coefficient models complementarity, and a negative one
models redundancy in a validated two-additive capacity. These coefficients
express model choices. Correlation, causal attribution and decision rules
require separate evidence.

```python
from fractions import Fraction

from fuzzyroutines.capacities import TwoAdditiveCapacity
from fuzzyroutines.choquet import (
    ChoquetInteraction, ChoquetLevel, ChoquetResult, ChoquetSingleton, EvaluateChoquet,
    EvaluateTwoAdditiveChoquet, TwoAdditiveChoquetResult,
)

capacity = TwoAdditiveCapacity(("flow", "cooling"), {
    "flow": Fraction(2, 5), "cooling": Fraction(3, 10),
}, (("flow", "cooling", Fraction(3, 10)),))
grades = {"flow": Fraction(4, 5), "cooling": Fraction(1, 5)}
levels: ChoquetResult = EvaluateChoquet(capacity, grades)
terms: TwoAdditiveChoquetResult = EvaluateTwoAdditiveChoquet(capacity, grades)
first: ChoquetLevel = levels.levels[0]
singleton: ChoquetSingleton = terms.singletons[0]
pair: ChoquetInteraction = terms.interactions[0]

assert levels.value == terms.value == Fraction(11, 25), "Both paths give the exact score"
assert first.addedCriteria == ("flow",) and first.contribution == Fraction(6, 25)
assert singleton.contribution == Fraction(8, 25)
assert pair.minimumGrade == Fraction(1, 5) and pair.contribution == Fraction(3, 50)
```

::: fuzzyroutines.choquet
    options:
      members:
        - ChoquetInteraction
        - ChoquetLevel
        - ChoquetResult
        - ChoquetSingleton
        - EvaluateChoquet
        - EvaluateTwoAdditiveChoquet
        - TwoAdditiveChoquetResult
