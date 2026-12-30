# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Finite reference enumeration and timing boundaries for persistence and phase matching."""

from dataclasses import FrozenInstanceError
from fractions import Fraction
from itertools import accumulate, product

import pytest

from fuzzyroutines.exceptions import InvalidParameterError, InvalidParameterTypeError
from fuzzyroutines.persistence import MatchPhases, MeasurePersistence, Phase
from fuzzyroutines.temporal import (
    EvaluateRelativeQuantifier,
    GradeObservation,
    RelativeQuantifier,
)


def _Rows(grades):
    """Use positions as source IDs in synthetic grade channels."""

    return tuple(GradeObservation(index, grade) for index, grade in enumerate(grades))


def test_EqualPrevalenceHasDifferentPersistence():
    """Distinguish four consecutive readings from four isolated readings."""

    identity = RelativeQuantifier(((0, 0), (1, 1)))
    clustered = _Rows((1, 1, 1, 1, 0, 0, 0, 0))
    alternating = _Rows((1, 0, 1, 0, 1, 0, 1, 0))

    for rows, length, count in ((clustered, 4, 1), (alternating, 1, 4)):
        report = MeasurePersistence(rows, timestamps=range(8), threshold=0.5, maxGap=1)

        assert EvaluateRelativeQuantifier(rows, identity).share == Fraction(1, 2), "The two counts agree"
        assert (report.longestRun, report.longestDuration) == (length, length - 1), "No final dwell time"
        assert len(report.runs) == count and report.runs[0].observations == rows[:length]


def test_HighLevelAndSignedTransitionsAreIndependent():
    """A rise below threshold and a fall above threshold are both observable."""

    times = (2, 4, 5, 7)
    values = (0, 0.25, 0.5, 1)
    rise = MeasurePersistence(_Rows(values), timestamps=times, threshold=0.5, maxGap=2)
    fall = MeasurePersistence(_Rows(values[::-1]), timestamps=times, threshold=0.5, maxGap=2)

    assert rise.longestRun == fall.longestRun == 2, "Reversing the sequence preserves high count"
    assert tuple(change.delta for change in rise.transitions) == (Fraction(1, 4), Fraction(1, 4), Fraction(1, 2))
    assert tuple(change.delta for change in fall.transitions) == tuple(-change.delta for change in rise.transitions[::-1])
    assert [change.crossing for change in rise.transitions] == [None, "enter", None]
    assert [change.crossing for change in fall.transitions] == [None, "leave", None]
    assert rise.transitions[1].span.observations == rise.observations[1:3]
    assert rise.transitions[0].span.duration == 2, "A transition reports elapsed time independently of delta"
    strict = MeasurePersistence(rise.observations, timestamps=times, threshold=0.5, maxGap=2, inclusive=False)
    assert strict.longestRun == 1 and strict.transitions[-1].crossing == "enter"


def test_IrregularClockMasksAndIndependentDurationFilter():
    """Reject unsupported adjacency and keep count and duration maxima distinct."""

    rows = list(_Rows((1, 1, 1, 0.75, 1, None, 1, 0, 1)))
    rows[7] = GradeObservation(7, 0, False)
    times = [0, 1, 2, 6, 9, 10, 11, 12, 13]
    report = MeasurePersistence(rows, timestamps=times, threshold=0.5, maxGap=3)
    filtered = MeasurePersistence(rows, timestamps=times, threshold=0.5, maxGap=3, minSamples=2, minDuration=3)
    rows.clear()
    times.clear()

    assert tuple((r.start, r.end) for r in report.runs) == ((0, 2), (6, 9), (11, 11), (13, 13))
    assert report.longestRun == 3 and report.longestDuration == 3, "The longest elapsed run has only two readings"
    assert filtered.runs == (report.runs[1],), "Both minimum criteria apply, including equality"
    assert filtered.transitions == report.transitions and len(report.transitions) == 1
    assert report.transitions[0].span.startIndex == 3 and report.transitions[0].delta == Fraction(1, 4)
    assert report.runs[-1].duration == 0 and report.runs[-1].observations[0].sampleId == 8

    with pytest.raises(FrozenInstanceError):
        report.runs[-1].end = 14


def test_EmptyConstantSingletonAndExactClock():
    """Keep unknown, singleton and unchanged evidence separate on extreme timestamps."""

    for values in ((), (None,), (0,), (0, 0, 0)):
        report = MeasurePersistence(_Rows(values), timestamps=range(len(values)), threshold=0.5, maxGap=1)
        assert not report.transitions and not report.runs and report.longestDuration is None
        assert report.longestRun == 0

    tiny = Fraction(1, 10 ** 400)
    base = 10 ** 400
    times = (base, base + tiny, base + 3 * tiny)
    rows = (GradeObservation("same", 0),) * 3
    report = MeasurePersistence(rows, timestamps=times, threshold=0, maxGap=tiny)

    assert report.longestDuration == tiny and report.longestRun == 2
    assert not report.transitions and report.runs[-1].startIndex == 2
    assert report.runs[-1].duration == 0, "A single observed zero can qualify at a zero cutoff"


