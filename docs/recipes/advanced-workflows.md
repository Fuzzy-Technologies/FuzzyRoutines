<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Batch labels, fixed encoding, and portable replay

[Русский](advanced-workflows.ru.md) · [Workflow map](workflow-scenario-map.md)

Run the [same executable example](../../examples/advanced_workflows.py) from
this checkout using the corresponding installed package with the `config`
extra. All observations are synthetic. The default uses scalar fuzzification.
Add `--numpy` with the `numpy` extra to check the same ordered rows against
public `FuzzifyBatch`. For the default calculation, the `config` extra is enough.

```bash
python -m examples.advanced_workflows
python -m examples.advanced_workflows --numpy
python -m examples.advanced_workflows --export 'fan replay'
python -m examples.advanced_workflows --replay 'fan replay'
```

| Workflow | Example report          | What to check                                                       |
| -------- | ----------------------- | ------------------------------------------------------------------- |
| 7        | `batchLabels`           | Row IDs, ordered grades, ties, selected terms and no-match result   |
| 8        | `fixedEncoding`         | Five fixed grades per input, target grades, label and centroid      |
| 9        | `sensitivity`           | Fixed inputs, score changes, winning branch and raw fan rule firing |
| 10       | `replay` and SVG export | The same inputs, operators, raw request, limit and explanation      |

The [automated check](../../tests/test_advanced_workflows.py) exercises the
scalar and optional NumPy reports, the sensitivity arithmetic and the fresh
process replay. The project and factor vectors come from the
[first six workflows](portable-workflows.md).

## Batch labels and figures

Compute `first`, `second` and `perturbed` with the same scalar factor
composition. Their scores are `0.80`, `0.46` and `0.75`. Batch only the
fuzzification step supported by the installed API. On the historical scale,
the labels are `High`, `Med` and `High`. Reuse the
[scale design](../site/content/en/guides/scale-design.md) probes to verify
an exact `Low`/`Med` tie at `0.375` and a zero-coverage gap on the point
scale. The linear probe uses explicit piecewise-linear knots at the same
peaks because the generic linear builder's callable is scalar-only.
Compare every grade to absolute tolerance `1e-12` and all decisions exactly.

With the `plot` extra installed, render the workflow 7 rows to a new directory.
Each SVG marks the observation on the curves and shows the ordered grade bars.

```bash
python -m examples.advanced_workflows --label-figures 'label figures' > label-report.json
```

Compare each SVG to the row with the same ID under `batchLabels.scales`.
`first.svg`, `second.svg` and `perturbed.svg` show the historical scale and
select `High`, `Med` and `High`. `linear-tie.svg` shows grades
`[0, 0.5, 0.5, 0, 0]` in the order `Min`, `Low`, `Med`, `High`, `Max`.
Both `Low` and `Med` tie and the `first` policy selects `Low`.
`coverage-gap.svg` shows three zero grades and `No match` on the point-defined
scale. The SVG grade labels use six significant digits. The JSON retains the
scalar values used for comparison.

### Define a custom seven-level scale

Place seven evenly spaced triangular levels on a closed interval from 0 to 12.
At 7, `Nominal` and `Raised` each have grade 0.5. The first-term policy selects
`Nominal`.

```python
from fuzzyroutines import FuzzificationPolicy
from fuzzyroutines.scale_builders import BuildTrapezoidalScale

labels = ("Minimum", "Very low", "Low", "Nominal", "Raised", "High", "Maximum")
scale = BuildTrapezoidalScale(labels, 0, 12, plateauFraction=0)
result = scale.Fuzzify(7, FuzzificationPolicy(tiePolicy="first"))
assert tuple(item.term.name for item in result.memberships) == labels
assert tuple(item.grade for item in result.memberships) == (0, 0, 0, 0.5, 0.5, 0, 0)
assert tuple(term.name for term in result.tiedTerms) == ("Nominal", "Raised")
assert tuple(term.name for term in result.selectedTerms) == ("Nominal",)
```

## Fixed fuzzy encoding for a neural network

The [fixed neural recipe](../../examples/neural/run.py) encodes two scalar
features into ten ordered grades using the historical scale and encodes the
output as a fixed term centroid or target vector. The example uses severity
`0.25` and exposure `0.75`, with target score `0.4375`, term `Med` and centroid
approximately `0.50`. Training changes the network weights. Learning
membership functions is a separate model design. The CPU training example
uses optional Torch, data seed `1729`, split seed `1730` and network seed
`1731`. It trains on the training split, selects a checkpoint on validation,
and evaluates held-out observations after selection. Membership grades are
compatibilities with terms. A calibrated probability needs separate evidence.

```bash
python -m examples.neural.run --seed 1729 --samples 600 --epochs 400 --output neural-report.json
```

## One-factor sensitivity and portable figures

The factor sweep fixes `a=0.8`, `c=0.5` and `d=0.2`. At the baseline `b=0.6`,
the weighted score is `0.60`, the critical condition wins and the score is
`0.80`. At `b=0.5`, the score is `0.75` and the critical condition still wins.
The report gives each contribution, the winning component and the change from
baseline. A separate [sampled rule audit #409](../site/content/en/api/modern/rule-audits.md)
checks the raw fan request at five heat coordinates with humidity fixed at
`0.25`. Comparing the raw output keeps an active capacity limit from masking
changes. Both sweeps describe their sampled points only.

Export writes the v1 project and a separate `scenario.json` with the project
SHA-256, versions, input identity, and application-side minimum and capacity.
The fresh process reloads the project and reports the observed package version.
For `heat=0.75` and `humidity=0.25`, exact firing strengths are
`(3, 1, 9, 3)/16`. Their normalized contributions `(0, 1, 27, 12)/64` give a
raw request of `0.625`. The independent capacity of `0.5` yields the command
`0.5`, in the same full-scale units. The v1 schema stores the model and saved
observations. The sidecar stores the application constraints.

Use the [diagnostic CLI #410](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/410)
with the saved project. The optional `plot` extra renders SVG headlessly.
Explicit output paths keep figure generation under caller control.

```bash
fuzzyroutines diagnose --project 'fan replay/project.json' --model vent \
  --axis heat=0:1:5 --input humidity=0.25 --direction heat=nondecreasing
fuzzyroutines plot --project 'fan replay/project.json' --rules --evaluation vent \
  --output 'fan replay/rules.svg'
fuzzyroutines plot --project 'fan replay/project.json' --model vent \
  --response --axis heat=0:1:5 --input humidity=0.25 --output 'fan replay/response.svg'
```
