# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Independent synthetic native systems, text invariants and atomic FIS publication."""

import os
from contextlib import contextmanager
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from tempfile import NamedTemporaryFile

import pytest

from fuzzyroutines.composition import ModelComposition, OutputBinding
from fuzzyroutines.defuzzification import CentroidPolicy
from fuzzyroutines.domain import ContinuousUniverse, IntegrationDomain
from fuzzyroutines.exceptions import NumericalError, UndefinedResultError
from fuzzyroutines.fis import FisError, LoadSugenoFis, ParseFis
from fuzzyroutines.fis_writer import DumpFis, WriteFis
from fuzzyroutines.fuzzysets import ScalarFuzzySet
from fuzzyroutines.inference import (
    AffineConsequent,
    AllOf,
    AnyOf,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    MamdaniModel,
    MamdaniRule,
    NotCondition,
    SugenoModel,
    SugenoRule,
    TermCondition,
)
from fuzzyroutines.linguistic import LinguisticTerm
from fuzzyroutines.mamdani_fis import LoadMamdaniFis
from fuzzyroutines.membership import Gaussian, Logistic, Trapezoid, Triangle
from fuzzyroutines.operators import NegationPolicy, SNormPolicy, TNormPolicy

_ORDER = ("base", "adjust", "reserve")
_ROUTES = (("load", "x"), ("temperature", "y"))
_POLICY = InferencePolicy(TNormPolicy("algebraic"), SNormPolicy("algebraic"), NegationPolicy("standard"))
_LOW = TermCondition("load", "low")
_HIGH = TermCondition("load", "high")
_WARM = NotCondition(TermCondition("temperature", "cool"))
_OPTIONS = {"name": " Регулятор % #1 ", "discardMetadata": True}


def _Variable(name, interval, *pairs):
    """Make an ordered variable without using exchange data."""

    domain = ContinuousUniverse(*interval, True, True)

    return FuzzyVariable(name, tuple(LinguisticTerm(label, ScalarFuzzySet(domain, curve)) for label, curve in pairs))


def _Inputs():
    """Include unused smooth terms and a trapezoid foot outside the declared interval."""

    return (
        _Variable("load", (0, 5), ("low", Triangle(0, 1, 4)), ("high", Triangle(1, 3, 5))),
        _Variable("temperature", (0, 2), ("cool", Trapezoid(-1, 0, 1, 2)),
                  ("near", Gaussian(1.25, 0.125)), ("fall", Logistic(-4, 0.5))),
    )


def _Sugeno():
    """Use reversed affine bindings, a constant and an implicit zero coefficient."""

    return SugenoModel(
        _Inputs(),
        (
            SugenoRule("base", _LOW, ConstantConsequent(4)),
            SugenoRule("adjust", AllOf((_HIGH, _WARM)), AffineConsequent(1, (("temperature", -1), ("load", 2))), 0.5),
            SugenoRule("reserve", AnyOf((_HIGH, _WARM)), AffineConsequent(6, (("load", 1),)), 0.75),
        ),
        _POLICY, ContinuousUniverse(-2, 12, True, True),
    )


def _Mamdani():
    """Use a centroid with asymmetric support and overlapping output terms."""

    return MamdaniModel(
        _Inputs(),
        _Variable("fan", (0, 10), ("slow", Triangle(0, 1, 5)), ("fast", Trapezoid(3, 7, 7, 12))),
        (
            MamdaniRule("base", _LOW, "slow"),
            MamdaniRule("adjust", AllOf((_HIGH, _WARM)), "fast", 0.5),
            MamdaniRule("reserve", AnyOf((_HIGH, _WARM)), "slow", 0.75),
        ),
        _POLICY, TNormPolicy("logic"), SNormPolicy("algebraic"),
    )


def _Pair(first, second):
    """Route independently declared scalar systems in the same external input order."""

    return ModelComposition((
        OutputBinding("power", first, _ROUTES, IntegrationDomain(0, 10) if isinstance(first, MamdaniModel) else None),
        OutputBinding("speed", second, _ROUTES, IntegrationDomain(-4, 2) if isinstance(second, MamdaniModel) else None),
    ), "fail-fast")


