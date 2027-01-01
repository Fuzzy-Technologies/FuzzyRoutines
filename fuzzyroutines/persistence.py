# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Persistence, adjacent grade changes and ordered phases on a sampled timeline.

A span includes both recorded endpoints. Its duration is elapsed time between
them, with no extrapolation after the final row. Eligibility, grades and the
clock belong to the caller. Missing support always breaks continuity.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from .exceptions import InvalidParameterError, InvalidParameterTypeError
from .membership import MembershipScalar
from .temporal import GradeObservation, _CheckSequence, _Ratio, _UnitRatio

__all__ = [
    "GradeTransition", "MatchPhases", "MeasurePersistence", "ObservationSpan",
    "PersistenceResult", "Phase", "PhaseMatch",
]

type _Rows = tuple[GradeObservation, ...]
type _Times = tuple[Fraction, ...]
type _Crossing = Literal["enter", "leave"]


@dataclass(frozen=True, slots=True)
class ObservationSpan:
    """Closed span of consecutive observations on the caller's timeline.

    Attributes:
        startIndex: Zero-based first position in the supplied window.
        endIndex: Last position, inclusive.
        start: First timestamp in caller units.
        end: Last timestamp in the same units.
        duration: Elapsed time, zero for a singleton.
        observations: Supporting rows in order. Their count is the run length.
    """

    startIndex: int
    endIndex: int
    start: Fraction
    end: Fraction
    duration: Fraction
    observations: _Rows


@dataclass(frozen=True, slots=True)
class GradeTransition:
    """A nonzero change between adjacent supported grades.

    Attributes:
        span: Pair of observations with no intervening gap.
        delta: Later grade minus earlier grade, independent of elapsed time.
        crossing: `enter` or `leave` when threshold membership changes, otherwise
            `None`. Run length and duration filters do not affect transitions.
    """

    span: ObservationSpan
    delta: Fraction
    crossing: _Crossing | None


@dataclass(frozen=True, slots=True)
class PersistenceResult:
    """Window evidence with independent run and grade-change summaries.

    Attributes:
        observations: All original rows, including missing and masked grades.
        timestamps: Strictly increasing observation times, stored as exact ratios.
        threshold: Grade cutoff for runs and crossings.
        inclusive: Whether a grade equal to the threshold qualifies.
        maxGap: Largest allowed separation between successive timestamps.
        minSamples: Minimum number of observations in a retained run.
        minDuration: Minimum elapsed time in a retained run.
        runs: Maximal qualifying spans within the supplied window, in time order.
        longestRun: Maximum retained row count, or zero without a run.
        longestDuration: Maximum retained elapsed time, or `None` without a run.
        transitions: All nonzero changes on supported adjacent pairs.
    """

    observations: _Rows
    timestamps: _Times
    threshold: Fraction
    inclusive: bool
    maxGap: Fraction
    minSamples: int
    minDuration: Fraction
    runs: tuple[ObservationSpan, ...]
    longestRun: int
    longestDuration: Fraction | None
    transitions: tuple[GradeTransition, ...]


def _Observations(observations: Sequence[GradeObservation]) -> _Rows:
    """Preserve ordered source identities, including repeated identifiers."""

    _CheckSequence(observations, "observations")
    rows = tuple(observations)

    if not all(isinstance(row, GradeObservation) for row in rows):
        raise InvalidParameterTypeError("observations must contain GradeObservation records")

    return rows


def _Timeline(timestamps: Sequence[MembershipScalar], size: int, maxGap: MembershipScalar) -> tuple[_Times, Fraction]:
    """Reject ambiguous ordering and misalignment before evaluating a window."""

    _CheckSequence(timestamps, "timestamps")
    times = tuple(_Ratio(value, "timestamp") for value in timestamps)
    gap = _Ratio(maxGap, "maxGap")

    if len(times) != size or any(times[i] <= times[i - 1] for i in range(1, size)):
        raise InvalidParameterError("provide one strictly increasing timestamp per observation")

    if gap <= 0:
        raise InvalidParameterError("maxGap must be positive")

    return times, gap


def _Criteria(
    threshold: MembershipScalar, inclusive: bool, count: int, minDuration: MembershipScalar,
) -> tuple[Fraction, Fraction]:
    """Validate shared persistence and threshold settings."""

    if type(inclusive) is not bool or type(count) is not int:
        raise InvalidParameterTypeError("inclusive must be boolean and the sample count must be an integer")

    duration = _Ratio(minDuration, "minDuration")

    if count < 1 or duration < 0:
        raise InvalidParameterError("the sample count must be positive and minDuration nonnegative")

    return _UnitRatio(threshold, "threshold"), duration


