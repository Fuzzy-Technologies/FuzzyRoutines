# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Scheduling and completion contracts for the installed package workflow."""

import json
import os
import re
import shutil
import subprocess
from itertools import takewhile
from pathlib import Path
from textwrap import dedent

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = PROJECT_ROOT / ".github/workflows/package-build-install.yml"
ACTION_PATH = PROJECT_ROOT / ".github/actions/ci-policy/action.yml"


@pytest.fixture(scope="module", name="workflow")
def WorkflowText() -> str:
    """Return the checked-in installed package workflow."""

    return WORKFLOW_PATH.read_text(encoding="utf-8")


def _Block(source: str, heading: str, indent: int) -> str:
    """Return an indented workflow block, preserving its original spacing."""

    padding = " " * indent
    lines = source.splitlines()
    headingLine = f"{padding}{heading}"
    assert headingLine in lines, f"Missing workflow block {heading!r}"
    followingLines = lines[lines.index(headingLine) + 1:]
    sectionLines = takewhile(lambda line: not line.strip() or line.startswith(padding + " "), followingLines)

    return "\n".join(sectionLines)


def _Needs(job: str) -> set[str]:
    """Read job names from GitHub Actions' scalar or list dependency syntax."""

    needs = re.search(r"(?m)^    needs:([^\n]*(?:\n      - [^\n]*)*)", job)
    assert needs is not None, "Missing job dependencies"

    return set(re.findall(r"[a-z][a-z-]*", needs[1]))


