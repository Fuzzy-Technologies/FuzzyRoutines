# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Scalar differential and stream boundaries for ordered Mamdani evaluation."""

from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
from weakref import ref

import pytest

from fuzzyroutines import (
    CentroidPolicy,
    ContinuousUniverse,
    IntegrationDomain,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
    Triangle,
)
from fuzzyroutines.exceptions import (
    InvalidDomainError,
    InvalidParameterError,
    InvalidParameterTypeError,
    NumericalError,
    UndefinedResultError,
)
from fuzzyroutines.inference import (
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    MamdaniModel,
    MamdaniRule,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.mamdani_batches import EvaluateMamdaniBatch, MamdaniBatchRow

DOMAIN = IntegrationDomain(-1, 1)
OUTPUT = ContinuousUniverse(-1, 1, True, True)
INPUT = ContinuousUniverse(0, 2, True, True)
LOGIC = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))


def _Model():
    """Clip the two outer shoulders of a signed universe with overlapping inputs."""

    inputs = FuzzyVariable("x", (
        LinguisticTerm("low", ScalarFuzzySet(INPUT, Triangle(-1, 0, 1))),
        LinguisticTerm("high", ScalarFuzzySet(INPUT, Triangle(0, 1, 2))),
    ))
    output = FuzzyVariable("z", (
        LinguisticTerm("left", ScalarFuzzySet(OUTPUT, Triangle(-2, -1, 0))),
        LinguisticTerm("right", ScalarFuzzySet(OUTPUT, Triangle(0, 1, 2))),
    ))
    rules = (
        MamdaniRule("lower", TermCondition("x", "low"), "left"),
        MamdaniRule("raise", TermCondition("x", "high"), "right"),
    )

    return MamdaniModel((inputs,), output, rules, LOGIC, LOGIC.conjunction, LOGIC.disjunction)


@pytest.mark.parametrize("size", (1, 2, 4, 8, 11))
@pytest.mark.parametrize("selection", ((), ("1", "tie", 8)))
def test_OrderedParityAcrossChunks(size, selection):
    """Match scalar outputs, exact exception classes and selected native evidence."""

    model = _Model()
    rows = (
        ("1", {"x": 1}), (1, {"x": 0}), ("tie", {"x": Fraction(1, 2)}),
        (8, {"x": 2}), ("bad", {"x": -1}), (6, {"x": True}), (9, {}),
        ("nan", {"x": float("nan")}), ("1", {"x": 0}),
    )
    chunks = list(EvaluateMamdaniBatch(model, iter(rows), integrationDomain=DOMAIN, chunkSize=size, traceIds=selection))
    actual = [record for chunk in chunks for record in chunk]

    assert [len(chunk) for chunk in chunks] == [min(size, len(rows) - i) for i in range(0, len(rows), size)]
    assert [record.value for record in actual[:3]] == pytest.approx([2 / 3, -2 / 3, 0])
    assert actual[2].value == 0 and actual[2].failure is None

    for index, ((sampleId, inputs), record) in enumerate(zip(rows, actual, strict=True)):
        assert (record.index, record.sampleId) == (index, sampleId)

        try:
            expected = model.Evaluate(inputs, DOMAIN)

        except (InvalidParameterError, InvalidParameterTypeError, NumericalError) as error:
            assert record == MamdaniBatchRow(index, sampleId, None, type(error).__name__, str(error), None)
            continue

        assert record.value == expected.value
        assert record.failure is None and record.message is None

        if sampleId not in selection:
            assert record.trace is None
            continue

        trace = record.trace
        assert trace is not None and trace.value == record.value
        assert trace.inputGrades == expected.inputGrades
        assert trace.centroidPolicy == expected.centroidPolicy
        assert trace.integrationDomain == DOMAIN
        assert trace.method == "adaptive-simpson"

        for item, original in zip(trace.rules, expected.rules, strict=True):
            assert (item.name, item.antecedentGrade, item.weight, item.firingStrength) == (
                original.name, original.antecedentGrade, original.weight, original.firingStrength,
            )

            for z in (-1, -0.5, 0, 0.5, 1):
                assert item.activatedSet.Membership(z) == original.activatedSet.Membership(z)
                assert trace.outputSet.Membership(z) == expected.outputSet.Membership(z)