def test_SugenoStableBytesAndRows():
    """Check independent values, positional coefficients, operator codes and both signed literals."""

    source = _Sugeno()
    encoded = DumpFis(source, outputName="power", **_OPTIONS)
    assert encoded == DumpFis(_Sugeno(), outputName="power", **_OPTIONS)
    assert b"\r" not in encoded and encoded.endswith(b"\n")
    text = encoded.decode("utf-8")
    assert "Name=' Регулятор % #1 '" in text
    assert "MF1='cool':'trapmf',[-1 0 1 2]" in text
    assert "MF2='near':'gaussmf',[0.125 1.25]" in text
    assert "MF3='fall':'sigmf',[-4 0.5]" in text
    assert "MF2='adjust':'linear',[2 -1 1]" in text
    assert "MF3='reserve':'linear',[1 0 6]" in text
    assert text.endswith("[Rules]\n1 0, 1 (1) : 1\n2 -1, 2 (0.5) : 1\n2 -1, 3 (0.75) : 2\n")
    parsed = LoadSugenoFis(encoded, noFiring="raise")
    assert parsed.document.system.name.value == _OPTIONS["name"]
    assert DumpFis(parsed.document, discardMetadata=True) == encoded

    for model in (source, parsed.model):
        result = model.Evaluate({"load": 2, "temperature": 1.5})
        assert [rule.firingStrength for rule in result.rules] == pytest.approx((2 / 3, 1 / 8, 9 / 16))
        assert [rule.consequentValue for rule in result.rules] == [4, 3.5, 8]
        assert result.value == pytest.approx((4 * 32 + 3.5 * 6 + 8 * 27) / 65)

        with pytest.raises(UndefinedResultError):
            model.Evaluate({"load": 0, "temperature": 0})


def test_MamdaniShapeAndCentroid():
    """Retain the complete geometry and verify an exact triangular centroid independently."""

    source = _Mamdani()
    domain = IntegrationDomain(0, 10)
    encoded = DumpFis(source, integrationDomain=domain, **_OPTIONS)
    assert b"ImpMethod='min'\nAggMethod='probor'\nDefuzzMethod='centroid'" in encoded
    assert b"MF2='fast':'trapmf',[3 7 7 12]" in encoded
    loaded = LoadMamdaniFis(encoded, noFiring="raise")
    assert loaded.integrationDomain == domain
    assert DumpFis(loaded.document, discardMetadata=True) == encoded
    assert loaded.Evaluate({"load": 1, "temperature": 0}).value == pytest.approx(2)

    for x, y in ((1.5, 1.5), (2, 2), (3, 1), (5, 2)):
        values = {"load": x, "temperature": y}
        original = source.Evaluate(values, domain)
        restored = loaded.Evaluate(values)
        assert original.value == restored.value

        for point in (0, 1, 3, 4.5, 7, 9, 10):
            assert original.outputSet.Membership(point) == restored.outputSet.Membership(point)


@pytest.mark.parametrize("mamdani", [False, True])
def test_AlignedOutputsWithOmissions(mamdani):
    """Preserve two asymmetric row subsequences and independent output universes."""

    if mamdani:
        first = _Mamdani()
        second = replace(first, output=_Variable(
            "speed", (-4, 2), ("fast", Triangle(-4, -2, 0)), ("slow", Triangle(-2, 1, 2)),
        ))
        loader = LoadMamdaniFis

    else:
        first = _Sugeno()
        second = replace(first, outputUniverse=ContinuousUniverse(-3, 15, True, True))
        loader = LoadSugenoFis

    source = _Pair(replace(first, rules=first.rules[:2]), replace(second, rules=second.rules[1:]))
    encoded = DumpFis(source, ruleOrder=_ORDER, **_OPTIONS)
    parsed = loader(encoded, noFiring="raise")
    assert DumpFis(parsed.document, discardMetadata=True) == encoded
    slots = [rule.consequents for rule in parsed.document.rules]
    assert slots == [(1, 0), (2, 1), (0, 2)]
    assert [v.range.value for v in parsed.document.outputs] == ([(0, 10), (-4, 2)] if mamdani else [(-2, 12), (-3, 15)])
    before = source.Evaluate({"x": 2, "y": 1.5})
    after = parsed.model.Evaluate({"input1": 2, "input2": 1.5})
    assert [row.outcome.value for row in before] == [row.outcome.value for row in after]
    assert [rule.name for rule in after[1].outcome.rules] == ["rule2", "rule3"]


