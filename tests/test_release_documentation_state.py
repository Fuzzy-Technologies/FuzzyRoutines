# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Published-baseline evidence and usable candidate installation instructions."""

import importlib.metadata
import re
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from tools.locale_documentation import ProtectedPageParts
from tools.release_content import PublishedVersion

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATHS = (
    "docs/migration/1.0.3-to-2.0.0.md",
    "docs/site/content/ru/migration/1.0.3-to-2.0.0.md",
)
PYPI_RELEASE = "https://pypi.org/project/fuzzyroutines/2.0.0/"
GITHUB_RELEASE = "https://github.com/Fuzzy-Technologies/FuzzyRoutines/releases/tag/v2.0.0"
PUBLISHED_VERSION = PublishedVersion(ROOT)


def test_ReadmeLinksRemainUsableFromThePackageIndex():
    """Keep package-description links independent of GitHub's relative URL rules."""

    text = (ROOT / "README.md").read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([^)]+)\)", text)
    assert targets, "The README must provide a documentation route"
    assert all(urlsplit(target).scheme == "https" and urlsplit(target).netloc for target in targets), "README links must work when rendered as the PyPI package description"


@pytest.mark.parametrize("relativePath", (
    "README.md", "docs/index.html", "docs/ru/index.html", "docs/llms.txt",
    *(f"docs/site/content/{locale}/{guide}.md" for locale in ("en", "ru")
      for guide in ("quick-start", "agent-quickstart", "guides/numpy-batches")),
))
def test_ProductEntryPointsInstallThePublishedVersion(relativePath):
    """Keep online onboarding reproducible for the documented published release."""

    text = (ROOT / relativePath).read_text(encoding="utf-8")
    pins = re.findall(r"fuzzyroutines(?:\[numpy\])?==([0-9.]+)", text)
    assert pins and set(pins) == {PUBLISHED_VERSION}, "Online installation commands must match the published release"
    assert f"https://pypi.org/project/fuzzyroutines/{PUBLISHED_VERSION}/" in text
    assert "$FUZZYROUTINES_WHEEL" not in text, "Published instructions must work without local artifacts"


@pytest.mark.parametrize("relativePath", ("README.md", "docs/llms.txt"))
def test_AgentDiscoveryLinksCurrentGuideAndTaggedRecipe(relativePath):
    """Keep live installation guidance separate from the reproducible executable."""

    text = (ROOT / relativePath).read_text(encoding="utf-8")
    guide = "https://fuzzy-technologies.github.io/FuzzyRoutines/api/latest/en/agent-quickstart/"
    recipe = f"https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v{PUBLISHED_VERSION}/examples/agent_recipe.py"
    assert f"]({guide})" in text and (ROOT / "docs/site/content/en/agent-quickstart.md").is_file()
    assert f"]({recipe})" in text and (ROOT / "examples/agent_recipe.py").is_file()


