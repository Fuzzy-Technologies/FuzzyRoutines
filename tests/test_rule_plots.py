# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Cross-check plots against scalar traces and independent arithmetic."""

from dataclasses import replace
from math import nextafter
from xml.etree import ElementTree

import pytest

from examples.inference import BuildModels
from fuzzyroutines import CentroidPolicy, IntegrationDomain, LinguisticTerm, ScalarFuzzySet, TNormPolicy, Triangle
from fuzzyroutines.exceptions import InvalidDomainError, InvalidParameterError
from fuzzyroutines.inference import AffineConsequent, ConstantConsequent
from fuzzyroutines.rule_plots import ExportRulePlot, _MamdaniEvidence

_INPUTS = {"risk": 0.25}
_IDS = ("rule-low", "rule-high", "rule-off")


def _Mamdani(activation="logic", known=True):
    """Include an inactive rule alongside the reference ramps."""
    model, _, _ = BuildModels()
    disabled = replace(model.rules[0], name="disabled", weight=0)
    output = model.output

    if known:
        universe = output.terms[0].fuzzySet.universe
        output = replace(output, terms=(
            LinguisticTerm("low", ScalarFuzzySet(universe, Triangle(-1, 0, 1))),
            LinguisticTerm("high", ScalarFuzzySet(universe, Triangle(0, 1, 2))),
        ))

    return replace(model, output=output, rules=(*model.rules, disabled), activation=TNormPolicy(activation))


def _Sugeno():
    """Use signed consequences with independently known weighted contributions."""
    _, model, _ = BuildModels()
    low, high = model.rules
    return replace(
        model,
        rules=(
            replace(low, consequent=ConstantConsequent(-1)),
            replace(high, consequent=AffineConsequent(0.5, (("risk", 1),))),
            replace(low, name="disabled", consequent=ConstantConsequent(1), weight=0),
        ),
        outputUniverse=replace(model.outputUniverse, left=-2, right=2),
    )


def _SvgEvidence(destination):
    """Read emitted text and artist identifiers from the actual SVG."""
    root = ElementTree.parse(destination)
    text = {element.text for element in root.findall(".//{*}text")}
    groups = {entry.attrib["id"] for entry in root.findall(".//{*}g") if "id" in entry.attrib}
    return text, groups


@pytest.mark.parametrize("activation", ("logic", "algebraic"))
def test_MamdaniSamplesExactActivationAndAggregate(activation):
    """Validate plotted grades and independently derive clipping and scaling samples."""
    model = _Mamdani(activation)
    result = model.Evaluate(_INPUTS, IntegrationDomain(0, 1), CentroidPolicy(1e-14, 1e-14, 30))
    panels, aggregate = _MamdaniEvidence(model, result, _IDS, (0, 1), 5)
    assert tuple(panel.ruleId for panel in panels) == _IDS
    assert tuple(panel.consequent for panel in panels) == ("low", "high", "low")
    assert tuple(panel.trace.firingStrength for panel in panels) == (0.75, 0.25, 0)

    for panel, trace in zip(panels, result.rules, strict=True):
        assert panel.trace is trace
        samples = tuple(sample for path in panel.original.paths for sample in path) + panel.original.markers
        for coordinate, grade in samples:
            assert grade == (1 - coordinate if panel.consequent == "low" else coordinate)
        samples = tuple(sample for path in panel.activated.paths for sample in path) + panel.activated.markers
        for coordinate, grade in samples:
            assert grade == trace.activatedSet.Membership(coordinate)

    samples = tuple(sample for path in aggregate.paths for sample in path) + aggregate.markers
    for coordinate, grade in samples:
        expected = (
            max(min(0.75, 1 - coordinate), min(0.25, coordinate)) if activation == "logic"
            else max(0.75 * (1 - coordinate), 0.25 * coordinate)
        )
        assert grade == result.outputSet.Membership(coordinate) == expected

    assert dict(panels[0].activated.paths[0])[0.5] == (0.5 if activation == "logic" else 0.375)
    assert set(dict(panels[2].activated.paths[0]).values()) == {0}
    if activation == "logic":
        assert result.value == pytest.approx(37 / 96, rel=0, abs=1e-12)


