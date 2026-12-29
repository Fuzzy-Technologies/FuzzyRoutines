<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Quantile scale fitting

`FitQuantileScale` places ordered labels at training-sample quantiles within
an explicit closed universe. The returned `LinguisticScale` has inspectable
piecewise-linear terms. Adjacent terms share the transition between their
peaks and the outer terms extend to the universe bounds.

```python
from fuzzyroutines.scale_fitting import FitQuantileScale

scale = FitQuantileScale((0, 2, 4, 8), ("low", "mid", "high"), (0.25, 0.5, 0.75), 0, 10)
assert tuple(item.grade for item in scale.Fuzzify(4).memberships) == (0, 0.5, 0.5)
```

See the [train-only fitting guide](../../guides/scale-fitting.md) for
sample validation, held-out evaluation and v1 model export.

::: fuzzyroutines.scale_fitting
    options:
      members:
        - FitQuantileScale
