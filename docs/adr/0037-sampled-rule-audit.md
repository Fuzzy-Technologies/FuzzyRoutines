<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0037 Sampled scalar rule audits

## Context

Rule-structure inspection cannot establish which rules fire for actual inputs
or whether a scalar output responds in an expected direction. Arbitrary
membership callbacks and differing fuzzy operators make findings dependent on
the model, scalar output policy and observations supplied by the caller.

## Decision

`AuditRules` evaluates an explicit grid or an ordered dataset, with a cap of
10,000 observations. It uses the existing scalar membership, firing and output
calculations. Sugeno retains its normalized weighted average. Mamdani requires
an explicit output interval and uses centroid or a supported geometric
selector. Firing vectors are retained when established, even on rows without
a scalar result. Model evaluation errors are recorded by category and
unexpected callback exceptions propagate. The scalar inference API keeps its
existing return values and exceptions.

Every axis is measured only between adjacent distinct coordinates in slices
with exactly equal other coordinates. At a repeated coordinate, every row
stays visible and all pairs touching that coordinate are ineligible. A sample
without a result also breaks adjacency. The output-step and tolerance
arithmetic uses exact ratios of recorded values to cover extreme finite
values and make boundary comparisons unambiguous. The largest violating step
uses sorted slice and coordinate order for deterministic tie-breaking.

## Consequences

The immutable report identifies all sampled coordinates, source IDs, operator
settings and output selection. Coverage is restricted to samples with known
firings. Directional evidence is restricted to eligible pairs, with empty
sets reported as insufficient. A clean sampled audit leaves unsampled regions
undetermined and makes no claim about model defaults. Structural diagnostics
remain available independently before a model is constructed.