def _Qualifies(row: GradeObservation, threshold: Fraction, inclusive: bool) -> bool:
    """Keep unknown grades outside both open and closed threshold sets."""

    return row.eligible and row.grade is not None and (row.grade >= threshold if inclusive else row.grade > threshold)


def _Span(rows: _Rows, times: _Times, start: int, end: int) -> ObservationSpan:
    """Snapshot an inclusive span without estimating any final dwell time."""

    return ObservationSpan(start, end, times[start], times[end], times[end] - times[start], rows[start:end + 1])


def MeasurePersistence(
    observations: Sequence[GradeObservation], *, timestamps: Sequence[MembershipScalar],
    threshold: MembershipScalar, maxGap: MembershipScalar, inclusive: bool = True,
    minSamples: int = 1, minDuration: MembershipScalar = 0,
) -> PersistenceResult:
    """Measure maximal high-grade runs and signed adjacent changes.

    Args:
        observations: Ordered rows. Missing or masked readings split runs.
        timestamps: One strictly increasing finite time per row. Ties are invalid.
        threshold: Lower grade cutoff in $[0, 1]$.
        maxGap: Positive maximum elapsed time between adjacent supported rows.
            Equality is allowed. Larger gaps break runs and transitions.
        inclusive: Include grades equal to the cutoff, or use strict comparison.
        minSamples: Positive minimum retained run length in observations.
        minDuration: Nonnegative minimum elapsed time in timestamp units.

    Returns:
        Runs clipped to this window and changes independent of run filters.
        A trailing run can grow when new data arrive. Reevaluate the same slice
        to reproduce a closed window. An empty window has no runs or changes.

    Raises:
        InvalidParameterTypeError: Wrong row, sequence, scalar or flag type.
        InvalidParameterError: Invalid timeline, threshold, count or duration.
    """

    rows = _Observations(observations)
    times, gap = _Timeline(timestamps, len(rows), maxGap)
    cutoff, minimum = _Criteria(threshold, inclusive, minSamples, minDuration)
    runs = []
    transitions = []
    start: int | None = None

    for index in range(len(rows) + 1):
        inside = index < len(rows)
        linked = inside and index > 0 and times[index] - times[index - 1] <= gap
        high = inside and _Qualifies(rows[index], cutoff, inclusive)

        if start is not None and (not high or not linked):
            if index - start >= minSamples and times[index - 1] - times[start] >= minimum:
                runs.append(_Span(rows, times, start, index - 1))

            start = None

        if high and start is None:
            start = index

        if not linked:
            continue

        before, after = rows[index - 1], rows[index]

        if not before.eligible or not after.eligible or before.grade is None or after.grade is None:
            continue

        if before.grade != after.grade:
            crossing: _Crossing | None = None

            if _Qualifies(before, cutoff, inclusive) != high:
                crossing = "enter" if high else "leave"

            transitions.append(GradeTransition(_Span(rows, times, index - 1, index), after.grade - before.grade, crossing))

    return PersistenceResult(
        rows, times, cutoff, inclusive, gap, minSamples, minimum, tuple(runs),
        max((len(run.observations) for run in runs), default=0),
        max((run.duration for run in runs), default=None), tuple(transitions),
    )


@dataclass(frozen=True, slots=True, init=False)
class Phase:
    """A fixed-width phase with its own aligned grade channel.

    Attributes:
        name: Unique phase name within the ordered pattern.
        observations: One candidate grade per source position.
        threshold: Lower cutoff for every grade in this phase.
        sampleCount: Exact number of successive rows consumed.
        inclusive: Whether equality to the cutoff qualifies.
        minDuration: Minimum elapsed time between first and last phase rows.
    """

    name: str
    observations: _Rows
    threshold: Fraction
    sampleCount: int
    inclusive: bool
    minDuration: Fraction

    def __init__(
        self, name: str, observations: Sequence[GradeObservation], threshold: MembershipScalar,
        sampleCount: int, *, inclusive: bool = True, minDuration: MembershipScalar = 0,
    ) -> None:
        """Freeze one caller-defined phase and its complete observation channel.

        Args:
            name: Nonblank case-sensitive identifier.
            observations: Ordered window of evidence for this phase.
            threshold: Required minimum grade in $[0, 1]$.
            sampleCount: Positive fixed width in rows.
            inclusive: Include grades equal to the cutoff.
            minDuration: Nonnegative minimum span in timestamp units.

        Raises:
            InvalidParameterTypeError: Invalid name, observation or setting type.
            InvalidParameterError: Blank name or invalid cutoff, width or duration.
        """

        if not isinstance(name, str):
            raise InvalidParameterTypeError("phase name must be a string")

        if not name.strip():
            raise InvalidParameterError("phase name must not be blank")

        cutoff, minimum = _Criteria(threshold, inclusive, sampleCount, minDuration)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "observations", _Observations(observations))
        object.__setattr__(self, "threshold", cutoff)
        object.__setattr__(self, "sampleCount", sampleCount)
        object.__setattr__(self, "inclusive", inclusive)
        object.__setattr__(self, "minDuration", minimum)


