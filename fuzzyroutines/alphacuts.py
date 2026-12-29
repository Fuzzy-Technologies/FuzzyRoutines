# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

r"""Exact discrete and piecewise-linear cuts and sampled continuous observations.

An alpha-cut uses the weak boundary convention $\mu(x) \geq \alpha$. Exact
evaluation is possible on a `DiscreteUniverse` by exhaustive evaluation and
for a piecewise-linear membership by inverting its declared segments.
Arbitrary continuous callables have a separate sampled operation.
"""

from dataclasses import dataclass
from itertools import pairwise
from typing import Literal, cast, overload

from fuzzyroutines._point_geometry import _PointPieces
from fuzzyroutines.domain import (
    ContinuousUniverse,
    DiscreteUniverse,
    IntegrationDomain,
)
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
)
from fuzzyroutines.fuzzysets import ScalarFuzzySet, _ContinuousPointSource
from fuzzyroutines.membership import MembershipScalar
from fuzzyroutines.numeric import _ExactRealRatio, _RequireFiniteReal, _RequireGrade
from fuzzyroutines.properties import ContinuousRegion, DiscreteRegion, _PointGradeRegion


def _RequireAlpha(alpha: MembershipScalar) -> MembershipScalar:
    """Return a finite alpha threshold in the closed unit interval."""

    alpha = _RequireFiniteReal(alpha, "alpha")

    if not 0 <= alpha <= 1:
        raise InvalidParameterError("alpha must lie in the closed interval [0, 1]")

    return alpha


def _RequireSampleCount(sampleCount: int) -> int:
    """Return a sample count that defines at least two grid endpoints."""

    if isinstance(sampleCount, bool) or not isinstance(sampleCount, int):
        raise InvalidParameterTypeError("sampleCount must be an integer")

    if sampleCount < 2:
        raise InvalidParameterError("sampleCount must be at least two")

    return sampleCount


@dataclass(frozen=True, slots=True)
class SampledAlphaCut:
    r"""Finite observations of a continuous alpha-cut with full provenance.

    Attributes:
        alpha: Weak membership threshold in $[0, 1]$.
        analysisDomain: Closed interval covered by the grid.
        sampleCount: Number of grid coordinates, including both endpoints.
        coordinates: Strictly increasing coordinates spanning
            `analysisDomain`. `SampleAlphaCut` produces a uniform grid;
            direct construction does not revalidate equal spacing.
        grades: Validated membership grades corresponding to `coordinates`.
        cutSamples: Coordinates whose grades satisfy
            $\mathrm{grade} \geq \alpha$.
        method: Required provenance label, currently always `"uniform-grid"`.
            The label records the supported producer contract but does not by
            itself prove equal spacing for a directly constructed instance.
    """

    alpha: MembershipScalar
    analysisDomain: IntegrationDomain
    sampleCount: int
    coordinates: tuple[MembershipScalar, ...]
    grades: tuple[MembershipScalar, ...]
    cutSamples: DiscreteRegion
    method: str = "uniform-grid"

    def __post_init__(self) -> None:
        """Require a complete, ordered, and internally consistent sample table."""

        alpha = _RequireAlpha(self.alpha)

        if not isinstance(self.analysisDomain, IntegrationDomain):
            raise InvalidParameterTypeError("analysisDomain must be an IntegrationDomain")

        sampleCount = _RequireSampleCount(self.sampleCount)

        if not isinstance(self.coordinates, tuple) or not isinstance(self.grades, tuple):
            raise InvalidParameterTypeError("sample coordinates and grades must be explicit tuples")

        if len(self.coordinates) != sampleCount or len(self.grades) != sampleCount:
            raise InvalidParameterError("sampleCount must match coordinate and grade counts")

        coordinates = tuple(
            _RequireFiniteReal(coordinate, f"coordinates[{coordinateIndex}]")
            for coordinateIndex, coordinate in enumerate(self.coordinates)
        )

        if any(
            leftCoordinate >= rightCoordinate
            for leftCoordinate, rightCoordinate in pairwise(coordinates)
        ):
            raise InvalidDomainError("sample coordinates must be strictly increasing and distinct")

        if (
            coordinates[0] != self.analysisDomain.left
            or coordinates[-1] != self.analysisDomain.right
        ):
            raise InvalidDomainError("sample coordinates must include both analysis-domain endpoints")

        grades = tuple(
            _RequireGrade(grade, f"grades[{gradeIndex}]")
            for gradeIndex, grade in enumerate(self.grades)
        )

        if not isinstance(self.cutSamples, DiscreteRegion):
            raise InvalidParameterTypeError("cutSamples must be a DiscreteRegion")

        expectedCutPoints = tuple(
            coordinate
            for coordinate, grade in zip(coordinates, grades, strict=True)
            if grade >= alpha
        )

        if self.cutSamples.points != expectedCutPoints:
            raise InvalidParameterError("cutSamples must contain exactly the coordinates with grade >= alpha")

        if self.method != "uniform-grid":
            raise InvalidParameterError("sampled alpha cuts require method='uniform-grid'")

        object.__setattr__(self, "alpha", alpha)
        object.__setattr__(self, "coordinates", coordinates)
        object.__setattr__(self, "grades", grades)

    @property
    def isExact(self) -> bool:
        """Prevent finite continuous samples from masquerading as exact geometry."""

        return False


