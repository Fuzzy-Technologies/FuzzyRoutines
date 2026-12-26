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