@dataclass(frozen=True, slots=True)
class PhaseMatch:
    """A complete sequence of consecutive, non-overlapping phase spans.

    Attributes:
        start: First timestamp of the first phase.
        end: Last timestamp of the final phase.
        duration: Total elapsed time including separation between phases.
        phases: Ordered pairs of phase name and supporting observation span.
    """

    start: Fraction
    end: Fraction
    duration: Fraction
    phases: tuple[tuple[str, ObservationSpan], ...]


def _Matches(phases: tuple[Phase, ...], times: _Times, gap: Fraction) -> Iterator[PhaseMatch]:
    """Track consecutive qualifying rows per phase, then stream complete hits."""

    width = sum(phase.sampleCount for phase in phases)

    if width > len(times):
        return

    candidates = bytearray([1]) * (len(times) - width + 1)
    offset = 0

    for phase in phases:
        streak = 0

        for index, row in enumerate(phase.observations):
            linked = index == 0 or times[index] - times[index - 1] <= gap

            if not linked:
                streak = 0

            if _Qualifies(row, phase.threshold, phase.inclusive):
                streak += 1

            else:
                streak = 0

            first = index - phase.sampleCount + 1
            start = first - offset

            if not 0 <= start < len(candidates):
                continue

            # A gap between different phases also breaks the whole pattern.
            if (
                streak < phase.sampleCount or times[index] - times[first] < phase.minDuration
                or offset and times[first] - times[first - 1] > gap
            ):
                candidates[start] = 0

        offset += phase.sampleCount

    for start, hit in enumerate(candidates):
        if not hit:
            continue

        spans = []
        first = start

        for phase in phases:
            end = first + phase.sampleCount - 1
            spans.append((phase.name, _Span(phase.observations, times, first, end)))
            first = end + 1

        yield PhaseMatch(times[start], times[first - 1], times[first - 1] - times[start], tuple(spans))


def MatchPhases(
    phases: Sequence[Phase], *, timestamps: Sequence[MembershipScalar], maxGap: MembershipScalar,
) -> Iterator[PhaseMatch]:
    """Find every complete ordered pattern, including overlapping matches.

    Args:
        phases: Nonempty ordered sequence of uniquely named phases. Each
            channel must have the same row IDs in the same order. Only the
            channel required at each position contributes its grade and mask.
        timestamps: One strictly increasing finite time per source row.
        maxGap: Largest allowed positive time step, also between phases.

    Returns:
        Iterator in increasing start order. Phases consume adjacent disjoint
        blocks of exactly their declared sizes. Missing or masked required
        grades invalidate a candidate. Partial matches are never returned.
        Appending data preserves every previously completed match.

    Raises:
        InvalidParameterTypeError: Invalid sequence, phase or time type.
        InvalidParameterError: Invalid clock, duplicate names or misaligned IDs.
    """

    _CheckSequence(phases, "phases")
    pattern = tuple(phases)

    if not all(isinstance(phase, Phase) for phase in pattern):
        raise InvalidParameterTypeError("phases must contain Phase records")

    if not pattern or len({phase.name for phase in pattern}) != len(pattern):
        raise InvalidParameterError("provide a nonempty pattern of uniquely named phases")

    ids = tuple(row.sampleId for row in pattern[0].observations)

    if any(tuple(row.sampleId for row in phase.observations) != ids for phase in pattern[1:]):
        raise InvalidParameterError("all phase channels must have identical ordered sample IDs")

    times, gap = _Timeline(timestamps, len(ids), maxGap)

    return _Matches(pattern, times, gap)
