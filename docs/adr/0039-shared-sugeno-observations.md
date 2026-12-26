<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0039 Reuse in shared-input Sugeno comparisons

- Research decision for [#494](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/494)
- Parent [#364](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/364)
- Reference [#407 baseline](../performance/sugeno-batch-baseline.md) and
  [ADR-0023](0023-explicit-sugeno-rule-batches.md)

## Decision

Keep independent `EvaluateSugenoBatch` calls as the supported way to compare
models over shared observations. The prototype is a one-shot experiment
with block-local reuse. It keeps public names, the v1 project format and
the default evaluator unchanged.

## Dependencies within a block

Reorder and convert the source slice once into the shared feature order.
Every variant in the block has the same ordered feature, term and rule
names and the same lowered antecedent structure. Source rows, input
domain checks and analytical parameter identity bind the grade stage.
Named columns and input coordinates belong to this evaluation only.
Model changes are validated before any block runs.

| Changed input          | Reusable stages                                                |
| ---------------------- | -------------------------------------------------------------- |
| Consequent parameters  | Grades, antecedents, weighted firings and normalization        |
| Rule weights           | Grades and antecedents                                         |
| Membership parameters  | Input slice conversion, when the feature binding is identical  |
| Norm or negation       | Grades; recompute antecedents, firing and normalization        |
| Coordinates or binding | No row-dependent stage across calls                            |

Normalization depends on the entire ordered vector of weighted firings
of each row. Compute the maximum-scaled denominator with the same
compensated sum as the independent engine. Reuse its rounded normalized
strengths only when that vector is unchanged. The production reduction
handles exact-ratio fallback rows. Validate all consequents for each
variant, including inactive rules. Consequent and output-domain errors
remain variant-specific.

The row and variant chunk limits cap the lifetime of intermediates. Each
block holds at most the configured row count times the variant count of
grade, antecedent and firing arrays, with each array's width set by the
number of terms or rules. Output arrays for all variants remain live
until the caller releases them. There is no state to invalidate between
calls. The bounded experiment uses mask mode only and rejects unsupported
models and inconsistent structures.

## Reproduce

Run from the checkout with NumPy installed and assertion checks enabled.
Use the same installed wheel and environment documented for #407 when
collecting evidence for the installed engine. The JSON contains all raw
alternating samples, memory high water, separate traced temporary and
retained allocations, model construction and prototype preparation cost.
Each case checks exact equality to independent public calls and compares
every variant row to the scalar result within the ADR-0023 tolerances.
Tests also change variant order, duplicate variants, vary both chunk sizes,
change a norm, coordinate or column mapping, and exercise numerical
underflow and exact trace ratios.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m experiments.benchmark_shared_sugeno \
  --profile smoke --no-memory > /tmp/shared-sugeno-smoke.json
python -m json.tool /tmp/shared-sugeno-smoke.json > /dev/null

PYTHONPATH="/tmp/sugeno-installed:$PWD" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python -P -m experiments.benchmark_shared_sugeno --distribution-root /tmp/sugeno-installed \
  --install-command 'Local #407 wheel built with python -m build --wheel --no-isolation and installed with pip --no-deps --target.' \
  --output /tmp/shared-sugeno-full.json
```

The default matrix uses seed `407494`, one variant as a control, the
constant and affine consequent changes, a weight change, a membership
change and the mixed group. The matched parameter families use prepared
arrays, full trace, two variants and the same row chunk size of 256 at 16,
1,024 and 8,192 rows. The default variant chunk is four. Each JSON record
reports the first tested size at which the prototype's median is lower
than the independent median. This is an observation at the sampled sizes
and configuration.

## Installed observation

Fifteen cases compared 90,241 variant-rows on CPython 3.13.5, NumPy 2.3.5
and Linux x86-64 on a Xeon Platinum 8573C. The installed engine came from
the same `cdb8d3fc91aa795182e9a5d862279821bd2c70c5` wheel as #407. All
public comparison fields agreed exactly and scalar numerical differences
were zero. Status checks included nonfinite input, input-domain failure,
no firing and output-domain failure.

This table divides the independent median wall time by the prototype
median. Values above one favored the prototype in that comparison.

| Changed parameters  | 16 rows | 1,024 rows | 8,192 rows |
| ------------------- | ------- | ---------- | ---------- |
| constant-consequent | 1.29×   | 1.05×      | 0.94×      |
| affine-consequent   | 1.03×   | 1.02×      | 1.08×      |
| weight              | 1.14×   | 0.85×      | 1.05×      |
| membership          | 0.79×   | 0.96×      | 1.32×      |

The single-variant prototype took 0.545 ms versus 0.446 ms independently.
The mixed list comparison also favored independent calls, at 385 ms versus
568 ms. The mixed array medians were 280 ms independently and 266 ms for
the prototype. Four of seven paired wall samples favored the prototype in
that mixed array case. Its model and key setup took 0.53 ms separately.
Both mixed array paths retained 1.48 MB of output arrays. The prototype's
traced peak above final retained bytes was 150 KiB, versus 86 KiB for
independent calls.

At 16 rows the constant-consequent prototype was faster in all seven
pairs. At 8,192 rows the medians favored independent calls for that
family. The 8,192-row membership median ratio was 1.32×. Three pairs favored the prototype. Reuse for that
family covers shared source setup and conversion. The measured sizes give no stable crossover
across families. These data support retaining independent calls.

The [compact raw record](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/494#issuecomment-8094905722) is `shared-sugeno-494-raw.jsonl` (SHA-256
`4688fd74983cd5ff11e050f53ab0ac0628ac8981de83e346a6174a2b4a4c2b45`). It preserves measured samples, engine and harness source
identities, parity and resource costs.

## Краткий вывод

Для нескольких моделей используйте отдельные вызовы `EvaluateSugenoBatch`.
Эксперимент переиспользует промежуточные расчёты только внутри блока с
одинаковыми входами и настройками соответствующего этапа. Замеры включают
подготовку, вычисления и хранение результатов всех вариантов.
