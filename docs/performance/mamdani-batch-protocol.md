<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->


# Pre-registered limits for Mamdani row evaluation

This is the decision rule for [task 565](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/565),
frozen before collecting timings. Follow the [common measurement protocol](benchmark-reproducibility-protocol.md)
and [ADR-0036](../adr/0036-mamdani-batch-follow-up.md).

## Hypotheses

The control is public scalar `MamdaniModel.Evaluate` with its own adaptive
centroid, ordered results and the same selected traces. Compare a bounded
row iterator using that evaluator, with chunks of 1 and 8 rows at a minimum.
A generic accelerator may replace the adaptive path only if it preserves
that contract. Report the exact geometry of clipped triangles separately,
using PriceGenerator v2.3.311 in an isolated environment on synthetic ratios.
Changing integration policy or omitting evidence disqualifies a speed comparison.

## Acceptance limits

- Require identical input order, failure category, selected trace IDs, terms,
  grades and firings. The bounded scalar path must produce the same floating
  values, including valid zero. For a separate floating algorithm require
  absolute error at most `1e-12` in grades and `1e-9 * domainWidth` in the
  centroid on successful rows. Record the worst input, both values and the
  count of comparisons. No silent substitution for a failed scalar result.
- Cover two rule counts, including at least 16 rules, at least three input
  sizes including singleton and partial chunks, compact output and selected
  traces. Include shoulders, ties, narrow overlaps, empty support, zero area,
  nonconvergence, invalid values and shuffled row identities. Use deterministic
  inputs. Select at most two traces per call in the bounded-memory trial.
- Reject an acceleration claim unless every eligible nontrivial configuration
  at or above 16 rows has at least 1.25 times scalar median throughput
  end to end. No compared singleton may exceed twice scalar median latency.
  Use at least one warm-up and seven measured repetitions, interleaving
  comparable alternatives. Isolate measurement from parallel tests.
- Measure peak allocated bytes separately from timings. Budget 8 MiB of
  temporary Python allocations for the measured models at chunk size up
  to eight. At fixed chunk size and fixed trace count allow at most 1 MiB
  additional scratch as rows grow. Report retained output separately, with
  limits of 4 KiB per compact row plus 256 KiB per selected trace and a fixed
  128 KiB allowance per call. Native arrays need explicit byte accounting.
- Record cold preparation, warm reuse, conversion, aggregation, quadrature,
  trace materialization and total call separately. Instrumented substeps
  may overlap and must never be summed into a synthetic total. Report noisy
  or unavailable measurements and reject unsupported performance claims.

A negative result preserves the scalar path and permits only the explicitly
ordered, bounded interface in [task 567](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/567).
Neither a fixed grid nor a price-specific implementation becomes a default.
