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
