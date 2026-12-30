<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Fit and freeze a linguistic scale {#scale-fitting}

Choose the labels, quantiles and allowed input range for your measurement.
Split observations first. For time-ordered data, use an earlier period for
training and a later one for evaluation. Pass only the training values to
[`FitQuantileScale`](../api/modern/scale-fitting.md). Keep the same frozen
scale when checking held-out readings or applying it to future values.

## Check the support {#check-support}

The retained readings are sorted without removing duplicates. For $n$
readings, the position of quantile $q$ is $(n-1)q$ in zero-based order.
When this position is between two readings, their values are interpolated
linearly and the peak is rounded to binary64. The extreme quantiles `0`
and `1` select the smallest and largest retained values.

The default minimum is two retained readings. The number of distinct
readings must also reach the number of labels. When the quantiles give
coincident peaks, choose different quantiles or use fewer labels. A
constant sample can support a one-term scale with grade one across the
universe if it meets the minimum count.

By default, an out-of-range training value raises an error. Specify
`outlierPolicy="discard"` when measurements outside the declared range
should be omitted from the fit. This setting does not discard values inside
the range and does not change how held-out values are evaluated. Every
coordinate outside the closed scale universe still raises a domain error.

## Evaluate and save {#evaluate-and-save}

The scale below is fitted on four values and evaluated on two later
readings. Its peaks are `1.5`, `3`, and `5`. The first held-out reading
has equal grades for the middle and upper terms. The second lies above
all training values but inside the declared universe, where the upper
term has grade one. A membership grade measures compatibility with a
term. To interpret it as a probability, you need a separate model or
calibration.

The optional `config` extra enables export and reload. Supply explicit v1
IDs for the universe, scale, and terms. Term names must meet the v1 length
and Unicode rules.

```python
from fuzzyroutines.configuration import AssembleModel, DumpModel, LoadModel, ScaleDefinition
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.scale_fitting import FitQuantileScale

labels = ("low", "mid", "high")
training = (0, 2, 4, 8)
heldOut = (4, 9)
scale = FitQuantileScale(training, labels, (0.25, 0.5, 0.75), lower=0, upper=10)

memberships = {}
for label, term in zip(labels, scale.terms, strict=True):
    membership = term.fuzzySet.membershipFunction
    assert isinstance(membership, PiecewiseLinearMembership)
    memberships[label] = membership

model = AssembleModel(
    {"loadRange": scale.terms[0].fuzzySet.universe},
    memberships,
    {"load": ScaleDefinition(scale, "loadRange", labels, labels)},
)
encoded = DumpModel(model)
restored = LoadModel(encoded).scales["load"].scale

for reading, expected in zip(heldOut, ((0, 0.5, 0.5), (0, 0, 1)), strict=True):
    assert tuple(item.grade for item in scale.Fuzzify(reading).memberships) == expected
    assert tuple(item.grade for item in restored.Fuzzify(reading).memberships) == expected
```

Save `encoded` as UTF-8 JSON bytes to reuse the model elsewhere. Keep the
training split and the fitting settings separately if you need to repeat
the fit later.

## Compare frozen motor-load scales {#motor-load-shift}

The [motor-load recipe](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/docs/recipes/scale-fitting-comparison.md)
compares three scales on the same synthetic load readings. The declared
scale domain is `[0, 100]` percent of rated motor load. The 12 training readings
are `12, 16, 18, 19, 20, 22, 24, 26, 28, 31, 35, 44`. Their quartiles
$Q_1=18.75$, $Q_2=23$ and $Q_3=28.75$ set the fitted scale's peaks.
The expert scale reaches full grades at 0–25, 50–70 and 90–100. The
uniform scale peaks at 0, 50 and 100. Keep all three definitions frozen
for both sets of readings.

[![Three aligned membership plots from 0 to 100 percent rated load. The fitted peaks are at 18.75, 23 and 28.75, the expert scale uses wider plateaus, and the uniform scale peaks at 0, 50 and 100.](../assets/figures/scale-fitting-memberships-en.svg)](../assets/figures/scale-fitting-memberships-en.svg)

Add **30 percentage points** to each held-out reading without changing its ID.
The two panels share a load axis. The dashed line marks the scale boundary
at 100%. The last shifted observation, H08 at 104%, gets an `outside`
result and no membership grades.

[![The eight held-out loads appear in the left panel and the same eight loads shifted by 30 points appear on the right. H08 moves from 74 to 104, past the 100-percent boundary. The fitted scale classifies all seven in-range shifted readings as high.](../assets/figures/scale-fitting-shift-en.svg)](../assets/figures/scale-fitting-shift-en.svg)

| Reading | Held-out (%) | Shifted (%)  |
|---------|-------------:|-------------:|
| H01     | 17           | 47           |
| H02     | 21           | 51           |
| H03     | 25           | 55           |
| H04     | 30           | 60           |
| H05     | 39           | 69           |
| H06     | 43           | 73           |
| H07     | 47           | 77           |
| H08     | 74           | 104, outside |

Select the first term on an exact tie. Abstain when the maximum grade is
at most `0.45`. Counts below are `low / normal / high / abstained / outside`.
The minimum maximum grade uses in-range rows only.

| Scale   | Held-out counts   | Shifted counts    | Minimum maximum grade, before → after |
|---------|-------------------|-------------------|---------------------------------------|
| Fitted  | 1 / 2 / 5 / 0 / 0 | 0 / 0 / 7 / 0 / 1 | 0.529 → 1.000                         |
| Expert  | 4 / 3 / 0 / 1 / 0 | 0 / 6 / 0 / 1 / 1 | 0.300 → 0.417                         |
| Uniform | 3 / 5 / 0 / 0 / 0 | 0 / 6 / 1 / 0 / 1 | 0.500 → 0.540                         |

For a local check, add two more percentage points to each in-range reading
and count changes when both values stay in range. Before the shift, the
fitted, expert and uniform counts are 1, 0 and 2 out of 8. After the shift,
they are all 0 out of 7. The fitted `high` term saturates at 28.75, so it
returns grade 1 for every shifted in-range reading. This stability can hide
changes in physical load. These synthetic readings have no reference labels,
so the result describes the scales' behavior and gives no accuracy estimate.

From the repository root with the `config` and `plot` extras installed,
run the generator in either locale and replay the fitted plot from the
saved project. Use new output directories.

```bash
python -m examples.scale_fitting_comparison --locale en --artifacts 'load comparison en'
python -m examples.scale_fitting_comparison --locale ru --artifacts 'load comparison ru'
python -m fuzzyroutines plot --project 'load comparison en/load-scales.json' --plot fitted --output 'load comparison en/fitted.svg'
python -m fuzzyroutines plot --project 'load comparison ru/load-scales.json' --plot fitted --output 'load comparison ru/fitted.svg'
```

Both runs write the same numerical `comparison.json`. Each also writes
`load-scales.json`, `memberships.svg` and `distribution-shift.svg`. Replay
uses the saved memberships and selection policy, with presentation labels
in the chosen language.
