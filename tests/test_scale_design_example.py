# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check the public three-scale example, portable project and generated plots."""

from fractions import Fraction
from math import nextafter
from pathlib import Path
from xml.etree import ElementTree

import pytest

from examples.scale_design import BuildScales, Explain, ExportFigures, PEAKS, PROBES, Run, WEAK_SCORE
from fuzzyroutines import ContinuousUniverse, LinguisticScale, LinguisticTerm, ScalarFuzzySet
from fuzzyroutines.exceptions import InvalidDomainError
from fuzzyroutines.linguistic import FuzzificationPolicy
from fuzzyroutines.project_configuration import DumpProject, LoadProject
from fuzzyroutines.scale_builders import BuildLinearScale
from tools.check_license_headers import ValidateHeader

_ROOT = Path(__file__).resolve().parents[1]
_PROJECT = _ROOT / "examples" / "scale_design_project.json"
_CONTENT = _ROOT / "docs" / "site" / "content"
_FIGURE_TITLES = {
    "scale-design-historical.svg": "Historical Universal Fuzzy Scale",
    "scale-design-linear.svg": "Linear Ruspini partition",
    "scale-design-points.svg": "Point-defined scale",
}


def test_WeakHistoricalWinnerRetainsGradesAndExactLastPolicy():
    """Regress the consumer coordinate independently of its reported ranking."""

    evidence = Run()
    results = evidence["historicalPolicies"]
    baseline = results["historical"]
    grades = baseline["memberships"]
    expected = (0.0018154086996311112, 0.0010349515608476636, 0, 0, 0)

    assert evidence["weakScore"] == 0.17136488563972438, "The example must retain the original coordinate"
    assert tuple(item["term"] for item in grades) == ("Min", "Low", "Med", "High", "Max")
    assert tuple(item["grade"] for item in grades) == pytest.approx(expected, abs=1e-14, rel=0)
    assert baseline["confidence"] == grades[0]["grade"]
    assert baseline["isMatch"] and not baseline["isTie"] and baseline["selectedTerms"] == ["Min"]
    assert baseline["runnerUp"] == grades[1]
    assert baseline["margin"] == pytest.approx(0.0007804571387834477, abs=1e-14, rel=0)
    assert baseline["policy"] == {"tiePolicy": "last", "tieTolerance": 0, "minimumConfidence": 0}
    assert baseline["warnings"]["weakCoverage"] and baseline["warnings"]["smallMargin"]
    assert not baseline["warnings"]["zeroCoverage"] and not baseline["warnings"]["thresholdAbstention"]
    assert evidence["sampledDiagnostic"] == {"sampleCount": 101, "containsWeakScore": False}

    for name in ("cutoff", "equalCutoff"):
        abstained = results[name]
        assert not abstained["isMatch"] and abstained["selectedTerms"] == abstained["tiedTerms"] == []
        assert abstained["warnings"]["thresholdAbstention"] and abstained["memberships"] == grades

    toleranceTie = results["toleranceTie"]
    assert toleranceTie["isTie"] and toleranceTie["tiedTerms"] == ["Min", "Low"]
    assert toleranceTie["selectedTerms"] == ["Low"] and toleranceTie["highestGrade"]["term"] == "Min"


def test_ComparisonSeparatesTiesZeroCoverageAndAnAbsentRunnerUp():
    """Check ranking stability, warning independence and immutable input evidence."""

    rows = {record["coordinate"]: record["scales"] for record in Run()["comparison"]}
    weak = rows[WEAK_SCORE]
    exactTie = rows[0.375]["linear"]
    assert weak["historical"]["selectedTerms"] == ["Min"] and weak["linear"]["selectedTerms"] == ["Low"]
    assert not weak["points"]["isMatch"] and weak["points"]["warnings"]["zeroCoverage"]
    assert not weak["points"]["warnings"]["thresholdAbstention"] and not weak["points"]["warnings"]["weakCoverage"]
    assert exactTie["tiedTerms"] == ["Low", "Med"] and exactTie["selectedTerms"] == ["Low"]
    assert exactTie["isTie"] and exactTie["margin"] == 0 and exactTie["runnerUp"]["term"] == "Med"
    assert rows[0]["historical"]["confidence"] == 1 and not rows[0]["historical"]["warnings"]["smallMargin"]
    scale = BuildLinearScale((("Only", 0.5),), 0, 1)
    classified = scale.Fuzzify(0.25, FuzzificationPolicy(tiePolicy="all"))
    original = classified.memberships
    explained = Explain(classified)

    assert explained["runnerUp"] is explained["margin"] is None and not explained["warnings"]["smallMargin"]
    assert classified.memberships is original, "The report must leave scalar result evidence untouched"


