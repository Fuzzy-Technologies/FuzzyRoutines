<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0045 Trainable Sugeno on packaged regression benchmarks

Research decision for [#428](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/428)
under [#373](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/373).
This extends the experiment in [ADR-0020](0020-differentiable-sugeno-feasibility.md).

## Decision

**No-go for a supported trainable backend.** The current CPU float64 graph
passes gradient checks and frozen scalar parity. Joint affine training
failed to improve held-out RMSE by 5% over the best of fixed-membership
affine, raw MLP and training-mean controls in any of the six trials. Keep
the graph as research and the scalar engine as the supported evaluator.
This screening threshold would only justify further investigation. A
public release would still need a separate API, portability and maintenance
decision supported by larger evaluations and an identified consumer.

## Reproduction and scope

The loaders use datasets bundled with scikit-learn 1.8.0. Diabetes selects
BMI and blood pressure to estimate the one-year progression score from
442 records. The loader uses `scaled=False` to start with unscaled inputs.
Linnerud selects chin-up and sit-up counts to estimate `Pulse` from 20
records. The curated columns and their order are fixed for all variants.
The report records loader URLs, selected-column hashes and split hashes.
No observation rows, labels or per-row predictions are included in the
checked-in evidence. [Diabetes loader](https://scikit-learn.org/1.8/modules/generated/sklearn.datasets.load_diabetes.html)
and [Linnerud loader](https://scikit-learn.org/1.8/modules/generated/sklearn.datasets.load_linnerud.html)

Each benchmark uses seeds 428, 1428 and 2428 for disjoint shuffled 60/20/20
training, validation and test splits. The packaged tables have no time
variable for chronological splitting. Diabetes's target is measured at
follow-up, but the split is by record and the results are ordinary held-out
regression. Apply a chronological split to a future dataset with time-ordered
observations. The Linnerud test has just four rows per seed.

Each feature passes through $0.5 + \mathrm{atan}((x-\mu)/\sigma)/\pi$,
using its training mean and standard deviation. This puts finite inputs
inside the unit square without clipping outside the observed feature range.
The target is affinely normalized using training extrema. All model outputs
must be finite. Values beyond the training target range are counted and
kept unchanged for errors, which are measured in original target units.

The variants share the same train and validation rows, fixed fuzzy
initialization, and full-batch Adam budget of 160 epochs at learning rate
0.01 where trained. Each input starts with centers `0.25` and `0.75` and
widths `0.25`. Consequent intercepts start at `0.15`, `0.40`, `0.60`, and
`0.85`, with zero affine slopes. Validation MSE selects the checkpoint, then test is
scored once. The raw MLP is the 2–16–16–1 Torch control from ADR-0020,
initialized with the reported split seed. PyTSK is a separate implementation
and is outside this matched Torch comparison. The sparse variant disables
the two off-diagonal rules of the existing four-rule graph, retaining the
same dense storage and arithmetic shape. Its 22 stored trainable scalars
include the inactive consequent entries. No sparse speedup is inferred.

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu -r examples/neural/requirements.txt
python -m pip install -r research/requirements-sugeno-benchmarks.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m research.run_sugeno_benchmarks > /tmp/sugeno-benchmarks.json
```

## Observed evidence

Mean test MAE and RMSE over the three seeds. Trials are in original units
for their benchmark, and cross-dataset averages have no interpretation.

| Variant                  | Diabetes MAE | Diabetes RMSE | Linnerud MAE | Linnerud RMSE |
| ------------------------ | ------------ | ------------- | ------------ | ------------- |
| Training mean            | 65.16        | 77.16         | 6.22         | 7.70          |
| Fixed rules              | 51.48        | 63.67         | 7.07         | 8.61          |
| Membership only          | 46.69        | 57.92         | 7.48         | 8.94          |
| Zero consequences only   | 47.59        | 58.24         | 7.69         | 8.97          |
| Joint zero-order         | 47.43        | 58.18         | 7.70         | 9.00          |
| Affine consequences only | 47.72        | 58.77         | 7.62         | 8.91          |
| Joint first-order        | 47.72        | 58.67         | 7.65         | 8.97          |
| Sparse joint first-order | 48.17        | 58.93         | 8.36         | 9.94          |
| Raw MLP                  | 48.42        | 59.44         | 5.90         | 8.11          |

Membership-only training had the lowest mean RMSE on Diabetes. It did not
carry that advantage to Linnerud, where the training-mean control gave the
lowest mean RMSE. The sparse variant improved on the dense joint affine
model in one Diabetes split, with no consistent benefit across splits.
Neither task is an applied or clinical validation, and no equivalence to an
ANFIS hybrid optimizer follows from this experiment.

Dense zero/first order and sparse first order passed `gradcheck` on inputs,
Gaussian parameters and consequences with `eps=1e-6`, `atol=1e-7` and
`rtol=1e-5`. Evaluating each frozen Sugeno variant on every held-out row gave
a maximum absolute scalar discrepancy of `2.22e-16` in normalized units
against a tolerance of `1e-12`. No test prediction in this run exceeded its
training target span. The CPU reference permits finite outputs beyond that span.

The [aggregate JSON](../../research/results/sugeno-benchmarks.json) contains
all individual trial metrics, training and prediction wall times, package
versions and source hashes. The measured execution was 10.31 s after
imports, with process peak RSS of 389,001,216 bytes. Installed Torch files
occupied 715,498,127 bytes and scikit-learn files 30,201,713 bytes, excluding
transitive dependencies. These costs describe one one-thread Linux x86-64
process under CPython 3.13.5, Torch 2.14.1+cpu and NumPy 2.5.5. They do not
establish throughput, GPU parity or portable deployment costs.
