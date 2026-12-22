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
from tools.verify_agent_baseline import VerifyDiscovery, VerifyScores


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


@pytest.mark.parametrize(("event", "arguments"), [
    ("socket.__new__", ()),
    ("subprocess.Popen", ()),
    ("open", (str(Path(__file__).resolve()), "r")),
])
def test_RejectsConsumerNetworkProcessAndCheckoutReads(event, arguments):
    """Fail closed when the consumer attempts to access external inputs."""

    with pytest.raises(PermissionError, match="isolated consumer rejected"):
        DenyExternalAccess(Path(__file__).resolve().parent, event, arguments)
