# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Fail-closed CI scope selection and exact-revision evidence contracts."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tools.ci_policy import (
    DOCUMENTATION_TESTS,
    PUBLIC_TESTS,
    TOOL_TESTS,
    Git,
    ReadPolicy,
    SelectPolicy,
    Trailers,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "Fuzzy-Technologies/FuzzyRoutines"
TRACKED = {
    "tests/test_ci_policy.py", "tests/test_membership_function_contracts.py",
    "tests/test_trusted_publishing_workflow.py", "tests/test_pr_merge_links.py",
    "tests/test_platform_workflow.py",
    *DOCUMENTATION_TESTS, *PUBLIC_TESTS, *TOOL_TESTS.values(),
}


def Event(action="synchronize", base="develop", *, head="feature", headRepository=REPOSITORY):
    """Return minimal PR metadata without pretending to supply Git evidence."""

    return {
        "action": action,
        "pull_request": {
            "base": {"ref": base, "repo": {"full_name": REPOSITORY}},
            "head": {"ref": head, "repo": {"full_name": headRepository}},
        },
    }


@pytest.mark.parametrize("eventName,event,trailers", [
    ("pull_request", Event("opened"), {}),
    ("pull_request", Event(base="master"), {}),
    ("pull_request", Event(), {"ci-full": "true"}),
    ("workflow_dispatch", {}, {}),
    ("push", {"ref": "refs/heads/master"}, {}),
])
def test_ExplicitFullTriggersCannotBecomeFocused(eventName, event, trailers):
    """Preserve opening, correction and release full-gate requirements."""

    policy = SelectPolicy(eventName, event, ["fuzzyroutines/membership.py"], trailers, TRACKED)

    assert policy["full"] is True
    assert policy["documentation"] is True
    assert policy["package"] is True
    assert policy["macos"] is False


@pytest.mark.parametrize("action", ["opened", "synchronize", "reopened"])
def test_DevelopCodePromotionRequiresMacOSForEveryPrAction(action):
    """Keep the platform requirement on new and updated code promotions."""

    policy = SelectPolicy("pull_request", Event(action, "master", head="develop"), ["setup.py"], {}, TRACKED)

    assert policy["macos"] is True
    assert policy["macos_reason"] == "promotion-code"


@pytest.mark.parametrize("changes,requiresMacOS,reason", [
    (["README.md"], False, "promotion-documentation"),
    (["docs/index.html", "docs/ru/index.html", "tests/test_pages_site.py"], False, "promotion-documentation"),
    (["docs/assets/site.css", "docs/assets/site.js", *DOCUMENTATION_TESTS], False, "promotion-documentation"),
    (["examples/README.md", "docs/llms.txt", "tests/test_pages_publication.py"], False, "promotion-documentation"),
    (["README.md", "fuzzyroutines/membership.py"], True, "promotion-code"),
    (["examples/agent_recipe.py"], True, "promotion-code"),
    (["docs/api-evaluation/agent_usability_example.py"], True, "promotion-code"),
    (["docs/site/api-discovery.toml"], True, "promotion-code"),
    (["tests/test_membership_function_contracts.py"], True, "promotion-code"),
    (["unclassified"], True, "promotion-code"),
    ([], True, "promotion-ambiguous-diff"),
])
def test_FullPromotionKeepsEditorialAndPlatformSelectionIndependent(changes, requiresMacOS, reason):
    """Run macOS unless the complete promotion is demonstrably editorial."""

    policy = SelectPolicy(
        "pull_request", Event(base="master", head="develop"), changes, {"ci-full": "true"}, TRACKED,
    )

    assert policy["full"] is policy["documentation"] is policy["package"] is True
    assert policy["macos"] is requiresMacOS
    assert policy["macos_reason"] == reason


@pytest.mark.parametrize("event", [
    Event(), Event(base="master"), Event(base="develop", head="develop"),
    Event(base="master", head="develop", headRepository="another-owner/FuzzyRoutines"),
])
def test_NonPromotionPrsNeverScheduleMacOSWithCode(event):
    """Exclude feature branches, development targets and fork branch names."""

    policy = SelectPolicy("pull_request", event, ["fuzzyroutines/membership.py"], {"ci-full": "true"}, TRACKED)

    assert policy["macos"] is False
    assert policy["macos_reason"] == "not-promotion"


