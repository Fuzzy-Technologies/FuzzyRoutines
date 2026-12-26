# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify canonical packaged resources and fail-closed quick-start behavior."""

import importlib.metadata
import importlib.resources
import json
import re
from pathlib import Path

import pytest

from tools.build_api_discovery import PYTHON_FENCE
from tools.packaged_discovery import (
    OFFLINE_PATH,
    RESOURCE_NAMES,
    BuildPackagedDiscovery,
    WritePackagedDiscovery,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = "2.2.0rc1"


@pytest.fixture(name="tmpPath")
def TmpPath(request):
    """Provide an isolated temporary directory using the project naming style."""

    return request.getfixturevalue("tmp_path")


@pytest.fixture(scope="module", name="payload")
def Payload():
    """Generate an offline candidate payload without mutating the source version."""

    return BuildPackagedDiscovery(PROJECT_ROOT, CANDIDATE)


def test_LocalLinksAndExamplesMatchCanonicalSources(payload):
    """Keep local links resolvable and preserve the executable EN/RU content."""

    assert payload.keys() == set(RESOURCE_NAMES)
    index = json.loads(payload["api-index.json"])
    assert index["packageVersion"] == CANDIDATE
    english = payload["quick-start.en.md"].decode("utf-8")
    russian = payload["quick-start.ru.md"].decode("utf-8")
    assert PYTHON_FENCE.findall(english) == PYTHON_FENCE.findall(russian)

    for name in ("quick-start.en.md", "quick-start.ru.md", "api-cheatsheet.en.md", "api-cheatsheet.ru.md"):
        text = payload[name].decode("utf-8")
        expected = f"fuzzyroutines=={CANDIDATE}" if name.startswith("api-cheatsheet") else CANDIDATE
        assert f"`{expected}`" in text
        token = "probability" if ".en." in name else "вероятность"
        assert token in text.lower(), "Explain the limits of a membership grade in each offline entry point"

        for link in re.findall(r"\]\(([^)]+)\)", text):
            assert link.startswith("https://") or link in payload, f"dead local link in {name}: {link}"

    for filename, canonical in (("temperature.py.txt", "quick-start.md"), ("abstention.py.txt", "guides/risk.md")):
        guide = (PROJECT_ROOT / "docs/site/content/en" / canonical).read_text(encoding="utf-8")
        example = PYTHON_FENCE.findall(guide)[0]
        assert payload[filename].decode("utf-8").endswith(example)
        assert repr(CANDIDATE) in payload[filename].decode("utf-8")


@pytest.mark.parametrize(("actual", "indexed", "diagnostic"), [
    ("2.2.0", None, "requires fuzzyroutines 2.2.0rc1"),
    (CANDIDATE, None, "Missing FuzzyRoutines offline resource"),
    (CANDIDATE, "2.2.0.dev1", "Offline index is for 2.2.0.dev1"),
])
def test_QuickStartStopsBeforeExecution(payload, tmpPath, monkeypatch, actual, indexed, diagnostic):
    """Report version or resource failures before opening an example."""

    monkeypatch.setattr(importlib.metadata, "version", lambda package: actual)
    monkeypatch.setattr(importlib.resources, "files", lambda package: tmpPath)
    offline = tmpPath / "offline"
    offline.mkdir()

    if indexed is not None:
        (offline / "api-index.json").write_text(json.dumps({"packageVersion": indexed}), encoding="utf-8")

    (offline / "temperature.py.txt").write_text("raise AssertionError('example ran')\n", encoding="utf-8")
    recipe, = PYTHON_FENCE.findall(payload["quick-start.en.md"].decode("utf-8"))

    with pytest.raises(SystemExit, match=re.escape(diagnostic)):
        exec(compile(recipe, "<quick-start fixture>", "exec"), {})


def test_SdistResourcesRoundTripAndRejectWrongMetadata(payload, tmpPath):
    """Carry payload bytes unchanged under Unicode paths and reject a stale sdist."""

    source = tmpPath / "Исходный пакет"
    target = tmpPath / "Сборка"
    offline = source / OFFLINE_PATH
    offline.mkdir(parents=True)

    for name, data in payload.items():
        (offline / name).write_bytes(data)

    WritePackagedDiscovery(target, CANDIDATE, source)
    assert {path.name: path.read_bytes() for path in (target / OFFLINE_PATH).iterdir()} == payload

    with pytest.raises(ValueError, match="offline payload is for 2.2.0rc1"):
        WritePackagedDiscovery(target, "2.2.0", source)

    (offline / "quick-start.ru.md").unlink()

    with pytest.raises(FileNotFoundError, match="quick-start.ru.md"):
        WritePackagedDiscovery(target, CANDIDATE, source)
