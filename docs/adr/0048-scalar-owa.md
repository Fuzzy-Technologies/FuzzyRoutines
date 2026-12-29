<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0048 Scalar ordered weighted averaging

## Context

[Task #560](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/560)
adds scalar OWA following [Yager (1988)](https://doi.org/10.1109/21.87068).
The operator expresses a preference for ranks in a complete batch of grades.
[ADR-0035](0035-multifactor-scoring.md) describes the separate use of
factor-specific weights and evidence when a grade is unavailable.

## Decision

Require a complete, nonempty sequence of unique named grades in $[0,1]$.
IDs are exact integers or nonblank strings. Require one finite nonnegative
weight per rank. Sort the grades descending and sum the products of the grades
and their corresponding normalized rank weights. Sorting costs $O(n\log n)$
comparisons, and the rank trace uses $O(n)$ records. Arithmetic costs depend
on the sizes of the exact ratios.

Use exact ratios for grade comparisons, weight normalization and all reported
products and sums. A rational weight vector must sum to one exactly. For a
vector containing floating reals, allow an absolute mass deviation of at most
$2^{-52}$ from one. Divide by the exact supplied mass so the effective weights
sum to one. Record the supplied weights, supplied mass and effective weights.
Applications can explicitly round the final exact ratio when needed.

An exact tie keeps the input order for rank provenance. The total weight of
the occupied ranks and their contribution to the value are invariant within
each grade group. Reordering tied inputs can change the weight and contribution
displayed for an individual factor without changing the group or scalar
contribution. Treat factor-level contributions inside a tie as rank assignments.

## Boundaries

An unavailable grade leaves the declared rank set incomplete. Resolve inputs
upstream or explicitly select a different factor set with its own rank weights.
Validation requires a supplied grade even at zero-weight ranks. Apply the
named-factor coverage and imputation policies of
[Task #554](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/554)
before preparing inputs to OWA.

Portable inputs can encode each grade and weight as integer numerator and
positive denominator. Keep factors in a sequence to preserve tie order and the
distinction between integer and string IDs. Validate the reconstructed inputs
on replay. The project schema and the existing scalar inference and norm APIs
retain their current contracts.
