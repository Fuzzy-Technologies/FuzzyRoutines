<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Compare linguistic scale designs {#scale-design}

Evaluate three scales on the same closed interval `[0, 1]`. The historical
Universal Fuzzy Scale preserves its original coefficients and last-exact
maximum policy. The linear Ruspini partition from `BuildLinearScale` uses
complementary ramps with peaks at `0`, `0.25`, `0.5`, `0.75`, and `1`. The
point-defined scale uses `PiecewiseLinearMembership` with explicit knots and
zero extension, leaving a gap between `0.125` and `0.25`.

| Score               | Historical | Linear Ruspini     | Point-defined |
| ------------------- | ---------- | ------------------ | ------------- |
| 0                   | Min        | Min                | Low           |
| 0.17136488563972438 | Min        | Low                | No match      |
| 0.375               | Med        | Low, tied with Med | Med           |
| 0.5                 | Med        | Med                | Med           |
| 0.875               | Max        | High               | High          |
| 1                   | Max        | Max                | High          |

Both endpoints are included. Coordinates outside the interval raise a domain
error. The Ruspini grades sum to one by construction. A grade measures how
well a coordinate fits a term. Even in a partition whose grades sum to one,
interpreting them as probabilities requires a separate probabilistic model
or calibration.

For observations with defined physical bounds and units, map to the scale
domain before evaluating memberships. See [affine input mapping](../api/modern/input-mapping.md).

## Explain the weak historical winner {#weak-winner}

At `x = 0.17136488563972438`, the ordered grades are `Min = 0.0018154086996311112`,
`Low = 0.0010349515608476636`, then zero for `Med`, `High`, and `Max`. Confidence
is the maximum. `Low` is the runner-up and the top-two margin is
`0.0007804571387834477`. The historical policy selects `Min` as a match with no
tie. Its effective minimum confidence and tie tolerance are both zero.

The example flags positive coverage below `0.1` and a top-two margin below
`0.01`. These illustrative warnings do not affect classification. Exactly
zero coverage produces no match. Setting `minimumConfidence=0.1` or setting it
equal to the maximum produces a threshold abstention with the original grades
and an empty selection. Check `isMatch` before reading a selected term.

The report ranks every membership by grade, keeping declaration order among
exact equals. A one-term scale has no runner-up or margin. At `0.375`, the
linear scale has an exact tie between `Low` and `Med`, and its first-term
policy selects `Low`. Setting `tieTolerance=0.001` on the historical score
makes both `Min` and `Low` eligible, so the last-term policy selects `Low`
even though `Min` still has the greatest grade. At `0`, historical `Min`
has grade one and a full margin. These cases distinguish low coverage,
small separation, and policy ties.

The evenly spaced 101-point `Diagnose` grid omits the original coordinate.
Evaluate the coordinate itself to preserve its exact evidence. A finite grid
can also miss a narrow weak-coverage region between adjacent samples.

## Reproduce the comparison {#reproduce}

Run the [executable comparison](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/examples/scale_design.py)
from the repository root with the reviewed 2.2 package installed. The command
prints the original score, the ordered grades and the policy decisions as JSON.
Add the `plot` extra to regenerate the three figures in an existing directory.

```bash
python -I examples/scale_design.py
python -I examples/scale_design.py --figures .
```

[![Historical memberships on the normalized interval](../assets/figures/scale-design-historical.svg)](../assets/figures/scale-design-historical.svg)

[![Sampled memberships of the linear Ruspini partition](../assets/figures/scale-design-linear.svg)](../assets/figures/scale-design-linear.svg)

[![Point-defined memberships with a gap between Low and Med](../assets/figures/scale-design-points.svg)](../assets/figures/scale-design-points.svg)

All three figures use `ExportMembershipPlot` with the same window and sample
count. The [v1 project](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/examples/scale_design_project.json)
contains the historical scale, an analytical representation of the linear
partition and the three point-defined terms. The latter use zero extension
outside their knots. At `0.17136488563972438` the point-defined scale has
no match because all three grades are zero. Use the development calculator
with the `config` and `plot` extras to reproduce the three designs.

```bash
fuzzyroutines plot --project examples/scale_design_project.json --plot historical --output historical.svg
fuzzyroutines plot --project examples/scale_design_project.json --plot linear --output linear.svg
fuzzyroutines plot --project examples/scale_design_project.json --plot points --output points.svg
```