@pytest.mark.parametrize("event,requiresMacOS", [
    ({"inputs": {"macos": "true"}}, True),
    ({"inputs": {"macos": "false"}}, False),
    ({"inputs": {"macos": True}}, True),
    ({"inputs": {"macos": False}}, False),
    ({"macos": "true"}, False),
    ({"inputs": None}, False),
    ({}, False),
])
def test_OnlyExplicitManualDispatchInputRunsMacOS(event, requiresMacOS):
    """Recognize the canonical GitHub dispatch input without truthiness coercion."""

    policy = SelectPolicy("workflow_dispatch", event, [], {}, TRACKED)

    assert policy["macos"] is requiresMacOS
    assert policy["macos_reason"] == ("manual-request" if requiresMacOS else "manual-disabled")


@pytest.mark.parametrize("inputs", [
    "true", {"macos": "TRUE"}, {"macos": " true"}, {"macos": ["true"]}, {"macos": None}, {"macos": 1},
])
def test_MalformedDispatchSelectionFailsClosed(inputs):
    """Reject malformed input instead of silently choosing a platform."""

    with pytest.raises(ValueError, match="Workflow dispatch"):
        SelectPolicy("workflow_dispatch", {"inputs": inputs}, [], {}, TRACKED)


@pytest.mark.parametrize("side,field,value", [
    ("head", "repo", None), ("head", "repo", {"full_name": "FuzzyRoutines"}),
    ("base", "repo", {}), ("base", "ref", None), ("head", "ref", "develop "),
])
def test_MalformedPrIdentityCannotExcludeMacOS(side, field, value):
    """Fail the policy when promotion provenance is missing or malformed."""

    event = Event(base="master", head="develop")
    event["pull_request"][side][field] = value

    with pytest.raises(ValueError, match="Pull request must identify valid"):
        SelectPolicy("pull_request", event, ["README.md"], {}, TRACKED)


@pytest.mark.parametrize("action", ["synchronize", "reopened"])
def test_OrdinaryUpdatesRequireReviewedCodeScope(action):
    """Reject missing coverage declarations instead of silently skipping tests."""

    with pytest.raises(ValueError, match="reviewed CI-Tests"):
        SelectPolicy("pull_request", Event(action), ["fuzzyroutines/membership.py"], {}, TRACKED)


@pytest.mark.parametrize("path", [
    "--collect-only", "/tmp/test_fake.py", "tests/../test_fake.py", "tests/test_missing.py",
    "tests/test_ci_policy.py::test_Fake", "tests/test_ci_policy.py;exit",
])
def test_InvalidPathsCannotBecomePytestOptions(path):
    """Allow only existing repository test files, never options or shell syntax."""

    with pytest.raises(ValueError, match="Unsafe or missing"):
        SelectPolicy("pull_request", Event(), ["tools/ci_policy.py"], {"ci-tests": path}, TRACKED)


def test_LibraryScopeIncludesPublicContractsAndChangedTests():
    """Supplement a reviewed selection with changed tests and public imports."""

    policy = SelectPolicy(
        "pull_request", Event(),
        ["fuzzyroutines/membership.py", "tests/test_membership_function_contracts.py"],
        {"ci-tests": "tests/test_ci_policy.py"}, TRACKED,
    )

    assert policy["mode"] == "focused"
    assert set(PUBLIC_TESTS) <= set(policy["tests"])
    assert "tests/test_membership_function_contracts.py" in policy["tests"]
    assert policy["documentation"] is False
    assert policy["package"] is False


def test_DocumentationScopeBuildsWithoutRunningWholeMathSuite():
    """Use documentation contracts automatically for authored prose changes."""

    policy = SelectPolicy("pull_request", Event(), ["docs/guide.md"], {}, TRACKED)

    assert policy["full"] is False
    assert policy["documentation"] is True
    assert set(DOCUMENTATION_TESTS) <= set(policy["tests"])


def test_ToolingAndWorkflowScopesRetainSafetyTests():
    """Always add tested workflow and task-closing policy invariants."""

    policy = SelectPolicy(
        "pull_request", Event(), ["tools/pr_merge_links.py", ".github/workflows/release-pypi.yml"],
        {"ci-tests": "tests/test_ci_policy.py"}, TRACKED,
    )

    assert {"tests/test_pr_merge_links.py", "tests/test_trusted_publishing_workflow.py"} <= set(policy["tests"])


