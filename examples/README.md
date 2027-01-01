<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Runnable FuzzyRoutines examples

Start with [scalar inference](inference.py). From the repository root, run
this with CPython 3.13 or 3.14. The JSON shows a Mamdani centroid of about
`0.385417`, a zero-order Sugeno result of `0.35` and a first-order result of `0.25`.

```console
python -m examples.inference
```

Rows marked **None** use the scalar core. For an optional extra, install the
named extra from this checkout in your Python environment. For example,
`python -m pip install ".[config,yaml]"` enables the YAML commands.
Rows marked **Installed core** use `python -m pip install .` and run with `-I`
to load the installed package.

## Memberships and inference

| Example                                                                                                                                                                        | What it shows                                      | Extras         | Run from the repository root                                                   | Expected result                                                                                                           |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------- | -------------- | ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| [Temperature](guide.py)<br><img src="../docs/site/content/en/assets/figures/temperature.svg" width="80" height="80" alt="Overlapping comfortable and warm temperature grades"> | Classify a temperature.                            | None           | `python -m examples.guide --scenario temperature`                              | At 24 °C, `Comfort` wins with grade 2/3 and `Warm` is 0.125.                                                              |
| [Inference](inference.py)                                                                                                                                                      | Compare Mamdani and Sugeno.                        | None           | `python -m examples.inference`                                                 | Three scalar results and firing strengths `[0.75, 0.25]`.                                                                 |
| [Defuzzification](defuzzification.py)                                                                                                                                          | Compare five scalar methods on three shapes.       | None           | `python -m examples.defuzzification`                                           | Asymmetric centroid ≈ `0.420455`, bisector `0.40625`.                                                                     |
| [Scale design](scale_design.py)                                                                                                                                                | Compare three scales and abstention policies.      | None           | `python -m examples.scale_design`                                              | The historical weak match selects `Min`. The `0.1` cutoff abstains.                                                       |
| [Scale fitting](scale_fitting_comparison.py)                                                                                                                                   | Compare fitted, expert and uniform scales.         | None           | `python -m examples.scale_fitting_comparison`                                  | Three sets of held-out and shifted outcomes. Each flags one shifted reading outside the range.                            |
| [Rule disagreement](rule_conflict.py)                                                                                                                                          | Inspect overlapping, inactive and divergent rules. | None           | `python -m examples.rule_conflict`                                             | No firing at `0`, agreement at `0.25` and a reported disagreement at `0.75`.                                              |
| [Agent recipe](agent_recipe.py)                                                                                                                                                | Classify a score with an installed package.        | Installed core | `python -I examples/agent_recipe.py --expect-version 2.2.dev0 --scenario risk` | Risk score `75` maps to coordinate `0.75` and term `High`. Use the installed distribution version for `--expect-version`. |

## Workflows and saved inputs