def test_MamdaniSvgShowsTermsAndActualCentroid(tmpPath):
    """Check emitted Mamdani artists, including the clipped-display case."""
    pytest.importorskip("matplotlib")
    path = ExportRulePlot(_Mamdani(), _INPUTS, tmpPath / "response.svg", ruleIds=_IDS,
                          integrationDomain=IntegrationDomain(0, 1))
    text, groups = _SvgEvidence(path)
    assert {"rule-low (low response) • low", "rule-off (disabled) • low"} <= text
    assert "Antecedent 0.75  |  weight 0  |  firing 0" in text
    assert "Aggregate (logic)  |  Centroid: 0.3854166667 • adaptive-simpson" in text
    assert {"rule-0-consequent-path-0", "rule-2-activated-path-0", "aggregate-path-0",
            "integration-interval", "centroid"} <= groups
    outside = ExportRulePlot(_Mamdani(), _INPUTS, tmpPath / "limited.svg", displayWindow=(0.6, 0.8),
                             integrationDomain=IntegrationDomain(0, 1))
    clippedText, clippedGroups = _SvgEvidence(outside)
    assert "Centroid outside display window" in clippedText and "centroid" not in clippedGroups


@pytest.mark.parametrize(("activation", "known"), (("drastic", True), ("logic", False)))
def test_UnknownContinuityAndDrasticActivationUseSamplesWithoutLines(activation, known):
    """Do not infer continuity from either a custom evaluator or drastic activation."""
    model = _Mamdani(activation, known=known)
    panels, aggregate = _MamdaniEvidence(model, model.Evaluate(_INPUTS), _IDS, (0, 1), 5)
    assert all(panel.original.paths for panel in panels) == known
    assert not any(panel.activated.paths for panel in panels)
    assert not aggregate.paths and aggregate.markers
    assert dict(panels[0].activated.markers)[0.25] == (0 if known else 0.75)
    assert dict(panels[0].activated.markers)[0] == 0.75


def test_SugenoSvgShowsSignedTraceAndInactiveRule(tmpPath):
    """Check signed weighted outcomes and all ordered rule artist IDs."""
    pytest.importorskip("matplotlib")
    model = _Sugeno()
    result = model.Evaluate(_INPUTS)
    assert result.value == -0.5625
    assert tuple(rule.consequentValue for rule in result.rules) == (-1, 0.75, 1)
    assert tuple(rule.contribution for rule in result.rules) == (-0.75, 0.1875, 0)
    assert tuple(rule.normalizedStrength for rule in result.rules) == (0.75, 0.25, 0)
    text, groups = _SvgEvidence(ExportRulePlot(model, _INPUTS, tmpPath / "weighted.svg", ruleIds=_IDS))
    assert {"-1", "0.75", "-0.75", "0.1875", "0", "Sugeno • Weighted average: -0.5625"} <= text
    assert all(f"rule-{index}-{part}" in groups for index in range(3)
               for part in ("firing", "normalized", "consequent", "contribution"))


@pytest.mark.parametrize("failure", ("no-fire", "underflow", "outside-output"))
def test_SvgSeparatesZeroFiringFromUnavailableEvidence(tmpPath, failure):
    """Keep numerical failures visible with the actual exception and rule IDs."""
    pytest.importorskip("matplotlib")
    model = _Sugeno()

    if failure == "no-fire":
        model = replace(model, rules=tuple(replace(rule, weight=0) for rule in model.rules))
        expected = "no rule fires"

    elif failure == "underflow":
        model = replace(model, rules=tuple(replace(rule, weight=nextafter(0, 1)) for rule in model.rules))
        expected = "underflowed to zero"

    else:
        model = replace(model, rules=(
            model.rules[0], replace(model.rules[1], consequent=AffineConsequent(3, ())), model.rules[2],
        ))
        expected = "outside output"

    text, groups = _SvgEvidence(ExportRulePlot(model, _INPUTS, tmpPath / "failure.svg", ruleIds=_IDS))
    body = " ".join(item for item in text if item is not None)
    assert "Evaluation failed" in text and all(name in body for name in _IDS)
    assert expected in body
    assert ("Firing strength = 0" in body) == (failure == "no-fire")
    assert ("Firing evidence unavailable" in body) == (failure != "no-fire")
    assert not any(key.endswith(("-contribution", "-consequent")) for key in groups)


