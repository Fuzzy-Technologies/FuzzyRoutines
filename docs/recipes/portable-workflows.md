<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Six portable workflows

[Русский](portable-workflows.ru.md) · [Workflow map](workflow-scenario-map.md)

Use the matching 2.2 checkout and an installed package with the `config`,
`yaml` and `plot` extras. Run from the repository root. You can also copy
[workflows.yaml](../../examples/workflows.yaml) or
[workflows.json](../../examples/workflows.json) on its own and adjust the path.
The same commands work with either file. Use fresh output names for plots.

```sh
fuzzyroutines fuzzify --project examples/workflows.yaml --model measure --scale room --x 24
fuzzyroutines fuzzify --project examples/workflows.yaml --model measure --scale severity --x 65
fuzzyroutines fuzzify --project examples/workflows.yaml --model measure --scale alarm --x 100
fuzzyroutines infer --project examples/workflows.yaml --evaluation fan
fuzzyroutines infer --project examples/workflows.yaml --evaluation score
fuzzyroutines fuzzify --project examples/workflows.yaml --model measure --scale alarm --x 80
fuzzyroutines membership --project examples/workflows.yaml --model measure --scale sensor --term vibration --x 10
fuzzyroutines infer --project examples/workflows.yaml --evaluation vent
fuzzyroutines plot --project examples/workflows.yaml --model measure --scale room --output room.svg
fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation fan --output fan.svg
fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation score --output score.svg
fuzzyroutines plot --project examples/workflows.yaml --model vent --response --axis heat=0:1:9 --axis humidity=0:1:9 --output vent.svg
```

1. At 24 °C the room grades are 2/3 and 1/8. Comfort wins. At 0 °C neither term fires.
2. At 65/100 the severity grades are 0, 0.4 and 9/32. The best falls below 0.45, so the policy abstains. At 50 the middle grade is one.
3. At 100 °C warning and critical give 1 and 0.5. The residual warning grade is `min(1, 1 − 0.5) = 0.5`.
4. The two clipped fan ramps give a maximum of 0.75 up to 0.25, then `1 − x` up to 0.75, then 0.25. Its area is 1/2 and first moment 37/192. Expect 37/96 within 1e-10.
5. The two normalized Sugeno weights 0.6 and 0.4 give `0.6 × 0.2 + 0.4 × 0.625 = 0.37`.
6. At 80 °C and 10 mm/s the grades are 0.5 and 0.75. Minimum gives 0.5 and product gives 0.375.

The CLI reports the individual grades in 3 and 6. Run
`python -I examples/workflows.py` to combine them, inspect the two stages
and apply external constraints. Keep [factor_bounds.py](../../research/factor_bounds.py)
beside the examples directory in its original `research` directory.
All other numeric checks allow absolute error 1e-12.

## Combining independent factors

The [companion](../../examples/workflows.py) uses the [#470 study](../adr/0035-multifactor-scoring.md).
For four normalized grades, use `W = 0.4a + 0.25b + 0.2c + 0.15d`,
`T = min(a, b + c − bc)` and `S = max(W,T)`. The report retains individual
contributions, the interaction and winning branch. Apply the historical
Universal Fuzzy Scale with its last exact maximum policy to unrounded S.
Inspect all five grades alongside the label.

- At (0.8, 0.6, 0.5, 0.2), W = 0.60 and T = S = 0.80 (High). Reducing b to 0.5 lowers S to 0.75.
- At (0.2, 0.8, 0.6, 0.4), W = S = 0.46 (Med) and T = 0.20. Equal weights raise W and S to 0.50.
- Four grades of 0.5 yield a tie. Four zeros give a valid score of zero.
- With b missing from the first row, observed weight is 0.75. Each component is nondecreasing because weights are nonnegative, the interaction has slope `1 − c` in b and min/max preserve order. At b = 0 and 1 respectively, W spans [0.45, 0.70], T and S both span [0.50, 0.80]. These are attainable score bounds. Intermediate membership peaks can exceed both endpoint grades. The explicit abstention path emits no score.

See [weak coverage #404](../site/content/en/guides/scale-design.md#weak-winner)
and [method selection #468](../site/content/en/guides/which-method.md).

## Bounding a fan request

For `vent`, heat and humidity are unit fractions. With complementary
ramps, product conjunction and equal rule weights, the four firing strengths
sum to one. The ordered constants (0, 1/4, 3/4, 1) give a raw duty fraction
`(3 × heat + humidity) / 4`. At (0.75, 0.25) the strengths are
(3, 1, 9, 3)/16. Contributions (0, 1, 27, 12)/64 sum to 0.625.
A capacity of 1 or 0.625 leaves that request unchanged, 0.5 caps it at
0.5 and zero forces zero. Keep the trace and clamp only the final command
to the independently supplied minimum and capacity.

A minimum above capacity, missing heat or a model with all weights disabled
returns no command with reason `infeasible`, `missing` or `no-activation`,
respectively. Invalid fractions raise an error. Observed (0, 0) requests zero.
No prior command is reused.

In `stages`, the first model combines (0.9, 0.4, 0.9, 0.25) with weights
(3, 1, 4, 2). Its score 0.9 becomes the heat demand for the second model.
Humidity 0.4 gives duty 0.775 within [0.35, 0.8]. This explicit dependency
differs from [independent outputs](../site/content/en/api/modern/composition.md).
The tests check both raw directions on a 9 × 9 grid and five capacities.
See [#409](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/409)
for sampled diagnostics. Saturation can hide changes in the raw response.
