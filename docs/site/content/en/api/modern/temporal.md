<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Quantify fuzzy prevalence over a window

`EvaluateRelativeQuantifier` answers questions such as “Were most sensor
readings high?” from grades already assigned to an ordered window. Each known,
eligible grade contributes its membership, so a grade of $0.5$ contributes
half its weight. An eligible zero contributes its weight to the denominator.
The resulting share describes prevalence of the fuzzy property. Use separate
operations to count threshold crossings or identify runs of consecutive highs.

Supply the meaning of “most” as an explicit `RelativeQuantifier`. Every curve
has endpoints $(0,0)$ and $(1,1)$, strictly ordered shares, and nondecreasing
satisfaction. `"linear"` interpolates between the knots. `"step"` holds the
left knot's value between knots and takes the new value at the knot.

The calculation uses exact ratios for grades, knot coordinates, shares, and
durations. For a real number without an exact ratio method or rational
representation, conversion to a float must preserve its value. Otherwise,
the evaluator raises `InvalidParameterError` to avoid rounding across a step.

Use equal weights for sample prevalence or give one positive duration per
observation in a common unit. The caller defines the intervals and their coverage
of gaps. The evaluator preserves order and IDs. Slice both inputs at the same
prefix to reevaluate an earlier window.

A missing grade (`None`) excludes an otherwise eligible observation. An explicit
false mask takes precedence, so a masked missing grade is counted only in the
masked category. Both categories reduce coverage across the supplied window.
Invalid values are rejected even when masked. Sample coverage is known eligible
samples divided by all supplied samples. Duration coverage uses the corresponding
weights and is available when durations were supplied for a nonempty window.
Reported satisfaction applies only to observed support. With empty support,
both share and satisfaction are `None`. A known zero remains a numerical result.

```python
from fractions import Fraction

from fuzzyroutines.temporal import (
    EvaluateRelativeQuantifier, GradeObservation, RelativeQuantifier, TemporalQuantifierResult,
)

most = RelativeQuantifier(((0, 0), (Fraction(1, 2), 0), (Fraction(3, 4), 1), (1, 1)))
readings = (
    GradeObservation("sensor-1", 1),
    GradeObservation("sensor-2", Fraction(1, 2)),
    GradeObservation("sensor-3", 0),
    GradeObservation("sensor-4", None),
)
samples: TemporalQuantifierResult = EvaluateRelativeQuantifier(readings, most)
seconds: TemporalQuantifierResult = EvaluateRelativeQuantifier(readings, most, durationWeights=(2, 1, 1, 2))
prefix = EvaluateRelativeQuantifier(readings[:2], most)
gap = EvaluateRelativeQuantifier(readings[3:], most)

assert samples.share == Fraction(1, 2), "Equal sample weights give half membership"
assert samples.sampleCoverage == Fraction(3, 4), "Only three readings have grades"
assert seconds.share == Fraction(5, 8), "Known grades contribute 2.5 over four seconds"
assert seconds.durationCoverage == Fraction(2, 3), "Only four of six seconds are observed"
assert seconds.satisfaction == Fraction(1, 2), "Apply the declared most curve to the share"
assert prefix.share == Fraction(3, 4) and prefix.satisfaction == 1, "The prefix uses only its two readings"
assert gap.share is None and gap.reason == "no-eligible-observations", "The missing window is unknown"
```

::: fuzzyroutines.temporal
    options:
      members:
        - EvaluateRelativeQuantifier
        - GradeObservation
        - RelativeQuantifier
        - TemporalQuantifierResult