@pytest.mark.parametrize(("suffix", "formatName", "options"), (
    ("png", "PNG", {}), ("jpg", "JPEG", {"background": "#101820"}),
))
def test_RulePlotRasterEncoders(tmpPath, suffix, formatName, options):
    """Decode actual PNG and JPEG files through Pillow."""
    pytest.importorskip("matplotlib")
    imageModule = pytest.importorskip("PIL.Image")
    path = ExportRulePlot(_Sugeno(), _INPUTS, tmpPath / f"response.{suffix}", **options)
    with imageModule.open(path) as image:
        assert image.format == formatName and image.width > 0 and image.height > 0
        image.load()


def test_RejectInvalidOptionsAndKeepExistingOutput(tmpPath):
    """Preserve existing bytes and reject unsupported plot options."""
    target = tmpPath / "existing.svg"
    target.write_bytes(b"original")
    invalid = tmpPath / "invalid.svg"
    with pytest.raises(FileExistsError):
        ExportRulePlot(_Sugeno(), _INPUTS, target)
    with pytest.raises(InvalidParameterError, match="unique"):
        ExportRulePlot(_Sugeno(), _INPUTS, invalid, ruleIds=("x", "x", "y"))
    with pytest.raises(InvalidParameterError, match="Mamdani"):
        ExportRulePlot(_Sugeno(), _INPUTS, invalid, displayWindow=(0, 1))
    with pytest.raises(InvalidDomainError, match="no renderable"):
        ExportRulePlot(_Mamdani(), _INPUTS, invalid, displayWindow=(2, 3))
    with pytest.raises(InvalidParameterError, match="integrationDomain"):
        ExportRulePlot(_Mamdani(), _INPUTS, invalid, defuzzificationMethod="bisector")
    with pytest.raises(InvalidParameterError, match="unknown defuzzificationMethod"):
        ExportRulePlot(_Mamdani(), _INPUTS, invalid, integrationDomain=IntegrationDomain(0, 1), defuzzificationMethod="bad")
    with pytest.raises(InvalidParameterError, match="activation"):
        ExportRulePlot(_Mamdani("drastic"), _INPUTS, invalid, integrationDomain=IntegrationDomain(0, 1), defuzzificationMethod="mom")
    with pytest.raises(InvalidParameterError, match="geometry"):
        ExportRulePlot(_Mamdani(known=False), _INPUTS, invalid, integrationDomain=IntegrationDomain(0, 1), defuzzificationMethod="som")
    assert target.read_bytes() == b"original" and not invalid.exists()


def test_NarrowPointConsequentKeepsItsPeakAndClippingCoordinates():
    """The recorded aggregate must include knots between the display grid points."""

    from fuzzyroutines.point_membership import PiecewiseLinearMembership

    model = _Mamdani()
    start, width = 33 / 256, 2 ** -30
    peak = start + width
    shape = PiecewiseLinearMembership(((start, 0), (peak, 1), (peak + width, 0)), "zero")
    term = LinguisticTerm("low", ScalarFuzzySet(model.output.terms[0].fuzzySet.universe, shape))
    model = replace(model, output=replace(model.output, terms=(term,)), rules=model.rules[:1])
    result = model.Evaluate(_INPUTS)
    panels, aggregate = _MamdaniEvidence(model, result, ("low",), (0, 1), 5)
    for series in (panels[0].activated, aggregate):
        samples = dict(series.paths[0])
        assert samples[peak] == samples[start + 0.75 * width] == samples[peak + 0.25 * width] == 0.75
        assert samples[start] == samples[peak + width] == 0


def test_ActivatedJumpKeepsSeparateOneSidedGrades():
    """The exterior path must reach the open zero without evaluating the included knot there."""

    from fuzzyroutines.point_membership import PiecewiseLinearMembership

    model = _Mamdani()
    shape = PiecewiseLinearMembership(((0.25, 1), (0.75, 1)), "zero")
    term = LinguisticTerm("low", ScalarFuzzySet(model.output.terms[0].fuzzySet.universe, shape))
    model = replace(model, output=replace(model.output, terms=(term,)), rules=model.rules[:1])
    panels, _ = _MamdaniEvidence(model, model.Evaluate(_INPUTS), ("low",), (0, 1), 5)
    left, middle, right = panels[0].activated.paths
    assert left[-1] == (0.25, 0) and right[0] == (0.75, 0)
    assert middle[0] == (0.25, 0.75) and middle[-1] == (0.75, 0.75)