@pytest.mark.parametrize("path", [
    "tools/ci_policy.py", ".github/actions/ci-policy/action.yml", ".github/workflows/package-build-install.yml",
])
def test_PlatformPolicyChangesIncludeWorkflowContract(path):
    """Run the platform workflow tests in focused policy and workflow updates."""

    policy = SelectPolicy("pull_request", Event(), [path], {"ci-tests": "tests/test_ci_policy.py"}, TRACKED)

    assert "tests/test_platform_workflow.py" in policy["tests"]


def test_EmptyDiffUnsupportedEventAndMissingContractsFailClosed():
    """Treat incomplete metadata and missing mandatory tests as failures."""

    cases = [
        ("pull_request", Event(), [], TRACKED),
        ("schedule", {}, ["README.md"], TRACKED),
        ("push", {"ref": "refs/heads/develop"}, [], TRACKED),
        ("pull_request", Event(), ["README.md"], set()),
    ]

    for eventName, event, changes, tracked in cases:
        with pytest.raises(ValueError):
            SelectPolicy(eventName, event, changes, {}, tracked)


def test_TrailersUseGitFooterParsingAndRejectAmbiguity():
    """Ignore incidental prose and reject repeated or malformed control values."""

    assert Trailers("Describe CI-Full: true inside a sentence\n") == {}
    assert Trailers("Update tests\n\nCI-Tests: tests/test_ci_policy.py\nCI-Full: true\n") == {
        "ci-tests": "tests/test_ci_policy.py", "ci-full": "true",
    }

    for footer in ("CI-Full: yes", "CI-Full: true\nCI-Full: false", "CI-Tests: one\nCI-Tests: two"):
        with pytest.raises(ValueError):
            Trailers("Update tests\n\n" + footer + "\n")


def EventEnvironment(eventPath):
    """Keep synthetic CI fixtures out of the real runner's output and summary files."""

    environment = {
        key: value for key, value in os.environ.items()
        if key not in {"GITHUB_OUTPUT", "GITHUB_SHA", "GITHUB_STEP_SUMMARY"}
    }
    environment.update({"GITHUB_EVENT_PATH": str(eventPath), "GITHUB_EVENT_NAME": "pull_request"})

    return environment


def MakeRepository(directory):
    """Create an isolated real Git checkout for event-to-evidence integration."""

    directory.mkdir()
    Git("init", "-q", projectRoot=directory)
    Git("config", "user.email", "ci-policy@example.invalid", projectRoot=directory)
    Git("config", "user.name", "CI Policy Test", projectRoot=directory)

    for path in TRACKED:
        destination = directory / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text('"""Synthetic policy test fixture."""\n', encoding="utf-8")

    tool = directory / "tools" / "ci_policy.py"
    tool.parent.mkdir()
    tool.write_bytes((PROJECT_ROOT / "tools" / "ci_policy.py").read_bytes())
    Git("add", ".", projectRoot=directory)
    Git("commit", "-qm", "Create policy fixture", projectRoot=directory)

    return Git("rev-parse", "HEAD", projectRoot=directory).strip()


def WritePromotionEvent(eventPath: Path, baseSha: str, headSha: str) -> None:
    """Record the GitHub metadata for a synthetic same-repository promotion."""

    event = Event(base="master", head="develop")
    event["pull_request"]["base"]["sha"] = baseSha
    event["pull_request"]["head"]["sha"] = headSha
    eventPath.write_text(json.dumps(event), encoding="utf-8")


