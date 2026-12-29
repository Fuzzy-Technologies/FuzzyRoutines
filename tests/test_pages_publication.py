# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Deterministic contracts for GitHub Pages composition and publication."""

import json
from pathlib import Path

import pytest

from tools import compose_pages_site as composePagesSite

PROJECTROOT = Path(__file__).parents[1]
WORKFLOWPATH = PROJECTROOT / ".github" / "workflows" / "api-reference.yml"


def CreateApiFixture(apiRoot):
    """Create the smallest generated API tree accepted by the composer."""

    (apiRoot / "api").mkdir(parents=True)
    (apiRoot / "search").mkdir()
    (apiRoot / "index.html").write_text("<html>English API</html>", encoding="utf-8")
    (apiRoot / "api" / "index.html").write_text(
        "<html>API index</html>",
        encoding="utf-8",
    )
    (apiRoot / "objects.inv").write_bytes(b"inventory")
    (apiRoot / "search" / "search_index.json").write_text("{}", encoding="utf-8")


def test_PagesCompositionPublishesEnglishAndHonestRussianFallbacks(tmpPath):
    """Keep both supported routes and remove retired routes from rebuilt output."""

    apiRoot = tmpPath / "generated-api"
    outputRoot = tmpPath / "pages"
    CreateApiFixture(apiRoot)

    for route in ("zh-CN", "api/latest/zh-CN"):
        directory = outputRoot / route
        directory.mkdir(parents=True)
        (directory / "index.html").write_text("Previous locale artifact", encoding="utf-8")

    composePagesSite.ComposeSite(apiRoot, outputRoot)

    englishPage = outputRoot / "api" / "latest" / "en" / "index.html"
    russianPage = outputRoot / "api" / "latest" / "ru" / "index.html"
    assert englishPage.read_text(encoding="utf-8") == "<html>English API</html>"
    fallbackText = russianPage.read_text(encoding="utf-8")

    assert "Reviewed documentation is not available" in fallbackText
    assert "/api/latest/en/" in fallbackText
    assert 'rel="canonical"' in fallbackText
    assert not (outputRoot / "zh-CN").exists()
    assert {route.name for route in (outputRoot / "api/latest").iterdir()} == {"en", "ru"}


def test_PagesCompositionRejectsIncompleteApiInputBeforeWriting(tmpPath):
    """Fail closed rather than publishing a partial API reference."""

    apiRoot = tmpPath / "incomplete-api"
    outputRoot = tmpPath / "pages"
    apiRoot.mkdir()

    try:
        composePagesSite.ComposeSite(apiRoot, outputRoot)

    except FileNotFoundError as error:
        assert "generated API reference is incomplete" in str(error)

    else:
        raise AssertionError("incomplete API input must fail Pages composition")

    assert not outputRoot.exists()


def test_DraftLocalesAreAvailableOnlyInAnExplicitReviewArtifact(tmpPath):
    """Production composition must not replace honest fallbacks with unapproved prose."""

    apiRoot = tmpPath / "english"
    CreateApiFixture(apiRoot)
    localeRoot = tmpPath / "locales"
    CreateApiFixture(localeRoot / "ru/site")
    (localeRoot / "ru/evidence.json").write_text(json.dumps({"approved": False}), encoding="utf-8")
    publicRoot = tmpPath / "public"
    reviewRoot = tmpPath / "review"
    composePagesSite.ComposeSite(apiRoot, publicRoot, localeRoot)
    composePagesSite.ComposeSite(apiRoot, reviewRoot, localeRoot, includeDrafts=True)
    assert "Reviewed documentation is not available" in (publicRoot / "api/latest/ru/index.html").read_text(encoding="utf-8")
    assert (reviewRoot / "api/latest/ru/index.html").read_text(encoding="utf-8") == "<html>English API</html>"
    deepFallback = (publicRoot / "api/latest/ru/api/index.html").read_text(encoding="utf-8")
    assert "/api/latest/en/api/" in deepFallback
    assert 'href="../../../../assets/site.css"' in deepFallback


