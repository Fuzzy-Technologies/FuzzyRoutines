# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Test the version and source stamping contracts of numbered builds."""

import json

import pytest

from tools.build_version import BuildVersion, StampProjectVersion
from tools.verify_installed_platform import DistributionVersion


@pytest.mark.parametrize(
    "sourceVersion,buildRef,buildNumber,expected",
    [
        ("2.2.dev0", "refs/heads/develop", "1", "2.2.dev1"),
        ("2.2.dev0", "refs/heads/master", "123", "2.2.123"),
        ("10.0.dev0", "refs/heads/develop", "9876543210", "10.0.dev9876543210"),
    ],
)
def test_BuildVersionUsesTheRunNumberAndBranch(sourceVersion, buildRef, buildNumber, expected):
    """Derive the new version without hardcoding the release line."""

    assert BuildVersion(sourceVersion, buildRef, buildNumber) == expected


@pytest.mark.parametrize("sourceVersion", ["2.2.0", "2.2.dev1", "2.2.0.dev0", "02.2.dev0", "2.2.dev0\n"])
def test_BuildVersionRejectsNoncanonicalSource(sourceVersion):
    """Only the unstamped X.Y.dev0 series is accepted as a numbered build input."""

    with pytest.raises(ValueError, match="canonical X.Y.dev0"):
        BuildVersion(sourceVersion, "refs/heads/develop", "15")


@pytest.mark.parametrize(
    "buildRef",
    ["develop", "refs/pull/42/merge", "refs/tags/master", "refs/heads/develop\n", "refs/heads/feature/master"],
)
def test_BuildVersionRejectsOtherRefs(buildRef):
    """Only full refs of the designated branches can generate numbered versions."""

    with pytest.raises(ValueError, match="Build ref"):
        BuildVersion("2.2.dev0", buildRef, "15")


@pytest.mark.parametrize("buildNumber", ["", "0", "001", "-1", "+1", " 12", "12\n", "1.5", "１２", 12])
def test_BuildVersionRejectsNoncanonicalRunNumbers(buildNumber):
    """Run numbers must be strings of canonical positive ASCII digits."""

    with pytest.raises(ValueError, match="Build number"):
        BuildVersion("2.2.dev0", "refs/heads/master", buildNumber)


def test_ProjectStampChangesOnlyTheProjectVersion(tmpPath):
    """Keep the original quoting, comments, line endings, and other tables."""

    pyprojectPath = tmpPath / "pyproject.toml"
    source = b"[project] # metadata\r\nversion = '2.2.dev0' # pin\r\n[tool.example]\r\nversion = '2.2.dev0'\r\n"
    pyprojectPath.write_bytes(source)

    StampProjectVersion(pyprojectPath, "2.2.123")

    assert pyprojectPath.read_bytes() == source.replace(b"'2.2.dev0'", b"'2.2.123'", 1)


def test_ProjectStampRefusesAlternateMetadataChange(tmpPath):
    """Reject matching text within a multiline string before writing any change."""

    pyprojectPath = tmpPath / "pyproject.toml"
    source = '[project]\ndescription = """\nversion = "2.2.dev0"\n"""\nversion = "2.2.dev0"\n'
    pyprojectPath.write_text(source, encoding="utf-8")

    with pytest.raises(ValueError, match="must only change project.version"):
        StampProjectVersion(pyprojectPath, "2.2.123")

    assert pyprojectPath.read_text(encoding="utf-8") == source


@pytest.mark.parametrize("target, number, expected", [
    ("refs/heads/develop", "135", "2.2.dev135"), ("refs/heads/master", "135", "2.2.135"), (None, None, "2.2.dev0"),
])
def test_InstalledVerificationUsesTheDistributionIdentity(tmpPath, target, number, expected):
    """Use the verified stamped version for installed probes, retaining local source defaults."""

    artifacts = {
        "wheel": (tmpPath / f"fuzzyroutines-{expected}-py3-none-any.whl", ""),
        "sdist": (tmpPath / f"fuzzyroutines-{expected}.tar.gz", ""),
    }
    report = {"source_revision": "a" * 40}

    if target:
        report.update(build_ref=target, build_number=number, package_version=expected)

    path = tmpPath / "reproducibility.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    assert DistributionVersion(tmpPath, "a" * 40, "2.2.dev0", artifacts) == expected

    with pytest.raises(ValueError, match="revisions differ"):
        DistributionVersion(tmpPath, "b" * 40, "2.2.dev0", artifacts)

    with pytest.raises(ValueError, match="filenames"):
        DistributionVersion(tmpPath, "a" * 40, "2.2.dev0", artifacts | {"sdist": (tmpPath / "other.tar.gz", "")})

    report["package_version"] = "2.2.333"
    path.write_text(json.dumps(report), encoding="utf-8")

    with pytest.raises(ValueError, match="branch and run number|Incomplete numbered"):
        DistributionVersion(tmpPath, "a" * 40, "2.2.dev0", artifacts)