def test_ExactBinary64AndDeclarations():
    """Preserve adjacent floating-point values and reject inexact source ratios."""

    model = _Sugeno()
    value = 0.5000000000000001
    rule = replace(model.rules[0], weight=value, consequent=ConstantConsequent(5e-324))
    data = DumpFis(replace(model, rules=(rule,)), outputName="power", **_OPTIONS)
    document = ParseFis(data)
    assert document.rules[0].weight == value
    assert document.outputs[0].memberships[0].parameters == (5e-324,)

    with pytest.raises(FisError) as error:
        bad = replace(rule, weight=Fraction(1, 3))
        DumpFis(replace(model, rules=(bad,)), outputName="power", **_OPTIONS)

    assert (error.value.category, error.value.path) == ("invalid_number", "Rules[1].Weight")


@pytest.mark.parametrize("name", ["", " ", "a'b", 'a"b', "c\r", "x\ny", "\tq", "x\u200b", "x\ud800", "A" * 257])
def test_UnsafeNames(name):
    """Reject ambiguous quoting or unrepresentable Unicode before emitting bytes."""

    with pytest.raises(FisError) as error:
        DumpFis(_Sugeno(), name=name, outputName="power", discardMetadata=True)

    assert error.value.path == "System.Name"


@pytest.mark.parametrize("condition,path", [
    (NotCondition(AllOf((_LOW, _WARM))), "Rules[1]"),
    (AllOf((_LOW, AnyOf((_HIGH, _WARM)))), "Rules[1]"),
    (AnyOf((_LOW, _HIGH)), "Rules[1].Input[1]"),
    (NotCondition(NotCondition(_LOW)), "Rules[1]"),
])
def test_AvoidFlattening(condition, path):
    """Reject repeated variables, negated groups and nested logical nodes."""

    model = _Sugeno()

    with pytest.raises(FisError) as error:
        DumpFis(replace(model, rules=(replace(model.rules[0], antecedent=condition),)), outputName="power", **_OPTIONS)

    assert error.value.path == path


def test_FeatureRejections():
    """Reject unsupported operations, aggregate-only output and implicit default ranges."""

    mamdani = _Mamdani()
    sugeno = _Sugeno()
    centroid = {"integrationDomain": IntegrationDomain(0, 10)}

    for source, options, path in (
        (mamdani, {}, "Output1.Range"),
        (mamdani, {"integrationDomain": IntegrationDomain(1, 10)}, "Output1.Range"),
        (replace(mamdani, activation=TNormPolicy("boundary")), centroid, "System.ImpMethod"),
        (replace(mamdani, aggregation=SNormPolicy("drastic")), centroid, "System.AggMethod"),
        (replace(mamdani, policy=replace(_POLICY, negation=NegationPolicy("parametric", 0.5))), centroid, "System.Negation"),
        (replace(sugeno, outputUniverse=ContinuousUniverse()), {"outputName": "s"}, "Output1.Range"),
        (replace(sugeno, outputUniverse=ContinuousUniverse(-2, 12)), {"outputName": "s"}, "Output1.Range"),
        (sugeno, {}, "Output1"),
        (sugeno, {"outputName": "load"}, "Output1.Name"),
    ):
        with pytest.raises(FisError) as error:
            DumpFis(source, **options, **_OPTIONS)

        assert error.value.path == path