| Example                                                 | What it shows                                        | Extras            | Run from the repository root                                                                                                                                          | Expected result                                                  |
| ------------------------------------------------------- | ---------------------------------------------------- | ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| [Workflows](workflows.py) · [JSON](workflows.json)      | Combine grades and constrain a fan request.          | `config`          | `python -m examples.workflows`                                                                                                                                        | The raw request `0.625` is limited to `0.5`.                     |
| [Advanced workflows](advanced_workflows.py)             | Compare batch labels and replay a saved model.       | `config`, `numpy` | `python -m examples.advanced_workflows --numpy`                                                                                                                       | `numpyVerified` is `true` and replay retains the command `0.5`.  |
| [Fan evaluation](workflows.yaml)                        | Replay a saved Mamdani input from YAML.              | `config`, `yaml`  | `python -m fuzzyroutines infer --project examples/workflows.yaml --evaluation fan`                                                                                    | Centroid ≈ `0.385417`.                                           |
| [Calculator project](calculator.yaml)                   | Replay a weighted Sugeno score from YAML.            | `config`, `yaml`  | `python -m fuzzyroutines infer --project examples/calculator.yaml --evaluation score`                                                                                 | Score `0.37` and both rule contributions.                        |
| [Named outputs](fan_alert_composition.json)             | Reuse the thermal input across fan and alert models. | `config`          | `python -m fuzzyroutines compose --project examples/fan_alert_composition.json --input thermal=0.25 --input load=0.75`                                                | `fanDuty` ≈ `0.385417` and `alertScore` = `0.37`.                |
| [Rule audit project](rule_audit_project.json)           | Find sampled violations for the minimum conjunction. | `config`          | `python -m fuzzyroutines diagnose --project examples/rule_audit_project.json --model minimum --axis x=0:1:9 --axis y=0:1:9 --direction x=nonincreasing --format text` | 81 samples and 6 violations in 72 adjacent `x` pairs.            |
| [Defuzzification project](defuzzification_project.json) | Replay a saved bisector model.                       | `config`          | `python -m fuzzyroutines infer --project examples/defuzzification_project.json --model bisector --input load=0.5`                                                     | Bisector `0.40625`.                                              |
| [Scale plot project](scale_design_project.json)         | Render a named chart from a saved scale.             | `config`, `plot`  | `python -m fuzzyroutines plot --project examples/scale_design_project.json --plot historical --output historical.svg`                                                 | Creates `historical.svg` and prints its path and format as JSON. |

## Migration

| Example                                                           | What it shows                               | Extras | Run from the repository root                            | Expected result                                                       |
| ----------------------------------------------------------------- | ------------------------------------------- | ------ | ------------------------------------------------------- | --------------------------------------------------------------------- |
| [Historical compatibility](migration/historical_compatibility.py) | Use the historical facade.                  | None   | `python -m examples.migration.historical_compatibility` | Centroid `0.5` and selected term `Med`.                               |
| [Modern API](migration/modern_supported.py)                       | Use explicit domains and operator policies. | None   | `python -m examples.migration.modern_supported`         | At `0.25`, membership and overlap with the complement are both `0.5`. |
| [Custom membership](migration/custom_membership.py)               | Supply a callable membership function.      | None   | `python -m examples.migration.custom_membership`        | Grade `0.25` at `0.25` and centroid ≈ `0.666667`.                     |

## Batch processing and learning

| Example                                                                                                                                                                                              | What it shows                                                | Extras                                                 | Run from the repository root                                                                              | Expected result                                                                    |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ | ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| [NumPy batches](numpy_batches.py)                                                                                                                                                                    | Evaluate a triangle and classify five inputs.                | `numpy`                                                | `python -m examples.numpy_batches`                                                                        | Triangle grades `[0, 0.5, 1, 0.5, 0]` and membership shape `[5, 5]`.               |
| [Fuzzy pipeline](fuzzy_pipeline.py)                                                                                                                                                                  | Compare raw and fuzzy features fitted within training folds. | `sklearn`                                              | `python -m examples.fuzzy_pipeline`                                                                       | Four folds and `outOfFoldMetrics` for both readouts.                               |
| [Neural CPU example](neural/run.py)<br><img src="../docs/site/content/en/assets/figures/neural-workflow.svg" width="80" height="80" alt="Fuzzy encoding, neural prediction and linguistic decoding"> | Train and compare scalar and fuzzy neural readouts.          | Installed core, [CPU PyTorch](neural/requirements.txt) | `python -I examples/neural/run.py --verify-installed --epochs 30 --samples 90 --output neural-smoke.json` | JSON on stdout and in `neural-smoke.json`, with `scalarAblations` and `gradeHead`. |

For Linux CPU, install PyTorch with
`python -m pip install --index-url https://download.pytorch.org/whl/cpu -r examples/neural/requirements.txt`.
See the [neural guide](../docs/site/content/en/guides/neural-integration.md),
[full-run reference output](neural/reference.json) and
[CI smoke workflow](../.github/workflows/neural-examples.yml). The shorter
command checks execution with fewer samples and epochs than the reference run.
