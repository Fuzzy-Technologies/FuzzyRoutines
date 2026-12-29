<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Compare frozen scales on motor-load readings

[Русский](scale-fitting-comparison.ru.md)

The [executable comparison](../../examples/scale_fitting_comparison.py) uses
12 training readings and eight separate held-out readings, all synthetic.
Loads are percentages of rated motor load on the declared range `[0, 100]`.
The script assigns explicit row IDs and reports every reading. The shifted
cohort adds 30 percentage points to each held-out reading with the same ID.
All three scales stay frozen during evaluation.

| Scale   | Meaning of its peaks or plateaus                                   |
| ------- | ------------------------------------------------------------------ |
| Fitted  | Training quartiles at 18.75, 23 and 28.75 (ADR-0038, #420)         |
| Expert  | Illustrative operating bands for full grade at 0–25, 50–70, 90–100 |
| Uniform | Equally spaced peaks at 0, 50 and 100                              |

Report coverage as the maximum grade per in-range reading. Select the first
term on an exact tie and abstain if the maximum is at most 0.45. Report
out-of-range readings separately. For local stability, add two percentage
points to a reading and count outcome changes among pairs that stay in range.
The lowest recorded maximum grades below are rounded to three decimal places.

| Scale   | Held-out lowest max grade | Held-out abstentions | Held-out changes | Shifted lowest max grade | Shifted high labels | Shifted abstentions |
| ------- | ------------------------- | -------------------- | ---------------- | ------------------------ | ------------------- | ------------------- |
| Fitted  | 0.529                     | 0                    | 1 of 8           | 1.000                    | 7                   | 0                   |
| Expert  | 0.300                     | 1                    | 0 of 8           | 0.417                    | 0                   | 1                   |
| Uniform | 0.500                     | 0                    | 2 of 8           | 0.540                    | 1                   | 0                   |

In the shifted cohort, one reading exceeds the universe and each scale
has zero changes among the seven in-range perturbation pairs. The fitted
scale gives every remaining shifted reading full grade in `high` because
the upper shoulder begins at 28.75. Its apparent local stability comes
from this saturation. The expert and uniform definitions put different
physical loads in `high`. The recipe has no reference classes, so these
results measure the behavior of the partitions. Membership grades do not
supply calibrated probabilities or demonstrate classification accuracy.

Run from the checkout containing the [quantile fitter](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/420).
With the optional `config` and `plot` extras installed, the second command
writes `comparison.json` with the exact settings, readings and outcomes,
`load-scales.json` with the frozen v1 project, and the two SVGs. Read
`memberships.svg` for the different band boundaries and `distribution-shift.svg`
for the paired inputs and outcome counts, including the reading at 104.
The calculator command re-renders an individual scale from the saved project.

```bash
python -m examples.scale_fitting_comparison
python -m examples.scale_fitting_comparison --artifacts 'load comparison'
fuzzyroutines plot --project 'load comparison/load-scales.json' --plot fitted --output 'load comparison/fitted.svg'
```
