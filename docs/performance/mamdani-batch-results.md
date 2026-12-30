<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Adaptive Mamdani rows and clipped triangles

Keep scalar `MamdaniModel.Evaluate` inside the ordered iterator. The
[pre-registered limits](mamdani-batch-protocol.md) allow bounded delivery.
They do not support general acceleration. Of 16 comparisons at 16 or 19
rows, 14 missed the 1.25× throughput threshold. Ratios were 0.692–1.476×.
Both apparent wins came from the same noisy scalar control at 16 rules,
16 compact rows. All singleton medians met the 2× latency limit.

## Matched calls

The [record](evidence/mamdani-adaptive.json) gives all seven samples per
series, inputs, integration settings, failures, selected traces and scalar
module digests. The measured clean tree is identical to the linked
[experiment](https://github.com/Fuzzy-Technologies/FuzzyRoutines/commit/5e376008d7138db4eb8707eaf5c0299b52b9d7f5).
Local paths were removed and the commit ID was mapped by tree identity.
The run used CPython 3.14.11 on Linux 6.18.64 x86-64, AMD EPYC 9V74, nine
logical CPUs and 10,451,402,752 bytes of visible RAM. Other tests were idle.

The rows use minimum conjunction and clipping, maximum aggregation and
adaptive Simpson integration over $[-1,1]$. Each alternative had one warm-up.
The order rotated after each round. Cells give median latency in milliseconds
with inclusive interquartile range in parentheses. In 18 of 36 series the
range exceeded one quarter of the median.

| Rules | Rows | Traces | Scalar          | Chunk 1        | Chunk 8         |
|-------|------|--------|-----------------|----------------|-----------------|
| 4     | 1    | 0      | 1.65 (0.09)     | 1.99 (0.65)    | 1.97 (0.51)     |
| 4     | 1    | 1      | 3.86 (1.46)     | 3.40 (1.44)    | 2.72 (1.30)     |
| 4     | 16   | 0      | 92.75 (71.73)   | 134.06 (73.35) | 131.29 (109.25) |
| 4     | 16   | 2      | 88.64 (38.01)   | 76.02 (13.85)  | 98.50 (23.97)   |
| 4     | 19   | 0      | 87.14 (15.36)   | 89.65 (15.99)  | 83.66 (15.29)   |
| 4     | 19   | 2      | 88.52 (24.46)   | 87.53 (32.04)  | 84.76 (17.87)   |
| 16    | 1    | 0      | 6.77 (1.50)     | 7.64 (2.50)    | 7.39 (4.57)     |
| 16    | 1    | 1      | 7.26 (0.70)     | 7.16 (1.58)    | 7.28 (1.64)     |
| 16    | 16   | 0      | 194.82 (288.18) | 131.98 (24.77) | 132.49 (45.67)  |
| 16    | 16   | 2      | 106.35 (24.68)  | 110.29 (17.56) | 118.51 (43.94)  |
| 16    | 19   | 0      | 104.48 (10.68)  | 110.08 (3.84)  | 112.92 (20.48)  |
| 16    | 19   | 2      | 118.00 (34.05)  | 126.59 (15.41) | 108.41 (28.47)  |

Empty process and fresh import medians were 23.62 and 79.60 ms respectively.
Construction took 53.2 and 140.0 microseconds for four and sixteen rules.
Warm lookups took 170 and 220 ns. Separate conversion, set evaluation
(including native traces), quadrature and result projection timings are in
`kernelNs`. These diagnostics overlap. Only `wallNs` measures a full call.
Across separate allocation trials, maximum Python peak, retained output and
estimated scratch were 38,097, 8,088 and 35,105 bytes respectively. These
are observed maxima for the given models with at most two retained traces.
Keeping every returned row still costs memory proportional to row count.

The 15 edge rows cover shoulders, ties, narrow overlap, invalid inputs, empty
support, zero area and nonconvergence. Chunking preserved order, outcomes,
values and selected evidence exactly. For example, with 16 rules and
`(x, y) = (0, 0.5)` both paths returned `-0.11904761904761905`.

## Independent clipped profile

A separate environment ran the pinned four-rule PriceGenerator profile on
81 synthetic input pairs. Replay compared 162 scores, input grades and
rule identities with the installed evaluator. The largest absolute score
difference was `1.2318868147787043e-11` at `(1.125, 1.75)`. The analytical
result was `0.46875` and adaptive integration gave `0.46875000001231887`.
This checks accuracy for that geometry only.

For 81 scores from an ordered list of pairs, including input conversion
and delivery as Python floats, the analytical kernel took 0.122 ms
(median, IQR 0.023 ms) and the adaptive scalar model took 689.4 ms
(IQR 199.8 ms). Each warm model had one warm-up and seven trials in its
own environment. Every measured output was checked. The scalar series
was noisy. Different integration policies and trace costs rule out using
these separate observations as a generic speedup.

## Reproduction

Use an isolated directory outside the checkout. Point `src` at this repository
and place the [CI wheel](https://github.com/Fuzzy-Technologies/FuzzyRoutines/actions/runs/52638681996/artifacts/18194512891)
there. An equivalent wheel must match the six scalar digests in the record.

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
wheel=fuzzyroutines-2.2.dev0-py3-none-any.whl
echo "14eb6d42621a9969240a761e728866f779a43dfc1bd79c9aacead66acddd1507  $wheel" | sha256sum -c -
python3.14 -m venv scalar
scalar/bin/python -m pip install "./$wheel"
scalar/bin/python -I -B "$src/experiments/benchmark_mamdani.py" \
    --install-command "python -m pip install ./$wheel" --output run.json
python3.14 -m venv producer
producer/bin/python -m pip install --only-binary=:all: --no-deps \
    pricegenerator==2.3.311 numpy==2.3.5 fuzzyroutines==2.1.0
producer/bin/python -I -B "$src/experiments/compare_clipped_profile.py" --timings > profile.json
scalar/bin/python -I -B "$src/experiments/compare_clipped_profile.py" --timings --replay profile.json
```

## Итог

Допустима выдача результатов порциями с сохранением порядка, ошибок и
выбранных трасс. В 14 из 16 сравнений выигрыш оказался ниже заданного
порога. Проверка на треугольных термах относится только к одной модели.