def _RunBashStep(step: str, environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run an Ubuntu workflow step with its supplied Actions inputs."""

    script = dedent(_Block(step, "run: |", 8))
    bash = shutil.which("bash") if os.name != "nt" else None

    if bash is None:
        pytest.skip("The platform guard executes on Ubuntu with Bash")

    return subprocess.run(
        [bash, "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def test_PlatformWorkflowRunsBeforeMergeAndManualMacosIsOptIn(workflow: str) -> None:
    """Keep ordinary PR checks and make standalone macOS dispatch explicit."""

    triggers = _Block(workflow, "on:", 0)
    assert set(re.findall(r"(?m)^  ([a-z_]+):", triggers)) == {"pull_request", "workflow_dispatch"}

    pullRequest = _Block(triggers, "pull_request:", 2)
    branchBlock = _Block(pullRequest, "branches:", 4)
    assert set(re.findall(r"(?m)^      - (\w+)$", branchBlock)) == {"develop", "master"}
    assert re.search(r"(?m)^    paths(?:-ignore)?:", pullRequest) is None

    activityTypes = re.search(r"(?m)^    types:([^\n]*(?:\n      - [^\n]*)*)", pullRequest)

    if activityTypes is not None:
        assert {"opened", "synchronize", "reopened"} <= set(re.findall(r"[a-z_]+", activityTypes[1]))

    dispatch = _Block(triggers, "workflow_dispatch:", 2)
    macosInput = _Block(_Block(dispatch, "inputs:", 4), "macos:", 6)
    assert "        type: boolean" in macosInput
    assert "        default: false" in macosInput
    gate = _Block(workflow, "platform-gate:", 2)
    assert "github.event_name == 'workflow_dispatch' && 'Manual platform diagnostics'" in gate
    assert "|| 'Required package platforms'" in gate


def test_PlatformPolicyRunsOnceWithCompleteGitHistory(workflow: str) -> None:
    """Use a single Linux plan and export its policy for downstream jobs."""

    plan = _Block(workflow, "plan:", 2)
    actionReference = "uses: ./.github/actions/ci-policy"
    assert workflow.count(actionReference) == 1
    assert "    runs-on: ubuntu-latest" in plan
    assert "    strategy:" not in plan
    assert "          fetch-depth: 0" in plan
    scope = re.search(r"(?m)^        id: scope\n        uses: \./\.github/actions/ci-policy$", plan)
    assert scope is not None, "Plan outputs must refer to the step running the policy action"
    assert "      package: ${{ steps.scope.outputs.package }}" in plan

    actionOutputs = _Block(ACTION_PATH.read_text(encoding="utf-8"), "outputs:", 0)
    macos = _Block(actionOutputs, "macos:", 2)
    reason = _Block(actionOutputs, "macos_reason:", 2)
    assert "    value: ${{ steps.policy.outputs.macos }}" in macos
    assert "    value: ${{ steps.policy.outputs.macos_reason }}" in reason


@pytest.mark.parametrize("package, macos, reason, expectedPass", [
    ("true", "true", "promotion with code", True),
    ("true", "false", "documentation-only promotion", True),
    ("false", "false", "routine pull request", True),
    ("false", "true", "inconsistent platform", False),
    ("true", "", "missing macOS output", False),
    ("", "false", "missing package output", False),
    ("true", "true", "", False),
])
def test_PlatformPlanRejectsMissingOrInconsistentOutputs(
    workflow: str, package: str, macos: str, reason: str, expectedPass: bool,
) -> None:
    """Reject unchecked scheduling if the composite action omits a valid decision."""

    plan = _Block(workflow, "plan:", 2)
    guard = _Block(plan, "- name: Validate the platform decision before scheduling", 6)
    assert "          PACKAGE: ${{ steps.scope.outputs.package }}" in guard
    assert "          MACOS: ${{ steps.scope.outputs.macos }}" in guard
    assert "          REASON: ${{ steps.scope.outputs.macos_reason }}" in guard

    completed = _RunBashStep(guard, {"PACKAGE": package, "MACOS": macos, "REASON": reason})

    assert (completed.returncode == 0) == expectedPass, completed.stdout + completed.stderr


def test_OptionalMacosIsRemovedBeforeRunnerScheduling(workflow: str) -> None:
    """Keep both Windows versions and include both macOS versions only on selection."""

    plan = _Block(workflow, "plan:", 2)
    build = _Block(workflow, "build-and-install:", 2)
    platform = _Block(workflow, "installed-platform:", 2)
    planOutputs = _Block(plan, "outputs:", 4)
    platforms = re.search(
        r"platforms:\s*(?:>-\s*)?\$\{\{\s*steps\.scope\.outputs\.macos\s*==\s*'true'\s*"
        r"&&\s*'([^']+)'\s*\|\|\s*'([^']+)'\s*\}\}",
        planOutputs,
    )
    assert platforms is not None, "Select the OS axis from the macOS policy output"
    assert json.loads(platforms[1]) == ["windows-latest", "macos-latest"]
    assert json.loads(platforms[2]) == ["windows-latest"]

    assert _Needs(build) == {"plan"}
    assert "    runs-on: ubuntu-latest" in build
    assert _Needs(platform) == {"plan", "build-and-install"}
    assert "    runs-on: ${{ matrix.os }}" in platform
    assert "        os: ${{ fromJSON(needs.plan.outputs.platforms) }}" in platform
    assert re.search(r"(?m)^    if:", platform) is None
    assert re.search(r"(?m)^        (?:include|exclude):", platform) is None
    assert "      fail-fast: false" in platform
    assert all('        python-version: ["3.13", "3.14"]' in job for job in (build, platform))


def test_ScheduledPlatformUsesTheVerifiedArtifactForItsPythonVersion(workflow: str) -> None:
    """Keep clean-install checks coupled to the corresponding Linux build."""

    linux = _Block(workflow, "build-and-install:", 2)
    platform = _Block(workflow, "installed-platform:", 2)
    upload = _Block(linux, "- name: Upload reproducible artifact evidence", 6)
    download = _Block(platform, "- name: Download the verified distributions for this Python version", 6)
    smoke = _Block(platform, "- name: Smoke-test the installed distributions", 6)

    assert all("        if: needs.plan.outputs.package == 'true'" in step for step in (upload, download, smoke))
    artifactName = "          name: package-artifacts-python-${{ matrix.python-version }}"
    assert all(artifactName in step for step in (upload, download))
    assert "python tools/verify_installed_platform.py --artifacts dist" in smoke


def test_PlatformGateAlwaysReadsAllScheduledResults(workflow: str) -> None:
    """Prevent a skipped or tolerated required check from reporting success."""

    gate = _Block(workflow, "platform-gate:", 2)
    assert _Needs(gate) == {"plan", "build-and-install", "installed-platform"}
    assert "    runs-on: ubuntu-latest" in gate
    assert re.search(r"(?m)^    if: (?:\$\{\{ )?always\(\)(?: \}\})?$", gate) is not None
    assert "continue-on-error:" not in workflow

    guard = _Block(gate, "- name: Require all scheduled platforms", 6)
    assert "        shell: bash" in guard
    assert "          PLAN_RESULT: ${{ needs.plan.result }}" in guard
    assert "          BUILD_RESULT: ${{ needs.build-and-install.result }}" in guard
    assert "          PLATFORM_RESULT: ${{ needs.installed-platform.result }}" in guard


@pytest.mark.parametrize("planResult, buildResult, platformResult", [
    ("success", "success", "success"),
    ("failure", "success", "success"),
    ("cancelled", "success", "success"),
    ("skipped", "success", "success"),
    ("success", "failure", "success"),
    ("success", "cancelled", "success"),
    ("success", "skipped", "success"),
    ("success", "success", "failure"),
    ("success", "success", "cancelled"),
    ("success", "success", "skipped"),
])
def test_PlatformGateScriptRequiresSuccess(
    workflow: str, planResult: str, buildResult: str, platformResult: str,
) -> None:
    """Run the actual gate with every upstream conclusion Actions can supply."""

    gate = _Block(workflow, "platform-gate:", 2)
    guard = _Block(gate, "- name: Require all scheduled platforms", 6)
    environment = {
        "PLAN_RESULT": planResult,
        "BUILD_RESULT": buildResult,
        "PLATFORM_RESULT": platformResult,
    }
    completed = _RunBashStep(guard, environment)
    expectedPass = planResult == buildResult == platformResult == "success"

    assert (completed.returncode == 0) == expectedPass, completed.stdout + completed.stderr
