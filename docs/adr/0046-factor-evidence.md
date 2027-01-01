<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0046 Factor evidence and partial weighted means

## Context

[ADR-0035](0035-multifactor-scoring.md) established that a partial mean can
match the complete mean while leaving an interaction undetermined. A caller
needs to see how much of the original weight has supporting observations.

## Decision

Keep factor IDs, weights, grades, applicability and provenance together in
ordered, immutable records. Count only applicable observations towards
coverage. Missing, assumed and overridden grades retain their original
applicable weights in the denominator. The caller decides which factors
apply and whether a reading is stale, imputed or overridden.

Require an explicit mean policy. `observed` selects measured grades.
`supplied` also includes assumptions and overrides. `abstain` withholds the
mean unless all positive applicable weight is observed. A missing zero-weight
factor cannot change this mean but remains visible for other calculations.
No applicable weight leaves coverage undefined. No selected weight leaves
the mean undefined. Exact ratios preserve small positive masses and avoid
overflow when summing finite weights.

## Compatibility and serialization

The focused module leaves scalar inference, root exports and the project
schema unchanged. No project serializer or automatic imputation is added.
For portable records, keep a sequence of rows so integer and string IDs
remain distinct. Preserve a missing grade as null, the applicability flag
as a boolean and each fraction as its integer numerator and positive
denominator. Reconstruct the fractions and validate the inputs again.
A calculated mean alone cannot recover coverage or certify any bounds.