def test_NoCallbackOrShoulderApproximation():
    """Reject a callback without probing it and an ambiguous repeated endpoint."""

    def Callback(value):
        """Detect any accidental sampling of a nonportable source."""

        raise AssertionError(value)

    model = _Mamdani()

    for curve in (Callback, Triangle(0, 3, 3)):
        output = _Variable("fan", (0, 10), ("slow", curve), ("fast", Triangle(0, 5, 10)))

        with pytest.raises(FisError) as error:
            DumpFis(replace(model, output=output), integrationDomain=IntegrationDomain(0, 10), **_OPTIONS)

        assert (error.value.category, error.value.path) == ("unsupported_membership", "Output1.MF1")


def test_RejectIncompatibleOutputs():
    """Require matching logic, coordinates, rules and failure behavior for every named output."""

    model = _Sugeno()
    pair = _Pair(model, model)
    first, second = pair.outputs
    changed = replace(model, rules=(replace(model.rules[0], weight=0.25),))
    otherInputs = (_Variable("load", (0, 5), ("low", Triangle(0, 2, 4)), ("high", Triangle(1, 3, 5))), model.inputs[1])

    for source, order, path in (
        (pair, None, "Rules"),
        (pair, ("base", "adjust", "base"), "Rules"),
        (pair, tuple(reversed(_ORDER)), "Output1.Rules"),
        (pair, (*_ORDER, "missing"), "Rules[4]"),
        (replace(pair, failurePolicy="per-output"), _ORDER, "System.FailurePolicy"),
        (_Pair(model, changed), _ORDER, "Rules[1]"),
        (_Pair(model, replace(model, inputs=otherInputs)), _ORDER, "Output2.Input1"),
        (_Pair(_Mamdani(), model), _ORDER, "Output2"),
        (_Pair(model, replace(model, policy=replace(_POLICY, conjunction=TNormPolicy("logic")))), _ORDER, "Output2"),
        (ModelComposition((first, replace(second, inputs=(("load", "y"), ("temperature", "x")))), "fail-fast"),
         _ORDER, "Output2.Input"),
        (ModelComposition((replace(_Pair(_Mamdani(), model).outputs[0], centroidPolicy=CentroidPolicy(maximumDepth=3)),),
                          "fail-fast"), _ORDER, "Output1.Centroid"),
    ):
        with pytest.raises(FisError) as error:
            DumpFis(source, ruleOrder=order, **_OPTIONS)

        assert error.value.path == path


def test_DocumentRevalidationAndLimits():
    """Preserve document-only term names and refuse altered records with invalid counts or references."""

    source = _Sugeno()
    data = DumpFis(source, outputName="power", **_OPTIONS).replace(b"'base'", b"'original name'")
    document = ParseFis(data)
    assert DumpFis(document, discardMetadata=True) == data

    with pytest.raises(FisError):
        DumpFis(document, discardMetadata=False)

    with pytest.raises(FisError):
        DumpFis(replace(document, rules=document.rules[:2]), discardMetadata=True)

    with pytest.raises(FisError) as error:
        rule = replace(document.rules[0], consequents=(4,))
        DumpFis(replace(document, rules=(rule, *document.rules[1:])), discardMetadata=True)

    assert error.value.path == "Rules[1].Output[1]"

    with pytest.raises(FisError) as error:
        many = tuple(replace(source.rules[0], name=str(index)) for index in range(257))
        DumpFis(replace(source, rules=many), outputName="power", **_OPTIONS)

    assert (error.value.category, error.value.path) == ("limit_exceeded", "Output1.NumMFs")


def test_WriteProtection(tmpPath, monkeypatch):
    """Keep an existing file intact through validation, collisions and staging errors."""

    target = tmpPath / "saved" / "model.fis"
    target.parent.mkdir()
    source = _Sugeno()
    options = dict(_OPTIONS, outputName="power")

    assert WriteFis(target, source, **options) == target.absolute()
    data = DumpFis(source, **options)
    assert target.read_bytes() == data

    with pytest.raises(FileExistsError):
        WriteFis(target, source, **options)

    with pytest.raises(FisError):
        WriteFis(target, source, overwrite=True, **_OPTIONS)

    with pytest.raises(FisError):
        WriteFis(tmpPath / "invalid.txt", source, **options)

    assert target.read_bytes() == data
    target.write_bytes(b"old")

    def FailReplace(*args):
        """Simulate a filesystem rejecting publication after staging succeeds."""

        raise OSError("replacement rejected")

    with monkeypatch.context() as context:
        context.setattr(Path, "replace", FailReplace)

        with pytest.raises(OSError, match="replacement rejected"):
            WriteFis(target, source, overwrite=True, **options)

    assert list(target.parent.iterdir()) == [target]
    assert target.read_bytes() == b"old"
    WriteFis(target, source, overwrite=True, **options)
    assert target.read_bytes() == data


