<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0044 Split-conformal Sugeno intervals

- Research decision for [#430](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/430)
  under [#375](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/375).
- [Reproducible example](../../research/conformal_sugeno.py) and
  [independent tests](../../tests/test_conformal_sugeno_research.py).

## Decision

Keep split conformal as a research baseline for forecast intervals around
a frozen Sugeno predictor. Defer a supported calibration API until there
is a defined application and evidence for the relevant sampling regime.
This experiment estimates statistical forecast uncertainty separately
from membership uncertainty. [ADR-0043](0043-bounded-interval-type2.md)
studies the latter.

## Protocol

Draw heat $x$ uniformly on $[0,1)$ and generate synthetic demand
$Y=0.25+0.45x+(0.03+0.13x)U$ with independent $U$ uniform on $[-1,1)$.
The train, calibration and test generators use seeds `43001`,
`43002` and `43003` and sample counts 160, 199 and 512 respectively.
Train least squares on the first split using fixed fuzzy memberships
$1-x$ and $x$. Freeze the fitted singleton consequents before predicting
with the public Sugeno scalar model. Use calibration labels only to
compute scores $r_i=|Y_i-\hat f(x_i)|$.

For target miscoverage $\alpha=1/10$, select $k=\lceil(n+1)(1-\alpha)\rceil$
and $q=r_{(k)}$ from the $n$ ordered calibration scores. At $n=199$ this
selects rank 180. Use the inclusive interval
$[\hat f(x)-q,\hat f(x)+q]$. If $k>n$, the interval is unbounded.
Under exchangeability of calibration and new observations given the
trained predictor, this procedure guarantees marginal coverage of at
least $1-\alpha$. The guarantee averages over calibration and the new
observation. A realized calibration set can produce lower empirical
coverage, and coverage can differ between heat slices.
[Lei et al., Distribution-Free Predictive Inference for Regression](https://arxiv.org/abs/1604.04173)

## Observation

The fitted singleton consequents were 0.250607 and 0.705605. The
calibration radius was 0.098907, giving width 0.197815 in normalized
demand units. The paired stress case adds 0.12 to held-out demand
while keeping heat, noise, predictions and the interval width fixed.

| Evaluation                          | Covered | Observations | Coverage | Width    |
| ----------------------------------- | ------- | ------------ | -------- | -------- |
| Held-out sample                     | 445     | 512          | 86.9%    | 0.197815 |
| Held-out heat below 0.5             | 234     | 234          | 100.0%   | 0.197815 |
| Held-out heat at or above 0.5       | 211     | 278          | 75.9%    | 0.197815 |
| Paired stress, demand shifted +0.12 | 198     | 512          | 38.7%    | 0.197815 |

The observed 86.9% is one test sample under one realized calibration
split. The two slices expose variation with heat. The shifted targets
break the calibration-to-test exchangeability assumption.

E-values express statistical evidence and can exceed one. They belong
to a separate statistical representation. `ScalarFuzzySet` represents
linguistic membership grades in $[0,1]$.
[Conformal prediction with e-values](https://arxiv.org/html/2509.13130v3) ·
[Type-2 fuzzy logic with conformal prediction](https://doi.org/10.1109/TETCI.2025.3647649)

## Reproduction

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m research.conformal_sugeno > conformal-sugeno.json
python -m json.tool conformal-sugeno.json > /dev/null
python -m pytest -q tests/test_conformal_sugeno_research.py
```

The report records the source revision, exact split identities, fitted
consequents, calibration scores, width and empirical coverage. The compact
record is `430-research-raw.json`, SHA-256
`8a0f2fd0330a1795f36f6e5b0f02475faa7eca12b107b0d34acd4c126d49235d`.

## Краткий вывод

Модель Сугено обучена на 160 наблюдениях. Отдельная калибровка по 199
наблюдениям дала ширину интервала 0,197815. На тесте покрыто 445 из 512
значений, после сдвига спроса на 0,12 покрыто 198 из 512. Гарантия
маргинального покрытия относится к обменным наблюдениям. Степени
принадлежности сохраняют исходный смысл. Метод остаётся контрольным
примером для отдельного исследования.
