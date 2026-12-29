# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Offline release metadata contracts, independent of website availability."""

import tomllib
from pathlib import Path

from tools.release_content import PublishedVersion

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED_VERSION = PublishedVersion(ROOT)


def test_OnlineDiscoveryAndCitationFollowThePublishedVersion():
    """Keep candidate builds from implying that their source tag or release exists."""

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = PUBLISHED_VERSION
    urls = project["urls"]
    guide = "docs/site/content/en/agent-quickstart.md"
    assert urls["Agent Quick Start"] == f"{urls['Documentation']}agent-quickstart/"
    assert (ROOT / guide).is_file()
    assert urls["Documentation"] == f"{urls['Homepage']}api/latest/en/"
    assert urls["Issues"] == f"{urls['Repository']}/issues"
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8").splitlines()
    assert f'version: "{version}"' in citation
    assert f"url: https://pypi.org/project/{project['name']}/{version}/" in citation
    assert f"license: {project['license']}" in citation
    assert f"repository-code: {urls['Repository']}" in citation
    assert "include CITATION.cff" in (ROOT / "MANIFEST.in").read_text(encoding="utf-8").splitlines()
