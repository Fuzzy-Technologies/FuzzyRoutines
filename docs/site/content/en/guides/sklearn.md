<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Encode a linguistic feature in scikit-learn {#sklearn}

Pass one coordinate per row as a two-dimensional array such as `[[2], [4]]`.
For different scales across several input columns, give each column its own
`FuzzyTransformer` in a `ColumnTransformer`. When selecting a DataFrame
column, pass a list of column names so the input remains two-dimensional.

## Choose an encoding {#choose-encoding}

With a predefined scale, `transform` can run immediately. Calling `fit` also
records the validated input metadata without estimating new terms. A fitted
DataFrame with a string column name uses that name as the feature prefix.
Array inputs use `x0` by default. `get_feature_names_out` returns the input
prefix and each term name joined by `__`.

`encoding="memberships"` returns the full ordered vector. Grades describe how
a value fits each term. Probabilistic interpretation requires a separate
model or calibration. `encoding="selection"` returns a column of indicators
for each term. It uses the selection policy to resolve ties or select all
eligible terms. An abstention produces zeros across the row.

## Fit inside the pipeline {#fit-pipeline}

Set `labels`, `quantiles` and `bounds` to learn a scale in `fit`. Split first
and place the transformer inside the pipeline supplied to cross-validation,
so each clone learns only from that fold's training rows. Inputs are converted
to finite binary64 coordinates. The declared bounds apply to every transform,
even when `outlierPolicy="discard"` was used during fit.

```python
from sklearn.pipeline import Pipeline

from fuzzyroutines.sklearn_integration import FuzzyTransformer

training = [[0], [2], [4], [8]]
heldOut = [[4], [9]]
pipeline = Pipeline([
    ("fuzzy", FuzzyTransformer(labels=("low", "mid", "high"), quantiles=(0.25, 0.5, 0.75), bounds=(0, 10))),
])
pipeline.fit(training)
assert pipeline.transform(heldOut).tolist() == [[0.0, 0.5, 0.5], [0.0, 0.0, 1.0]]
assert pipeline.get_feature_names_out().tolist() == ["x0__low", "x0__mid", "x0__high"]
```

After fitting, `scale_` holds the frozen scale. Use `clone` for a fresh
estimator with the same parameters. `set_params` clears fitted state.
For trusted pipelines, pickle or joblib can preserve the fitted estimator,
including its column names. Load those files only from sources you trust
and use the training environment's dependency versions. The existing v1
configuration codec can store supported scale geometry as a separate,
data-only model.
