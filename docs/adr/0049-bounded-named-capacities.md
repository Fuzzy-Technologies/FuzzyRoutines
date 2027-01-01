<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0049 Bounded capacities on named criteria

A capacity on a finite, nonempty named set $N$ is monotone under inclusion.
Normalization fixes $\mu(\varnothing)=0$ and $\mu(N)=1$. Preserve the given
criterion order for exported coefficient rows and identify subsets by their
names. An explicit table provides all subsets and proves monotonicity on
each cover, $\mu(A)\leq\mu(A\cup\{i\})$ for $i\notin A$. Transitivity gives
all inclusion relations. Allocation is limited to 12 criteria and 4,096
table entries before computing or expanding the power set.

For a 2-additive Möbius representation, store one singleton per criterion
and the supplied unordered pairs. Its marginal for adding criterion $i$ to
$A$ is $m_i+\sum_{j\in A}m_{ij}$. The smallest marginal chooses exactly the
negative incident terms. Checking that sum for each criterion therefore
establishes monotonicity in $O(n+p)$ arithmetic operations for $n$ criteria
and $p$ supplied pairs. Canonicalizing pair order costs up to $O(p\log p)$
time. Storage is bounded by 10,000 criteria and 100,000 pair rows.

All checks and values use exact ratios of the supplied scalars. Explicit
endpoints must equal zero and one. Pair mass defaults to an exact unit-sum
requirement. A caller may explicitly allow an absolute normalization tolerance
below one. Accepted positive mass within that tolerance divides every
coefficient uniformly, preserving every marginal's sign. Monotonicity is
checked exactly, including zero marginals.

The sparse form evaluates a subset in $O(|A|+p)$ operations. Conversion to
an explicit table first checks the explicit limit. The bounded expansion
uses $O((n+p)2^n)$ time and $O(n2^n)$ temporary space for named subsets and
cover checks. Choquet evaluation and parameter elicitation build on these
validated representations in separate tasks. [Grabisch, *Fuzzy Measures and
Integrals in Multicriteria Decision Analysis*](https://doi.org/10.1002/9780470400531.eorms1087)
