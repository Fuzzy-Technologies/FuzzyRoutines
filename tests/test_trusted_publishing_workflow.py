# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Security invariants for the PyPI Trusted Publishing workflow."""

import hashlib
import json
import os
import subprocess
import textwrap
from pathlib import Path

import pytest

from tools.release_identity import BuildIdentity

PROJECTROOT = Path(__file__).parents[1]
WORKFLOWPATH = PROJECTROOT / ".github" / "workflows" / "release-pypi.yml"
RUNBOOKPATH = PROJECTROOT / "docs" / "trusted-publishing-runbook.md"


def WorkflowText():
    """Return the canonical workflow text for structural assertions."""

    return WORKFLOWPATH.read_text(encoding="utf-8")


def test_PublishIdentityIsJobScopedAndTokenless():
    """Publication permissions remain job-scoped and tokenless."""

    workflowText = WorkflowText()
    publishText = workflowText.split("  publish-pypi:", maxsplit=1)[1]

    assert "permissions:\n      id-token: write" in publishText
    assert "environment:\n      name: pypi" in publishText
    assert "pypa/gh-action-pypi-publish@release/v1" in publishText
    assert "password:" not in workflowText
    assert "PYPI_TOKEN" not in workflowText
    assert "secrets." not in workflowText


def test_PublishCannotRunForPullRequestOrManualDispatch():
    """Only protected tag pushes can reach the gated publication job."""

    workflowText = WorkflowText()
    publishText = workflowText.split("  publish-pypi:", maxsplit=1)[1]

    requiredCondition = (
        "github.event_name == 'push' &&\n"
        "      startsWith(github.ref, 'refs/tags/v') &&\n"
        "      vars.PYPI_TRUSTED_PUBLISHING_ENABLED == 'true'"
    )
    assert requiredCondition in publishText
    assert "pull_request:" in workflowText
    assert "workflow_dispatch:" in workflowText
    assert "needs:\n      - verify-distributions\n      - attest-provenance" in publishText


def test_ReleaseTagAndPackageVersionAreFailClosed():
    """Only stable annotated tags backed by the verified master artifact can publish."""

    workflowText = WorkflowText()

    assert "^refs/tags/v([0-9]+)" in workflowText
    assert 'git cat-file -t "$GITHUB_REF_NAME"' in workflowText
    assert "push:\n    branches:\n      - develop\n      - master" in workflowText
    assert "actions/workflows/release-pypi.yml/runs?branch=master&head_sha=$GITHUB_SHA" in workflowText
    assert "run-id: ${{ steps.identity.outputs.master_run }}" in workflowText
    assert 'args=(--build-ref "$BUILD_REF" --build-number "$BUILD_NUMBER")' in workflowText
    assert 'cmp dist/source-revision.txt approved-master/source-revision.txt' in workflowText
    assert 'cmp dist/SHA256SUMS approved-master/SHA256SUMS' in workflowText
    assert '(cd approved-master && sha256sum --check SHA256SUMS)' in workflowText


def MasterBuild(sha):
    """Represent a successful numbered build from the same GitHub repository."""

    repository = {"full_name": "Fuzzy-Technologies/FuzzyRoutines"}

    return {
        "id": 73122, "run_number": 47, "run_attempt": 2, "head_sha": sha, "head_branch": "master",
        "repository": repository, "head_repository": repository, "event": "push",
        "path": ".github/workflows/release-pypi.yml", "status": "completed", "conclusion": "success",
    }


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
@pytest.mark.parametrize("branch, expected", [("develop", "2.2.dev47"), ("master", "2.2.47")])
def test_NumberedBuildUsesOneRunNumberAcrossAttempts(event, branch, expected):
    """The workflow number survives retries, regardless of run ID or attempt."""

    ref = f"refs/heads/{branch}"
    environment = {
        "GITHUB_EVENT_NAME": event, "GITHUB_REF": ref, "GITHUB_RUN_NUMBER": "47",
        "GITHUB_RUN_ID": "73122", "GITHUB_RUN_ATTEMPT": "3",
    }

    assert BuildIdentity("2.2.dev0", environment) == {
        "version": expected, "build_ref": ref, "build_number": "47", "master_run": "", "master_attempt": "",
    }, "The package must use the release workflow number for its branch"