@pytest.mark.parametrize("count", (0, 1, 7, 8, 9, 16, 17))
def test_SourceIsConsumedOnceWithoutReadingAhead(count):
    """Snapshot a reused mapping before the source advances and stop on boundaries."""

    reads = []

    def Source():
        """Yield one mutable buffer repeatedly, including a partial final chunk."""

        inputs = {}

        for index in range(count):
            reads.append(index)
            inputs["x"] = index % 2
            yield index, inputs

    stream = EvaluateMamdaniBatch(_Model(), Source(), integrationDomain=DOMAIN, traceIds=(0, 99))
    assert not reads and iter(stream) is stream

    for offset in range(0, count, 8):
        chunk = next(stream)
        assert isinstance(chunk, tuple) and len(chunk) == min(8, count - offset)
        assert reads == list(range(offset + len(chunk)))
        assert [row.value for row in chunk] == pytest.approx([(-1 if i % 2 == 0 else 1) * 2 / 3 for i in reads[offset:]])

        with pytest.raises(FrozenInstanceError):
            chunk[0].value = 0

    assert list(stream) == []


def test_NumericalFailuresHaveNoInventedEvidence():
    """Keep convergence, underflow, no firing and zero area at scalar precision."""

    model = _Model()
    curve = FuzzyVariable("z", (LinguisticTerm("left", ScalarFuzzySet(OUTPUT, lambda z: z ** 4)),))
    quartic = replace(model, output=curve, rules=model.rules[:1])
    tiny = replace(model, rules=(replace(model.rules[0], weight=5e-324),))
    positive = IntegrationDomain(0, 1)

    for candidate, x, policy, failure in (
        (quartic, 0, CentroidPolicy(maximumDepth=0), "CentroidConvergenceError"),
        (tiny, 0.5, None, "NumericalError"),
        (model, 2, None, "UndefinedResultError"),
        (model, 0, None, "UndefinedResultError"),
    ):
        inputs = {"x": x}
        stream = EvaluateMamdaniBatch(candidate, (("a", inputs),), integrationDomain=positive, centroidPolicy=policy, traceIds=("a",))
        row, = next(stream)

        with pytest.raises(NumericalError) as caught:
            candidate.Evaluate(inputs, positive, policy)

        assert type(caught.value).__name__ == failure
        assert row == MamdaniBatchRow(0, "a", None, failure, str(caught.value), None)


@pytest.mark.parametrize(("options", "error"), (
    ({"chunkSize": True}, InvalidParameterTypeError), ({"chunkSize": 0.5}, InvalidParameterTypeError),
    ({"chunkSize": -1}, InvalidParameterError), ({"chunkSize": 0}, InvalidParameterError),
    ({"traceIds": [0]}, InvalidParameterTypeError), ({"traceIds": (True,)}, InvalidParameterTypeError),
    ({"traceIds": ("  ",)}, InvalidParameterError), ({"centroidPolicy": {}}, InvalidParameterTypeError),
    ({"integrationDomain": None}, InvalidParameterTypeError), ({"integrationDomain": IntegrationDomain(-1, 2)}, InvalidDomainError),
))
def test_SettingsFailBeforeAnyRows(options, error):
    """Reject invalid configuration even when the stream is empty."""

    with pytest.raises(error):
        EvaluateMamdaniBatch(_Model(), (), **({"integrationDomain": DOMAIN} | options))


@pytest.mark.parametrize("source", (None, {}, "", set(), frozenset(), b"", bytearray(), 42))
def test_InvalidOrUnorderedSourcesFailImmediately(source):
    """Exclude containers whose iteration cannot reliably identify ordered rows."""

    with pytest.raises(InvalidParameterTypeError):
        EvaluateMamdaniBatch(_Model(), source, integrationDomain=DOMAIN)


@pytest.mark.parametrize("bad", (None, (1,), ("a", {}, 4), [1, {}], (True, {}), (1.0, {}), (3, [])))
def test_StreamStructureStopsAtTheFirstMalformedItem(bad):
    """Reject a broken identity or record while keeping the previous complete chunk."""

    good = 1, {"x": 0}
    stream = EvaluateMamdaniBatch(_Model(), [good, good, good, bad], integrationDomain=DOMAIN, chunkSize=2)
    assert len(next(stream)) == 2

    with pytest.raises(InvalidParameterTypeError):
        next(stream)

    assert list(stream) == []


