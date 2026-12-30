<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0054 Ranking observed target changes

A finite target query supplies the feasible observations and their scalar
outputs. Keep its failure and scan information. Rank every match in the
visited prefix before limiting the returned alternatives. Equal distances
follow source order. The method caps the scan, target verification and final
trace collection separately. [ADR-0047](0047-target-queries.md)

For baseline $x$ and candidate $z$, use the exact weighted distance
$\sum_i c_i|z_i-x_i|/s_i$, where $s_i>0$ has the units of input $i$ and
$c_i\geq0$ weights a change of one scale unit. Record signed input deltas
in original units. A fixed input has the same value in the baseline and
all candidates. Zero cost makes a coordinate irrelevant to distance while
its delta and inference evidence remain available. Closest changes can tie.

Compare the forward scalar and rule traces with those of the baseline.
Keep distance, output residual, and the original-interval crossing separate
from entry into the tolerance band. A complete failure-free scan can identify
a minimum over the declared finite set. With a partial scan or failed rows,
the reported minimum applies only to successful observations already visited.
A failed row can be closer. A sampled result supplies neither a bracket nor
a certificate over unobserved values. The caller defines feasible combinations.