def test_RacingPublication(tmpPath, monkeypatch):
    """Do not clobber a concurrent creator even after the staging write."""

    target = tmpPath / "saved" / "race.fis"
    target.parent.mkdir()
    link = os.link

    def Race(staged, destination):
        """Create a competing entry immediately before the final link."""

        destination.write_bytes(b"winner")
        link(staged, destination)

    monkeypatch.setattr(os, "link", Race)

    with pytest.raises(FileExistsError):
        WriteFis(target, _Sugeno(), outputName="power", **_OPTIONS)

    assert list(target.parent.iterdir()) == [target]
    assert target.read_bytes() == b"winner"


def test_ReplaceRelinquishesTheTemporaryName(tmpPath, monkeypatch):
    """Do not remove an unrelated entry created after the replacement."""

    target = tmpPath / "published.fis"
    target.write_bytes(b"old")
    moved = []
    move = Path.replace

    def ReuseName(path, destination):
        """Create a new file under the vacated name before returning."""

        move(path, destination)
        path.write_bytes(b"new owner")
        moved.append(path)

        return destination

    monkeypatch.setattr(Path, "replace", ReuseName)
    assert WriteFis(target, _Sugeno(), outputName="power", overwrite=True, **_OPTIONS) == target.absolute()
    assert target.read_bytes() == DumpFis(_Sugeno(), outputName="power", **_OPTIONS)
    assert moved[0].read_bytes() == b"new owner"


@pytest.mark.parametrize("collision", [False, True])
def test_CleanupFailurePreservesPublicationStatus(tmpPath, monkeypatch, collision):
    """Distinguish a failed link from cleanup of a successfully published file."""

    target = tmpPath / "published.fis"
    denied = PermissionError("temporary link is busy")
    attempts = []

    if collision:
        target.write_bytes(b"old")

    def FailCleanup(path, **options):
        """Keep the original staging name in place."""

        assert options == {"missing_ok": True}
        attempts.append(path)

        raise denied

    with monkeypatch.context() as context:
        context.setattr(Path, "unlink", FailCleanup)

        with pytest.raises(OSError) as failure:
            WriteFis(target, _Sugeno(), outputName="power", **_OPTIONS)

    staged, = attempts
    assert staged.read_bytes() == DumpFis(_Sugeno(), outputName="power", **_OPTIONS)

    if collision:
        assert isinstance(failure.value, FileExistsError)
        assert "already published" not in str(failure.value)
        assert str(staged) in failure.value.__notes__[0]
        assert target.read_bytes() == b"old"

    else:
        assert failure.value.__cause__ is denied
        assert "already published" in str(failure.value)
        assert str(target.absolute()) in str(failure.value) and str(staged) in str(failure.value)
        assert staged.samefile(target)


def test_ShortWriteStopsBeforePublication(tmpPath, monkeypatch):
    """Never replace a valid destination with a truncated byte stream."""

    target = tmpPath / "published.fis"
    target.write_bytes(b"old")
    before = set(tmpPath.iterdir())

    @contextmanager
    def ShortStream(**options):
        """Write and report one byte less than requested."""

        with NamedTemporaryFile(**options) as stream:
            write = stream.write
            stream.write = lambda data: write(data[:-1])

            yield stream

    monkeypatch.setattr("fuzzyroutines.fis_writer.NamedTemporaryFile", ShortStream)

    with pytest.raises(OSError, match="Incomplete write"):
        WriteFis(target, _Sugeno(), outputName="power", overwrite=True, **_OPTIONS)

    assert set(tmpPath.iterdir()) == before
    assert target.read_bytes() == b"old"


