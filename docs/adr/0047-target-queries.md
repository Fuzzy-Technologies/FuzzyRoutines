<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0047 Finite target queries

## Context

A caller may know which input combinations are feasible but need examples
whose output lies in a given band. [ADR-0037](0037-sampled-rule-audit.md)
defines finite scalar observations, including failures and repeated inputs.

## Decision

Validate the whole source before scanning a prefix. Reject declarations above
`maxEvaluations` before expanding a grid, even when the requested prefix is
short. Reuse the audit's axis order, dataset IDs and failure categories.
For each scalar output record the nonnegative distance to the closed target
interval. Compare exact ratios of recorded values to an inclusive absolute
margin in output units. The caller chooses any allowance for numerical
integration error.

Cap retained witnesses separately. The audit visits at most `scanLimit`
rows, defaulting to `maxEvaluations`. Replay the first `maxMatches` hits,
or all hits if fewer, with the public scalar method and identical settings.
Reject a replay that changes the output or firing strengths. This bounds
the additional evaluations without limiting internal quadrature work.

## Consequences

The caller supplies deterministic models and the feasible set. Report
attempted rows, successful coverage, audit failures, total hits and omitted
witnesses separately. A failure-free exhaustive scan with no hits establishes
absence only on that finite source under the specified policy. Skipped
coordinates, failed rows and continuous regions remain unresolved.
No changes to scalar inference or project serialization are required.
