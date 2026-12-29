<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Compare raw and fuzzy regression inside validation folds

[Русский](fuzzy-pipeline.ru.md)

The [executable comparison](../../examples/fuzzy_pipeline.py) uses 24
explicit synthetic motor-load readings in `[0, 100]`. The response is
$0.1 + 0.8\,(\mathrm{load}/100)^2$. Both models use ordinary linear
regression with an intercept. One sees the raw load. The other receives
five full membership grades for peaks fitted at the minimum, quartiles
and maximum of its training inputs. Output width and order are fixed before
validation.

Install the matching development wheel with `[sklearn]`. From the checkout,
run the module and save its report. You can also use the example file from a
separate directory with the matching package installed.

```bash
python -m examples.fuzzy_pipeline > fuzzy-pipeline.json
```

The report records all splits from shuffled four-fold cross-validation
with seed `423`, plus training metrics and every held-out prediction. Each
clone is fitted on 18 rows and evaluated on the other six. Every row appears
once in the pooled held-out results.

| Representation | Pooled MAE | Pooled RMSE |
| -------------- | ---------- | ----------- |
| Raw load       | 0.047686   | 0.057515    |
| Fuzzy grades   | 0.007716   | 0.018172    |

For an isolation check, change all six held-out loads to `0` or `100` and
replace their targets with `1 - target`. Refit a fresh clone using the same
training indices. The knots and predictions at the original test inputs
stay identical. Predictions at the perturbed inputs change. The report's
all-row quantiles differ from the fold-local peaks and are included only
as a reference for spotting leakage.

Five membership features let the linear readout approximate the synthetic
curvature with piecewise slopes. Those extra degrees of freedom can also
fit noise. In fold 3 the training maximum is `89` and the fuzzy shoulder
is flat above it. At held-out load `94`, its prediction is about `0.722`,
compared with the target `0.807`. The measured errors describe this fixed
simulation and split. Evaluate the representation on data and splits
appropriate to any intended application.
