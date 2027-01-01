<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Five phases in ten readings

Can high stress persist without a decline? Compare the `high-up` and
`high-down` cases below. Both have stress $7/8$ throughout. Only the
second has a falling response. Conversely, a high average can coexist
with a longest run of just one point.

The [script](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/examples/temporal_phases.py) and its
[portable fixture](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/examples/temporal_phases.json) need only the core
package. Use a matching installation and checkout. The first command checks
the frozen expectations and prints JSON. The second regenerates the shared
timing diagram in memory and compares it with the saved SVG. Omit `--check`
to write the diagram.

```bash
python -I examples/temporal_phases.py
python -I examples/temporal_phases.py --figures docs/site/content/en/assets/figures --check
```

## Portable inputs and outputs

Version 1 uses ten minute marks, 0 through 9. Each case shares the same
ordered `ids` and `minutes`. Divide `stress8` and `motion8` by eight to get
stress $s$ and signed response $v$. Positive motion encodes an upward grade,
negative motion a downward grade. The signed response is supplied separately
from stress. A pair of JSON nulls marks a missing sample. IDs in `masked`
are warm-up rows. They remain in the coverage denominator.

The `sensor` replay interprets stress as equipment load and motion as
a change in flow. All five phase calculations remain the same. In the
positive case, the two phase names above each block refer to these two
interpretations. The red dashed line marks the inclusive cutoff of 3/4.

[![Ten samples with high load at E and F. Both phase grades in each block reach at least 3/4. With gaps only the last has full support. The lower rows contrast five consecutive highs with isolated highs.](../assets/figures/temporal-phases.svg)](../assets/figures/temporal-phases.svg)

Each two-point block uses the indicated phase grade. For rising stress use
the previous supported minute, including the last point of the prior block.
Without that predecessor the rise is unknown. The first two numeric columns
give raw eighths in the positive case. The grades and scores are fractions.

| ID  | 8s  | 8v     | Phase grade                    | Values   | Q   |
| --- | --- | ------ | ------------------------------ | -------- | --- |
| A B | 0 1 | 0 0    | $1-s$                          | 1, 7/8   | 7/8 |
| C D | 3 5 | 0 0    | $\min(1,\max(0,4\Delta s))$    | 1, 1     | 1   |
| E F | 8 7 | -8 -6  | $\max(0,-v)$                   | 1, 3/4   | 3/4 |
| G H | 5 4 | 0 1    | $1-\mathrm{abs}(v)$            | 1, 7/8   | 7/8 |
| I J | 2 1 | 7 6    | $\max(0,v)$                    | 7/8, 3/4 | 5/8 |

[Prevalence](../api/modern/temporal.md) gives equal weight to eligible
observations. For their mean $p$, this example sets $Q(p)=\max(0,2p-1)$.
A score is withheld below $3/4$ coverage. For example, E and F give
$p=7/8$ and $Q=3/4$. The [phase matcher](../api/modern/persistence.md)
separately requires two adjacent grades of at least $3/4$ per block, a span
of at least one minute and at most one minute between samples, even across
blocks. The match A through J spans nine minutes. The high-stress run E
through F spans one minute. No time is added beyond the last point.

For `incomplete`, A and B are masked. C has no usable predecessor. F and G
are missing. The supported counts by block are 0, 1, 1, 1, 2 out of two.
The last block alone receives a score, $5/8$. The whole stress window has
six supported points out of ten. Its observed share $23/48$ remains visible
while its score is null.

## Frozen checks

The case report preserves minutes, IDs, stress, phase windows, high runs
and complete matches. Each window exposes grades, support, coverage and
the observed share. Exact fractions are JSON strings. A null score signals
insufficient coverage. The status describes the first ten observations.

| Case          | Stress share | Run | Status       |
| ------------- | ------------ | --- | ------------ |
| `positive`    | 9/20         | 2   | match        |
| `reversed`    | 9/20         | 2   | no-match     |
| `high-up`     | 7/8          | 10  | no-match     |
| `high-down`   | 7/8          | 10  | no-match     |
| `alternating` | 13/16        | 1   | no-match     |
| `clustered`   | 13/16        | 5   | no-match     |
| `incomplete`  | 23/48        | 1   | insufficient |

Run length counts points. The reversed case replays the same paired
observations backwards on a forward clock. The following standalone check
uses the two bottom rows of the diagram. Both give the same share and
satisfaction, but only the clustered row sustains the high state.

```python
from fractions import Fraction

from fuzzyroutines.persistence import MeasurePersistence
from fuzzyroutines.temporal import EvaluateRelativeQuantifier, GradeObservation, RelativeQuantifier

most = RelativeQuantifier(((0, 0), (Fraction(1, 2), 0), (1, 1)))
for ticks, longest in (([8]*5 + [5]*5, 5), ([8, 5]*5, 1)):
    rows = tuple(GradeObservation(key, Fraction(tick, 8)) for key, tick in zip("ABCDEFGHIJ", ticks, strict=True))
    result = EvaluateRelativeQuantifier(rows, most)
    runs = MeasurePersistence(rows, timestamps=range(10), threshold=Fraction(3, 4), maxGap=1)
    assert result.share == Fraction(13, 16) and result.satisfaction == Fraction(5, 8)
    assert runs.longestRun == longest and runs.longestDuration == longest - 1
```
