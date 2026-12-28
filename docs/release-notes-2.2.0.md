<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Testing the FuzzyRoutines 2.2.0 release candidate

[Русский](release-notes-2.2.0.ru.md) · [Final qualification](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/434)

Use the candidate wheel and source from the same commit on CPython 3.13 or
3.14. [CPython 3.15 remains experimental](adr/0032-python-support-matrix.md).
The [published baseline](https://github.com/Fuzzy-Technologies/FuzzyRoutines/releases/tag/v2.1.0)
remains 2.1.0. No migration of existing scalar calls is required.

When using regions as dictionary keys, compare exact coordinates. A singleton
at `numpy.float64(2**53)` is distinct from one at `2**53 + 1`. A singleton at
the integer `2**53` matches the first key. This applies to continuous and
discrete regions.

## Try a project

Start in a checkout of the verified commit. The repository contains
[the example project](../examples/workflows.yaml). The wheel and the
source distribution omit the examples. Place the verified wheel in `dist`
at the repository root and use a fresh environment. Check the SHA-256
against the handoff for this commit. The candidate uses the target version
number. Install the local file until publication is confirmed.

```sh
python -m pip install "dist/fuzzyroutines-2.2.0-py3-none-any.whl[config,yaml,plot,numpy]"
python -I -m fuzzyroutines --version
python -I -m fuzzyroutines infer --project examples/workflows.yaml --evaluation fan
python -I -m fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation fan --output fan.svg
```

Expect version `2.2.0`, a normalized fan request of `37/96` within
`1e-10` and an SVG in a new file. The [ten workflows](recipes/workflow-scenario-map.md)
cover constrained replay and sampled diagnostics. See also the separate
[JSON example for named outputs](recipes/named-outputs.md).
Use [NumPy](site/content/en/guides/sugeno-batches.md) for supported Sugeno
batches. Add `sklearn` for the [fold-local pipeline](recipes/fuzzy-pipeline.md).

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