def test_ByteLimitPrecedesPublication(tmpPath):
    """Count UTF-8 bytes before staging even when each individual label fits."""

    model = _Sugeno()
    labels = tuple((f"{index:03d}" + "я" * 253, Triangle(0, 1, 2)) for index in range(256))
    variables = tuple(_Variable(f"extra{i}", (0, 2), *labels) for i in range(9))
    source = replace(model, inputs=(*model.inputs, *variables))
    destination = tmpPath / "absent" / "large.fis"

    with pytest.raises(FisError) as error:
        WriteFis(destination, source, outputName="power", **_OPTIONS)

    assert error.value.category == "limit_exceeded"
    assert not destination.parent.exists()


def test_PreserveQuotedSpacesAndNonblankName():
    """Preserve punctuation and Unicode spaces inside explicitly quoted names."""

    output = "  power\u00a0scale: 100% #1  "
    encoded = DumpFis(_Sugeno(), outputName=output, **_OPTIONS)
    assert ParseFis(encoded).outputs[0].name.value == output


def test_NoImplicitPublicationOnValidationFailure(tmpPath, monkeypatch):
    """Validate metadata, filename and overwrite policy before opening any output stream."""

    def FailOpen(*args, **kwargs):
        """Detect any attempt to stage even a single byte."""

        raise AssertionError((args, kwargs))

    monkeypatch.setattr("fuzzyroutines.fis_writer.NamedTemporaryFile", FailOpen)
    target = tmpPath / "data.fis"

    with pytest.raises(FisError):
        WriteFis(target, _Mamdani(), **_OPTIONS)

    with pytest.raises(FisError):
        WriteFis(target, _Sugeno(), outputName="power", overwrite=1, **_OPTIONS)

    with pytest.raises(FisError):
        WriteFis(target, _Sugeno(), outputName="power", discardMetadata=False, name="demo")

    assert not target.exists()


def test_FiringOrderAtUnderflow():
    """Reject a permutation that changes support under binary64 product reduction."""

    inputs = tuple(_Variable(key, (0, 1), ("rise", Triangle(0, 1, 2))) for key in "abc")
    a, b, c = (TermCondition(key, "rise") for key in "abc")
    rule = SugenoRule("support", AllOf((b, c, a)), ConstantConsequent(1))
    model = SugenoModel(inputs, (rule,), _POLICY, ContinuousUniverse(0, 1, True, True))
    values = {"a": 1e-323, "b": 0.3, "c": 0.7}

    with pytest.raises(UndefinedResultError):
        model.Evaluate(values)

    ordered = replace(model, rules=(replace(rule, antecedent=AllOf((a, b, c))),))
    assert ordered.Evaluate(values).rules[0].firingStrength == 5e-324

    with pytest.raises(FisError) as error:
        DumpFis(model, outputName="power", **_OPTIONS)

    assert error.value.path == "Rules[1].Input[1]"


def test_AffineCancellationOrder():
    """Reject normalization of an affine vector when cancellation must occur first."""

    inputs = tuple(_Variable(key, (0, 1), ("rise", Triangle(0, 1, 2))) for key in "ab")
    consequent = AffineConsequent(1e308, (("b", -1e308), ("a", 1e308)))
    rule = SugenoRule("cancellation", TermCondition("a", "rise"), consequent)
    model = SugenoModel(inputs, (rule,), _POLICY, ContinuousUniverse(-1.6e308, 1.6e308, True, True))
    values = {"a": 1, "b": 1}
    assert model.Evaluate(values).value == 1e308
    reordered = replace(consequent, coefficients=tuple(reversed(consequent.coefficients)))

    with pytest.raises(NumericalError):
        replace(model, rules=(replace(rule, consequent=reordered),)).Evaluate(values)

    with pytest.raises(FisError) as error:
        DumpFis(model, outputName="power", **_OPTIONS)

    assert error.value.path == "Output1.MF1"