def test_PullRequestsKeepTheUnnumberedVersion():
    """A synthetic PR tree must not be mistaken for a release build."""

    environment = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_REF": "refs/pull/42/merge", "GITHUB_RUN_NUMBER": "47"}
    identity = BuildIdentity("2.2.dev0", environment)
    assert identity == {"version": "2.2.dev0", "build_ref": "", "build_number": "", "master_run": "", "master_attempt": ""}


@pytest.mark.parametrize("event, ref", [
    ("push", "refs/heads/topic"), ("workflow_dispatch", "refs/tags/v2.2.47"),
    ("pull_request", "refs/heads/master"), ("push", "refs/tags/v2.2.dev47"),
    ("push", "refs/tags/v2.2.047"), ("push", "refs/tags/v2.3.47"), ("push", "refs/tags/v2.2.0"),
])
def test_RejectUnnumberedOrMismatchedReleaseTargets(event, ref):
    """A valid upstream run cannot authorize an unrelated event, tag or release line."""

    environment = {"GITHUB_EVENT_NAME": event, "GITHUB_REF": ref, "GITHUB_RUN_NUMBER": "100"}

    with pytest.raises(ValueError):
        BuildIdentity("2.2.dev0", environment, [MasterBuild("a" * 40)])


@pytest.mark.parametrize("suffix", ["", "@master", "@refs/heads/master", "@" + "a" * 40])
def test_TagAcceptsMatchingWorkflowReferences(suffix):
    """Recognize the bare workflow path and references to this exact master build."""

    sha = "a" * 40
    environment = {
        "GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/tags/v2.2.47", "GITHUB_SHA": sha,
        "GITHUB_REPOSITORY": "Fuzzy-Technologies/FuzzyRoutines", "GITHUB_RUN_NUMBER": "100",
    }
    run = MasterBuild(sha)
    run["path"] += suffix
    identity = BuildIdentity("2.2.dev0", environment, [run])

    assert identity["master_run"] == "73122", "Resolve the exact successful workflow run"
    assert identity["master_attempt"] == "2", "Bind the download to the verified master attempt"
    assert identity["version"] == "2.2.47", "A tag must retain the master build number"


@pytest.mark.parametrize("defect", [
    {"event": "pull_request"}, {"head_branch": "develop"}, {"conclusion": "failure"}, {"status": "in_progress"},
    {"run_number": 48}, {"id": 0}, {"path": ".github/workflows/other.yml"}, {"head_sha": "b" * 40},
    {"path": ".github/workflows/other.yml@master"}, {"path": ".github/workflows/release-pypi.yml@develop"},
    {"path": ".github/workflows/release-pypi.yml@" + "b" * 40}, {"path": ".github/workflows/release-pypi.yml@"},
    {"run_attempt": None}, {"run_attempt": True}, {"run_attempt": 0},
    {"head_repository": {"full_name": "fork/other"}}, {"repository": {"full_name": "fork/other"}},
])
def test_TagRejectsUnrelatedMasterBuilds(defect):
    """Require one unambiguous successful upstream identity before using any artifact."""

    sha = "a" * 40
    environment = {
        "GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/tags/v2.2.47", "GITHUB_SHA": sha,
        "GITHUB_REPOSITORY": "Fuzzy-Technologies/FuzzyRoutines", "GITHUB_RUN_NUMBER": "100",
    }
    valid = MasterBuild(sha)

    for runs in ([], [valid | defect], [valid, valid]):
        with pytest.raises(ValueError, match="successful master build"):
            BuildIdentity("2.2.dev0", environment, runs)


