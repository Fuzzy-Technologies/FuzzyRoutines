# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Round trips and validation for configured discrete and interpolated grades."""

import json
from fractions import Fraction
from math import copysign
from pathlib import Path

import pytest

from fuzzyroutines.configuration import AssembleModel, ConfigurationError, DumpModel, LoadModel, SugenoBinding
from fuzzyroutines.exceptions import InvalidDomainError
from fuzzyroutines.point_membership import DiscreteMembershipTable, PiecewiseLinearMembership
from fuzzyroutines.project_configuration import DumpProject, LoadProject

pytest.importorskip("jsonschema")

_FIXTURES = Path(__file__).resolve().parents[1] / "docs" / "schemas" / "config-v1" / "fixtures"
_POINT_FIXTURE = _FIXTURES / "valid-point-memberships.json"


def _CheckMemberships(model, boundary):
    """Check loaded evaluator data, exact lookup, interpolation and extension."""

    table = model.memberships["table"]
    curve = model.memberships["curve"]
    assert type(table) is DiscreteMembershipTable
    assert type(curve) is PiecewiseLinearMembership
    assert table.points == ((-2, -0.0), (0, 0.5), (2.75, 1))
    assert table.universe == model.universes["sampled"]
    assert copysign(1, table(-2)) == -1, "The stored sample must retain signed zero."
    assert table(0) == 0.5
    assert model.scales["samples"].scale.terms[0].fuzzySet.membershipFunction is table
    assert model.scales["interpolated"].scale.terms[0].fuzzySet.membershipFunction is curve

    with pytest.raises(InvalidDomainError):
        table(1)

    assert curve.knots == ((-2, 0.25), (-0.75, 0.75), (2.75, 0.5))
    assert curve.boundary == boundary
    assert tuple(curve(coordinate) for coordinate, _ in curve.knots) == (0.25, 0.75, 0.5)
    assert (curve(-1.375), curve(1)) == (0.5, 0.625), "Use the actual width of each knot interval."

    if boundary == "error":
        for coordinate in (-3, 3):
            with pytest.raises(InvalidDomainError):
                curve(coordinate)

    else:
        assert (curve(-3), curve(3)) == ((0, 0) if boundary == "zero" else (0.25, 0.5))


@pytest.mark.parametrize("boundary", ("error", "zero", "clamp"))
def test_PointModelRoundTripPreservesIrregularKnotsAndBoundaryPolicies(boundary):
    """Rebuild point families from JSON and via named runtime assembly."""

    document = json.loads(_POINT_FIXTURE.read_bytes())
    document["memberships"]["curve"]["parameters"]["boundary"] = boundary
    model = LoadModel(json.dumps(document).encode())
    _CheckMemberships(model, boundary)
    assembled = AssembleModel(model.universes, model.memberships, model.scales)
    encoded = DumpModel(assembled)
    assert json.loads(encoded) == document
    assert DumpModel(LoadModel(encoded)) == encoded
    _CheckMemberships(LoadModel(encoded), boundary)


@pytest.mark.parametrize("formatName", ("json", "yaml"))
@pytest.mark.parametrize("boundary", ("error", "zero", "clamp"))
def test_PointProjectRoundTripPreservesScaleAndInferenceBindings(formatName, boundary):
    """Round-trip both point families and a configured Sugeno runtime model."""

    if formatName == "yaml":
        pytest.importorskip("yaml")

    document = json.loads((_FIXTURES / "valid-project.json").read_bytes())
    points = json.loads(_POINT_FIXTURE.read_bytes())
    points["memberships"]["curve"]["parameters"]["boundary"] = boundary
    document["models"]["points"] = points
    document["models"]["weighted"]["memberships"]["rising"] = {
        "family": "piecewise_linear", "parameters": {"knots": [[0, 0], [0.25, 0.125], [1, 1]], "boundary": "error"},
    }
    original = LoadProject(json.dumps(document).encode())
    encoded = DumpProject(original, formatName=formatName)
    project = LoadProject(encoded, formatName=formatName)
    assert DumpProject(project, formatName=formatName) == encoded
    assert DumpProject(project) == DumpProject(original)
    _CheckMemberships(project.SelectModel("points"), boundary)
    inference = project.SelectModel().inference
    assert isinstance(inference, SugenoBinding)
    assert inference.model.Evaluate({"Risk": 0.25}).value == 0.296875


def test_PointModelCodecLeavesMembershipsUnevaluated(monkeypatch):
    """Load and export the declared points without sampling either evaluator."""

    def RejectEvaluation(*arguments, **options):
        """Fail if serialization evaluates a membership."""

        raise AssertionError("Point membership must remain unevaluated during configuration.")

    monkeypatch.setattr(DiscreteMembershipTable, "__call__", RejectEvaluation)
    monkeypatch.setattr(PiecewiseLinearMembership, "__call__", RejectEvaluation)
    assert DumpModel(LoadModel(_POINT_FIXTURE.read_bytes()))


