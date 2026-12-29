<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Centroids and numerical accuracy

**Question:** how can we replace a continuous fuzzy profile with one
representative coordinate, and verify the number independently?

For a finite integration domain $[a,b]$ with positive membership area,

$$
c=\frac{\int_a^b x\mu(x)\,\mathrm{d}x}{\int_a^b \mu(x)\,\mathrm{d}x}.
$$

```python
from math import isclose
from fuzzyroutines import (
    Centroid, ContinuousUniverse, IntegrationDomain,
    ScalarFuzzySet, SNormPolicy, Triangle, Union,
)

universe = ContinuousUniverse(0, 8, leftClosed=True, rightClosed=True)
triangle = ScalarFuzzySet(universe, Triangle(0, 2, 8))
centroid = Centroid(triangle, IntegrationDomain(0, 8))
assert isclose(centroid, (0 + 2 + 8) / 3, abs_tol=1e-12)

combinedUniverse = ContinuousUniverse(0, 10, leftClosed=True, rightClosed=True)
left = ScalarFuzzySet(combinedUniverse, Triangle(0, 1, 3))
right = ScalarFuzzySet(combinedUniverse, Triangle(4, 6, 10))
combined = Union(left, right, SNormPolicy("logic"))
combinedCentroid = Centroid(combined, IntegrationDomain(0, 10))
assert isclose(combinedCentroid, 44 / 9, abs_tol=1e-9, rel_tol=1e-9)
print(centroid, combinedCentroid)
```

For the first triangle, the geometric centroid is
$(0+2+8)/3=10/3\approx3.333333$. This is an independent analytical oracle.
The library uses analytical moments for the recognized triangular family.

[![Triangle centroid and a separate four-point trapezoidal approximation](../assets/figures/centroid.svg)](../assets/figures/centroid.svg)

The cyan dashed line joins four user-side samples at
$0,8/3,16/3,8$, whose grades are $0,8/9,4/9,0$. Applying the trapezoidal rule
separately to area and first moment gives

$$
A_4=\frac{32}{9},\qquad M_4=\frac{1024}{81},\qquad
c_4=\frac{M_4}{A_4}=\frac{32}{9}\approx3.555556.
$$

The absolute difference is $c_4-c=2/9$; the relative difference is
$(c_4-c)/c=1/15$, about 6.67%. The executable scenario implements this
calculation explicitly. **Library `Centroid` does not use that fixed grid.**
The picture shows why a coarse sampled representation can change a result.

For the two disjoint triangles, areas are $3/2$ and $3$, while their
centroids are $4/3$ and $20/3$. Because their positive supports are
disjoint, maximum union adds their area moments without overlap correction:

$$
c=\frac{(3/2)(4/3)+3(20/3)}{3/2+3}=\frac{44}{9}\approx4.888889.
$$

The composed callable uses adaptive quadrature. Its observed result agrees
with this oracle within the asserted $10^{-9}$ tolerance.

**Engineering checks:** an integration domain must lie within the continuous
universe. Zero area raises `UndefinedResultError`. Exhausting the adaptive
depth raises `CentroidConvergenceError`, rather than returning a silent fallback.
The policy's tolerances govern moment integration; they are not a proven
absolute bound on centroid-coordinate error. Generic functions must be
sufficiently regular: narrow features missed by quadrature cannot be ruled out
by finite evaluation alone. Choose domain and model accordingly.

**Use in your project:** record units, finite integration limits, policy, and
an independent reference when a representative coordinate influences a
decision. Truncating a curve changes the centroid being requested.

```bash
python -I examples/guide.py --scenario centroid
```

## Choose a defuzzification method {#defuzzification-choices}

Call `Defuzzify` with an explicit method. For a continuous set, supply a finite
closed integration window within the universe. The continuous alternatives
require supported piecewise-linear geometry. A dense sampling grid alone
cannot establish a maximum tie for an arbitrary membership callback.

| Method     | Use it when                                                                                                                   |
|------------|-------------------------------------------------------------------------------------------------------------------------------|
| `centroid` | Every part of the membership area should contribute in proportion to its moment.                                              |
| `bisector` | You want the first coordinate that splits the area in half. Use this leftmost choice when half the area ends at a gap.        |
| `som`      | You need the smallest coordinate that attains the maximum grade.                                                              |
| `mom`      | You want to average isolated maxima or use the length-weighted center of maximal plateaus. The result can lie between maxima. |
| `lom`      | You need the largest coordinate that attains the maximum grade.                                                               |

The asymmetric profile is a trapezoid with knots `(0, 0.125, 0.5, 1)` at full
strength. Its rising triangle, plateau and falling triangle have areas
$1/16$, $3/8$ and $1/4$. The total area is $11/16$ and the first moment is
$37/128$, so the centroid is $37/88$. Half the area is reached on the plateau
at $1/8+(11/32-1/16)=13/32$. The maximal plateau runs from $1/8$ to $1/2$,
and its midpoint is $5/16$.

The second profile has two equal peaks at $1/8$ and $7/8$. Each triangle
has area $3/16$, with a zero-membership gap from $3/8$ to $5/8$. The
bisector selects $3/8$ because the cumulative area reaches half there first.
The mean of maxima is $1/2$, where the membership grade is zero.

| Continuous profile    | `centroid` | `bisector` | `som` | `mom` | `lom` |
|-----------------------|------------|------------|-------|-------|-------|
| Asymmetric trapezoid  | 37/88      | 13/32      | 1/8   | 5/16  | 1/2   |
| Separated equal peaks | 1/2        | 3/8        | 1/8   | 1/2   | 7/8   |

[![Five defuzzification coordinates on the asymmetric profile](../assets/figures/defuzzification-asymmetric.svg)](../assets/figures/defuzzification-asymmetric.svg)

[![Defuzzification coordinates on a profile with two separated equal peaks](../assets/figures/defuzzification-tied.svg)](../assets/figures/defuzzification-tied.svg)

For a discrete universe, grades are masses at the declared coordinates. The
spacing supplies no interval widths. The atoms at `(0, 2, 10)` with grades
`(0.25, 1, 1)` have centroid `16/3`, bisector `2` and mean of maxima `6`.
Zero total mass or area leaves the corresponding result undefined. The
maximum methods require an attained positive maximum.

Run the [public API comparison](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/examples/defuzzification.py)
from a `v2.2.339` checkout with FuzzyRoutines 2.2.339 installed. The optional `plot` extra
regenerates the SVGs in an existing directory.

```bash
python -I examples/defuzzification.py
python -I examples/defuzzification.py --figures docs/site/content/en/assets/figures \
  --project examples/defuzzification_project.json --overwrite
```

The [portable project](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/examples/defuzzification_project.json)
holds the same asymmetric output behind a rule that fires at strength one
when `load = 0.5`. Install the `config` extra to run the calculator with this project.
Select `centroid`, `bisector`, `som`, `mom` or `lom` for the first profile,
or `tied-mom` to reproduce the zero-membership midpoint. The centroid
model stores its integration window and numerical policy under `centroid`.
Alternative models store the explicit method and window under `defuzzification`.

```bash
fuzzyroutines infer --project examples/defuzzification_project.json --model bisector --input load=0.5 --explain
fuzzyroutines infer --project examples/defuzzification_project.json --model tied-mom --input load=0.5 --explain
```

These commands return `0.40625` and `0.5`, respectively. The trace reports
the firing strengths alongside the selected method and result.

Continue with [scale auditing](scale-audit.md).
