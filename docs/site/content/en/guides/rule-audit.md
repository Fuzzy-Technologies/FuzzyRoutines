<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Sampled rule audits

Use [AuditRules](../api/modern/rule-audits.md) with a scalar Mamdani or Sugeno
model. Inspect the sample outcomes alongside the coverage summary. A rule with
zero firings across many evaluated samples may deserve a closer look. Firing
strengths are weighted membership grades. They have no probabilistic or
calibrated uncertainty interpretation.

Use the [sampled rule conflict recipe](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/docs/recipes/rule-conflict.md)
to compare structural findings with scalar rule traces on a three-point grid.

- **Grid.** Supply exact coordinate tuples for the sampled inputs. The report
  retains the declared tuples and any `fixedInputs`. The Cartesian product
  follows model input order, with the final axis varying fastest. Sample IDs
  are zero-based. The product is checked against `maxEvaluations` before any
  evaluation. The maximum supported limit is 10,000 observations.
- **Dataset.** Supply ordered `(sourceId, inputs)` rows. IDs are unique strings
  or integers. A row provides every input absent from `fixedInputs`. Exact
  bindings and finite real coordinates are required for all rows. Repeating
  positions preserves all source rows, including different IDs at the same
  coordinate.
- **Output.** Sugeno uses its normalized weighted average. Mamdani requires an
  explicit `IntegrationDomain`. The default selector is centroid with a
  recorded `CentroidPolicy`. Where the aggregate supports it, choose `bisector`,
  `som`, `mom` or `lom` instead. `maxEvaluations` limits model observations.
  The centroid policy controls numerical quadrature separately.

The report distinguishes `no-firing` from undefined output, invalid model
coordinates or values, and numerical failures. A zero-area aggregated
Mamdani output can be undefined even with positive rule firing. When strengths
were established before the scalar failure, the report still counts them. A
missing scalar output has no value and blocks comparisons on both sides. A
finite coordinate outside a model's input universe remains an `invalid`
observation. A malformed dataset row, such as a missing coordinate or
`NaN`, has no place in a sorted slice and causes the declaration to fail
before sampling. Unexpected callback exceptions propagate to the caller.

## Directions and sensitivity

Set `directions` to `nondecreasing`, `nonincreasing` or `unchecked` per input.
An omitted direction is `unchecked`. For each input, the audit groups rows
with exactly equal values for every other input and sorts each slice by that
input's coordinate. It compares unique neighboring coordinates only when
both have scalar outputs. A repeated position is an ambiguous endpoint and
blocks both comparisons. Rows with no eligible pair and slices with no
eligible pair are counted. A checked direction with no eligible pairs reports
`insufficient`.

`maxAbsoluteStep` summarizes the largest observed adjacent output change in
output units, including on unchecked axes. The absolute step depends on the
sample spacing. The largest wrong-way step is reported before tolerance. A
violation requires a wrong-way step strictly above the greater of the absolute
tolerance and the relative tolerance times the larger endpoint's output
magnitude. The default tolerances are zero. Arithmetic for comparison uses
exact ratios of recorded scalar outputs. When violations exist, the report
keeps the largest violating pair. Ties go to the first slice in sorted order,
then the first lower coordinate. The witness records model operators, both
coordinates and outputs, fixed inputs and source IDs.

## Reference model

On the unit square, both inputs have low and high grades $1-t$ and $t$. All
four rules have unit weight. The zero-order Sugeno consequences in low/high
order for rows $x$ and columns $y$ are

$$
\begin{bmatrix}1 & 1/8\\ 7/8 & 0\end{bmatrix}.
$$

Sample both axes at $i/8$ for $i=0,\ldots,8$ and check both directions for
nonincrease. With minimum conjunction there are six violations among 72
adjacent $x$ pairs and the largest increase is $13/320$. At $y=3/4$, the
weighted-average output increases from $11/32$ to $29/80$ when $x$ moves from
0 to $1/8$. With product conjunction, the same step ends at $21/64$ and the
grid has zero violations along $x$. Neither run shows any violations along
$y$. A clean grid establishes only what happened on that grid. It cannot
prove a global property or establish which operator a model should use.

## Reproduce the grid