def test_ProjectArtworkIsReusableAcrossVersions():
    """Keep the original wide and square artwork discoverable from the README."""

    directory = ROOT / "docs/assets/promo"
    names = {f"FTech-card-FuzzyRoutines-{shape}.{extension}" for shape in ("4", "4a") for extension in ("gif", "png", "mp4")}
    assert names <= {item.name for item in directory.iterdir() if item.is_file()}
    assert not list(directory.glob("*.zip"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert 'src="https://raw.githubusercontent.com/Fuzzy-Technologies/FuzzyRoutines/master/docs/assets/promo/FTech-card-FuzzyRoutines-4.gif"' in readme
    assert "https://github.com/Fuzzy-Technologies/FuzzyRoutines/tree/master/docs/assets/promo" in readme


@pytest.mark.parametrize("locale", ("en", "ru"))
@pytest.mark.parametrize("installedVersion", (PUBLISHED_VERSION, "2.1.0", "2.2.dev339", "2.2.339rc1"))
def test_BatchGuideChecksTheInstalledCandidateBeforeUsingItsApi(locale, installedVersion, monkeypatch):
    """Exercise the copyable version guard against the candidate and wrong versions."""

    text = (ROOT / "docs/site/content" / locale / "guides/numpy-batches.md").read_text(encoding="utf-8")
    recipe = next(block for block in re.findall(r"```bash\n(.*?)\n```", text, re.DOTALL) if "fuzzyroutines[numpy]==" in block)
    commands = [shlex.split(line) for line in recipe.splitlines()]
    guard = next(command for command in commands if "-c" in command)
    guardIndex = commands.index(guard)
    installIndex = next(index for index, command in enumerate(commands) if command[:4] == ["python", "-m", "pip", "install"])
    assert installIndex < guardIndex, "Check the package that was just installed"
    assert commands[installIndex][4:] == [f"fuzzyroutines[numpy]=={PUBLISHED_VERSION}"]
    assert "-I" in guard, "A checkout must not shadow the installed candidate"
    monkeypatch.setattr(importlib.metadata, "version", lambda package: installedVersion)
    with pytest.raises(SystemExit) as outcome:
        exec(guard[guard.index("-c") + 1], {})  # noqa: S102 - Execute the reviewed local documentation fixture.
    assert (outcome.value.code == 0) == (installedVersion == PUBLISHED_VERSION), "Only the documented exact candidate may proceed"
    canonical = (ROOT / "docs/site/content/en/guides/numpy-batches.md").read_text(encoding="utf-8")
    assert ProtectedPageParts(text) == ProtectedPageParts(canonical), "Translations must preserve executable and mathematical fragments"


@pytest.mark.parametrize("relativePath", MIGRATION_PATHS)
def test_MigrationLocalesPointToThePublishedBaseline(relativePath):
    """Keep release-specific migration claims tied to actual published artifacts."""

    text = (ROOT / relativePath).read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)]+)\)", text)
    assert PYPI_RELEASE in links and GITHUB_RELEASE in links, "Every migration locale must link its published PyPI baseline and verified release artifacts"
    staleStatements = ("prepared `2.0.0` candidate", "подготовленный кандидат `2.0.0`", "已准备好的 `2.0.0` 候选版本")
    assert not any(statement in text for statement in staleStatements), "Published 2.0 must not be presented as an unreleased candidate"
    canonical = (ROOT / MIGRATION_PATHS[0]).read_text(encoding="utf-8")
    assert ProtectedPageParts(text) == ProtectedPageParts(canonical), "Publication-status edits must preserve every protected mathematical and executable fragment"
    assert "{#migration-notes-103-to-the-planned-200-release}" in text, "Keep the historical explicit anchor stable for existing migration links"


def test_CurrentStatusDistinguishesThePublishedBaselineFromTheCheckout():
    """Tie the living status page to the published package and the actual source version."""

    summary = (ROOT / "docs/current-status.md").read_text(encoding="utf-8").split("\n## ", 1)[0]
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

    assert f"https://pypi.org/project/fuzzyroutines/{PUBLISHED_VERSION}/" in summary, "Missing published baseline."
    assert f"{PUBLISHED_VERSION} has not been published" not in summary, "The stable package is already available."
    assert f"`{version}`" in summary, "The status page must identify the checkout version."


def test_ReadinessSeparatesProductionEvidenceFromNewCandidateAcceptance():
    """Retain immutable 2.0 publication evidence and an independent future gate."""

    text = (ROOT / "docs/release-readiness.md").read_text(encoding="utf-8")
    assert PYPI_RELEASE in text and GITHUB_RELEASE in text, "Living readiness must identify the published baseline"
    assert "actions/runs/38087564208" in text and "49c9aee67a60cad74bc9494943b8745b72d2f43c" in text, "Publication claims need the successful production run and its exact source"
    assert "blob/v2.0.0/docs/release-readiness.md" in text, "Historical preparation evidence must remain available at its immutable tag"
    assert "issues/337" in text and "## Current 2.1 development gate" in text, "Current candidate acceptance must have its own explicitly separate owner"
    assert "## Audit follow-ups" in text, "Existing audit-follow-up links must remain navigable"


