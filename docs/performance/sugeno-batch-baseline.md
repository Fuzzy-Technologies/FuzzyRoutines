<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Sugeno batch inference baseline

[#407](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/407) measures
complete calls to `EvaluateSugenoBatch` and provides the independent-call
control for [#494](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/494).
See [ADR-0023](../adr/0023-explicit-sugeno-rule-batches.md) for the numerical
and resource contract and [ADR-0036](../adr/0036-mamdani-batch-follow-up.md)
for the Mamdani decision.

## Reproduce

Run from the checkout using a supported CPython on Linux. For a quick
functional check with NumPy installed, redirect stdout and parse the report.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m experiments.benchmark_sugeno_batches \
  --profile smoke --no-memory > /tmp/sugeno-smoke.json
python -m json.tool /tmp/sugeno-smoke.json > /dev/null
```

For the installed baseline, create a local wheel from the checkout and install
it into a dedicated target. The environment also needs the NumPy extra and
the `build` module, used to build the wheel. The commands below use the Python
environment's NumPy installation and read the measured fuzzy engine from the
separate target. The runner verifies the actual import location. Its no-extra
probe starts Python with site imports disabled and only the wheel target
available on `PYTHONPATH`.

```bash
python -m build --wheel --no-isolation --outdir /tmp/sugeno-dist
python -m pip install --no-deps --target /tmp/sugeno-installed /tmp/sugeno-dist/fuzzyroutines-*.whl
PYTHONPATH="/tmp/sugeno-installed:$PWD" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  python -P -m experiments.benchmark_sugeno_batches --distribution-root /tmp/sugeno-installed \
  --install-command 'Local wheel built with python -m build --wheel --no-isolation and installed with pip --no-deps --target into an environment prepared with the NumPy extra.' \
  --output /tmp/sugeno-baseline.json
python -m json.tool /tmp/sugeno-baseline.json > /dev/null
```

The default practical profile measures 1, 16, 1,024, 8,192 and 10,000 rows.
The `full` profile replaces the 10,000-row controls with 100,000 rows and
adds an 8,192-row list case. The `matrix` profile omits the largest
single-model controls. Use `--case` to repeat individual named cases.
Use ordinary Python execution so parity assertions are enabled. The runner
rejects optimized Python before emitting a report.

The profiles cover both consequent orders, list and prepared read-only
binary64 array sources, all three trace scopes and chunk sizes of 7, 256
and 4,096. They sample those dimensions without running their Cartesian
product. Matched array/list comparisons at 16 rows and, with the full
profile, 8,192 rows use identical variants, traces and chunks.
The matched trace comparison at 1,024 rows keeps inputs and models fixed.

## Shared observations and variants

The [workload module](../../experiments/sugeno_batch_workload.py) generates
correlated records with three bounded features. It uses Python
`random.Random` with seed `407494` and repeats five fixed witnesses every
257 rows, including a nonfinite input, an out-of-domain input, a no-fire
point and an affine output-domain error. Prefixes and layouts share
coordinates. Source columns are ordered `gate, b, a`. Model declaration
order is `a, b, gate`. Each model has four declared terms and three rules.
The model's antecedent graph, names and operator policies are fixed.
Within each order, variants follow the sequence in the table. The full
control evaluates the constant group first, then the affine group.

| IDs                                                       | Change from the corresponding base                              |
| --------------------------------------------------------- | --------------------------------------------------------------- |
| `constant-base`, `affine-base`                            | No parameter change                                             |
| `constant-consequent`, `affine-consequent`                | First constant value or first affine coefficient of `a`         |
| `constant-weight`, `affine-weight`                        | First rule weight                                               |
| `constant-membership`, `affine-membership`                | Triangle peak for the `b` membership term                       |

The comparison loop retains all results in variant order. Every batch call
receives the same source object, named columns, policy `onError="mask"` and
selected trace scope. Scalar control calls `SugenoModel.Evaluate` per
observation, including mapping creation and ordinary scalar trace work,
and retains values and row statuses, firing summaries, or the native full
trace objects, depending on the selected scope. The native scalar trace
objects include per-row metadata such as coordinates. Before timing, the runner compares every model and row, including status, mask,
values and every selected trace field. Grades, firings and normalized
strengths use absolute tolerance `1e-12` and exact zero/one decisions.
Values, consequents and contributions use `max(1e-12, 8 * ulp(reference))`.
The analytical edge cases in the engine's tests supplement this corpus.

## Read the report

- Each main sample measures a complete retained loop, including validation,
  chunk conversion, evaluation, trace work and result allocation. The harness
  alternates the order of scalar and batch runs. The JSON retains all seven
  wall and CPU samples and reports median, minimum and IQR. Per-model timing
  spans one complete call, or the corresponding scalar row loop.
- Per-model rows/s divides rows by that model's median complete-call wall
  time. Total variant-row evaluations/s divides rows times number of
  variants by median whole-loop wall time. Both include invalid rows.
- The separate diagnostic samples measure model construction, source
  generation, model preparation, source validation, internal chunk
  conversion, chunk evaluation including trace writes, trace allocation
  and freezing. The base array allocation control allocates three arrays
  of the result shape without initializing the mask. Matched trace-off,
  summary and full loops estimate the net cost of retaining trace data.
  Instrumented boundaries, allocation controls and differences describe
  stages from different runs. They cannot be added to reconstruct the
  main timing.
- A fresh process records RSS high water for each case and backend before
  and after producing and retaining results. A separate NumPy execution
  records the traced allocation peak and the bytes still live at its end. Their
  difference describes transient traced allocation above that retained
  level. RSS includes process baseline and input preparation. The dense
  output byte count covers only the NumPy result arrays. The report also
  records fresh process startup, cold imports with and without the extra,
  and installed NumPy distribution bytes.

Timing is observational. The deterministic tests check parity, resource
accounting and report shape. Use the runner and its recorded source hashes,
environment and command to repeat the measurements before applying them to
another machine or workload.

## Installed observation

The practical profile ran on an installed local wheel built from
`cdb8d3fc91aa795182e9a5d862279821bd2c70c5`, with CPython 3.13.5, NumPy 2.3.5,
Linux x86-64, a Xeon Platinum 8573C, nine exposed logical CPUs and about
9.7 GiB of reported RAM. OpenBLAS and OpenMP thread counts were set to one.
The eleven cases checked 112,417 variant-rows including 1,589 failed rows.
The observed numerical differences were zero and row statuses, masks and
trace decisions agreed. A separate installed CPython 3.14.11 smoke check
compared 128 variant-rows in full trace against scalar inference.

| Case                      | Scalar ms  | Batch ms  | Batch variant-rows/s | Retained bytes | Batch RSS increase KiB |
| ------------------------- | ---------- | --------- | -------------------- | -------------- | ---------------------- |
| `single-row-control`      | 0.122      | 0.920     | 1,087                | 10             | 380                    |
| `small-variants`          | 16.700     | 32.079    | 3,990                | 23,360         | 580                    |
| `small-list-variants`     | 16.162     | 26.665    | 4,800                | 23,360         | 576                    |
| `medium-variants-off`     | 1,369.428  | 277.346   | 29,537               | 81,920         | 452                    |
| `medium-variants-summary` | 1,805.447  | 495.200   | 16,543               | 212,992        | 732                    |
| `medium-variants-full`    | 1,470.886  | 348.447   | 23,510               | 1,482,944      | 2,012                  |
| `large-variants`          | 18,635.119 | 4,685.698 | 13,986               | 655,360        | 1,600                  |
| `10k-constant-list`       | 1,593.224  | 406.393   | 24,607               | 260,000        | 1,024                  |
| `10k-affine-array`        | 1,589.549  | 402.874   | 24,822               | 1,810,024      | 3,212                  |

The single-observation and 16-row controls favored scalar evaluation on
this run. Across the two 10,000-row controls and the 8,192-row
eight-variant case, NumPy's conversion-inclusive median was about four
times faster than scalar. At 1,024 rows the observed medians for the
matched trace modes spread enough to prevent ranking summary and full
trace timing. Their retained payloads were 212,992 and 1,482,944 bytes
respectively. The full affine 10,000-row call retained 1.81 MB of arrays
with a further 1.31 MB above the final retained allocation in the traced
run.

The [compact raw record](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/407#issuecomment-8094875409) is `sugeno-batch-407-raw.jsonl` (SHA-256
`07154df88f0d105d1677a583d12608b61e4a1a8195cf96234ff23e1d6e4f7495`). It contains the environment, engine and harness source
identities, all samples and per-case resource observations.
