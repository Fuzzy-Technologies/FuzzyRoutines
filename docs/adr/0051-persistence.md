<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0051 Persistence and ordered phases on a sampled clock

## Context

A weighted share discards order. Four consecutive highs and four alternating
highs among eight readings have the same prevalence. The caller also needs
to know when grades changed and which readings support a complete pattern.

## Decision

Reuse `GradeObservation` and pair every source position with a finite numeric
timestamp in one caller-defined unit. Require strictly increasing times.
Reject ties and reversals so no implicit sort or tie break changes the record.
Repeated sample IDs are labels and positions distinguish them.

A qualifying run includes both observed endpoints. Elapsed duration is the
last timestamp minus the first. A singleton has zero duration. Each missing
or ineligible row and each step above the chosen maximum gap breaks continuity.
The caller selects the threshold, whether equality counts, minimum sample
count and minimum elapsed duration. Report signed changes only on adjacent
supported rows, even if neither belongs to a retained run.

An ordered pattern has one grade channel and an exact positive row count per
named phase. Check only the required channel at each position. The phase
spans are consecutive and disjoint within a match. Enforce the gap limit
across their boundaries too. Emit complete matches in start order, allowing
different matches to overlap. An iterator avoids retaining all their rows.

## Consequences

The clock records sampled evidence. There is no inferred duration after the
last row or claim about unsampled grades. Runs are maximal within the window
and its final run can grow. Completed phase matches remain valid under
appending. The caller owns eligibility, phase definitions and window selection.
Relative quantification, scalar inference and project serialization stay
unchanged.
