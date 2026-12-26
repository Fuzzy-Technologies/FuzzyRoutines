# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise deterministic baseline rejection independently of wheel availability."""

from email.message import EmailMessage
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.agent_baseline_consumer import DenyExternalAccess, ObserveDiscovery
from tools.verify_agent_baseline import VerifyCandidateDiscovery, VerifyDiscovery, VerifyScores, _CANDIDATE_IMPORTS
from tools import verify_installed_executables as installedVerifier


def test_RejectsMissingDiscoveryAndUnexpectedBackend():
    """Observe metadata from a mock distribution and detect discovery drift."""

    metadata = EmailMessage()
    metadata.set_content("See the online agent-quickstart for an example.")
    distribution = SimpleNamespace(metadata=metadata, files=[])
    report = {
        "packageVersion": "2.1.0",
        "discovery": ObserveDiscovery(distribution, "Package help."),
        "extrasPresent": [],
        "distributions": [["fuzzyroutines", "2.1.0"]],
    }
    VerifyDiscovery(report)
    metadata.set_content("This mutation removes the only agent guide pointer.")
    report["discovery"] = ObserveDiscovery(distribution, "Package help.")

    with pytest.raises(ValueError, match="installed discovery profile"):
        VerifyDiscovery(report)

    metadata.set_content("See the online agent-quickstart for an example.")
    report["discovery"] = ObserveDiscovery(distribution, "Package help.")
    report["extrasPresent"] = ["numpy"]

    with pytest.raises(ValueError, match="dependency-free"):
        VerifyDiscovery(report)


def test_RejectsWrongMultifactorScore():
    """Require the independent score oracle to detect a plausible nearby value."""

    wrong = {
        "weighted": 0.60,
        "interaction": 0.80,
        "score": 0.79,
        "contributions": [0.32, 0.15, 0.10, 0.03],
        "classification": {"selectedTerms": ["High"]},
    }

    with pytest.raises(ValueError, match="High score expected 0.8, observed 0.79"):
        VerifyScores({"complete": [wrong]})


def test_RejectsBrokenCandidateDiscoveryAndCompatibilityOnlyImports():
    """Reject missing bundled instructions and an obsolete import even if it is callable."""

    discovery = {
        "agentProjectUrl": True,
        "rootDiscoveryPointer": True,
        "bundledDiscoveryResources": [
            "fuzzyroutines/offline/api-cheatsheet.en.md", "fuzzyroutines/offline/api-cheatsheet.ru.md",
            "fuzzyroutines/offline/api-index.json", "fuzzyroutines/offline/quick-start.en.md",
            "fuzzyroutines/offline/quick-start.ru.md",
        ],
    }
    imports = {symbol: {"import": path, "member": member, "extras": []}
               for symbol, (path, member) in _CANDIDATE_IMPORTS.items()}
    report = {"discovery": discovery, "indexedImports": imports, "extrasPresent": [],
              "distributions": [["fuzzyroutines", "2.2.0"]]}
    VerifyCandidateDiscovery(report)

    with pytest.raises(ValueError, match="bundled candidate discovery resources"):
        VerifyCandidateDiscovery({**report, "discovery": {
            **discovery, "bundledDiscoveryResources": discovery["bundledDiscoveryResources"][:-1],
        }})

    imports["fuzzyroutines.linguistic.LinguisticScale.Fuzzify"]["import"] = "from fuzzyroutines.FuzzyRoutines import FuzzyScale"

    with pytest.raises(ValueError, match="modern indexed imports"):
        VerifyCandidateDiscovery(report)


def test_InstalledCandidateUsesOnlyGuardedImportOrigin(tmpPath, monkeypatch, capsys):
    """Keep package imports inside the guarded worker even for the outer summary."""

    import json

    def UnexpectedOrigin(*arguments):
        """Fail if the deterministic candidate uses the legacy origin probe."""

        raise AssertionError("candidate ran the unguarded package-origin probe")

    def GuardedAcceptance(options, directory, environment):
        """Return the single origin established by the guarded candidate."""

        return {"origin": "/isolated/site-packages/fuzzyroutines/__init__.py"}

    monkeypatch.setattr(installedVerifier, "VerifyPackageOrigin", UnexpectedOrigin)
    monkeypatch.setattr(installedVerifier, "RunAgentAcceptance", GuardedAcceptance)
    args = ("--consumer-only", "--artifact-directory", str(tmpPath / "evidence"), "--wheel", str(tmpPath / "wheel.whl"),
            "--sha256", "0" * 64, "--revision", "0" * 40)
    assert installedVerifier.Main(args) == 0, "A successful guarded probe must complete the candidate check"
    stdout, stderr = capsys.readouterr()
    report = json.loads(stdout)
    assert not stderr and report["installed_package"] == report["results"]["agent-acceptance"]["origin"], "Reuse the exact guarded origin"


@pytest.mark.parametrize(("event", "arguments"), [
    ("socket.__new__", ()),
    ("subprocess.Popen", ()),
    ("open", (str(Path(__file__).resolve()), "r")),
])
def test_RejectsConsumerNetworkProcessAndCheckoutReads(event, arguments):
    """Fail closed when the consumer attempts to access external inputs."""

    with pytest.raises(PermissionError, match="isolated consumer rejected"):
        DenyExternalAccess(Path(__file__).resolve().parent, event, arguments)
