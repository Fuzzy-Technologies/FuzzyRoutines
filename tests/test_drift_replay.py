# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise chronological restart on both sides of scheduled updates."""

import json

import pytest

from research.controlled_drift import GenerateChallengeStream, RunPrequential, _Baseline, _Resume, _State
from research.drift_replay import Restore, RunReplay, Snapshot


def test_EveryCursorMatchesTheUninterruptedChallenge():
    """Check complete state replay even when the refit window has only partially filled."""

    stream = tuple(GenerateChallengeStream())
    reference = tuple(RunPrequential(stream))
    model = _Baseline()
    rows = tuple(_Resume(stream, model, _State()))
    for cursor, (_, saved) in enumerate(rows, start=1):
        fresh = Restore(Snapshot(saved), cursor)
        assert fresh == saved
        if cursor < len(rows):
            nextRow, nextState = next(_Resume(stream[cursor:cursor + 1], model, fresh))
            assert nextRow == reference[cursor] and nextState == rows[cursor][1]
    report = RunReplay()
    assert report["replayedRows"] == 123 and report["probeCount"] == 33
    for name in ("periodic", "adaptive"):
        before, after, rollback = report[name]
        assert before < 0.04 and after > 0.15
        assert rollback == report["fixed"] and rollback < 1e-14


def test_RejectIncompleteOrMismatchedState():
    """Reject the wrong window, cursor, configuration and numerical state."""

    saved = RunReplay()["checkpoint"]
    for field in saved:
        with pytest.raises(ValueError):
            Restore(json.dumps({key: value for key, value in saved.items() if key != field}), 101)
    for field, value in (
        ("processed", 100), ("processed", True), ("residuals", []), ("adaptive", None),
        ("periodic", 2), ("adaptive", float("nan")), ("seed", 7), ("profile", "other"),
    ):
        with pytest.raises(ValueError):
            Restore(json.dumps({**saved, field: value}), 101)


def test_ImpossibleCheckpointPhase():
    """Reject unreachable initial state, inconsistent refits and out-of-stream positions."""

    for state in (
        _State(periodic=0.1), _State(adaptive=0.1),
        _State(1, (0.0,), periodic=0.1), _State(1, (0.0,), adaptive=0.1),
        _State(24, (0.0,) * 24, periodic=0.1), _State(225, (0.0,) * 24),
    ):
        with pytest.raises(ValueError):
            Restore(Snapshot(state), state.processed)
