<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Which method fits the question?

**You have a measurement and need a label.** Use a [scale](risk.md) on its
declared domain. At `x = 0.25`, the ramps `1 − x` and `x` give grades
`0.75` and `0.25`. A maximum policy picks the low term. At `0.5` the grades
tie. Inspect `isTie` and `isMatch` before indexing `selectedTerms`. Even a
unique winner can be weak. A threshold can leave the selection empty and
preserve every grade. See the [historical scale](universal-fuzzy-scale.md)
and [coverage audit](scale-audit.md).

In the [weak-winner example](scale-design.md#weak-winner), the historical
scale selects `Min` at `0.17136488563972438`. Its grade is below `0.002`.
With a minimum confidence of `0.1` the same observation yields no match.
At tie tolerance `0.001` with the original zero threshold the last eligible
term is `Low`. Choose the threshold for coverage and the tie tolerance
for separation.

**You need a response.** Use the [same two ramps and unit rule weights](inference.md)
on `[0, 1]`. Keeping the input at `0.25` isolates the effect of the consequences.

- **Mamdani** retains the output shape. Clip the output ramps by the firing
  strengths and take the maximum. Its area is `1/2` and first moment `37/192`,
  so the centroid is `37/96`. Specify a finite window and check convergence
  under [CentroidPolicy](centroid.md). A zero area has no centroid.
  [Compare centroid, bisector and maximum-based methods](centroid.md#defuzzification-choices)
  on asymmetric and tied outputs.
  On the same asymmetric trapezoid, the centroid is `37/88`, the area
  bisector is `13/32` and the mean of maxima is `5/16`. For separated
  equal peaks, the mean can land in a gap. Use the smallest or largest
  maximum if the output must itself have maximal membership.
- **Zero-order Sugeno** gives a direct scalar. With constants `0.2` and `0.8`
  the normalized weighted result is `0.35`.
- **First-order Sugeno** lets each local response vary with the input. The
  affine consequences `x/2` and `0.5 + x/2` give `0.25` after weighting.
  Check every consequence against the declared output domain.

All three models raise `UndefinedResultError` when no rule fires.

## Combining grades

Run the [operator example](api-recipes.md) at `0.4` and `0.7`.
Each pair is dual under `1 − x`. AND has neutral element 1 and OR has
neutral element 0.

| Family      | AND  | OR   | Behavior                     |
| ----------- | ---- | ---- | ---------------------------- |
| `logic`     | 0.4  | 0.7  | Minimum and maximum          |
| `algebraic` | 0.28 | 0.82 | Product and algebraic sum    |
| `boundary`  | 0.1  | 1    | Bounded sums with saturation |
| `drastic`   | 0    | 1    | Jump at the boundary         |

`logic` preserves the limiting grade. `algebraic` changes smoothly.
`boundary` reaches 0 or 1 over a whole region. With `drastic`, two
interior grades always yield 0 for AND and 1 for OR.

## When one score is enough

For four comparable grades in `[0, 1]`, use fixed nonnegative weights
summing to one if strong factors can compensate for weak ones. Weights
express importance and grades express membership. Neither supplies a
calibrated event probability. If a critical condition must set a floor,
take the maximum of the weighted score and that condition.

```python
from math import isclose
from fuzzyroutines import SNormPolicy, TNormPolicy

for factors, expected in (
    ((0.8, 0.6, 0.5, 0.2), (0.60, 0.80, 0.80)),
    ((0.2, 0.8, 0.6, 0.4), (0.46, 0.20, 0.46)),
):
    a, b, c, d = factors
    weighted = 0.40*a + 0.25*b + 0.20*c + 0.15*d
    critical = TNormPolicy("logic").Evaluate(a, SNormPolicy("algebraic").Evaluate(b, c))
    score = SNormPolicy("logic").Evaluate(weighted, critical)
    actual = (weighted, critical, score)
    assert all(isclose(x, y, rel_tol=0, abs_tol=1e-14) for x, y in zip(actual, expected, strict=True))
```

The first case rises from `0.60` to `0.80`. The second stays at `0.46`.
Increasing a single grade cannot decrease the score. The sum has nonnegative
coefficients, and `b + c − b*c` has slopes `1 − c` and `1 − b`. Minimum and
maximum preserve this order. This argument covers the entire cube. A sampled
grid checks only its own points. The membership of a middle term can still fall.

Grouping can matter. With `m(x, y) = (x + y)/2`, `m(m(0, 0), 1) = 0.5`
while `m(0, m(0, 1)) = 0.25`. Preserve the total weight of each group when
combining partial means.

## Ten executable workflows {#ten-workflows}

Open the [workflow map](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/docs/recipes/workflow-scenario-map.md) and run the workflows from a checkout of `v2.2.339` with the matching
PyPI package installed. The tagged recipe pages retain their pre-release
wording. Use `config` for JSON, `yaml` for YAML, `plot` for figures and
`numpy` for batch processing.

```bash
python -m pip install 'fuzzyroutines[config,yaml,plot,numpy]==2.2.339'
```

[Workflows 1–6](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/docs/recipes/portable-workflows.md) start with a measurement and end with a sensor comparison.
[Workflows 7–10](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/docs/recipes/advanced-workflows.md) reuse the observations and project.

1. At 24 °C the grade for `Comfort` is `2/3`.
2. At 65 out of 100 the maximum `0.4` falls below `0.45`. Retain the grades and leave the observation unlabelled.
3. At 100 °C the residual warning grade is `min(1, 1 − 0.5) = 0.5`.
4. The centroid of the Mamdani aggregate gives `37/96` of full capacity.
5. Two weighted Sugeno contributions give `0.37`.
6. At 80 °C and 10 mm/s the minimum gives `0.5` and the product gives `0.375`.
7. Match labels and all grades in row order. Add the `numpy` extra to check the batch path.
8. For `(0.25, 0.75)` the fixed encoding of target `0.4375` selects `Med`. Only training needs PyTorch.
9. [Audit the response](../api/modern/rule-audits.md) before clipping. Findings apply only at sampled points.
10. Reload the project and scenario. For `vent` at `(0.75, 0.25)` the limit reduces the request from `0.625` to `0.5`.

In the multifactor example identify the branch that sets the maximum.
With a missing input, the observed weight `0.75` measures completeness.
Neither completeness nor a membership grade specifies an event probability.
The range `[0.50, 0.80]` spans possible scores under the stated input bounds.
A prediction interval with a coverage target needs separate calibration.
