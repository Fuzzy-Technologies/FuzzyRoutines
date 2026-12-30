<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Similar outputs, different rule evidence

`FindSimilarOutputs` searches a [rule audit](rule-audits.md) for pairs with
similar scalar outputs and different [recorded evidence](rule-evidence.md).
One matching pair can show exactly what a scalar summary leaves out.

## Two shapes, one centroid

Input $x$ selects the outer or inner triangles. The model clips each output
triangle at its rule's effective firing strength and takes the maximum.
The table lists the weights in rule order after firing.

| ID | x   | Left | Right | Center | Area | Centroid |
| -- | --: | ---: | ----: | -----: | ---: | -------: |
| A  | 0   | 1/2  | 1/2   | 0      | 3/2  | 1        |
| G  | 2   | 0    | 0     | 0      | 0    | —        |
| B  | 4   | 0    | 0     | 1      | 1    | 1        |

[![A has two plateaus of height 0.5 at −2 and 4. B has one peak of height 1 at 1. Both dashed centroid lines pass through 1.](../../assets/figures/similar-outputs.svg)](../../assets/figures/similar-outputs.svg)

Each unit-radius triangle clipped at height $h$ has area $2h-h^2$.
In A the two areas are $3/4$ each, giving the centroid
$C=(-2\cdot3/4+4\cdot3/4)/(3/2)=1$. In B the triangle is symmetric about
$1$. At this very coordinate the aggregate membership is zero in A and one
in B. The centroid loses both the distribution of support and its total area.
The shapes have disjoint support, so the area between them is $3/2+1=5/2$.
Here the half-unit grid captures every corner. Other grids can miss features.

The example generates the linked SVG in memory directly from the recorded
samples. The common axes show the output coordinate $y$ and grade $\mu$.

```python
from fractions import Fraction
from html import escape

from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    SNormPolicy, ScalarFuzzySet, TNormPolicy, Triangle,
)
from fuzzyroutines.inference import (
    FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, TermCondition,
)
from fuzzyroutines.rule_audits import AuditRules
from fuzzyroutines.similar_outputs import FindSimilarOutputs, SimilarOutputReport


def Variable(name, low, high, radius, peaks):
    """Build unit-height triangular terms on a closed interval."""

    universe = ContinuousUniverse(low, high, True, True)

    return FuzzyVariable(name, tuple(
        LinguisticTerm(label, ScalarFuzzySet(universe, Triangle(x - radius, x, x + radius)))
        for label, x in peaks
    ))


source = Variable("x", -2, 6, 2, (("outer", 0), ("inner", 4)))
target = Variable("y", -3, 5, 1, (("L", -2), ("C", 1), ("R", 4)))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
outer = TermCondition("x", "outer")
model = MamdaniModel((source,), target, (
    MamdaniRule("left", outer, "L", Fraction(1, 2)),
    MamdaniRule("right", outer, "R", Fraction(1, 2)),
    MamdaniRule("center", TermCondition("x", "inner"), "C"),
), policy, policy.conjunction, policy.disjunction)

rows = (("A", {"x": 0}), ("G", {"x": 2}), ("B", {"x": 4}))
audit = AuditRules(model, dataset=rows, integrationDomain=IntegrationDomain(-3, 5), absoluteTolerance=1e-12)
report: SimilarOutputReport = FindSimilarOutputs(model, audit, modelId="peaks/v1", sampleCount=17)
assert report.comparedPairs == 1 and not report.scanTruncated
assert report.unavailable[0].sampleId == "G"
pair, = report.matches
assert (pair.left.sampleId, pair.right.sampleId) == ("A", "B")
assert pair.outputDistance <= 1e-12
assert pair.sampledAggregateL1 == Fraction(5, 2)
assert pair.maximumSampledGradeDifference == 1


def Panel(trace, shift, color):
    """Project the recorded nodes onto the same axes in both panels."""

    points = " ".join(
        f"{54 + 40 * (y + 3):.0f},{184 - 120 * grade:.0f}"
        for y, grade in zip(trace.samplePoints, trace.aggregateGrades, strict=True)
    )
    ticks = "".join(f'<text x="{54 + 40 * (y + 3)}" y="209">{y}</text>' for y in (-3, -2, 1, 4, 5))

    return f"""<g transform="translate({shift} 0)">
<text x="214" y="32" font-weight="bold" fill="{color}">{escape(str(trace.sampleId))} · x = {trace.inputs[0][1]} · C = {trace.output:g}</text>
<path d="M54 64H374 M54 124H374" stroke="#9eacbd" stroke-dasharray="3 4"/>
<path d="M54 52V184H386" fill="none" stroke="#243754" stroke-width="2"/>
<polygon points="{points}" fill="{color}" fill-opacity=".16"/>
<polyline points="{points}" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"/>
<path d="M214 48V184" stroke="#582397" stroke-width="2" stroke-dasharray="6 4"/>
<text x="28" y="44">μ</text><text x="28" y="70">1</text>
<text x="28" y="130">0.5</text><text x="28" y="190">0</text>
{ticks}<text x="400" y="190">y</text></g>"""


svg = f"""<!-- SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0 -->
<svg xmlns="http://www.w3.org/2000/svg" width="840" height="226" viewBox="0 0 840 226"
 role="img" aria-labelledby="title description">
<title id="title">A, B · C = 1</title>
<desc id="description">A: μ(-2) = μ(4) = 0.5, μ(1) = 0. B: μ(-2) = μ(4) = 0, μ(1) = 1.</desc>
<rect width="840" height="226" fill="white"/>
<g fill="#243754" font-family="sans-serif" font-size="17" text-anchor="middle">
{Panel(pair.left, 0, "#005580")}
{Panel(pair.right, 420, "#984020")}
</g></svg>
"""
```

## Read the search limits

Use the original deterministic model. The audit records its settings and
rule IDs but cannot establish model identity. The search checks replayed
outputs and firing strengths for similar pairs. It skips pairs involving
unavailable rows, retaining those rows in `unavailable`. A and B can be
compared across G because this query makes no claim about the path between them.

The audit supplies an absolute tolerance in output units and a dimensionless
relative tolerance. Each pair must satisfy
$|a-b|\leq\max(t_\mathrm{abs}, t_\mathrm{rel}\max(|a|,|b|))$.
With absolute tolerance one and relative tolerance zero, pairs $(0,1)$ and
$(1,2)$ qualify by distance but $(0,2)$ does not. No groups are inferred.

Pairs follow lexicographic source order without sorting by distance.
The search visits $(0,1)$,
$(0,2)$ and so on, skipping unavailable rows. Check `scanTruncated` even
if the match list is empty. When true, the comparison limit stopped the
search and the unexplored suffix may contain matches. `matchesTruncated`
means that additional matches were found but omitted from the list.
The scan needs linear storage for row references and output ratios plus
the retained traces. It never builds the full list of candidate pairs.

::: fuzzyroutines.similar_outputs
    options:
      members:
        - FindSimilarOutputs
        - SimilarOutputReport
