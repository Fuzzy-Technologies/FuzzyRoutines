<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Compute a fan duty and an alert score from shared inputs

[Русский](named-outputs.ru.md)

The [fan and alert example](../../examples/fan_alert_composition.json) uses
two existing scalar models. Both read `thermal`. The alert model also reads
`load`. At `thermal=0.25` and `load=0.75`, the fan's Mamdani centroid is
$37/96$ within absolute quadrature tolerance $10^{-10}$. The alert's Sugeno
score is $0.6(0.2)+0.4(0.625)=0.37$ within $10^{-12}$. Both outputs are
normalized fractions.

```mermaid
flowchart LR
    T["thermal = 0.25"] --> F["fan · Mamdani"]
    T --> A["alert · Sugeno"]
    L["load = 0.75"] --> A
    F --> D["fanDuty = 37/96"]
    A --> S["alertScore = 0.37"]
```

Install the `config` extra for this calculator command. The first call
prints a calculator result record. Its `outputs` array keeps declaration
order and names the output, source model, input bindings and scalar trace
on each success. For the fan, the ordered firing strengths are `0.75` and
`0.25`. For the alert they are `0.375` and `0.25`, which normalize to `0.6`
and `0.4`.

```bash
fuzzyroutines compose --project examples/fan_alert_composition.json --input thermal=0.25 --input load=0.75
fuzzyroutines compose --project examples/fan_alert_composition.json --export > composition.json
fuzzyroutines compose --project composition.json --input thermal=0.25 --input load=0.75
```

The export is canonical JSON for the complete composition and can be reopened
in a fresh invocation. Use `--export` without observations. The command
prints the export to stdout, so you choose whether to save it.

## Composition v1

The JSON envelope declares `kind: "composition"`, `schemaVersion: 1`, a
`project` containing a complete inline v1 `project` object, an ordered
`outputs` array and `failurePolicy`. Each output has `id`, `model` and a
complete `inputs` mapping from its source model's local wire input IDs to
external IDs. References resolve only to scalar models in the inline
project. Composition IDs are case-sensitive. Distinct bindings can share an
external coordinate explicitly. Every declared external input is required
exactly once when invoking `compose`.

Mamdani uses its configured centroid or reports `method: "fuzzy-set"` with
a null scalar and an ordinary rule trace. Composition v1 rejects a source
with a configured geometric defuzzifier. Sugeno uses the existing normalized
weighted average. Composition v1 uses JSON. The separate v1 model and
project codecs continue to use their existing formats.

With `per-output`, a failed component has an `error` record and evaluation
continues, returning exit `0` with the full ordered report. With `fail-fast`,
the first scalar failure gives exit `4` and names the failed output on
stderr. Document errors use exit `3`. Missing, extra or duplicate observation
bindings use exit `2` before evaluating any component.

## Draw the selected source model

Install the `plot` extra to render a rule contribution diagram. Select a
named output and provide a new destination. The figure title identifies both
the output and its source model, for example `Output fanDuty · model fan`.
The renderer uses that component's normal scalar method and rule IDs.

```bash
fuzzyroutines compose --project composition.json --input thermal=0.25 --input load=0.75 \
  --plot-output fanDuty --output fan-duty.svg
fuzzyroutines compose --project composition.json --input thermal=0.25 --input load=0.75 \
  --plot-output alertScore --output alert-score.svg
```

The [automated check](../../tests/test_cli_composition.py) round-trips the
whole envelope, compares scalar traces and verifies the visible SVG labels.
