<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Reproduce the research Sugeno benchmark

[Русский](sugeno-benchmarks.ru.md)

[ADR-0045](../adr/0045-trainable-sugeno-benchmarks.md) evaluates the existing
CPU float64 prototype on the Diabetes and Linnerud regression datasets
bundled with scikit-learn. The benchmark compares fixed rules, several
blocks of learned Sugeno parameters, a two-active-rule variant, an MLP and
a training-mean baseline. The dependencies are local to the research run.

From the repository root, install the optional CPU and dataset dependencies
and run the recorded three-seed comparison. The report contains split and
source hashes, per-trial errors, scalar parity and resource measurements.
It contains aggregate evidence only.

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu -r examples/neural/requirements.txt
python -m pip install -r research/requirements-sugeno-benchmarks.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m research.run_sugeno_benchmarks > /tmp/sugeno-benchmarks.json
```

For a short smoke run, add `--dataset linnerud --seed 428 --epochs 2`.
Every run checks numerical derivatives before fitting, and compares each
frozen Sugeno prediction with the scalar engine on the held-out split.
A smoke run establishes that this path executes. The no-go decision uses
all six recorded trials. [Recorded aggregate evidence](../../research/results/sugeno-benchmarks.json)