def test_SourceAndCallbackFailuresEscape():
    """Keep source exceptions and unexpected model errors outside scalar failures."""

    def Source():
        """Stop after one complete chunk with an application-level input error."""

        yield "ok", {"x": 0}
        raise InvalidParameterError("reader failed")

    def Broken(x):
        """Propagate a callback failure without replacing it by a row status."""

        raise RuntimeError(x)

    model = _Model()
    stream = EvaluateMamdaniBatch(model, Source(), integrationDomain=DOMAIN, chunkSize=1)
    assert next(stream)[0].failure is None

    with pytest.raises(InvalidParameterError, match="reader failed"):
        next(stream)

    broken = replace(model, inputs=(FuzzyVariable("x", (
        LinguisticTerm("low", ScalarFuzzySet(INPUT, Broken)), model.inputs[0].terms[1],
    )),))

    with pytest.raises(RuntimeError):
        next(EvaluateMamdaniBatch(broken, ((0, {"x": 0}),), integrationDomain=DOMAIN))

    with pytest.raises(InvalidParameterError):
        next(EvaluateMamdaniBatch(model, ((" ", {"x": 0}),), integrationDomain=DOMAIN))


def test_SugenoRetainsItsScalarContract():
    """Reject the other model family without intercepting its own no-fire error."""

    model = _Model()
    rule = SugenoRule("zero", model.rules[0].antecedent, ConstantConsequent(0))
    sugeno = SugenoModel(model.inputs, (rule,), LOGIC, OUTPUT)

    with pytest.raises(InvalidParameterTypeError):
        EvaluateMamdaniBatch(sugeno, (), integrationDomain=DOMAIN)

    assert sugeno.Evaluate({"x": 0}).value == 0

    with pytest.raises(UndefinedResultError):
        sugeno.Evaluate({"x": 1})


def test_SelectedNativeResultKeepsTheRequestedPolicyAndOrder():
    """Preserve exact rational coordinates and nondefault settings with product activation."""

    model = replace(_Model(), activation=TNormPolicy("algebraic"), aggregation=SNormPolicy("algebraic"))
    policy = CentroidPolicy(maximumDepth=16)
    inputs = {"x": Fraction(1, 3)}
    expected = model.Evaluate(inputs, DOMAIN, policy)
    stream = EvaluateMamdaniBatch(
        model, [(1, inputs)], integrationDomain=DOMAIN, centroidPolicy=policy, chunkSize=10**30, traceIds=(1, 1),
    )
    row, = next(stream)
    assert row.trace is not None
    assert row.trace.centroidPolicy is policy and row.trace.inputGrades == expected.inputGrades
    assert row.trace.inputGrades[0].coordinate == Fraction(1, 3)
    assert row.value == expected.value == pytest.approx(-2 / 9)


def test_OptionalNumpyPreservesPolicyAndSugenoFailures():
    """Exercise the same scalar path with NumPy present and verify existing status codes."""

    np = pytest.importorskip("numpy")
    from fuzzyroutines.sugeno_batches import EvaluateSugenoBatch

    model = _Model()
    inputs = {"x": np.float64(0.5)}
    source = ((0, inputs), (1, {"x": 2}))
    rule = SugenoRule("zero", model.rules[0].antecedent, ConstantConsequent(0))
    sugeno = SugenoModel(model.inputs, (rule,), LOGIC, OUTPUT)
    values = np.array([[0.0], [1.0], [-1.0], [np.nan]])

    with np.errstate(all="raise"):
        before = np.geterr()
        success, failure = next(EvaluateMamdaniBatch(model, source, integrationDomain=DOMAIN, traceIds=(0,)))
        assert success.value == model.Evaluate(inputs, DOMAIN).value == 0
        assert success.trace is not None and success.trace.inputGrades == model.Evaluate(inputs, DOMAIN).inputGrades
        assert failure.failure == "UndefinedResultError"
        assert np.geterr() == before
        masked = EvaluateSugenoBatch(sugeno, values, featureNames=("x",), onError="mask")
        assert masked.status.tolist() == [0, 3, 2, 1]
        assert masked.values[0] == 0 and np.isnan(masked.values[1:]).all()

        with pytest.raises(UndefinedResultError, match="row 1"):
            EvaluateSugenoBatch(sugeno, values, featureNames=("x",))

        assert np.geterr() == before


def test_CompactRowsDoNotKeepEarlierInputMappingsAlive():
    """Bound live input buffers independently of the number of retained compact rows."""

    class Buffer(dict):
        """A weak-referenceable mapping to monitor source retention."""

    references = []

    def Source():
        """Create a new weakly observable mapping for every source record."""

        for index in range(41):
            values = Buffer(x=index % 2)
            references.append(ref(values))
            yield index, values

    retained = []

    for chunk in EvaluateMamdaniBatch(_Model(), Source(), integrationDomain=DOMAIN, chunkSize=4):
        retained.extend(chunk)
        assert sum(reference() is not None for reference in references) <= 1

    assert len(retained) == 41 and all(reference() is None for reference in references)
    assert all(record.trace is None for record in retained)
