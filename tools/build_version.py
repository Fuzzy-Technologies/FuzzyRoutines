# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Resolve the distribution version of a numbered branch build."""

import re
import tomllib
from pathlib import Path

_BRANCH_SUFFIXES = {"refs/heads/develop": ".dev", "refs/heads/master": "."}


def BuildVersion(sourceVersion: str, buildRef: str, buildNumber: str) -> str:
    """Derive a PEP 440 version from a source baseline and a workflow run number."""

    if not isinstance(sourceVersion, str) or not re.fullmatch(
        r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.dev0", sourceVersion
    ):
        raise ValueError("Source version must use the canonical X.Y.dev0 form")

    suffix = _BRANCH_SUFFIXES.get(buildRef)

    if suffix is None:
        raise ValueError("Build ref must be refs/heads/develop or refs/heads/master")

    if not isinstance(buildNumber, str) or not re.fullmatch(r"[1-9][0-9]*", buildNumber):
        raise ValueError("Build number must be a positive decimal integer without leading zeros")

    return sourceVersion.removesuffix(".dev0") + suffix + buildNumber


def StampProjectVersion(pyprojectPath: Path, packageVersion: str) -> None:
    """Write the selected version into an exported TOML file and verify the edit."""

    sourceText = pyprojectPath.read_text(encoding="utf-8", newline="")
    expectedMetadata = tomllib.loads(sourceText)
    sourceVersion = expectedMetadata["project"]["version"]
    expectedMetadata["project"]["version"] = packageVersion
    versionAssignment = re.compile(
        r"""[ \t]*version[ \t]*=[ \t]*(?P<quote>["'])(?P<version>"""
        + re.escape(sourceVersion)
        + r")(?P=quote)"
    )
    lines = sourceText.splitlines(keepends=True)
    inProject = False

    for index, line in enumerate(lines):
        if line.lstrip().startswith("["):
            inProject = bool(re.fullmatch(r"[ \t]*\[project\][ \t]*(?:#.*)?", line.rstrip("\r\n")))

        if inProject and (assignment := versionAssignment.match(line)):
            start, end = assignment.span("version")
            lines[index] = line[:start] + packageVersion + line[end:]
            break

    else:
        raise ValueError("Expected a version assignment in the [project] table")

    stampedText = "".join(lines)

    if tomllib.loads(stampedText) != expectedMetadata:
        raise ValueError("Version stamp must only change project.version")

    pyprojectPath.write_text(stampedText, encoding="utf-8", newline="")