@pytest.mark.parametrize("codeLocation", ["head", "merge-only"])
def test_PromotionLooksAtWholePrAndTestedMerge(tmpPath, codeLocation):
    """Keep macOS when code is absent from either view of a multi-commit promotion."""

    checkout = tmpPath / "promotion"
    originalBase = MakeRepository(checkout)
    Git("checkout", "-qb", "develop", projectRoot=checkout)
    code = checkout / "setup.py"

    if codeLocation == "head":
        code.write_text('"""Synthetic package change."""\n', encoding="utf-8")
        Git("add", code.name, projectRoot=checkout)
        Git("commit", "-qm", "Update packaging", projectRoot=checkout)

    (checkout / "README.md").write_text("Follow-up documentation\n", encoding="utf-8")
    Git("add", "README.md", projectRoot=checkout)
    Git("commit", "-qm", "Document packaging", projectRoot=checkout)
    headSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    Git("checkout", "-qb", "promotion-base", originalBase, projectRoot=checkout)
    (checkout / "base.txt").write_text("Independent base change\n", encoding="utf-8")

    if codeLocation == "head":
        code.write_text('"""Synthetic package change."""\n', encoding="utf-8")

    Git("add", ".", projectRoot=checkout)
    Git("commit", "-qm", "Update promotion base", projectRoot=checkout)
    baseSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    Git("merge", "--no-ff", "--no-commit", "develop", projectRoot=checkout)

    if codeLocation == "merge-only":
        code.write_text('"""Synthetic merge resolution."""\n', encoding="utf-8")
        Git("add", code.name, projectRoot=checkout)

    Git("commit", "-qm", "Merge develop for testing", projectRoot=checkout)
    testedSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    eventPath = tmpPath / "event.json"
    outputPath = tmpPath / "output.txt"
    WritePromotionEvent(eventPath, baseSha, headSha)
    environment = {**EventEnvironment(eventPath), "GITHUB_OUTPUT": str(outputPath), "GITHUB_SHA": testedSha}
    result = subprocess.run(
        [sys.executable, "tools/ci_policy.py"], cwd=checkout, env=environment,
        capture_output=True, text=True, check=False,
    )

    assert result.returncode == 0, result.stderr
    policy = json.loads(result.stdout)
    assert policy["macos"] is True
    assert policy["macos_reason"] == "promotion-code"
    assert policy["head_sha"] == headSha
    assert policy["tested_sha"] == testedSha
    assert ("setup.py" in policy["changed_files"]) is (codeLocation == "merge-only")
    assert ("setup.py" in policy["pr_changed_files"]) is (codeLocation == "head")
    outputs = dict(line.split("=", 1) for line in outputPath.read_text(encoding="utf-8").splitlines())
    assert outputs["macos"] == "true"
    assert outputs["macos_reason"] == "promotion-code"


@pytest.mark.parametrize("operation", ["rename", "delete", "no-op"])
def test_PromotionRetainsCodePathForRenameDeletionOrEmptyDelta(tmpPath, monkeypatch, operation):
    """Require macOS when a path disappears or the promotion diff is empty."""

    checkout = tmpPath / "promotion"
    MakeRepository(checkout)
    source = "setup.py"
    (checkout / source).write_text('"""Synthetic setup fixture."""\n', encoding="utf-8")
    Git("add", source, projectRoot=checkout)
    Git("commit", "-qm", "Add packaging fixture", projectRoot=checkout)
    baseSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    expectedChanges = []

    if operation == "rename":
        Git("mv", source, "README.md", projectRoot=checkout)
        expectedChanges = ["README.md", source]

    elif operation == "delete":
        Git("rm", source, projectRoot=checkout)
        expectedChanges = [source]

    Git("commit", "--allow-empty", "-qm", "Update promotion fixture", projectRoot=checkout)
    headSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    eventPath = tmpPath / "event.json"
    WritePromotionEvent(eventPath, baseSha, headSha)
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(eventPath))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_SHA", headSha)

    policy = ReadPolicy(checkout)

    assert policy["macos"] is True
    assert policy["changed_files"] == expectedChanges
    assert policy["macos_reason"] == ("promotion-code" if expectedChanges else "promotion-ambiguous-diff")


@pytest.mark.parametrize("wrongRevision,error", [
    ("missing", "Event revisions must be full hexadecimal Git SHAs"),
    ("checkout", "checkout must be the PR head or a merge of the event base and head"),
    ("github-sha", "checkout does not match GITHUB_SHA"),
])
def test_PromotionRejectsUnboundRevisions(tmpPath, monkeypatch, wrongRevision, error):
    """Reject absent event SHAs, unrelated checkouts and stale runner revisions."""

    checkout = tmpPath / "promotion"
    baseSha = MakeRepository(checkout)
    Git("commit", "--allow-empty", "-qm", "Update source", projectRoot=checkout)
    testedSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    headSha = testedSha if wrongRevision == "github-sha" else baseSha
    eventPath = tmpPath / "event.json"
    WritePromotionEvent(eventPath, "" if wrongRevision == "missing" else baseSha, headSha)
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(eventPath))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_SHA", baseSha if wrongRevision == "github-sha" else testedSha)

    with pytest.raises(ValueError, match=error):
        ReadPolicy(checkout)


