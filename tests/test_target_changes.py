# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent exact ranks, traced crossings and partial search conclusions."""

from copy import deepcopy
from fractions import Fraction

import pytest

from fuzzyroutines import (
    ContinuousUniverse,
    DiscreteUniverse,
    IntegrationDomain,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
    Triangle,
)
from fuzzyroutines.exceptions import (
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
)
from fuzzyroutines.inference import (
    AllOf,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    MamdaniModel,
    MamdaniRule,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.target_changes import RankTargetChanges, TargetChange

WINDOW = IntegrationDomain(0, 1)
BASELINE = {"position": 0, "trim": 0, "mode": 1}
SCALES = {"position": 2, "trim": 5, "mode": 1}
COSTS = {"position": 3, "trim": 0, "mode": 1}
FIXED = {"mode": 1}


def _Model(kind, trimMembership=lambda coordinate: 1):
    """Produce low output at the center and high output on either side."""

    positionDomain = DiscreteUniverse((-2, -1, 0, 1, 2))
    binary = DiscreteUniverse((0, 1))
    variables = (
        FuzzyVariable("position", (
            LinguisticTerm("center", ScalarFuzzySet(positionDomain, lambda coordinate: int(coordinate == 0))),
            LinguisticTerm("outer", ScalarFuzzySet(positionDomain, lambda coordinate: int(coordinate != 0))),
        )),
        FuzzyVariable("trim", (LinguisticTerm("available", ScalarFuzzySet(DiscreteUniverse((0, 1, 2)), trimMembership)),)),
        FuzzyVariable("mode", (LinguisticTerm("on", ScalarFuzzySet(binary, lambda coordinate: coordinate)),)),
    )
    policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
    mode = TermCondition("mode", "on")
    low = AllOf((TermCondition("position", "center"), mode))
    high = AllOf((TermCondition("position", "outer"), mode))
    unit = ContinuousUniverse(0, 1, True, True)

    if kind == "sugeno":
        return SugenoModel(variables, (
            SugenoRule("low", low, ConstantConsequent(Fraction(1, 4))),
            SugenoRule("high", high, ConstantConsequent(Fraction(3, 4))),
        ), policy, unit)

    output = FuzzyVariable("response", (
        LinguisticTerm("low", ScalarFuzzySet(unit, Triangle(0.125, 0.25, 0.375))),
        LinguisticTerm("high", ScalarFuzzySet(unit, Triangle(0.625, 0.75, 0.875))),
    ))

    return MamdaniModel(variables, output, (
        MamdaniRule("low", low, "low"), MamdaniRule("high", high, "high"),
    ), policy, policy.conjunction, policy.disjunction)


def _Settings(kind="sugeno"):
    """Use explicit distance scales and a common fixed mode."""

    return {
        "axisScales": SCALES, "axisCosts": COSTS, "fixedInputs": FIXED,
        "integrationDomain": WINDOW if kind == "mamdani" else None,
    }


@pytest.mark.parametrize("kind", ["mamdani", "sugeno"])
def test_ObservedDisjointChangesTieAfterExactScaling(kind):
    """Rank all hits before retention and preserve correlated feasible rows."""

    model = _Model(kind)
    dataset = (
        ("far", {"position": -2, "trim": 0}),
        ("right", {"position": 1, "trim": 2}),
        ("left", {"position": -1, "trim": 1}),
        ("same-position", {"position": 0, "trim": 2}),
    )
    before = deepcopy(dataset)
    baseline = dict(BASELINE)
    report = RankTargetChanges(model, baseline, Fraction(7, 10), Fraction(4, 5), dataset=dataset, **_Settings(kind))
    truncated = RankTargetChanges(model, baseline, Fraction(7, 10), Fraction(4, 5), dataset=dataset, maxAlternatives=1, **_Settings(kind))

    assert (report.status, report.message, report.baselineInputs) == ("ranked", None, tuple(BASELINE.items()))
    assert report.baselineOutput == pytest.approx(Fraction(1, 4), rel=0, abs=1e-14)
    assert report.baselineResidual == Fraction(7, 10) - Fraction(report.baselineOutput)
    assert report.axisScales == tuple(SCALES.items()) and report.axisCosts == tuple(COSTS.items())
    assert report.query.exhausted and report.query.matchCount == 3
    assert report.nearestTieCount == truncated.nearestTieCount == 2
    assert not report.changesTruncated and truncated.changesTruncated
    assert truncated.changes == report.changes[:1]
    observedOutput = report.changes[0].output
    outputDelta = Fraction(observedOutput) - Fraction(report.baselineOutput)
    assert observedOutput == pytest.approx(Fraction(3, 4), rel=0, abs=1e-14)
    assert report.changes == (
        TargetChange("right", (("position", 1), ("trim", 2), ("mode", 1)), (("position", 1), ("trim", 2), ("mode", 0)),
                     Fraction(3, 2), Fraction(), observedOutput, outputDelta, ("high", "low"), True, True),
        TargetChange("left", (("position", -1), ("trim", 1), ("mode", 1)), (("position", -1), ("trim", 1), ("mode", 0)),
                     Fraction(3, 2), Fraction(), observedOutput, outputDelta, ("high", "low"), True, True),
        TargetChange("far", (("position", -2), ("trim", 0), ("mode", 1)), (("position", -2), ("trim", 0), ("mode", 0)),
                     Fraction(3), Fraction(), observedOutput, outputDelta, ("high", "low"), True, True),
    )
    assert baseline == BASELINE and dataset == before

    for change in report.changes:
        coordinates = dict(change.inputs)
        position = coordinates["position"]
        direct = model.Evaluate(coordinates, WINDOW) if kind == "mamdani" else model.Evaluate(coordinates)
        assert direct.value == change.output
        assert change.distance == Fraction(3 * abs(position), 2)
        assert any(row == {"position": position, "trim": coordinates["trim"]} for _, row in dataset)

    dataset[1][1]["trim"] = 0
    assert report.changes[0].inputs[1] == ("trim", 2)


def test_CloserFailedCandidatePreventsACompleteMinimum():
    """Keep a zero-distance numerical failure distinct from unattainment."""

    def TrimMembership(coordinate):
        """Make one categorical measurement unavailable to inference."""

        if coordinate == 1:
            raise NumericalError("trim observation unavailable")

        return 1

    model = _Model("sugeno", TrimMembership)
    rows = (("unknown", {"position": 0, "trim": 1}), ("observed", {"position": 1, "trim": 2}))
    report = RankTargetChanges(model, BASELINE, Fraction(3, 4), Fraction(3, 4), dataset=rows, **_Settings())
    missed = RankTargetChanges(model, BASELINE, 1, 1, dataset=rows, **_Settings())

    assert report.status == missed.status == "incomplete"
    assert report.query.exhausted and report.query.coverage == Fraction(1, 2)
    assert report.query.failures[0].sampleId == "unknown" and report.query.failures[0].status == "numerical"
    assert report.changes[0].distance == Fraction(3, 2)
    assert not missed.query.absenceEstablished and missed.changes == ()
    assert missed.nearestTieCount == 0
    unavailable = RankTargetChanges(model, BASELINE | {"trim": 1}, 0, 1, dataset=rows, **_Settings())
    assert unavailable.status == "baseline-unavailable" and "trim observation unavailable" in unavailable.message
    assert unavailable.query is None and unavailable.baselineOutput is None


def test_EmptyMissingUnattainedAndUnscannedCasesAreDistinct():
    """Separate unavailable baselines, empty sources and incomplete absence claims."""

    model = _Model("sugeno")
    rows = (("baseline", {"position": 0, "trim": 0}), ("later", {"position": 2, "trim": 0}))
    missing = RankTargetChanges(model, None, Fraction(3, 4), 1, dataset=rows, **_Settings())
    empty = RankTargetChanges(model, BASELINE, Fraction(3, 4), 1, dataset=(), **_Settings())
    unattained = RankTargetChanges(model, BASELINE, Fraction(3, 4), 1, dataset=rows[:1], **_Settings())
    incomplete = RankTargetChanges(model, BASELINE, Fraction(3, 4), 1, dataset=rows, scanLimit=1, **_Settings())

    assert missing.status == "missing-baseline" and missing.message and missing.baselineInputs is None
    assert empty.status == "empty-candidates" and empty.message and empty.baselineInputs == tuple(BASELINE.items())
    assert missing.query is None and empty.query is None
    assert unattained.status == "unattained" and unattained.query.absenceEstablished
    assert incomplete.status == "incomplete" and not incomplete.query.exhausted and not incomplete.query.absenceEstablished
    assert all(item.changes == () and item.nearestTieCount == 0 for item in (missing, empty, unattained, incomplete))


def test_TargetMarginDoesNotEraseResidualOrClaimRawIntervalEntry():
    """Keep exact cost and baseline distance separate from crossing the target margin."""

    model = _Model("sugeno")
    report = RankTargetChanges(
        model, BASELINE, Fraction(4, 5), Fraction(9, 10), dataset=((1, {"position": 1, "trim": 2}),),
        absoluteTolerance=Fraction(1, 20), **_Settings(),
    )
    change = report.changes[0]

    assert report.baselineResidual == Fraction(11, 20)
    assert change.distance == Fraction(3, 2) and change.residual == Fraction(1, 20)
    assert change.enteredToleranceBand and not change.enteredInterval


def test_ZeroCostAxisCanReachTheTargetAtZeroDistance():
    """Retain a signed changed coordinate even when its caller cost is zero."""

    model = _Model("sugeno")
    settings = _Settings() | {"axisCosts": COSTS | {"position": 0}}
    result = RankTargetChanges(model, BASELINE, Fraction(3, 4), 1, grid={"position": (1, -1), "trim": (0,)}, **settings)

    assert result.nearestTieCount == 2
    assert [change.sampleId for change in result.changes] == [0, 1]
    assert all(change.distance == 0 and change.enteredInterval for change in result.changes)
    assert [change.deltas[0] for change in result.changes] == [("position", 1), ("position", -1)]


def test_ReplayBudgetKeepsEveryMatchBeforeOnlyReturningInitialRanks():
    """Count the one baseline, candidate audit, hit verification and selected traces."""

    calls = []

    def Record(coordinate):
        """Count the input membership once per evaluation."""

        calls.append(coordinate)

        return 1

    model = _Model("sugeno", Record)
    dataset = tuple((index, {"position": 2 if index < 3 else 1, "trim": index % 3}) for index in range(4))
    result = RankTargetChanges(model, BASELINE, Fraction(3, 4), 1, dataset=dataset, maxEvaluations=4, maxAlternatives=1, **_Settings())

    assert calls == [0, 0, 1, 2, 0, 0, 1, 2, 0, 0]
    assert result.query.matchCount == 4 and result.changesTruncated
    assert result.changes[0].sampleId == 3


@pytest.mark.parametrize("axis, value, error", [
    ("axisScales", 0, InvalidParameterError), ("axisScales", -1, InvalidParameterError),
    ("axisScales", float("inf"), InvalidParameterError), ("axisScales", True, InvalidParameterTypeError),
    ("axisCosts", -1, InvalidParameterError), ("axisCosts", float("nan"), InvalidParameterError),
])
def test_InvalidDistanceSettingsFailBeforeMembership(axis, value, error):
    """Reject non-positive scales and invalid costs without scalar work."""

    def Unexpected(coordinate):
        """Fail if an invalid distance declaration reaches inference."""

        pytest.fail(f"unexpected evaluation at {coordinate}")

    model = _Model("sugeno", Unexpected)
    settings = _Settings()
    settings[axis] = settings[axis] | {"position": value}

    with pytest.raises(error):
        RankTargetChanges(model, BASELINE, 0, 1, grid={"position": (1,), "trim": (0,)}, **settings)


def test_FixedAxisMustAlreadyMatchBaseline():
    """An axis declared fixed cannot silently become an input change."""

    with pytest.raises(InvalidParameterError, match="fixed inputs must match"):
        RankTargetChanges(_Model("sugeno"), BASELINE | {"mode": 0}, 0, 1, grid={"position": (1,), "trim": (0,)}, **_Settings())
