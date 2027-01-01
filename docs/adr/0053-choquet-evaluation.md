<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0053 Exact scalar Choquet evaluation

## Decision

Evaluate complete finite grades in $[0,1]$ using the named monotone normalized
capacities of [ADR-0049](0049-bounded-named-capacities.md). Inputs use exactly
the capacity criterion IDs. Quantities remain exact ratios, including any
binary floating inputs. An absent grade leaves the requested evaluation
incomplete and requires an explicit upstream decision.

For distinct grades in descending order $t_1>\dots>t_k\ge 0$, let $t_{k+1}=0$
and $A_j=\{i:x_i\ge t_j\}$. The integral is

$$
C_\mu(x)=\sum_{j=1}^k (t_j-t_{j+1})\mu(A_j).
$$

Record one level per exact grade, with equal-grade IDs in capacity order.
Each level reports only its entering IDs. The union through that level gives
its full upper set. This stores each ID once and includes a final zero level
when present. Explicit lookups use the prevalidated twelve-criterion table.
In sparse form, a singleton becomes active at its grade and a pair at its
minimum grade. Accumulate their signed masses at those thresholds before the
descending sweep. This requires $O(n\log n+p)$ operations with $O(n)$ extra
records and leaves the pair representation sparse.

For a two-additive capacity, evaluate the same integral directly as

$$
C_\mu(x)=\sum_i m_i x_i+\sum_{i<j} m_{ij}\min(x_i,x_j).
$$

Summing level widths for a term telescopes to the smallest grade in its
support. This establishes equivalence for every validated signed coefficient
set. The direct evaluator uses $O(n+p)$ time and term records within the
capacity size limits. Report the singleton and interaction totals separately.

## Interpretation and boundaries

Increasing any grade increases the corresponding upper sets by inclusion, so
monotonicity of the capacity gives monotonicity of the integral. The integral
of a common grade equals that grade by normalization. Together these facts
bound any result between the minimum and maximum grades. When all pair terms
vanish, the direct sum is the additive weighted mean. For a symmetric capacity,
consecutive capacity differences by coalition size give descending OWA weights.

Use elicited judgments about coalitions of criteria when choosing a capacity.
The pair coefficients describe the supplied model's redundancy or complementarity.
They carry through to signed contributions via the pair minimum. A coefficient
is a model preference and a contribution describes one evaluation. Correlation
and causal effects are separate claims that require their own evidence.

The additive case can use interval bounds for nonnegative weighted means when
the intervals and independence assumptions match the declared inputs.
Interactions require their own monotonicity and admissible-domain argument.
Keep thresholds, imputation and critical-evidence decisions in the caller's
policy. Existing scalar aggregation and inference contracts retain their scope.