@pytest.mark.parametrize("tagKind", ["annotated", "lightweight", "wrong-commit", "wrong-version", "unprotected"])
def test_ReleaseValidationRestoresCheckoutTagWithoutWeakeningChecks(tmpPath, tagKind, workflowShell):
    """Repair a peeled local ref while rejecting invalid protected remote tags."""

    remotePath = tmpPath / "remote"
    checkoutPath = tmpPath / "checkout"
    remotePath.mkdir()

    def Git(*arguments, cwd=remotePath):
        """Run Git against isolated repositories without external network access."""

        return subprocess.run(
            ["git", *arguments], cwd=cwd, check=True, capture_output=True, text=True,
        ).stdout.strip()

    Git("init")
    Git("config", "user.name", "Release test")
    Git("config", "user.email", "release-test@example.invalid")
    (remotePath / "pyproject.toml").write_text('[project]\nversion = "2.2.dev0"\n')
    Git("add", "pyproject.toml")
    Git("commit", "-m", "Release fixture")
    eventCommit = Git("rev-parse", "HEAD")

    if tagKind == "wrong-commit":
        Git("commit", "--allow-empty", "-m", "Different commit")

    tagName = "v2.2.48" if tagKind == "wrong-version" else "v2.2.47"
    tagRef = f"refs/tags/{tagName}"
    if tagKind == "lightweight":
        Git("tag", tagName)

    else:
        Git("tag", "-a", tagName, "-m", "Release fixture")
    remoteObject = Git("rev-parse", tagRef)
    Git("clone", "--no-local", str(remotePath), str(checkoutPath))
    Git("checkout", "--detach", eventCommit, cwd=checkoutPath)
    # Reproduce actions/checkout's second fetch, which peels the local tag.
    Git("fetch", "--no-tags", "origin", f"+{eventCommit}:{tagRef}", cwd=checkoutPath)
    assert Git("cat-file", "-t", tagRef, cwd=checkoutPath) == "commit"

    validationText = WorkflowText().split(
        "      - name: Validate protected release tag and version", maxsplit=1,
    )[1].split("      - name:", maxsplit=1)[0]
    script = textwrap.dedent(validationText.split("        run: |\n", maxsplit=1)[1])
    resolution = WorkflowText().split("      - name: Resolve the package version from the build run", 1)[1]
    script += '\ngh() { printf "%s\\n" "$FIXTURE_RUNS"; }\n'
    script += textwrap.dedent(resolution.split("        run: |\n", 1)[1].split("      - name:", 1)[0])
    output = tmpPath / "outputs"
    environment = {
        **os.environ, "GITHUB_REF": tagRef, "GITHUB_REF_NAME": tagName,
        "GITHUB_REF_PROTECTED": "false" if tagKind == "unprotected" else "true",
        "GITHUB_SHA": eventCommit, "GITHUB_EVENT_NAME": "push", "GITHUB_OUTPUT": str(output),
        "GITHUB_REPOSITORY": "Fuzzy-Technologies/FuzzyRoutines", "GITHUB_RUN_NUMBER": "100",
        "PYTHONPATH": str(PROJECTROOT),
        "FIXTURE_RUNS": json.dumps(MasterBuild(eventCommit)),
    }
    result = subprocess.run(
        [workflowShell, "-c", script], cwd=checkoutPath, env=environment,
        capture_output=True, text=True, check=False,
    )
    assert (result.returncode == 0) == (tagKind == "annotated"), result.stderr

    if tagKind == "annotated":
        assert output.read_text().splitlines() == [
            "version=2.2.47", "build_ref=refs/heads/master", "build_number=47", "master_run=73122",
            "master_attempt=2",
        ], "The tag must reuse the master build number even when the tag run has a different number"

    else:
        assert not output.exists(), "A rejected tag must not produce build arguments"

    assert Git("rev-parse", tagRef) == remoteObject
    assert Git("rev-parse", "HEAD", cwd=checkoutPath) == eventCommit


