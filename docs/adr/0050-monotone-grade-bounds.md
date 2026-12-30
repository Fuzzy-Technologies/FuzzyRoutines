<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0050 Monotone bounds for compound grade expressions

## Context

[ADR-0035](0035-multifactor-scoring.md) established a partial observed mean
and a separate monotone interaction. [ADR-0046](0046-factor-evidence.md)
defines observed coverage with the original applicable weight denominator.
[Task #556](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/556)
extends that evidence to explicitly declared expressions and admissible
grade intervals.

## Decision

A factor reference returns its grade. A weighted mean uses original
nonnegative weights from applicable factors and requires positive
applicable mass. Binary operations are min, max, product and probabilistic
sum. They compose through a closed expression tree.

Validate at most 64 levels and 4,095 node occurrences before numerical
evaluation. The depth cap leaves headroom for the recursive endpoint trace.
The node cap bounds the size of that trace even when many branches reuse
the same expression object. A depth-first preflight uses an explicit stack
and counts shared subtrees once per occurrence.

On the unit interval, increasing one coordinate by $\delta\ge 0$ increases
the weighted mean by $\delta w_i/W$, where $W>0$. Min and max preserve
coordinatewise order. With the second argument fixed at $y$, product changes
by $\delta y$ and probabilistic sum changes by $\delta(1-y)$. Symmetry gives
the same bounds for the second argument. All these differences are
nonnegative. Composition therefore preserves monotonicity on the unit box.
All supported nodes are continuous in their grade arguments.

The all-lower and all-upper corner evaluations enclose every point of the
declared box. In a Cartesian product of independent grade intervals the
corners are admissible and attain the extrema. Continuity on the segment
joining the corners shows that all intermediate values are attainable.
If the intervals enclose a constrained set, the same result is an outer
bound. Its corner evaluations are retained as evidence and may lie outside
the feasible set. For example, with $y=1-x$ and $x,y\in[0,1]$, the product
can attain at most $1/4$, while the box encloses it by $[0,1]$.

Endpoint evaluation requires a monotonicity argument. For $4x(1-x)$ on
$[0,1]$, both endpoint values are zero, and the maximum is one at $x=1/2$.
The supported tree contains neither arbitrary callbacks nor complement or
subtraction nodes.

## Evidence and unavailable results

An observation fixes its interval. Missing, assumed and overridden grades
use their declared intervals or the full unit interval. An explicit singleton
interval represents a caller assumption and keeps observed coverage intact.
Inapplicable factors are left outside the mean, and referencing one directly
leaves the expression unavailable. A zero-weight factor remains available for
explicit interactions. `abstain` requires an actual observation for every
explicit reference and positive-weight factor used by a mean. An unavailable
result carries its reason distinctly from an evaluated zero.

Return exact corner assignments, expression traces, mean contributions and
the original observed evidence. For an inclusive threshold $t$, the range
certifies the predicate when the lower endpoint is at least $t$. It certifies
the complement when the upper endpoint is strictly below $t$. Otherwise it
leaves the comparison undecided. These endpoints concern declared grade
completions. A downstream evidence policy determines whether to use the result.
