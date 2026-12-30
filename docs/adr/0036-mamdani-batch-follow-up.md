<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0036 Defer bounded Mamdani batching

- Decision for [#407](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/407)
- Preserves [ADR-0017](0017-scalar-fuzzy-rule-inference.md) and
  [ADR-0023](0023-explicit-sugeno-rule-batches.md)

## Original decision

Keep Mamdani inference scalar. Defer a bounded Mamdani batch implementation
until a separate experiment establishes parity and an end-to-end benefit.
`EvaluateSugenoBatch` remains the explicit operation for supported Sugeno
models. Continue to evaluate the shared-input Sugeno variants as separate
public calls for the [#494 baseline](../performance/sugeno-batch-baseline.md).

Sugeno reduces a fixed set of scalar rule consequents per row. Mamdani
aggregates output membership functions and uses adaptive centroid
integration under ADR-0017. Each row can need different integration
points and refinement depth. A dense row-by-grid buffer changes the memory
requirements and a fixed grid changes the centroid contract. The measured
Sugeno costs for model preparation, input conversion, computation and trace
retention do not quantify those Mamdani stages.

A follow-up would need a scalar differential corpus covering domain
boundaries, no firing, zero integrated area and adaptive convergence.
Measure the complete call with the original conversion and trace costs.
Publish error and resource bounds for adaptive scratch and retained
evidence. Compare against identical rows and the same scalar integration
policy.

## Updated decision for ordered rows

The [measured comparison](../performance/mamdani-batch-results.md) permits
ordered chunks that delegate each row to the scalar evaluator. This lifts
the interface deferral for bounded streaming only. Keep adaptive
integration and failure semantics. The throughput criterion failed in 14 of
16 eligible comparisons. The separate clipped profile covers only one model.

## Краткий вывод

Вывод Мамдани остаётся скалярным. Замеры Сугено дают контрольную точку для
[#494](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/494).
Замеры допускают обработку порциями с тем же адаптивным интегрированием.
Общего ускорения не обнаружено.