def test_RunEnumerationMatchesEveryMaximalClosedSubinterval():
    """Enumerate all closed subintervals independently of the streaming run scan."""

    times = (0, 1, 3, 6, 7)
    intervals = tuple((start, end) for start in range(5) for end in range(start, 5))

    for values in product((None, 0, 1), repeat=5):
        for gap in (1, 2, 3):
            eligible = {
                (start, end) for start, end in intervals
                if all(value == 1 for value in values[start:end + 1])
                and all(times[i] - times[i - 1] <= gap for i in range(start + 1, end + 1))
            }
            maximal = sorted((a, b) for a, b in eligible if (a - 1, b) not in eligible and (a, b + 1) not in eligible)
            result = MeasurePersistence(_Rows(values), timestamps=times, threshold=0.5, maxGap=gap)
            assert [(r.startIndex, r.endIndex) for r in result.runs] == maximal, (values, gap)
            expected = [
                (i, values[i + 1] - values[i]) for i in range(4)
                if None not in values[i:i + 2] and values[i] != values[i + 1] and times[i + 1] - times[i] <= gap
            ]
            assert [(t.span.startIndex, t.delta) for t in result.transitions] == expected, (values, gap)


def test_OverlappingPhaseMatchesArePrefixStable():
    """Keep completed windows unchanged and never emit a partial suffix."""

    times = (5, 6, 8, 9, 11)
    rows = _Rows((1,) * 5)

    def Windows(size):
        """Require one onset reading followed by two sustained readings."""

        phases = (Phase("onset", rows[:size], 1, 1), Phase("held", rows[:size], 1, 2))

        return tuple(MatchPhases(phases, timestamps=times[:size], maxGap=2))

    full = Windows(5)
    assert [(match.start, match.end, match.duration) for match in full] == [(5, 8, 3), (6, 9, 3), (8, 11, 3)]
    assert full[0].phases[1][1].observations == rows[1:3]

    for size in range(6):
        assert Windows(size) == tuple(match for match in full if match.end in times[:size]), size


def test_RecoveryRequiresAllSelectedRowsAndTheInterphaseGap():
    """Only the required channel at each position may support the pattern."""

    onset = Phase("decline", _Rows((1, None, None)), 1, 1)
    recovery = Phase("recovery", _Rows((None, 0.5, 1)), 0.5, 2, minDuration=2)
    plan = [onset, recovery]
    times = [0, 2, 4]
    pending = MatchPhases(plan, timestamps=times, maxGap=2)
    plan.clear()
    times.clear()
    hit, = pending
    assert hit.duration == 4 and hit.phases[-1][1].duration == 2
    assert tuple(name for name, _ in hit.phases) == ("decline", "recovery")

    for clock in ((0, 3, 5), (0, 1, 4), (0, 1, 2)):
        assert not tuple(MatchPhases((onset, recovery), timestamps=clock, maxGap=2)), clock

    for middle in (GradeObservation(1, None), GradeObservation(1, 1, False), GradeObservation(1, 0.25)):
        interrupted = Phase("recovery", (recovery.observations[0], middle, recovery.observations[2]), 0.5, 2)
        assert not tuple(MatchPhases((onset, interrupted), timestamps=(0, 1, 2), maxGap=1))

    strict = Phase("recovery", recovery.observations, 0.5, 2, inclusive=False)
    assert not tuple(MatchPhases((onset, strict), timestamps=(0, 1, 2), maxGap=1))


def test_OrderedPhaseSearchMatchesDirectFiniteEnumeration():
    """Check every binary pair of four-row channels and all intervening gap masks."""

    for states in product(range(4), repeat=4):
        first = Phase("first", _Rows(tuple(state & 1 for state in states)), 1, 2)
        last = Phase("last", _Rows(tuple(state >> 1 for state in states)), 1, 1)

        for steps in product((1, 2), repeat=3):
            times = tuple(accumulate(steps, initial=0))
            expected = [
                i for i in (0, 1) if states[i] & states[i + 1] & 1 and states[i + 2] >= 2
                and times[i + 2] == times[i] + 2
            ]
            matches = MatchPhases((first, last), timestamps=times, maxGap=1)
            assert [hit.phases[0][1].startIndex for hit in matches] == expected, (states, steps)


def test_InvalidTimesCriteriaAndContainersFailBeforeEvaluation():
    """Reject ties, reversed clocks, unordered data and malformed persistence policies."""

    rows = _Rows((1, 1))
    settings = {"timestamps": (0, 1), "threshold": 0.5, "maxGap": 1}

    for change in (
        {"timestamps": (1, 1)}, {"timestamps": (1, 0)}, {"timestamps": (1,)},
        {"timestamps": (0, float("inf"))}, {"maxGap": 0}, {"threshold": 1.1},
        {"minDuration": -1}, {"minSamples": 0}, {"maxGap": float("nan")},
    ):
        with pytest.raises(InvalidParameterError):
            MeasurePersistence(rows, **(settings | change))

    for change in ({"timestamps": {1, 2}}, {"minSamples": True}, {"inclusive": 1}, {"maxGap": True}):
        with pytest.raises(InvalidParameterTypeError):
            MeasurePersistence(rows, **(settings | change))

    for invalid in (set(rows), (1, 1)):
        with pytest.raises(InvalidParameterTypeError):
            MeasurePersistence(invalid, **settings)


def test_PhaseDeclarationsAreValidatedBeforeIteration():
    """Reject invalid declarations even when no complete phase could fit."""

    phase = Phase("state", _Rows((1,)), 0.5, 2)
    other = Phase("other", (GradeObservation("wrong", 1),), 0.5, 1)

    for phases in ((), (phase, phase), (phase, other)):
        with pytest.raises(InvalidParameterError):
            MatchPhases(phases, timestamps=(1,), maxGap=1)

    with pytest.raises(InvalidParameterTypeError):
        MatchPhases((None,), timestamps=(1,), maxGap=1)

    with pytest.raises(InvalidParameterError):
        Phase(" ", (), 0, 1)

    with pytest.raises(InvalidParameterTypeError):
        Phase(1, (), 0, 1)

    with pytest.raises(InvalidParameterError):
        Phase("short", (), 0, 0)