def test_CliRecordsHeadAndCheckedRevisionAndRejectsUntrackedScope(tmpPath):
    """Exercise the actual CLI on Git history, including its nonzero failure path."""

    checkout = tmpPath / "repository"
    baseSha = MakeRepository(checkout)
    (checkout / "README.md").write_text("Example\n", encoding="utf-8")
    Git("add", "README.md", projectRoot=checkout)
    Git("commit", "-qm", "Document example", projectRoot=checkout)
    headSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    event = Event()
    event["pull_request"]["base"]["sha"] = baseSha
    event["pull_request"]["head"]["sha"] = headSha
    eventPath = tmpPath / "event.json"
    eventPath.write_text(json.dumps(event), encoding="utf-8")
    outputPath = tmpPath / "output.txt"
    summaryPath = tmpPath / "summary.md"
    environment = {
        **EventEnvironment(eventPath),
        "GITHUB_OUTPUT": str(outputPath), "GITHUB_STEP_SUMMARY": str(summaryPath),
    }
    result = subprocess.run(
        [sys.executable, "tools/ci_policy.py"], cwd=checkout, env=environment,
        capture_output=True, text=True, check=False,
    )

    assert result.returncode == 0, result.stderr
    policy = json.loads((checkout / "_build" / "ci-policy.json").read_text(encoding="utf-8"))

    assert policy["head_sha"] == policy["tested_sha"] == headSha
    assert policy["base_sha"] == baseSha
    assert policy["changed_files"] == ["README.md"]
    outputs = dict(line.split("=", 1) for line in outputPath.read_text(encoding="utf-8").splitlines())
    assert outputs["full"] == "false"
    assert outputs["macos"] == "false"
    assert outputs["macos_reason"] == "not-promotion"
    assert headSha in summaryPath.read_text(encoding="utf-8")

    Git("commit", "--allow-empty", "-qm", "Declare bad scope\n\nCI-Tests: tests/test_absent.py", projectRoot=checkout)
    event["pull_request"]["head"]["sha"] = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    eventPath.write_text(json.dumps(event), encoding="utf-8")
    rejected = subprocess.run(
        [sys.executable, "tools/ci_policy.py"], cwd=checkout, env=environment,
        capture_output=True, text=True, check=False,
    )

    assert rejected.returncode != 0
    assert "Unsafe or missing CI-Tests" in rejected.stderr
    stale = subprocess.run(
        [sys.executable, "tools/ci_policy.py", "--run-tests"], cwd=checkout,
        capture_output=True, text=True, check=False,
    )

    assert stale.returncode != 0
    assert "different checked-out revision" in stale.stderr


def test_WorkflowsKeepScopedChecksAndDoNotRepeatDevelopmentPushes():
    """Retain real current-head work and full release protection without duplicate push runs."""

    workflowRoot = PROJECT_ROOT / ".github" / "workflows"
    names = (
        "quick-gate.yml", "math-coverage.yml", "package-build-install.yml",
        "public-typing.yml", "documentation-gates.yml", "api-reference.yml",
    )

    for name in names:
        text = (workflowRoot / name).read_text(encoding="utf-8")

        assert "uses: ./.github/actions/ci-policy" in text, name
        assert "fetch-depth: 0" in text, name
        assert "cancel-in-progress: true" in text, name
        assert "  push:" not in text or name == "api-reference.yml", name

    math = (workflowRoot / "math-coverage.yml").read_text(encoding="utf-8")
    package = (workflowRoot / "package-build-install.yml").read_text(encoding="utf-8")
    pages = (workflowRoot / "api-reference.yml").read_text(encoding="utf-8")

    assert "python tools/ci_policy.py --run-tests" in math
    assert "if: steps.scope.outputs.full == 'true'" in math
    assert '== "2.0.0"' not in package
    assert 'os.environ["EXPECTED_PACKAGE_VERSION"]' in package
    assert "github.ref == 'refs/heads/master'" in pages
    assert "  push:\n    branches:\n      - master\n" in pages


def test_PackageGateRunsBothPlotProbesAgainstTheSameWheel():
    """Keep the core and constrained plot-extra probes in the installed wheel gate."""

    workflow = (PROJECT_ROOT / ".github/workflows/package-build-install.yml").read_text(encoding="utf-8")
    wheelStep = workflow.split("- name: Clean-install wheel and verify installed package", 1)[1]
    wheelStep = wheelStep.split("- name: Clean-install source distribution", 1)[0]
    assert "if: needs.plan.outputs.package == 'true'" in wheelStep
    assert '--no-deps "$wheelPath"' in wheelStep
    assert '"$venvPath/bin/python" -I "$plotProbe" --mode core' in wheelStep
    assert 'python -m venv "$plotRoot/environment"' in wheelStep
    assert '--constraint "$GITHUB_WORKSPACE/docs/requirements-plots.txt" "$wheelPath[plot]"' in wheelStep
    assert '"$plotPython" -I "$plotProbe" --mode plot' in wheelStep
    assert 'plotEvidence="$GITHUB_WORKSPACE/dist/plot-evidence"' in wheelStep


