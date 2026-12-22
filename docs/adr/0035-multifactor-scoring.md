<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0035 Multifactor scoring with missing grades

- Proposed research decision for [#470](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/470)
- Keep composition in a recipe for [#417](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/417).
- Reproduce with `python -m research.factor_bounds` and
  `python -m pytest -q tests/test_factor_bounds.py`.

## Decision

The public scalar operators in ADR-0004 cover both interactions. A recipe
can preserve factor order, weights, contributions and both branch values.
Keep the 2.x API and ADR-0021 project format unchanged. A new abstraction
would need typed immutable traces, an explicit policy for missing values,
and agreement on which interactions admit interval evaluation. The two
examples share arithmetic but do not establish a general policy.

- A normalized mean allows compensation. Sugeno weights are attached to
  fired rules (ADR-0017). Substituting them for factor weights changes the
  calculation. Existing inference traces already explain rule firing.
- LinguisticCodec represents terms and grades (ADR-0016). For #404, sort
  existing grades for the runner-up and margin, preserving declaration
  order. Keep ties, thresholds and abstention under ADR-0013. The sample
  diagnostics in ADR-0014 cannot guarantee detection of a weak point.
- A cooling controller feeds its first-stage demand (0.9) into a second
  minimum fan-speed decision (0.35). Both are fractions of capacity. The
  resulting speed fraction is 0.9. This dependency differs from evaluating
  independent named outputs in #426. Neither case requires a new engine.

## Evidence

For independent grades in [0, 1], define W as the mean with nonnegative
weights (40, 25, 20, 15), T = min(a, b + c − bc) and S = max(W, T).
Reject invalid grades or weights and zero total weight. Use exact weight
ratios until conversion of each reported scalar. Rounding normalized
weights individually before summing can exceed one at (1, 1, 2, 14).

At (0.8, 0.6, 0.5, 0.2), W = 0.60 and T = 0.80. Decreasing b by 0.1
changes S by −0.05. Increasing b instead leaves S at 0.80 locally.
This directional comparison complements the sampled sensitivity planned
in #409. A winning branch alone establishes neither derivative nor cause.
The second case gives W = 0.46 and T = 0.20. Equal branch values retain a tie.

When b is unknown, observed weight is 0.75. Reject or abstain unless a
policy is explicit. The observed mean 0.60 is useful only when the remaining
factors represent the missing one. It cannot supply the interaction.
With no positive observed weight this mean is undefined. A known zero is
an observation. Even a zero-weight factor can affect T.

The partial derivatives of b + c − bc are 1 − c and 1 − b. Thus W, T and
S are nondecreasing in every grade. For a free b the attainable ranges are
[0.45, 0.70], [0.50, 0.80] and [0.50, 0.80] respectively. With all grades
unknown, S spans [0, 1]. Joint constraints may exclude a corner. The
response 4x(1 − x) peaks at 0.5 despite zero endpoint values. Recheck the
hypotheses for each model. Score bounds do not bound individual membership
grades, prescribe a label or describe a statistical prediction interval.

## Вывод для авторов моделей

Сохраняйте исходные факторы и вклад каждого из них. При неизвестном
втором факторе доступно 75 % веса. Итоговая оценка лежит от 0,50 до 0,80,
если пропущенный фактор свободно меняется от нуля до единицы. Среднее
по известным факторам равно 0,60. По нему нельзя восстановить критическое
условие. Для принятия решения задайте явную политику обработки пропусков.
