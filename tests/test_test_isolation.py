# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Invariant tests for reusable process-safe test resources."""

import os
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

import pytest

from tests import conftest


def test_WorkflowShellPrefersTestPython(tmpPath, monkeypatch, request):
    """Prefer a venv launched without activation over a Python alias on PATH."""

    environment = tmpPath / "test venv"
    venv.create(environment, symlinks=os.name != "nt", with_pip=False)
    interpreter = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    monkeypatch.setattr(sys, "executable", str(interpreter))
    alias = tmpPath / "python"
    alias.write_bytes(b"#!/bin/sh\nexit 49\n")
    alias.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmpPath), prepend=os.pathsep)
    shell = request.getfixturevalue("workflowShell")
    prefix = subprocess.check_output(
        [shell, "-c", 'python -c "import sys; print(sys.prefix)"'], text=True,
    )

    assert Path(prefix.strip()) == environment, "Workflow Python must use the test environment"


def test_EveryTestReceivesAnIsolatedStateAndDatabaseRoot(isolatedStateRoot, isolatedDatabasePath):
    """Verify that every test receives an isolated state and database root."""

    assert isolatedStateRoot.exists()
    assert isolatedDatabasePath.parent == isolatedStateRoot
    assert os.environ["FUZZYROUTINES_TEST_STATE_ROOT"] == str(isolatedStateRoot)
    assert os.environ["FUZZYROUTINES_TEST_DATABASE"] == str(isolatedDatabasePath)
    assert Path(tempfile.gettempdir()).parent == isolatedStateRoot.parent


def test_ReservedPortsRemainUniqueWhileHeld(reservedPortFactory):
    """Verify that reserved ports remain unique while held."""

    firstReservation = reservedPortFactory()
    secondReservation = reservedPortFactory()

    assert firstReservation.port != secondReservation.port
    assert firstReservation.reservation.fileno() >= 0
    assert secondReservation.reservation.fileno() >= 0


@pytest.mark.parametrize(("platformName", "ciFlag", "windowsError", "expectedError"), [
    pytest.param("win32", None, 1314, pytest.skip.Exception, id="local-windows-privilege"),
    pytest.param("win32", "CI", 1314, OSError, id="ci-privilege"),
    pytest.param("win32", "GITHUB_ACTIONS", 1314, OSError, id="actions-privilege"),
    pytest.param("win32", None, 5, OSError, id="other-windows-error"),
    pytest.param("win32", None, None, OSError, id="no-windows-error-code"),
    pytest.param("linux", None, 1314, OSError, id="other-platform"),
])
def test_FileSymlinkSkipsOnlyForLocalWindowsPrivilegeDenial(
    tmpPath, monkeypatch, createFileSymlink, platformName, ciFlag, windowsError, expectedError,
):
    """Keep symlink errors visible except for a local Windows privilege denial."""

    monkeypatch.setattr(conftest, "PLATFORM", platformName)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    if ciFlag is not None:
        monkeypatch.setenv(ciFlag, "1" if ciFlag == "CI" else "true")

    linkPath = tmpPath / "link"
    denied = OSError("Simulated file symlink failure")

    if windowsError is not None:
        denied.winerror = windowsError

    def DenySymlink(self, target):
        """Reject the actual filesystem call with the selected failure."""

        assert self == linkPath
        assert target == "target"

        raise denied

    monkeypatch.setattr(Path, "symlink_to", DenySymlink)

    with pytest.raises(expectedError) as outcome:
        createFileSymlink(linkPath, "target")

    if expectedError is pytest.skip.Exception:
        assert "WinError 1314" in str(outcome.value)

    else:
        assert outcome.value is denied