This example uses the core package. Each pair in `steps` contains both
sample IDs, exact coordinates, firing vectors and recorded outputs.
With zero tolerance an increase counts only between two adjacent available
outputs. To save the report, see [Export JSON](#audit-export).

```python
from fractions import Fraction
from itertools import product

from fuzzyroutines import (
    ContinuousUniverse, LinguisticTerm, NegationPolicy, ScalarFuzzySet,
    SNormPolicy, TNormPolicy,
)
from fuzzyroutines.inference import (
    AllOf, ConstantConsequent, FuzzyVariable, InferencePolicy,
    SugenoModel, SugenoRule, TermCondition,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.rule_audits import AuditRules

unit = ContinuousUniverse(0, 1, True, True)
terms = tuple(
    LinguisticTerm(name, ScalarFuzzySet(unit, PiecewiseLinearMembership(((0, a), (1, b)))))
    for name, a, b in (("L", 1, 0), ("H", 0, 1))
)
inputs = tuple(FuzzyVariable(name, terms) for name in ("x", "y"))
rules = tuple(
    SugenoRule(x + y, AllOf((TermCondition("x", x), TermCondition("y", y))), ConstantConsequent(value))
    for (x, y), value in zip(product("LH", repeat=2), (1, 1/8, 7/8, 0), strict=True)
)
axis = tuple(Fraction(i, 8) for i in range(9))


def Sweep(family):
    """Check both directions at adjacent sites of the same grid."""

    policy = InferencePolicy(TNormPolicy(family), SNormPolicy("logic"), NegationPolicy("standard"))

    return AuditRules(
        SugenoModel(inputs, rules, policy, unit), grid={"x": axis, "y": axis},
        directions={"x": "nonincreasing", "y": "nonincreasing"},
    )


minimum = Sweep("logic")
algebraic = Sweep("algebraic")
for report, count in ((minimum, 6), (algebraic, 0)):
    xAxis, yAxis = report.inputSensitivity
    assert xAxis.eligiblePairCount == yAxis.eligiblePairCount == 72
    assert (xAxis.violatingPairCount, yAxis.violatingPairCount) == (count, 0)
    assert all(rule.firedSampleCount == 64 for rule in report.ruleCoverage)

witness = minimum.inputSensitivity[0].witness
assert witness is not None and abs(witness.wrongWayStep - Fraction(13, 320)) < 3e-16
left = minimum.samples[witness.leftSampleId]
right = minimum.samples[witness.rightSampleId]
assert (left.sampleId, right.sampleId) in ((64, 73), (7, 16))
assert minimum.samples[6].firingStrengths == (1/4, 3/4, 0, 0)
assert abs(minimum.samples[15].output - 29/80) < 3e-16
assert algebraic.samples[15].output == 21/64

steps = []
for j in range(9):
    for i in range(8):
        start = 9*i + j
        a, b = minimum.samples[start], minimum.samples[start + 9]

        if a.output is not None and b.output is not None and b.output > a.output:
            steps.append((a, b))

assert len(steps) == minimum.inputSensitivity[0].violatingPairCount
```

## Read the maps

Column $i=8x$ and row $j=8y$ identify sample $9i+j$. The origin is at the
bottom left. Both inputs and the output $z$ are dimensionless. Open a map
to enlarge it. Darker blue indicates higher values.

[![Minimum firing in eighths. LL peaks at the lower left, LH at the upper left, HL at the lower right and HH at the upper right.](../assets/figures/rule-audit-firing.svg)](../assets/figures/rule-audit-firing.svg)

The maps show $8w$ for each rule. Under either conjunction every rule fires
at 64 of the 81 sites. For example, LL has positive strength wherever both
coordinates are below one. Equal coverage can hide different responses.

[![Scalar outputs. Both models run from one at the lower left to zero at the upper right. The minimum model rises locally along x.](../assets/figures/rule-audit-output.svg)](../assets/figures/rule-audit-output.svg)

The output maps round to two decimals for display. Compare the original
numbers. At $(1,1)$ the HH rule fires alone and returns a genuine zero.

[![Six increases along x for minimum, none for product. The strip below separates zero from three unavailable outcomes.](../assets/figures/rule-audit-steps.svg)](../assets/figures/rule-audit-steps.svg)

Each step cell starts at $(i,j)$ in grid indices and ends one column to the
right. Numbers give $320\Delta z$ for increases, dots indicate no increase
and a cross marks an unavailable pair. The table gives both firing vectors
in eighths, ordered LL, LH, HL, HH, and the exact outputs for all six rises.

| j   | i     | ID      | 8w                | z             | Δz     |
| --: | ----- | ------- | ----------------- | ------------- | -----: |
| 1   | 7 → 8 | 64 → 73 | 1,1,7,1 → 0,0,7,1 | 29/40 → 49/64 | 13/320 |
| 2   | 6 → 7 | 56 → 65 | 2,2,6,2 → 1,1,6,2 | 5/8 → 51/80   | 1/80   |
| 2   | 7 → 8 | 65 → 74 | 1,1,6,2 → 0,0,6,2 | 51/80 → 21/32 | 3/160  |
| 6   | 0 → 1 | 6 → 15  | 2,6,0,0 → 2,6,1,1 | 11/32 → 29/80 | 3/160  |
| 6   | 1 → 2 | 15 → 24 | 2,6,1,1 → 2,6,2,2 | 29/80 → 3/8   | 1/80   |
| 7   | 0 → 1 | 7 → 16  | 1,7,0,0 → 1,7,1,1 | 15/64 → 11/40 | 13/320 |

The two largest steps tie analytically. Binary rounding of the outputs can
separate them, so use the report's `witness` for the recorded maximum.
Coarser sampling can miss a rise. At $y=3/4$, sampling only $x=0$ and $x=1$
would show a fall from $11/32$ to $7/32$.

### Gaps

The strip below the step maps is a separate one-rule Sugeno example with
output $z=x$ and rule weight $1/2$. Its input grade is one except at
$x=1/8$ (zero) and $x=3/8$ (the smallest positive binary64 value). At the
latter site the positive weighted grade rounds to zero. The audit reports
a numerical failure. The last coordinate lies outside the unit interval.

| 8x  | 0   | 1           | 2   | 3           | 4   | 5   | 9         |
| --- | --- | ----------- | --- | ----------- | --- | --- | --------- |
| z   | 0   | `no-firing` | 1/4 | `numerical` | 1/2 | 5/8 | `invalid` |

Only $4/8$ to $5/8$ is eligible. A missing output breaks adjacency.
See the [figure generator](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/tools/generate_rule_audit_figures.py)
for this audit and all three SVGs.

## Export JSON {#audit-export}

With the `config` extra, run the following against the
[example project](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/examples/rule_audit_project.json)
from a matching checkout. Replace `minimum` with `product` to change the
conjunction. Read `result.sampled` in the exported JSON.

```bash
fuzzyroutines diagnose --project examples/rule_audit_project.json --model minimum \
  --axis x=0:1:9 --axis y=0:1:9 --direction x=nonincreasing --direction y=nonincreasing > audit.json
```

See [sampled audits #409](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/409), the
[project report and export recipe](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/docs/recipes/advanced-workflows.md#one-factor-sensitivity-and-portable-figures)
and [similar output comparisons #555](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/555).