@pytest.mark.parametrize("state", [
    "2 completed success", "3 completed success", "2 in_progress null", "2 completed failure", "",
])
def test_TagRejectsMasterRerunsDuringDownload(workflowShell, state):
    """Run the workflow guard with the original attempt and changed or incomplete API responses."""

    workflow = WorkflowText()
    step = "      - name: Confirm the master attempt after download"
    assert workflow.index("uses: actions/download-artifact@") < workflow.index(step) < workflow.index("cmp dist/SHA256SUMS")
    block = workflow.split(step, 1)[1].split("      - name:", 1)[0]
    script = 'gh() { [[ "$2" == "repos/owner/repo/actions/runs/73122" ]] || return 1; printf "%s\\n" "$STATE"; }\n'
    script += textwrap.dedent(block.split("        run: |\n", 1)[1])
    environment = {
        **os.environ, "GITHUB_REPOSITORY": "owner/repo", "MASTER_RUN": "73122", "MASTER_ATTEMPT": "2", "STATE": state,
    }
    result = subprocess.run([workflowShell, "-c", script], env=environment, capture_output=True, text=True, check=False)

    assert (result.returncode == 0) == (state == "2 completed success"), "Only the original successful attempt qualifies"


@pytest.mark.parametrize("defect", [None, "source", "checksum", "payload"])
def test_TagBuildMustMatchVerifiedMasterBytes(tmpPath, workflowShell, defect):
    """Run the actual comparison before a tagged rebuild can reach the publisher."""

    block = WorkflowText().split('          if [[ "$GITHUB_REF" == refs/tags/* ]]; then', 1)[1]
    command = textwrap.dedent(block.split('          fi', 1)[0])
    payload = b"tested package"
    name = "fuzzyroutines-2.2.47.tar.gz"
    digest = hashlib.sha256(payload).hexdigest()

    for directory in (tmpPath / "dist", tmpPath / "approved-master"):
        directory.mkdir()
        (directory / name).write_bytes(payload)
        (directory / "SHA256SUMS").write_bytes(f"{digest}  {name}\n".encode())
        (directory / "source-revision.txt").write_text("a" * 40)

    approved = tmpPath / "approved-master"

    if defect == "source":
        (approved / "source-revision.txt").write_text("b" * 40)

    elif defect == "checksum":
        (approved / "SHA256SUMS").write_bytes(b"")

    elif defect == "payload":
        (approved / name).write_bytes(b"different package")

    result = subprocess.run(
        [workflowShell, "-ec", command], cwd=tmpPath, capture_output=True, text=True, check=False,
    )
    assert (result.returncode == 0) == (defect is None), f"Invalid master comparison for {defect}: {result.stderr}"


def test_BuildEvidencePrecedesPublishing():
    """Reproducible candidates and full CI evidence precede publication."""

    workflowText = WorkflowText()

    for evidence in (
        "python -m tools.reproducible_artifacts --output-directory dist",
        "-r requirements-build.txt",
        "python -m twine check --strict dist/*.whl dist/*.tar.gz",
        "sha256sum --check SHA256SUMS",
        "python -m tools.test_runner --jobs auto --timeout 60",
        "actions/attest-build-provenance@v3",
    ):
        assert evidence in workflowText

    assert 'python-version: ["3.13", "3.14"]' in workflowText


def test_RunbookDefinesExternalProtectionWithoutSecrets():
    """The runbook distinguishes platform protection from source mechanics."""

    runbookText = RUNBOOKPATH.read_text(encoding="utf-8")

    for requiredText in (
        "required reviewers",
        "tag ruleset",
        "release-pypi.yml",
        "Fuzzy-Technologies",
        "FuzzyRoutines",
        "Environment",
        "`pypi`",
        "annotated tag",
        "PYPI_TRUSTED_PUBLISHING_ENABLED",
    ):
        assert requiredText in runbookText

    assert "Do not create a `PYPI_TOKEN`" in runbookText


def test_PostPublicationVerificationHasNoPublishingIdentity():
    """Only a successful publish enables the read-only consumer verification matrix."""

    verification = WorkflowText().split("  verify-published:", maxsplit=1)[1]
    assert "if: needs.publish-pypi.result == 'success'" in verification
    assert "needs: publish-pypi" in verification
    assert "permissions:\n      contents: read" in verification
    assert "id-token:" not in verification
    assert "--require-hashes -r published-evidence/requirements-published.txt" in verification
    assert "--index-url https://pypi.org/simple" in verification
    assert "tools/verify_installed_executables.py" in verification
    assert 'python-version: ["3.13", "3.14"]' in verification
