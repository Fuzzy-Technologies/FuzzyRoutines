<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0042 Portable named output compositions

## Context

[ADR-0034](0034-named-model-composition.md) defines independent, named scalar
outputs with an explicit input routing and failure policy. Applications need
to exchange bindings as data and evaluate or visualize the selected outputs
using the installed calculator. Model and project v1 envelopes must keep
their established meanings and validators.

## Decision

Composition v1 is a separately versioned JSON envelope. Its `kind` is
`composition`, its own `schemaVersion` is `1`, and its `project` member is a
complete inline project with `kind: "project"` and the project's own
`schemaVersion: 1`. Version numbers are dispatched by envelope kind. Adding a
future composition version requires explicit support. The v1 model and
project schemas do not accept this envelope.

The root also declares `failurePolicy` and an ordered array `outputs`. Each
output has `id`, `model` and a map `inputs`. `model` is an exact ID in the
inline project's models. `inputs` binds every source model wire input ID
exactly once to an external ID. The runtime binding order comes from the
source model. Local case-sensitive identifiers use the existing ASCII ID
grammar. Unknown members, duplicate output IDs and invalid references fail
closed. There are no external file references, composition nesting, or
outputs routed as inputs to other components. The same 1 MiB, 65,536-node,
96-container and 64-node antecedent limits apply to composition JSON. The
runtime composition validates its 64 outputs, 256 distinct external inputs
and 4,096 binding pairs limits. Draft rule strings still require their own
opt-in project codec and are excluded from composition v1.

Loaded Mamdani components keep their configured centroid settings. Without
one, their output is an aggregate with an ordinary rule trace and no scalar
value. Configured geometric Mamdani methods fail explicitly because the
in-memory composition's output binding does not represent that selector.
Sugeno keeps its native weighted average. Any future extension of scalar
output selection requires a contract change at the relevant layer.

The `compose` command is the opt-in decoder entry point. Its JSON result
retains output and source model IDs, the wire input routes, declared result
order, scalar values, and the same rule and membership trace as existing
single-output inference. Under `per-output`, it records the scalar error
category without synthetic results. Under `fail-fast`, it emits the first
failed output ID to stderr with the calculator's evaluation exit status.
Input prevalidation always applies to the complete composition.

`compose --export` writes canonical complete envelope JSON to stdout without
model evaluation. The exported envelope is validated as a whole before being
returned. `compose --plot-output ID --output PATH` invokes the existing rule
renderer for one explicitly identified component using the same scoped input
binding. The figure title names the output and its source model. Existing
format and overwrite checks apply. No file is written by a composition
invocation unless a diagram destination is explicitly supplied.

## Evidence

The [fan and alert example](../../examples/fan_alert_composition.json)
composes a Mamdani centroid and Sugeno score over a shared normalized thermal
coordinate and one independent load. The CLI tests verify canonical export,
source identities, existing single-output trace parity, paired failure
policies, embedded parser limits and the labels emitted by the SVG renderer.