@overload
def AlphaCut(fuzzySet: ScalarFuzzySet, alpha: MembershipScalar, *, continuous: Literal[False] = False) -> DiscreteRegion:
    """Return the exact weak cut of a discrete set."""


@overload
def AlphaCut(fuzzySet: ScalarFuzzySet, alpha: MembershipScalar, *, continuous: Literal[True]) -> ContinuousRegion:
    """Return the exact weak cut of a piecewise-linear set."""


@overload
def AlphaCut(fuzzySet: ScalarFuzzySet, alpha: MembershipScalar, *, continuous: bool) -> DiscreteRegion | ContinuousRegion:
    """Return the weak cut under the explicitly selected universe contract."""


def AlphaCut(fuzzySet: ScalarFuzzySet, alpha: MembershipScalar, *, continuous: bool = False) -> DiscreteRegion | ContinuousRegion:
    """Return the exact weak alpha-cut under the selected universe contract.

    The discrete result contains every declared coordinate with grade at least
    `alpha`. The continuous result inverts the exact declared affine segments.

    Args:
        fuzzySet: Discrete scalar set, or a continuous set with a built-in
            `PiecewiseLinearMembership` when explicitly selected.
        alpha: Weak membership threshold in $[0, 1]$.
        continuous: Select exact interval geometry for a piecewise-linear set.

    Returns:
        Ordered qualifying points or an exact region of qualifying intervals.

    Raises:
        TypeError: If arguments do not match the chosen exact contract.
        ValueError: If `alpha` is invalid or the piecewise membership is
            undefined within the universe.
    """

    if not isinstance(fuzzySet, ScalarFuzzySet):
        raise InvalidParameterTypeError("fuzzySet must be a ScalarFuzzySet")

    level = _ExactRealRatio(_RequireAlpha(alpha))

    if not isinstance(continuous, bool):
        raise InvalidParameterTypeError("continuous must be a boolean")

    if continuous:
        if not isinstance(fuzzySet.universe, ContinuousUniverse):
            raise InvalidParameterTypeError("exact continuous alpha cuts require a ContinuousUniverse")

        source = _ContinuousPointSource(fuzzySet)

        if source is None:
            raise InvalidParameterTypeError("exact continuous alpha cuts require a built-in piecewise-linear membership")

        return _PointGradeRegion(_PointPieces(source, fuzzySet.universe), level)

    if not isinstance(fuzzySet.universe, DiscreteUniverse):
        raise InvalidParameterTypeError(
            "exact alpha cuts require a DiscreteUniverse; "
            "use SampleAlphaCut for explicit continuous observations"
        )

    return DiscreteRegion(
        tuple(
            coordinate
            for coordinate in fuzzySet.universe.points
            if _ExactRealRatio(fuzzySet.Membership(coordinate)) >= level
        )
    )


def SampleAlphaCut(
    fuzzySet: ScalarFuzzySet,
    alpha: MembershipScalar,
    analysisDomain: IntegrationDomain,
    sampleCount: int = 101,
) -> SampledAlphaCut:
    """Observe a continuous weak alpha-cut on one explicit uniform grid.

    The result records coordinates, validated membership grades, threshold,
    domain, resolution, and method.  It is a sampled observation with
    `isExact == False` and is not a proof of the continuous alpha-cut.

    Args:
        fuzzySet: Scalar fuzzy set over a continuous universe.
        alpha: Weak membership threshold in $[0, 1]$.
        analysisDomain: Closed finite interval to sample inside the universe.
        sampleCount: Number of uniform-grid coordinates, including endpoints.

    Returns:
        A provenance-rich sampled alpha-cut observation.

    Raises:
        TypeError: If argument types do not match the continuous contract.
        ValueError: If a value is invalid or the domain lies outside the
            fuzzy-set universe.
    """

    if not isinstance(fuzzySet, ScalarFuzzySet):
        raise InvalidParameterTypeError("fuzzySet must be a ScalarFuzzySet")

    alpha = _RequireAlpha(alpha)

    if not isinstance(fuzzySet.universe, ContinuousUniverse):
        raise InvalidParameterTypeError("sampled alpha cuts require a ContinuousUniverse")

    if not isinstance(analysisDomain, IntegrationDomain):
        raise InvalidParameterTypeError("analysisDomain must be an IntegrationDomain")

    analysisDomain.ValidateWithin(fuzzySet.universe)
    sampleCount = _RequireSampleCount(sampleCount)
    step = (cast(float, analysisDomain.right) - cast(float, analysisDomain.left)) / (sampleCount - 1)
    # Assign the final endpoint directly so binary64 accumulation cannot move
    # a logically closed grid endpoint outside the declared domain.
    coordinates = tuple(
        analysisDomain.right
        if sampleIndex == sampleCount - 1
        else cast(float, analysisDomain.left) + sampleIndex * step
        for sampleIndex in range(sampleCount)
    )
    grades = tuple(fuzzySet.Membership(coordinate) for coordinate in coordinates)
    cutSamples = DiscreteRegion(
        tuple(
            coordinate
            for coordinate, grade in zip(coordinates, grades, strict=True)
            if cast(float, grade) >= alpha
        )
    )
    return SampledAlphaCut(
        alpha,
        analysisDomain,
        sampleCount,
        coordinates,
        grades,
        cutSamples,
    )