@pytest.mark.parametrize("candidateVersion", ["2.0.0", "2.1.0.dev0"])
def test_PagesVersionIndexDoesNotInventAnUnreleasedVersion(tmpPath, monkeypatch, candidateVersion):
    """Expose the moving route and real historical sources without fake snapshots."""

    apiRoot = tmpPath / "generated-api"
    outputRoot = tmpPath / "pages"
    CreateApiFixture(apiRoot)
    metadataPath = tmpPath / "pyproject.toml"
    metadataPath.write_text(f'[project]\nversion = "{candidateVersion}"\n', encoding="utf-8")
    monkeypatch.setattr(composePagesSite, "PROJECTMETADATA", metadataPath)

    composePagesSite.ComposeSite(apiRoot, outputRoot)
    versionText = (
        outputRoot / "api" / "versions" / "index.html"
    ).read_text(encoding="utf-8")

    assert candidateVersion in versionText
    assert "../latest/en/quick-start/" in versionText
    assert "https://pypi.org/project/fuzzyroutines/" in versionText
    assert "../latest/en/" in versionText
    assert "Separately hosted documentation snapshots for individual releases" in versionText
    assert "are not currently provided" in versionText
    assert "https://github.com/Fuzzy-Technologies/FuzzyRoutines/tags" in versionText
    assert "/api/versions/&lt;version&gt;/" not in versionText


def test_PagesWorkflowBuildsEveryReviewButDeploysOnlyMaster():
    """Keep documentation builds independent from production publication."""

    workflowText = WORKFLOWPATH.read_text(encoding="utf-8")

    assert "actions/upload-pages-artifact@v3" in workflowText
    assert "actions/deploy-pages@v4" in workflowText
    assert "github.event_name == 'push'" in workflowText
    assert "github.ref == 'refs/heads/master'" in workflowText
    assert "pages: write" in workflowText
    assert "id-token: write" in workflowText
    assert "python tools/compose_pages_site.py" in workflowText


def test_PagesCompositionDistributesStandaloneAgentEntrypoints(tmpPath):
    """Publish canonical instructions and recipe bytes without requiring a checkout."""

    apiRoot = tmpPath / "generated-api"
    outputRoot = tmpPath / "pages"
    CreateApiFixture(apiRoot)
    composePagesSite.ComposeSite(apiRoot, outputRoot)
    assert (outputRoot / "llms.txt").read_bytes() == (PROJECTROOT / "docs/llms.txt").read_bytes()
    assert (outputRoot / "recipes/agent_recipe.py").read_bytes() == (PROJECTROOT / "examples/agent_recipe.py").read_bytes()
    assert (outputRoot / "recipes/requirements-plots.txt").read_bytes() == (PROJECTROOT / "docs/requirements-plots.txt").read_bytes()


def test_RussianLandingPublishesIndependentlyOfApiTranslationApproval(tmpPath):
    """Product locales remain complete pages even when API locales use explicit fallback."""

    apiRoot = tmpPath / "generated-api"
    outputRoot = tmpPath / "pages"
    CreateApiFixture(apiRoot)
    composePagesSite.ComposeSite(apiRoot, outputRoot)

    page = outputRoot / "ru/index.html"
    assert page.read_bytes() == (PROJECTROOT / "docs/ru/index.html").read_bytes()
    assert '<html lang="ru">' in page.read_text(encoding="utf-8")
    assert 'id="quickstart-code"' in page.read_text(encoding="utf-8")
    assert "Reviewed documentation is not available" in (outputRoot / "api/latest/ru/index.html").read_text(encoding="utf-8")


def test_MissingProductLocaleDoesNotReplaceExistingArtifact(tmpPath, monkeypatch):
    """Reject an incomplete source set before removing a previously composed artifact."""

    apiRoot = tmpPath / "generated-api"
    outputRoot = tmpPath / "pages"
    CreateApiFixture(apiRoot)
    productRoot = tmpPath / "product"
    productRoot.mkdir()
    (productRoot / "index.html").write_text("English", encoding="utf-8")
    outputRoot.mkdir()
    previous = outputRoot / "previous.html"
    previous.write_text("Existing artifact", encoding="utf-8")
    monkeypatch.setattr(composePagesSite, "PRODUCTROOT", productRoot)

    try:
        composePagesSite.ComposeSite(apiRoot, outputRoot)

    except FileNotFoundError as error:
        assert "localized product page is missing" in str(error)

    else:
        raise AssertionError("Missing Russian landing source must fail composition.")

    assert previous.read_text(encoding="utf-8") == "Existing artifact"
