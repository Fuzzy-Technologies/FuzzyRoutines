# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bind a package version to the build workflow, keeping the master number on tag pushes."""

import json
import os
import re
import sys
import tomllib
from pathlib import Path

from tools.build_version import BuildVersion

MASTER = "refs/heads/master"
WORKFLOW = ".github/workflows/release-pypi.yml"


def MasterRun(runs, repository, sha, number):
    """Select the unique successful master build for this repository, revision and number."""

    # The Actions API can qualify the workflow path with a ref. Reject unrelated refs.
    paths = {WORKFLOW, f"{WORKFLOW}@master", f"{WORKFLOW}@{MASTER}", f"{WORKFLOW}@{sha}"}
    matches = [
        (run["id"], run.get("run_attempt"))
        for run in runs
        if run["path"] in paths
        and run["repository"]["full_name"] == repository
        and run["head_repository"]["full_name"] == repository
        and run["head_branch"] == "master"
        and run["head_sha"] == sha
        and run["event"] in {"push", "workflow_dispatch"}
        and run["status"] == "completed"
        and run["conclusion"] == "success"
        and str(run["run_number"]) == number
    ]

    if len(matches) != 1 or any(type(value) is not int or value <= 0 for value in matches[0]):
        raise ValueError("Expected one successful master build for the tagged revision and number")

    identifier, attempt = matches[0]

    return str(identifier), str(attempt)


def BuildIdentity(sourceVersion, environment, runs=()):
    """Resolve the source default, a numbered branch build, or an approved stable tag."""

    event = environment["GITHUB_EVENT_NAME"]
    ref = environment["GITHUB_REF"]
    number = environment["GITHUB_RUN_NUMBER"]
    masterRun = ""
    masterAttempt = ""

    if event == "pull_request" and re.fullmatch(r"refs/pull/[1-9][0-9]*/merge", ref):
        return {"version": sourceVersion, "build_ref": "", "build_number": "", "master_run": "", "master_attempt": ""}

    if event == "push" and ref.startswith("refs/tags/"):
        tag = ref.removeprefix("refs/tags/v")
        number = tag.rsplit(".", 1)[-1]
        ref = MASTER

        if BuildVersion(sourceVersion, ref, number) != tag:
            raise ValueError("Tag does not match the current release line and master build number")

        masterRun, masterAttempt = MasterRun(runs, environment["GITHUB_REPOSITORY"], environment["GITHUB_SHA"], number)

    elif event not in {"push", "workflow_dispatch"}:
        raise ValueError("Unsupported package build event")

    return {
        "version": BuildVersion(sourceVersion, ref, number),
        "build_ref": ref,
        "build_number": number,
        "master_run": masterRun,
        "master_attempt": masterAttempt,
    }


def Main():
    """Emit the exact build arguments as GitHub Actions step outputs."""

    sourceVersion = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    runs = (json.loads(line) for line in sys.stdin)
    identity = BuildIdentity(sourceVersion, os.environ, runs)

    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        for key, value in identity.items():
            print(f"{key}={value}", file=output)

    print(f"FuzzyRoutines {identity['version']} from {os.environ['GITHUB_SHA']}")


if __name__ == "__main__":
    Main()