@pytest.mark.parametrize("version", ("2.0.0", "2.1.0.dev0", "2.1.0rc1", "2.2.dev0", "2.2.dev123", "2.2.123"))
def test_PackagingRecipeSelectsTheWheelThatWasJustBuilt(tmpPath, version):
    """Resolve the documented install operand against stable and candidate builds."""

    text = (ROOT / "docs/release-packaging-notes.md").read_text(encoding="utf-8")
    operand = re.search(r"^python -m pip install --force-reinstall (\S+)$", text, re.MULTILINE).group(1)
    distribution = tmpPath / "dist" / f"fuzzyroutines-{version}-py3-none-any.whl"
    distribution.parent.mkdir()
    distribution.touch()
    assert list(tmpPath.glob(operand)) == [distribution], "The clean-output recipe must select the actual candidate wheel rather than a hard-coded 2.0 filename"


@pytest.mark.parametrize(("version", "wheelCount"), (
    ("2.2.dev0", 1),
    ("2.2.dev123", 1),
    ("2.2.123", 1),
    ("2.2.123", 0),
    ("2.2.123", 2),
))
def test_CandidateGuidesInstallTheMatchingLocalWheel(tmpPath, monkeypatch, version, wheelCount):
    """Run both guides' wheel selection against local, numbered, and ambiguous outputs."""

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    summary = (ROOT / "docs/current-status.md").read_text(encoding="utf-8").split("\n## ", 1)[0]
    guides = re.findall(r"\]\((release-notes-[^()]+\.md)\)", summary)
    wheel = f"dist/{project['name']}-{version}-py3-none-any.whl"
    recipes = []

    assert len(guides) == 2, "Link both candidate guides from the current status"
    english, russian = sorted(guides)
    assert russian == english.removesuffix(".md") + ".ru.md", "Link matching English and Russian guides"

    (tmpPath / "dist").mkdir()

    if wheelCount:
        (tmpPath / wheel).touch()

    if wheelCount == 2:
        (tmpPath / f"dist/{project['name']}-2.2.456-py3-none-any.whl").touch()

    monkeypatch.chdir(tmpPath)

    for guide in guides:
        text = (ROOT / "docs" / guide).read_text(encoding="utf-8")
        parts = ProtectedPageParts(text)
        recipes.append(parts)
        shellRecipes = [block for language, block in parts[0] if language == "sh"]
        assert len(shellRecipes) == 1, f"{guide} must give an unambiguous local install recipe"
        install, versionCheck, *_ = [shlex.split(line) for line in shellRecipes[0].splitlines()]
        assert install[:2] == ["python", "-c"] and len(install) == 3, f"{guide} must select the wheel with portable Python"
        assert versionCheck == ["python", "-I", "-m", "fuzzyroutines", "--version"], f"{guide} must check the installed version"
        assert all(wrappedVersion in text for wrappedVersion in (f"`{project['version']}`", "`2.2.devN`", "`2.2.N`")), f"{guide} must identify the local and numbered versions"
        invocations = []
        monkeypatch.setattr(subprocess, "check_call", invocations.append)

        if wheelCount == 1:
            exec(install[2], {})  # noqa: S102 - Execute the reviewed local documentation fixture.
            assert invocations == [[sys.executable, "-m", "pip", "install", f"{wheel}[config,yaml,plot,numpy]"]], f"{guide} must install the exact wheel with its extras"

        else:
            with pytest.raises(ValueError):
                exec(install[2], {})  # noqa: S102 - Execute the reviewed local documentation fixture.

            assert not invocations, f"{guide} must require exactly one wheel before installing"

    assert recipes[0] == recipes[1], "English and Russian qualification commands and formulas must agree"
