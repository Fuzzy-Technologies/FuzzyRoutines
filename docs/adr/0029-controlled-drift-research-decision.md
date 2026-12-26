<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0029 Controlled drift research decision

- Status: Proposed research decision for 2.2
- Task: [#431](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/431)
- Feature: [#376](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/376)
- Builds on [ADR-0017](0017-scalar-fuzzy-rule-inference.md)

## Decision

No-go for advancing this particular threshold-and-bounded-step offset
policy. Keep the periodic refit as a baseline for later research. The
experiment supports a decision about this implementation and these
synthetic streams. It establishes no supported adaptive API or
recommendation for a production stream.

## Evidence

A fixed two-rule Sugeno model evaluates each observation. Periodic and
adaptive policies apply a shared offset to the two constant consequents.
Every prediction precedes the update from its label. The intervention test
changes a boundary label and all following labels, checks unchanged
predictions through the intervention row, and verifies a real subsequent
update. Both candidates operate without observing the drift schedule.

The original abrupt scenarios used noise uniformly distributed on
`[-0.015, 0.015]`. For seed 431 the 24-row periodic baseline recovered
24 rows after a shift at index 96 and 36 rows after a shift at index 84.
The bounded policy did not reach eight consecutive absolute errors at
or below 0.05 in either case.

Before evaluating the gradual challenge, [the Task protocol](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/431#issuecomment-6674991501)
fixed seed 431, 224 observations, a 48-row linear intercept increase
starting at index 84 and ending at index 131 with shift 0.25, and noise
uniformly distributed on `[-0.04, 0.04]`. Shifted MAE starts at index 84.
Recovery starts at the first eight-row qualifying error window at or
after index 131.

| Policy            | Shifted MAE | Recovery delay from full shift | Stable steps at least 0.01 |
| ----------------- | ----------- | ------------------------------ | -------------------------- |
| Fixed             | 0.21052     | No qualifying window           | 0                          |
| Periodic refit    | 0.05347     | 13 observations                | 1                          |
| Bounded adaptive  | 0.04205     | 65 observations                | 0                          |

Advancement required every gate. The bounded candidate had zero stable
steps at least 0.01, improved shifted MAE by at least 10% relative to
fixed and kept it below periodic. It failed the recovery gate by 52
observations relative to periodic. The smaller average error therefore
does not establish faster recovery.

The periodic model retains at most 24 residuals and refits once per
24 observations. The adaptive candidate retains one offset and tries at
most one update per revealed label. These constraints and the recorded
operation counts are independent of machine timing.

## Reproduction

From the repository root, with the pinned `docs/requirements-plots.txt`
toolchain for SVG generation:

```bash
python -m research.controlled_drift --challenge
python -m research.controlled_drift --evidence --drift-at 84
python -m research.plot_controlled_drift --challenge --output-dir ./drift-figures
```

Future candidates require a separate protocol and untouched challenge
streams. Evaluate other seeds, non-additive drift and delayed feedback
before drawing broader conclusions.

## Old-regime error and restart

Run `python -m research.drift_replay` from the checkout with no extras.
The challenge is unchanged. Before its first shifted observation and after
the last observation, freeze the offsets and evaluate 33 equally spaced
probes on [0, 1] against the noiseless original response `0.2 + 0.4x`.
The probes never update the model. This measures loss of fit to the old
regime separately from tracking the new one.

- The fixed model stays within 1e-14 mean absolute error. Periodic refit
  goes from 0.00528 to 0.25332 and bounded adaptation from below 1e-14 to
  0.22500. Allow 0.00001 on displayed nonzero values.
- The checkpoint after 101 rows carries both offsets, the processed count
  and all 24 recent residuals. Reloading it reproduces all 123 remaining
  records exactly, including the next scheduled refit. Restoring the initial
  state returns both old-regime errors to the fixed baseline. Updates resume
  when labels arrive. The checkpoint is specific to this experiment.
- The command times one shared scalar evaluation, two updates and state
  capture per observation after one warm-up, with seven repeats over the
  same 224 input rows. It reports raw nanoseconds per row, median, minimum
  and inclusive interquartile range. A separate pass measures peak traced
  Python allocations. Serialized state length is in UTF-8 bytes. Input
  generation, model construction and import time are excluded.

The original no-go decision stands. Both updates lose accuracy on the old
regime, and replay cannot remove the recovery delay.

## Проверка сохранения точности и восстановления

Команда `python -m research.drift_replay` проверяет 33 точки исходной
зависимости до и после изменения потока. Контрольные точки не участвуют
в обучении. После сдвига средняя абсолютная ошибка на исходной зависимости
составляет 0,25332 для периодического пересчёта и 0,22500 для адаптации.
Откат к начальному состоянию возвращает точность фиксированной модели.
Из снимка после 101 наблюдения точно воспроизводятся остальные 123 записи.
Замеры времени и памяти относятся к совместному расчёту и зависят от
окружения. Решение не включать этот метод в библиотеку сохраняется.
