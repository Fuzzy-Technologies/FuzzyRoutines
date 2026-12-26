<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Practical fuzzy workflow map

This map fixes the ten scenarios for [Feature #368](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/368).
Every input below is synthetic. Several are reused from the linked executable
guides, which contain the full models. Other rows specify small reference cases
for future recipes. The expected outputs are acceptance anchors. Membership grades express
compatibility with defined criteria. The monitoring and risk examples
illustrate model behavior. Operational security and financial predictions
require independent validation.

[Русский](workflow-scenario-map.ru.md)

[Run workflows 1–6 in JSON or YAML](portable-workflows.md)

| Workflow                             | Capability and reference                                                                                                                                     | Synthetic input and expected result                                                                                                                                                            | Figure or report                                                                                                                                                         |
|--------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 1. Measurement levels                | [Scalar linguistic scale][temperature]                                                                                                                       | At 24 °C, `Comfort = 2/3` and `Warm = 1/8`; select `Comfort`. Keep both grades.                                                                                                                | Mark the measurement on both membership curves.                                                                                                                          |
| 2. Risk scoring                      | [Fuzzification with abstention][severity]                                                                                                                    | A severity index of 65/100 yields `Moderate = 0.4`. At a minimum confidence of 0.45 the policy returns no match and retains the grades.                                                        | Show grades beside the threshold. This is a policy illustration for an input score.                                                                                      |
| 3. Alert triage                      | [Directed fuzzy difference][alert]                                                                                                                           | At 100 °C, warning grade 1 and critical grade 0.5 yield warning-without-critical grade `min(1, 1 − 0.5) = 0.5`.                                                                                | Plot warning, critical and residual curves. This illustrates queue triage for a synthetic monitor.                                                                       |
| 4. Fan control                       | [Mamdani activation, aggregation and centroid][inference]                                                                                                    | Normalized thermal demand 0.25 fires two ramp rules at 0.75 and 0.25. Min activation and max aggregation give centroid `37/96`, or about 38.54% of a normalized duty range.                    | Shade the aggregate and mark its centroid. Treat the result as an illustrative command before plant constraints.                                                         |
| 5. Multicriteria scoring             | [Sugeno with explicit weights][inference]                                                                                                                    | Criteria 0.25 and 0.75 give antecedent grades 0.75 and 0.25 in the two-rule example. Weights 0.5 and 1 give normalized strengths 0.6 and 0.4; consequences 0.2 and 0.625 give `0.37`.          | Show the two contributions. The value is a model-defined score.                                                                                                          |
| 6. Sensor quality                    | [Grade combination][sensors]                                                                                                                                 | If 80 °C and 10 mm/s give criterion grades 0.5 and 0.75, a minimum policy gives 0.5 and a product policy gives 0.375.                                                                          | Show the input grades and both outputs. The grades express fit to chosen criteria, not calibration or failure rates.                                                     |
| 7. Bulk labelling                    | [Explicit NumPy batch fuzzification][batch]                                                                                                                  | Historical-scale inputs `[0, 0.3, 0.5, 0.7, 1]` select `[Min, Low, Med, High, Max]` in row order.                                                                                              | Show per-row grades and label masks. [Batch file transport #391][batch files] is in [develop, PR #484][combined workflows].                                              |
| 8. Neural preprocessing and decoding | [Fixed encodings and held-out example][neural]                                                                                                               | Synthetic inputs `(0.37, 0.63)` give reference score `0.4795`, which encodes to the `Med` centroid 0.5. The fixed decoder maps a reference prediction of 0.4705 to `Med`.                      | Show input encoding and output decoding. The numeric prediction is a recorded witness, not a cross-environment training target.                                          |
| 9. Rule diagnosis                    | [Scalar inference trace][inference] in 2.1.0 and [structural inspection][rule diagnostics guide] in the 2.2 candidate.                                       | Two differently named rules with the same antecedent, consequent and unit weight both fire at 0.75. `InspectRules` identifies the pair as `duplicate_rule`.                                    | Mark both rule names. Partial overlap alone does not imply a conflict. [Diagnostic export #410][diagnostic export] is planned.                                           |
| 10. Project and figure reuse         | [Figure script][figures] in the 2.1.0 source. [Project restore][project restore] and [headless plot export][plot export] are available in the 2.2 candidate. | Restore a fixture containing the [historical scale][scale]. At `x = 0.2` the restored model should still select `Low` at 0.5. A display-only palette change should leave all grades identical. | Compare grades before and after restoration. Rendering that palette through [project-driven figures #395][project figures] is in [develop, PR #484][combined workflows]. |

Workflows 1–6 and the NumPy path in workflow 7 run with the published
[2.1.0 release][published]. Workflow 8 and the figure scripts use the matching
source examples. The neural example requires PyTorch and keeps its split and seeds
fixed under [ADR-0019](../adr/0019-optional-neural-integration-example.md).
The 2.2 work on develop includes the [installed calculator][installed CLI],
project restore and structural inspection. The [integration in PR #484][combined workflows]
adds batch input and project plots. The integrated recipes target 2.2.

## Consumer questions

Run the commands from the repository root with a matching installation. Compare
floating-point values with absolute tolerance `1e-12` unless noted.

| Question and workflow                                   | Minimal executable reference                                                                                                                                                                                                         | Assumption and check                                                                                                                                                                                                                                                                                                                                                                                | Target status                                                                                                                                  |
|---------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| Multifactor scoring and weighted decisions (2, 5)       | `python -I research/factor_bounds.py` ([experiment][factor study])                                                                                                                                                                   | Four freely varying grades in `[0, 1]`, fixed nonnegative weights summing to one, and a maximum that makes the critical condition a floor. `(W, T, S) = (0.60, 0.80, 0.80)` gives `High`, and `(0.46, 0.20, 0.46)` gives `Med`. Equal grades of 0.5 give a branch tie. Zero total weight raises `ValueError`.                                                                                       | Public operators in 2.1.0, runnable study on develop, [#417][scalar recipes] recipe planned.                                                   |
| Hierarchical inference (4, 5)                           | `cooling` and `fanFraction` in the same [experiment][factor study]                                                                                                                                                                   | The first stage passes cooling demand `0.90` to the second. The command is `max(0.90, 0.35) = 0.90`, with demand, floor and command all expressed as fractions of fan capacity. A missing required grade under the reject policy raises `ValueError`. [#426][named outputs] describes parallel named outputs.                                                                                       | Runnable scalar composition on develop, [#417][scalar recipes] recipe planned.                                                                 |
| Missing inputs and interval estimation (2, 5)           | `incomplete` in the [experiment][factor study] and [ADR-0035][bounds ADR]                                                                                                                                                            | At `(0.8, ?, 0.5, 0.2)` the observed weight is 0.75. The missing grade can vary freely in `[0, 1]` and the continuous score is monotone in that grade. The attained bounds are `W ∈ [0.45, 0.70]`, `T ∈ [0.50, 0.80]`, `S ∈ [0.50, 0.80]`. Reject raises `ValueError` and abstention returns no score. These are possible scores under the declared model.                                          | [#470][bounds study] retained the recipe approach, [#417][scalar recipes] recipe planned.                                                      |
| Sensitivity and model comparison (4, 5)                 | Match `first` and `second` in the [experiment][factor study] to the [#468 comparison][method comparison]. For sensitivity, compare `first` with `perturbed`.                                                                         | Compare plain weighting and a critical floor on identical factors. With other factors fixed, `b: 0.60 → 0.50` changes `S: 0.80 → 0.75`. The critical branch wins at both samples. A sweep reports sampled sensitivity.                                                                                                                                                                              | Two-point study on develop, [#468][method selection] guide in [develop, PR #484][combined workflows], [#418][advanced recipes] sweep planned.  |
| Explainable decisions (2, 5, 9)                         | [#404 draft scale example][weak example], the [experiment][factor study] and the [inference snippets][inference]                                                                                                                     | At `x = 0.17136488563972438`, `Min` wins with confidence about `0.0018154086996311112` and margin over `Low` about `0.0007804571387834477` (tolerance `1e-14`). A threshold of 0.1 clears the selection and retains every grade. Use the score's active branch and the inference rule contributions to explain the corresponding outputs.                                                           | Inference traces in 2.1.0, [#404][weak winner] in draft, [#417][scalar recipes] scoring explanation planned.                                   |
| Batch evaluation and reproducible configuration (7, 10) | [NumPy batch example][batch] and `python -I -m fuzzyroutines infer --project docs/schemas/config-v1/fixtures/valid-project.json --evaluation quarter --explain` ([CLI checks][replay checks] and [project controls][project checks]) | Compare scalar and NumPy fuzzification of the same computed scores in input order, including every grade and separate tie and no-match probes. The project fixture separately replays the scalar Sugeno case at `risk = 0.25` with result `0.296875`, rule strengths `0.875` and `0.125`, and the original trace. An unknown scenario ID fails. Use scalar fuzzification when NumPy is unavailable. | Fuzzification with `[numpy]` in 2.1.0, JSON replay with `[config]` in the 2.2 candidate, integrated [#418][advanced recipes] evidence planned. |

[Scientific and locale review #419][recipe review] tracks final links and
execution of both locales.

[temperature]: ../site/content/en/guides/temperature.md
[severity]: ../site/content/en/guides/risk.md
[alert]: ../site/content/en/guides/alarm.md
[inference]: ../site/content/en/guides/inference.md
[sensors]: ../site/content/en/guides/sensors.md
[batch]: ../site/content/en/guides/numpy-batches.md
[neural]: ../site/content/en/guides/neural-integration.md
[figures]: ../site/content/en/guides/figures.md
[scale]: ../site/content/en/guides/universal-fuzzy-scale.md
[rule diagnostics guide]: ../site/content/en/api/modern/rule-diagnostics.md
[plot export]: ../site/content/en/guides/plot-export.md
[project restore]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/387
[project figures]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/395
[installed CLI]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/390
[batch files]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/391
[diagnostic export]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/410
[scalar recipes]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/417
[advanced recipes]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/418

[published]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/releases/tag/v2.1.0
[factor study]: ../../research/factor_bounds.py
[named outputs]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/426
[bounds ADR]: ../adr/0035-multifactor-scoring.md
[bounds study]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/470
[method comparison]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/ce266ad921775820ff622f36f86e1087adf296fd/docs/site/content/en/guides/which-method.md
[method selection]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/468
[weak example]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/6b0990e47163e7e4db1234cc2a6398135d5b3824/examples/scale_design.py
[weak winner]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/404
[replay checks]: ../../tests/test_cli_json.py
[project checks]: ../../tests/test_config_project.py
[recipe review]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/419
[combined workflows]: https://github.com/Fuzzy-Technologies/FuzzyRoutines/pull/484