def test_ExplanationRanksExactGradesBeforeSerializingTheReport():
    """Keep a nonzero margin even when JSON grades round to the same float."""

    universe = ContinuousUniverse(0, 1, leftClosed=True, rightClosed=True)
    delta = Fraction(1, 2**55)
    scale = LinguisticScale((
        LinguisticTerm("lower", ScalarFuzzySet(universe, lambda x: 0.5)),
        LinguisticTerm("higher", ScalarFuzzySet(universe, lambda x: Fraction(1, 2) + delta)),
    ))
    evidence = Explain(scale.Fuzzify(0.25))

    assert not evidence["isTie"] and evidence["selectedTerms"] == ["higher"]
    assert evidence["highestGrade"]["term"] == "higher" and evidence["runnerUp"]["term"] == "lower"
    assert evidence["margin"] == float(delta) and evidence["warnings"]["smallMargin"]


def test_ClosedBoundariesAndRuspiniSumHaveIndependentWitnesses():
    """Check outside-unit rejection, endpoint labels and linear partition sums."""

    designs = BuildScales()

    for name, (scale, policy) in designs.items():
        for outside in (nextafter(0, -1), nextafter(1, 2)):
            with pytest.raises(InvalidDomainError):
                scale.Fuzzify(outside, policy)

        expected = ("Low", "High") if name == "points" else ("Min", "Max")

        for boundary, label in zip((0, 1), expected, strict=True):
            decision = scale.Fuzzify(boundary, policy)
            assert decision.isMatch and tuple(term.name for term in decision.selectedTerms) == (label,)

    linear, policy = designs["linear"]

    for index in range(129):
        report = Explain(linear.Fuzzify(index / 128, policy))
        assert report["membershipSum"] == 1, "Complementary linear ramps must sum to one on the witness grid"

    for label, knot in PEAKS:
        result = linear.Fuzzify(knot, policy)
        assert result.isMatch and result.confidence == 1 and tuple(term.name for term in result.selectedTerms) == (label,)


@pytest.mark.parametrize("codec", ("json", "yaml"))
def test_PortableProjectMatchesEveryDesign(codec):
    """Compare every restored grade, label and policy against the three public builders."""

    pytest.importorskip("jsonschema", reason="The project codec is optional")

    if codec == "yaml":
        pytest.importorskip("yaml", reason="The YAML codec is optional")

    original = LoadProject(_PROJECT.read_bytes())
    project = LoadProject(DumpProject(original, formatName=codec), formatName=codec)
    designs = BuildScales()
    assert project.models.keys() == project.plots.keys() == designs.keys()
    assert project.SelectModel() is project.models["historical"]

    for modelId, scaleId in (("historical", "universal"), ("linear", "ruspini"), ("points", "points")):
        definition = project.models[modelId].scales[scaleId]
        scale, policy = designs[modelId]
        assert project.plots[modelId].modelId == modelId and project.plots[modelId].scaleId == scaleId
        assert definition.fuzzification == policy

        for coordinate in (*PROBES, *(index / 128 for index in range(129))):
            expected = scale.Fuzzify(coordinate, policy)
            decoded = definition.scale.Fuzzify(coordinate, definition.fuzzification)
            assert [float(item.grade) for item in decoded.memberships] == pytest.approx(
                [float(item.grade) for item in expected.memberships], abs=1e-14, rel=0,
            )
            assert tuple(term.name for term in decoded.selectedTerms) == tuple(term.name for term in expected.selectedTerms)
            assert (decoded.isMatch, decoded.isTie) == (expected.isMatch, expected.isTie)


def test_DocumentedScaleFiguresAreLicensedAndLinkedInBothLocales():
    """Keep the canonical assets reachable from both guide pages."""

    assets = _CONTENT / "en" / "assets" / "figures"
    english = (_CONTENT / "en" / "guides" / "scale-design.md").read_text(encoding="utf-8")
    russian = (_CONTENT / "ru" / "guides" / "scale-design.md").read_text(encoding="utf-8")

    for name in _FIGURE_TITLES:
        assert not ValidateHeader(assets / name, _ROOT), f"{name} must carry its SPDX header"
        assert f"(../assets/figures/{name})" in english, f"{name} must be linked from the English guide"
        assert f"(../../en/assets/figures/{name})" in russian, f"{name} must be shared with the Russian guide"


def test_PublicExporterGeneratesThreeReadableScaleFigures(tmpPath):
    """Render each design with the production exporter and inspect SVG evidence."""

    pytest.importorskip("matplotlib", reason="The public figure exporter is optional")
    pytest.importorskip("PIL", reason="The public figure exporter is optional")
    generated = ExportFigures(tmpPath)
    tracked = _CONTENT / "en" / "assets" / "figures"
    assert {actual.name for actual in generated} == _FIGURE_TITLES.keys(), "Each scale has its own comparable figure"

    for actual in generated:
        assert not ValidateHeader(actual, tmpPath), f"{actual.name} must be generated with its SPDX header"
        rendered = ElementTree.parse(actual).getroot()
        recorded = ElementTree.parse(tracked / actual.name).getroot()
        expectedLabels = {"Normalized score", "Low", "Med", "High"}
        assert expectedLabels <= {item.text for item in rendered.findall(".//{*}text")}
        assert rendered.findtext("{*}title") == recorded.findtext("{*}title") == _FIGURE_TITLES[actual.name]
        assert rendered.get("viewBox") == recorded.get("viewBox")
