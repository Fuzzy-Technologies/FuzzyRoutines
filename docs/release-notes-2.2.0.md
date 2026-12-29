<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# FuzzyRoutines 2.2.339

[Русский](release-notes-2.2.0.ru.md) · [Final qualification](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/434)

Install [release 2.2.339](https://pypi.org/project/fuzzyroutines/2.2.339/)
on CPython 3.13 or 3.14. [CPython 3.15 remains experimental](adr/0032-python-support-matrix.md).
Existing scalar calls need no migration.

```bash
python -m pip install "fuzzyroutines[config,yaml,plot,numpy]==2.2.339"
python -I -m fuzzyroutines --version
```

When using regions as dictionary keys, compare exact coordinates. A singleton
at `numpy.float64(2**53)` is distinct from one at `2**53 + 1`. A singleton at
the integer `2**53` matches the first key. This applies to continuous and
discrete regions.

## Try a project

Download the [tagged source](https://github.com/Fuzzy-Technologies/FuzzyRoutines/tree/v2.2.339).
Run the installed package against the fan controller from the root of that checkout.

```bash
python -I -m fuzzyroutines infer --project examples/workflows.yaml --evaluation fan
python -I -m fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation fan --output fan.svg
```

Expect a normalized fan request of `37/96` within `1e-10` and
a new SVG file. The [ten workflows](recipes/workflow-scenario-map.md) cover
constrained replay and sampled diagnostics. See also the separate
[JSON example for named outputs](recipes/named-outputs.md).
Use [NumPy](site/content/en/guides/sugeno-batches.md) for supported Sugeno
batches. Add `sklearn` for the [fold-local pipeline](recipes/fuzzy-pipeline.md).

## Verify a local wheel separately

Start in a checkout of the verified commit. The repository contains
[the example project](../examples/workflows.yaml). The wheel and the
source distribution omit the examples. Use a fresh environment and put only
the wheel for the verified commit in `dist` at the repository root. Check its
filename and SHA-256 against the handoff before running the commands.

```sh
python -c "from pathlib import Path; import subprocess, sys; wheel, = Path('dist').glob('*.whl'); subprocess.check_call([sys.executable, '-m', 'pip', 'install', wheel.as_posix() + '[config,yaml,plot,numpy]'])"
python -I -m fuzzyroutines --version
python -I -m fuzzyroutines infer --project examples/workflows.yaml --evaluation fan
python -I -m fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation fan --output fan.svg
```

Expect the version in the verified wheel filename. Local and pull-request
builds use `2.2.dev0`, `develop` builds use `2.2.devN` and `master` builds use
`2.2.N`. `N` is the value of `github.run_number` for the matching release
workflow run.

## Inspect a decision

Run `help(fuzzyroutines)` after import. Use `importlib.resources.files("fuzzyroutines")`
to read `offline/quick-start.en.md`, `offline/api-cheatsheet.en.md` and
`offline/api-index.json` from the exact installation. The scalar core needs
no extras. [Compare methods](site/content/en/guides/which-method.md)
before choosing a label, a rule output or a weighted score.

For a [weak winner](site/content/en/guides/scale-design.md#weak-winner),
inspect all grades. Request `FuzzificationPolicy(tiePolicy="last", minimumConfidence=0.1)`
to retain the historical tie order and abstain at or below the threshold.
Check `isMatch` before using `selectedTerms`. A grade measures fit to a term.
Event probabilities require independent calibration.

[Rule audits](site/content/en/api/modern/rule-audits.md) report sampled
counterexamples. A clean grid gives no global guarantee. The
[missing-input bounds](adr/0035-multifactor-scoring.md) follow from model
assumptions. Trainable Sugeno, type-2 reduction, statistical intervals,
adaptive updates and reuse across parameter variants remain research studies.
