# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check the reproducible comparison, its project and native plot exports."""

import json
from fractions import Fraction
from math import isclose
from pathlib import Path
from xml.etree import ElementTree

import pytest

from examples.defuzzification import BuildProfiles, ExportFigures, ProjectDocument, Run
from fuzzyroutines.project_configuration import DumpProject, LoadProject

_ROOT = Path(__file__).resolve().parents[1]
_PROJECT = _ROOT / "examples" / "defuzzification_project.json"
_CONTENT = _ROOT / "docs" / "site" / "content"


@pytest.fixture(name="tmpPath")
def TmpPath(request):
    """Provide a disposable directory using the repository naming style."""
    return request.getfixturevalue("tmp_path")


def test_ComparisonMatchesIndependentMomentsAndTiedPeaks():
    """Derive the controls from the profile geometry and the atomic masses."""
    results = Run()
    asymmetric = results["asymmetric"]
    widths = (Fraction(1, 16), Fraction(3, 8), Fraction(1, 4))
    centers = (Fraction(1, 12), Fraction(5, 16), Fraction(2, 3))
    area = sum(widths)
    moment = sum(width * center for width, center in zip(widths, centers, strict=True))
    assert area == Fraction(11, 16) and moment == Fraction(37, 128)
    assert isclose(asymmetric["centroid"], moment / area, rel_tol=0, abs_tol=1e-12)
    assert asymmetric["bisector"] == Fraction(1, 8) + area / 2 - widths[0]
    assert (asymmetric["som"], asymmetric["mom"], asymmetric["lom"]) == (0.125, 0.3125, 0.5)

    tied = results["tied"]
    curve = BuildProfiles()["tied"]
    assert curve.Membership(tied["som"]) == curve.Membership(tied["lom"]) == 1
    assert tied["som"] == 0.125 and tied["lom"] == 0.875
    assert tied["mom"] == (tied["som"] + tied["lom"]) / 2 == tied["centroid"]
    assert tied["bisector"] == 0.375 and curve.Membership(tied["mom"]) == 0

    atoms = results["discrete"]
    assert isclose(atoms["centroid"], (2 + 10) / (0.25 + 1 + 1), rel_tol=0, abs_tol=1e-12)
    assert atoms["bisector"] == 2 and (atoms["som"], atoms["mom"], atoms["lom"]) == (2, 6, 10)


@pytest.mark.parametrize("codec", ("json", "yaml"))
def test_ProjectRoundTripsEveryExplicitMethod(codec):
    """Keep all six declared models and their method, domain and policy."""
    pytest.importorskip("jsonschema")
    if codec == "yaml":
        pytest.importorskip("yaml")

    raw = _PROJECT.read_bytes()
    assert json.loads(raw) == ProjectDocument()
    project = LoadProject(raw)
    restored = LoadProject(DumpProject(project, formatName=codec), formatName=codec)
    assert DumpProject(restored) == DumpProject(project)

    document = json.loads(DumpProject(restored))
    for modelId, model in document["models"].items():
        inference = model["inference"]
        if modelId == "centroid":
            assert "defuzzification" not in inference
            assert inference["centroid"] == {
                "domain": {"left": 0, "right": 1},
                "policy": {"absoluteTolerance": 1e-12, "relativeTolerance": 1e-12, "maximumDepth": 24},
            }

        else:
            method = "mom" if modelId == "tied-mom" else modelId
            assert "centroid" not in inference
            assert inference["defuzzification"] == {"method": method, "domain": {"left": 0, "right": 1}}


def test_ConsoleExampleExposesSelectedDefuzzificationAndTrace(capsys):
    """Use the ordinary calculator dispatcher with the shipped JSON project."""
    pytest.importorskip("jsonschema")
    from fuzzyroutines._cli import Main

    results = Run()
    for model in ("centroid", "bisector", "som", "mom", "lom", "tied-mom"):
        profile, method = ("tied", "mom") if model == "tied-mom" else ("asymmetric", model)
        arguments = ("infer", "--project", str(_PROJECT), "--model", model, "--input", "load=0.5", "--explain")
        code = Main(arguments)
        output = capsys.readouterr()
        assert code == 0 and not output.err, (model, output.err)
        result = json.loads(output.out)["result"]
        assert isclose(result["value"], results[profile][method], rel_tol=0, abs_tol=1e-12)
        assert result["method"] in ({"adaptive-simpson", "centroid"} if model == "centroid" else {method})
        assert tuple(item["firingStrength"] for item in result["trace"]["rules"]) == (
            (1, 1) if model == "tied-mom" else (1,)
        )


def test_PublicExporterRegeneratesBothComparisonFigures(tmpPath):
    """Check published and regenerated SVG labels and expected markers."""
    pytest.importorskip("matplotlib")
    files = ExportFigures(tmpPath)
    expected = {
        "defuzzification-asymmetric.svg": {"centroid: 0.420455", "bisector: 0.40625", "SOM: 0.125", "MOM: 0.3125", "LOM: 0.5"},
        "defuzzification-tied.svg": {"centroid / MOM: 0.5", "bisector: 0.375", "SOM: 0.125", "LOM: 0.875"},
    }

    geometry = {
        "defuzzification-asymmetric.svg": ((37 / 88, 1), (13 / 32, 1), (0.125, 1), (0.3125, 1), (0.5, 1)),
        "defuzzification-tied.svg": ((0.5, 0), (0.375, 0), (0.125, 1), (0.875, 1)),
    }

    assert {path.name for path in files} == set(expected)
    for actual in files:
        committed = _CONTENT / "en" / "assets" / "figures" / actual.name
        for path in (actual, committed):
            assert "SPDX-License-Identifier: Apache-2.0" in path.read_text(encoding="utf-8").splitlines()[3]
            parsed = ElementTree.parse(path)
            texts = {element.text for element in parsed.findall(".//{*}text")}
            assert {"Membership", "Output coordinate", *expected[path.name]} <= texts
            viewport = parsed.find(".//{*}clipPath/{*}rect")
            assert viewport is not None
            left, top, width, height = (float(viewport.attrib[key]) for key in ("x", "y", "width", "height"))

            for index, (coordinate, grade) in enumerate(geometry[path.name], start=1):
                point = parsed.find(f".//{{*}}g[@id='series-{index}-markers']/.//{{*}}use")
                assert point is not None
                assert isclose((float(point.attrib["x"]) - left) / width, coordinate, rel_tol=0, abs_tol=1e-8)
                assert isclose(1 - (float(point.attrib["y"]) - top) / height, grade, rel_tol=0, abs_tol=1e-8)

    for locale in ("en", "ru"):
        guide = (_CONTENT / locale / "guides" / "centroid.md").read_text(encoding="utf-8")
        assert all(name in guide for name in expected)
        assert all(cell in guide for cell in ("37/88", "13/32", "5/16", "3/8", "0.40625"))
