<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0043 Bounded interval type-2 threshold inference

- Research decision for [#429](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/429)
  under [#374](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/374).
- Prototype [`research.interval_type2`](../../research/interval_type2.py).
  [Independent tests](../../tests/test_interval_type2_research.py)

## Decision

No-go for a supported backend. Keep the prototype as a reproducible way
to assess uncertainty in expert thresholds. A single synthetic controller
shows when a decision can change. A maintained implementation would first
need representative decisions, explicit dependence between memberships,
and compatibility and performance evidence for a defined public contract.

## Experiment

Normalized heat $x$ is observed. Two rules request cooling fractions
$z=(1/4,3/4)$. Each expert's nominal threshold is $1/2$ and each can move
independently within $[3/8,5/8]$. With ramp
$g(x,t)=\min(1,\max(0,2(x-t)+1/2))$, the low request fires with grade
$1-g(x,t)$ and the high request with $g(x,t)$. Monotonicity in $t$ gives
both membership endpoints from the threshold endpoints. The firing box
allows each grade to range independently. Shared uncertainty would
require modelling the shared threshold explicitly.

For ordered singleton consequents $z_i$ and firings $w_i\in[l_i,u_i]$,
type reduction computes the range of
$R(w)=\sum_i z_iw_i/\sum_i w_i$ over positive total firing. The effect of
increasing a single $w_i$ has the sign of $z_i-R(w)$. A minimum can
therefore choose upper firings below a switch and lower firings above
it. A maximum uses the opposite choices. Equal consequents can use
either endpoint. The implementation scans the $m+1$ switch locations in
sorted order with running sums, skipping zero-total corners. This takes
$O(m\log m)$ comparisons and $O(m)$ arithmetic after sorting, with
$O(m)$ storage. Arithmetic uses exact fractions for this bounded probe.

At $x=1/2$, both grade intervals are $[1/4,3/4]$. Assigning more firing
to the low or high consequent gives the exact output range $[3/8,5/8]$.
The nominal public Sugeno model gives $1/2$. This range crosses the
illustrative review level $3/5$, so the decision is sensitive to the
expert thresholds. The range describes allowed model outputs. It has
no statistical coverage interpretation. The
[companion plot](assets/interval-type2-thresholds.svg) shows the
membership envelopes and type-reduced output.

## Evidence and reproduction

At 33 fixed heat coordinates, every reduced interval agreed exactly with
exhaustive vertex enumeration. Collapsing the threshold window matched
the public type-1 result within $10^{-12}$. At the 23 coordinates with
both upper firings positive, PyIT2FLS 0.9.1 Karnik–Mendel gave the same
two endpoints with zero observed absolute difference. Separate witnesses
cover all-zero firing, zero lower firing with a positive option, invalid
bounds and duplicate singleton values.

On CPython 3.13.5 with one thread, the switch scan took median 26, 49 and
103 μs for exact rational boxes with 2, 4 and 8 rules. The exhaustive
oracle took 24, 139 and 4,382 μs. These are isolated reduction costs.
The JSON records all seven paired samples, environment, commands and
source hashes. The SVG used Matplotlib 3.11.2. The external comparison
used NumPy 2.5.5 and SciPy 1.18.1.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m research.interval_type2 > interval-type2.json
python -m pip install 'pyit2fls==0.9.1' -r docs/requirements-plots.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg python -m research.interval_type2 \
  --with-pyit2fls --plot interval-type2-thresholds.svg > interval-type2-reference.json
python -m pytest -q tests/test_interval_type2_research.py
```

[PyIT2FLS source](https://github.com/Haghrah/PyIT2FLS) ·
[SoftwareX paper](https://doi.org/10.1016/j.softx.2025.102146)

## Краткий вывод

При нормированном нагреве 0,5 оба правила имеют степени активации от
0,25 до 0,75. Интервал запроса на охлаждение равен $[3/8,5/8]$ и
пересекает контрольный уровень 0,6. Модель первого типа даёт 0,5.
Эксперимент показывает чувствительность к экспертным порогам.
Для статистического интервала нужны данные и отдельная калибровка.
Прототип остаётся исследовательским.