@pytest.mark.parametrize(
    ("family", "parameters", "category", "suffix"),
    (
        ("discrete_table", {"points": []}, "invalid-shape", "/points"),
        ("discrete_table", {"points": [[0, 0]], "boundary": "zero"}, "invalid-shape", "/boundary"),
        ("discrete_table", {"points": [[0, 0, 0]]}, "invalid-shape", "/points/0"),
        ("discrete_table", {"points": [[True, 0]]}, "invalid-shape", "/points/0/0"),
        ("discrete_table", {"points": [[0, "0"]]}, "invalid-shape", "/points/0/1"),
        ("discrete_table", {"points": [[0, 1.25]]}, "invalid-shape", "/points/0/1"),
        ("discrete_table", {"points": [[0, 0], [-1, 1]]}, "invalid-value", "/points/1/0"),
        ("piecewise_linear", {"knots": [[0, 0]], "boundary": "zero"}, "invalid-shape", "/knots"),
        ("piecewise_linear", {"knots": [[0, 0], [1, 1]]}, "invalid-shape", "/boundary"),
        ("piecewise_linear", {"knots": [[0, 0], [1, 1]], "boundary": "extend"}, "invalid-shape", "/boundary"),
        ("piecewise_linear", {"knots": [[0, 0], [-0.0, 1]], "boundary": "zero"}, "invalid-value", "/knots/1/0"),
        (
            "piecewise_linear", {"knots": [[2**53, 0], [2**53 + 1, 1]], "boundary": "error"},
            "invalid-value", "/knots/1/0",
        ),
    ),
)
def test_InvalidPointDefinitionsIdentifyTheOffendingWireField(family, parameters, category, suffix):
    """Reject malformed data, duplicate coordinates and binary64 collisions."""

    document = json.loads(_POINT_FIXTURE.read_bytes())
    document["memberships"]["bad"] = {"family": family, "parameters": parameters}

    with pytest.raises(ConfigurationError) as failure:
        LoadModel(json.dumps(document).encode())

    assert (failure.value.category, failure.value.pointer) == (category, f"/memberships/bad/parameters{suffix}")


def test_InvalidYamlPointDefinitionRetainsTheInlineModelPointer():
    """Locate the second knot when inline YAML coordinates collapse in binary64."""

    pytest.importorskip("yaml")
    model = json.loads(_POINT_FIXTURE.read_bytes())
    model["memberships"]["curve"]["parameters"]["knots"] = [[2**53, 0], [2**53 + 1, 1]]
    encoded = json.dumps({"kind": "project", "schemaVersion": 1, "models": {"calibration": model}}).encode()

    with pytest.raises(ConfigurationError) as failure:
        LoadProject(encoded, formatName="yaml")

    assert (failure.value.category, failure.value.pointer) == (
        "invalid-value", "/models/calibration/memberships/curve/parameters/knots/1/0",
    )


@pytest.mark.parametrize(
    ("source", "suffix"),
    (
        (DiscreteMembershipTable(((0, Fraction(1, 3)),)), "/points/0/1"),
        (PiecewiseLinearMembership(((2**53, 0), (2**53 + 1, 1))), "/knots/1/0"),
    ),
)
def test_PointExportRejectsSourceRounding(source, suffix):
    """Fail at the source scalar before it can round or collapse a knot."""

    model = LoadModel(_POINT_FIXTURE.read_bytes())

    with pytest.raises(ConfigurationError) as failure:
        AssembleModel(model.universes, {**model.memberships, "bad": source}, model.scales)

    assert (failure.value.category, failure.value.pointer) == (
        "unsupported-source", f"/memberships/bad/parameters{suffix}",
    )


def test_PointExportAcceptsAnExactlyRepresentableRationalGrade():
    """Serialize binary fractions as wire numbers without rounding their values."""

    model = LoadModel(_POINT_FIXTURE.read_bytes())
    table = DiscreteMembershipTable(((0, Fraction(1, 8)),))
    assembled = AssembleModel(model.universes, {**model.memberships, "exact": table}, model.scales)
    loaded = LoadModel(DumpModel(assembled)).memberships["exact"]
    assert loaded(0) == table(0)


@pytest.mark.parametrize("universe", ("interval", "incomplete"))
def test_TableScaleRequiresItsExactDiscreteUniverse(universe):
    """Reject a scale that would give a table a different universe."""

    document = json.loads(_POINT_FIXTURE.read_bytes())
    document["universes"]["incomplete"] = {"kind": "discrete", "points": [-2, 0]}
    document["scales"]["samples"]["universe"] = universe

    with pytest.raises(ConfigurationError) as failure:
        LoadModel(json.dumps(document).encode())

    assert (failure.value.category, failure.value.pointer) == (
        "invalid-relationship", "/scales/samples/terms/0/membership",
    )


def test_TableCannotSupplyContinuousRepresentatives():
    """Keep centroid representatives limited to continuous scale universes."""

    document = json.loads(_POINT_FIXTURE.read_bytes())
    document["scales"]["samples"]["representatives"] = {
        "windows": {"sample": {"left": -2, "right": 0}},
        "policy": {"absoluteTolerance": 1e-12, "relativeTolerance": 1e-10, "maximumDepth": 20},
    }

    with pytest.raises(ConfigurationError) as failure:
        LoadModel(json.dumps(document).encode())

    assert (failure.value.category, failure.value.pointer) == ("invalid-value", "/scales/samples/representatives")


def test_TableCannotSupplyAContinuousMamdaniOutput():
    """Keep configured Mamdani outputs restricted to continuous scales."""

    points = json.loads(_POINT_FIXTURE.read_bytes())
    model = json.loads((_FIXTURES / "valid-project.json").read_bytes())["models"]["centroid"]
    model["memberships"]["table"] = points["memberships"]["table"]
    model["universes"]["sampled"] = points["universes"]["sampled"]
    model["scales"]["samples"] = points["scales"]["samples"]
    model["inference"]["output"]["scale"] = "samples"
    model["inference"]["rules"][0]["consequent"] = "sample"

    with pytest.raises(ConfigurationError) as failure:
        LoadModel(json.dumps(model).encode())

    assert (failure.value.category, failure.value.pointer) == ("invalid-value", "/inference/output/scale")
