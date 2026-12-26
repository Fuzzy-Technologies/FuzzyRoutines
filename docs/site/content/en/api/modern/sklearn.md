<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# scikit-learn transformer

Install `fuzzyroutines[sklearn]` to use `FuzzyTransformer`. It accepts a
finite numeric matrix with one input column and returns a dense column
per linguistic term in declaration order. Use it with a fixed scale or
[fit a quantile partition in a pipeline](../../guides/sklearn.md).

```python
from fuzzyroutines.scale_builders import BuildLinearScale
from fuzzyroutines.sklearn_integration import FuzzyTransformer

scale = BuildLinearScale((("low", 0), ("high", 8)), 0, 10)
transformer = FuzzyTransformer(scale)
assert transformer.transform([[2]]).tolist() == [[0.75, 0.25]]
transformer.set_params(encoding="selection")
assert transformer.fit([[0], [8]]).transform([[2]]).tolist() == [[1.0, 0.0]]
assert transformer.get_feature_names_out(["load"]).tolist() == ["load__low", "load__high"]
```

::: fuzzyroutines.sklearn_integration.FuzzyTransformer
    options:
      members:
        - fit
        - get_feature_names_out
        - set_params
        - transform
      show_bases: false
