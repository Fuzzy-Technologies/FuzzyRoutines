<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0038 Deterministic bounded quantile scale fitting

## Context

[Task #420](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/420)
initializes a linguistic partition from one scalar training sample. The
fitted result must support ordinary fuzzification and strict v1 model
export under [ADR-0021](0021-versioned-project-configuration.md).

## Decision

The caller declares a closed finite universe and a strictly increasing
sequence of quantiles, one per named term. The bounds have to be exactly
representable in binary64, so the declared fitting and application domains
agree after a v1 round trip. Out-of-domain observations fail by default.
The explicit `discard` policy drops them before sample support is checked.
Values of invalid type and non-finite values always fail. At evaluation,
coordinates outside the declared universe raise the normal domain error.

Retain repeated readings at full frequency. Require the caller's minimum
retained count and at least as many distinct readings as labels. For
$n$ sorted retained readings, interpolate between the neighboring values
at rank $(n-1)q$ for each quantile $q$. Use exact ratios of the supplied
scalars for the interpolation and round each peak once to binary64. A
custom real type without an integer ratio uses its Python float value.
Reject coincident peaks, whether caused by repeated readings or binary64
rounding. The caller chooses how to revise the quantiles or reduce the
number of terms. Constant data supports one term when it meets the minimum
count. One term has grade one across the declared universe.

Apply the linear partition geometry from #402 with ordinary
`PiecewiseLinearMembership` objects from [ADR-0024](0024-point-membership-contracts.md).
Adjacent terms have complementary ramps and the outer terms have constant
shoulders. In exact arithmetic the grades sum to one on the whole universe.
Reported interpolated grades follow the existing floating-point policy.
The scale stores the knots and term order, without the sample or fitting
settings. `AssembleModel` and `DumpModel` persist this geometry in v1 when
the term names satisfy the wire format. The existing codec reconstructs
it without a fitting step or a new dependency. Callers who need to repeat
a fit can save their splits, universe and settings separately.

Read at most 100,000 observations, including discarded values, plus one
advance to detect an overlong input. The limit bounds sample storage and
sorting. Up to 64 labels bound the resulting model size.

## Selections and evidence

The rank rule is reproducible and includes the sample minimum at $q=0$
and maximum at $q=1$. Distinct support and peak checks prevent the fitter
from inventing levels, moving coincident peaks by an arbitrary tolerance,
or silently dropping labels. Declared domain bounds keep application
behavior independent of observed extremes. The resulting membership is a
degree of compatibility with a term. Quantiles locate the peaks and do
not provide probabilistic calibration or a quality guarantee.

For `[0, 2, 4, 8]` and quantiles `(0.25, 0.5, 0.75)`, the independent
rank calculation yields peaks `(1.5, 3, 5)`. At coordinate `4`, grades are
`(0, 0.5, 0.5)`. Both endpoint shoulders and this interior ramp are tested,
along with duplicate readings, insufficient support, outliers, extreme
finite coordinates, permutation invariance, and v1 byte-stable round trips.