def test_MergeCheckoutUsesHeadTrailersAndRecordsBothRevisions(tmpPath):
    """Read feature trailers even when Actions checks out a synthetic merge commit."""

    checkout = tmpPath / "merge-repository"
    originalBase = MakeRepository(checkout)
    Git("checkout", "-qb", "feature", projectRoot=checkout)
    (checkout / "README.md").write_text("Feature docs\n", encoding="utf-8")
    Git("add", "README.md", projectRoot=checkout)
    Git("commit", "-qm", "Correct behavior\n\nCI-Full: true", projectRoot=checkout)
    headSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    Git("checkout", "-qb", "base-update", originalBase, projectRoot=checkout)
    (checkout / "base.txt").write_text("Independent base change\n", encoding="utf-8")
    Git("add", "base.txt", projectRoot=checkout)
    Git("commit", "-qm", "Update base", projectRoot=checkout)
    baseSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    Git("merge", "--no-ff", "-m", "Merge feature without CI trailers", "feature", projectRoot=checkout)
    testedSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    event = Event()
    event["pull_request"]["base"]["sha"] = baseSha
    event["pull_request"]["head"]["sha"] = headSha
    eventPath = tmpPath / "merge-event.json"
    eventPath.write_text(json.dumps(event), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "tools/ci_policy.py"], cwd=checkout,
        env=EventEnvironment(eventPath),
        capture_output=True, text=True, check=False,
    )

    assert result.returncode == 0, result.stderr
    policy = json.loads((checkout / "_build" / "ci-policy.json").read_text(encoding="utf-8"))

    assert policy["full"] is True, "The merge message must not hide the head's full-gate request."
    assert policy["head_sha"] == headSha != testedSha
    assert policy["tested_sha"] == testedSha
    assert policy["base_sha"] == baseSha
    assert policy["changed_files"] == ["README.md"]


@pytest.mark.parametrize("kind", ["deleted", "symlink"])
def test_TrackedButUnavailableScopeFailsAtTheCliBoundary(tmpPath, kind, createFileSymlink):
    """Reject removed tests and symlinks even when Git history contains their names."""

    checkout = tmpPath / "invalid-scope"
    baseSha = MakeRepository(checkout)
    relativePath = "tests/test_membership_function_contracts.py"
    selected = checkout / relativePath
    selected.unlink()

    if kind == "symlink":
        createFileSymlink(selected, "test_ci_policy.py")

    Git("add", relativePath, projectRoot=checkout)
    Git("commit", "-qm", f"Change test\n\nCI-Tests: {relativePath}", projectRoot=checkout)
    headSha = Git("rev-parse", "HEAD", projectRoot=checkout).strip()
    event = Event()
    event["pull_request"]["base"]["sha"] = baseSha
    event["pull_request"]["head"]["sha"] = headSha
    eventPath = tmpPath / "invalid-event.json"
    eventPath.write_text(json.dumps(event), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "tools/ci_policy.py"], cwd=checkout,
        env=EventEnvironment(eventPath),
        capture_output=True, text=True, check=False,
    )

    assert result.returncode != 0
    assert "Unsafe or missing CI-Tests" in result.stderr


def test_ExecutableDocumentationStillRequiresReviewedFeatureScope():
    """Prose convenience must not authorize arbitrary executable changes without a scope."""

    for path in ("tools/generate_guide_figures.py", "examples/agent_recipe.py", "docs/mkdocs.yml"):
        with pytest.raises(ValueError, match="reviewed CI-Tests"):
            SelectPolicy("pull_request", Event(), [path], {}, TRACKED)


def test_ReleaseWorkflowPreservesFullTagChecksWithFocusedPrUpdates():
    """Scoped PR checks cannot bypass full protected-tag verification or publish authorization."""

    text = (PROJECT_ROOT / ".github" / "workflows" / "release-pypi.yml").read_text(encoding="utf-8")

    assert "if: github.event_name != 'pull_request' || needs.build-distributions.outputs.full == 'true'" in text
    assert "if: github.event_name != 'pull_request' || needs.build-distributions.outputs.package == 'true'" in text
    assert "python -m pytest -q tests/test_trusted_publishing_workflow.py tests/test_pypi_release_verification.py" in text
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in text
    assert "vars.PYPI_TRUSTED_PUBLISHING_ENABLED == 'true'" in text
