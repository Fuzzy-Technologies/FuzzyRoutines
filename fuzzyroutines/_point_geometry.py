# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exact affine geometry of the built-in piecewise-linear membership."""

from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.exceptions import InvalidDomainError, InvalidParameterTypeError
from fuzzyroutines.numeric import _ExactRealRatio
from fuzzyroutines.point_membership import PiecewiseLinearMembership


@dataclass(frozen=True, slots=True)
class _PointPiece:
    """An affine interval with exact endpoint limits and inclusion flags."""

    left: Fraction | None
    right: Fraction | None
    leftGrade: Fraction
    rightGrade: Fraction
    leftClosed: bool
    rightClosed: bool

    def GradeAt(self, coordinate: Fraction) -> Fraction:
        """Return the affine grade, using its limit at an open endpoint."""

        if self.leftGrade == self.rightGrade:
            return self.leftGrade

        assert self.left is not None and self.right is not None
        weight = (coordinate - self.left) / (self.right - self.left)

        return self.leftGrade + weight * (self.rightGrade - self.leftGrade)


def _ClipPiece(
    piece: _PointPiece, left: Fraction | None, right: Fraction | None, leftClosed: bool, rightClosed: bool,
) -> _PointPiece | None:
    """Intersect a piece with the exact universe and preserve one-sided limits."""

    if left is None or (piece.left is not None and piece.left > left):
        left, leftClosed = piece.left, piece.leftClosed

    elif left == piece.left:
        leftClosed = leftClosed and piece.leftClosed

    if right is None or (piece.right is not None and piece.right < right):
        right, rightClosed = piece.right, piece.rightClosed

    elif right == piece.right:
        rightClosed = rightClosed and piece.rightClosed

    if left is not None and right is not None and (left > right or left == right and not (leftClosed and rightClosed)):
        return None

    leftGrade = piece.leftGrade if left is None else piece.GradeAt(left)
    rightGrade = piece.rightGrade if right is None else piece.GradeAt(right)

    return _PointPiece(left, right, leftGrade, rightGrade, leftClosed, rightClosed)


def _RequirePointUniverse(universe: ContinuousUniverse) -> None:
    """Require the standard endpoint-based membership contract for exact geometry."""

    contains = universe.Contains

    if (
        getattr(contains, "__func__", None) is not ContinuousUniverse.Contains
        or getattr(contains, "__self__", None) is not universe
    ):
        raise InvalidParameterTypeError("exact point geometry requires standard continuous universe membership")


def _PointPieces(source: PiecewiseLinearMembership, universe: ContinuousUniverse) -> tuple[_PointPiece, ...]:
    """Return a complete ordered partition, with shared continuous knots allowed."""

    _RequirePointUniverse(universe)
    bounds = ContinuousUniverse._ComparisonKey(universe)
    left, right = bounds[:2]
    knots = tuple((_ExactRealRatio(coordinate), _ExactRealRatio(grade)) for coordinate, grade in source.knots)
    first, last = knots[0], knots[-1]

    if source.boundary == "error" and (left is None or left < first[0] or right is None or right > last[0]):
        raise InvalidDomainError("the analysis domain extends outside the closed knot interval")

    pieces = tuple(
        _PointPiece(start, end, lower, upper, True, True)
        for (start, lower), (end, upper) in pairwise(knots)
    )

    if source.boundary != "error":
        startGrade = first[1] if source.boundary == "clamp" else Fraction(0)
        endGrade = last[1] if source.boundary == "clamp" else Fraction(0)
        pieces = (
            _PointPiece(None, first[0], startGrade, startGrade, False, False),
            *pieces,
            _PointPiece(last[0], None, endGrade, endGrade, False, False),
        )

    return tuple(clipped for piece in pieces if (clipped := _ClipPiece(piece, *bounds)) is not None)


def _PieceMoments(piece: _PointPiece) -> tuple[Fraction, Fraction]:
    """Return the area and first moment of a bounded affine piece."""

    if piece.left is None or piece.right is None:
        raise InvalidDomainError("segment moments require finite endpoints")

    width = piece.right - piece.left
    area = width * (piece.leftGrade + piece.rightGrade) / 2
    firstMoment = piece.left * area + width**2 * (piece.leftGrade + 2 * piece.rightGrade) / 6

    return area, firstMoment
