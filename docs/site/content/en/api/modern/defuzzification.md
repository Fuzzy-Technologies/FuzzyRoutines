<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Defuzzification

## Worked examples

[Centroid accuracy](../../guides/centroid.md) derives independent area-moment references.

::: fuzzyroutines.defuzzification
    options:
      members:
        - CentroidConvergenceError
        - CentroidPolicy
        - Centroid
        - Defuzzify

## Finite masses and maximum ties {#explicit-methods}

Choose the method explicitly. Each declared coordinate contributes its grade
as a point mass. The first point to reach half the mass wins a bisector tie.
The mean of maxima can fall between atoms. For a continuous set, pass a
closed integration window as the third argument. A maximal plateau contributes
its length and isolated maxima count only when all maxima are isolated.
A zero-area profile has no bisector.
The continuous centroid retains its existing numerical policy.

```python
from fractions import Fraction
from fuzzyroutines import ScalarFuzzySet
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.point_membership import DiscreteMembershipTable

table = DiscreteMembershipTable(((0, Fraction(1, 4)), (2, 1), (10, 1)))
output = ScalarFuzzySet(table.universe, table)
assert Defuzzify(output, "centroid") == Fraction(16, 3)
assert Defuzzify(output, "bisector") == 2
assert [Defuzzify(output, mode) for mode in ("som", "mom", "lom")] == [2, 6, 10]
```
