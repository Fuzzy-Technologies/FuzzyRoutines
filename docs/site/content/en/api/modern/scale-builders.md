<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Build a bounded linguistic scale

Use `fuzzyroutines.scale_builders.BuildLinearScale(terms, lower, upper)`
when adjacent labels should overlap. Supply ordered `(label, peak)` pairs and
a finite closed universe. Between adjacent peaks, two complementary linear
ramps share the grade. The first and last terms have flat shoulders out to
the respective endpoints. An endpoint peak is valid. For one term, its
grade is one throughout the universe.

Use `fuzzyroutines.scale_builders.BuildIntervalScale(labels, boundaries)`
when every coordinate should belong to exactly one bin. Supply one more
boundary than labels. An interior boundary belongs to the bin on its right,
and the final bin includes the upper endpoint.

Use `BuildTrapezoidalScale` for uniform levels with a flat region around
each center. Set `plateauFraction` in `[0, 1)` to the plateau width divided
by center spacing. With levels at 0, 20 and 40 °C and fraction 0.5, the
middle plateau spans 15–25 °C and the shoulders span 0–5 and 35–40 °C.
Zero gives triangular levels. A single label covers the whole interval.
Knots use exact ratios. Check representability separately before exporting
a non-binary rational knot as a v1 number.

All three functions return a `LinguisticScale` and preserve the order of labels.
Peaks and boundaries must be finite and strictly increasing. Labels must be
nonblank and unique under Unicode case folding. Coordinates outside the
closed universe raise the usual domain error during fuzzification.

Within the universe, grades sum to one. Coordinate comparisons and linear
interpolation use exact ratios of integers, rational and floating-point
values, including NumPy scalars. Custom real types without an integer ratio
use their Python float value.

```python
from fractions import Fraction

from fuzzyroutines.scale_builders import BuildIntervalScale, BuildLinearScale, BuildTrapezoidalScale

labels = ("low", "mid", "high")
linear = BuildLinearScale(tuple(zip(labels, (0, 2, 7), strict=True)), -2, 9)
interval = BuildIntervalScale(labels, (-2, 0, 2, 9))
temperature = BuildTrapezoidalScale(labels, 0, 40, plateauFraction=0.5)
unit = BuildTrapezoidalScale(labels, 0, 1, plateauFraction=0.5)
assert temperature.Fuzzify(10).isTie and unit.Fuzzify(0.25).isTie
assert tuple(item.grade for item in temperature.Fuzzify(15).memberships) == (0, 1, 0)

assert tuple(item.grade for item in linear.Fuzzify(3).memberships) == (0, Fraction(4, 5), Fraction(1, 5))
assert tuple(item.grade for item in interval.Fuzzify(2).memberships) == (0, 0, 1)
```

::: fuzzyroutines.scale_builders
    options:
      members:
        - BuildIntervalScale
        - BuildLinearScale
        - BuildTrapezoidalScale
