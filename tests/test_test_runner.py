# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Contract and end-to-end tests for the unified process test runner."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tools.test_runner import (
    AggregateResults,
    BuildPhases,
    ExecutionPhase,
    ParseJunitReport,
    PhaseResult,
    ResolveJobs,
)

PROJECTROOT = Path(__file__).resolve().parents[1]


def RunSyntheticSuite(tmpPath: Path, testFiles: dict[str, str], *arguments: str) -> subprocess.CompletedProcess[str]:
    """Create a temporary fixture suite and capture the actual process runner result."""

    for relativePath, content in testFiles.items():
        testPath = tmpPath / relativePath
        testPath.parent.mkdir(parents=True, exist_ok=True)
        testPath.write_text(content, encoding="utf-8")

    command = [sys.executable, "-m", "tools.test_runner", *arguments, str(tmpPath)]
    return subprocess.run(
        command,
        cwd=PROJECTROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def ParseSummary(completedProcess: subprocess.CompletedProcess[str]) -> dict[str, int | float]:
    """Require one machine-readable runner summary and return its parsed counters."""

    summaryLines = [line for line in completedProcess.stdout.splitlines() if line.startswith("TEST_SUMMARY ")]
    assert len(summaryLines) == 1, (
        "The runner must emit exactly one machine-readable TEST_SUMMARY line.\n"
        + completedProcess.stdout
        + completedProcess.stderr
    )
    return json.loads(summaryLines[0].removeprefix("TEST_SUMMARY "))


@pytest.mark.parametrize(
    ("cpuCount", "expectedWorkers"),
    ((None, 1), (1, 1), (4, 4), (64, 12)),
)
def test_AutoWorkersRespectCpuAvailabilityAndConfiguredCap(cpuCount, expectedWorkers, monkeypatch):
    """Limit automatic worker selection by available CPUs and the project cap."""

    monkeypatch.setattr(os, "cpu_count", lambda: cpuCount)
    assert ResolveJobs("auto", maxWorkers=12) == expectedWorkers


@pytest.mark.parametrize("requestedJobs", ("0", "-1", "thirteen", "13"))
def test_InvalidWorkerRequestsFailClosed(requestedJobs):
    """Verify that invalid worker requests fail closed."""

    with pytest.raises(ValueError, match="positive integer|configured maximum"):
        ResolveJobs(requestedJobs, maxWorkers=12, cpuCount=64)


def test_DefaultPhasesSeparateParallelSafeAndSerialTests():
    """Verify that default phases separate parallel safe and serial tests."""

    assert BuildPhases(serialOnly=False, workers=4) == (
        ExecutionPhase("parallel", "not serial", 4),
        ExecutionPhase("serial", "serial", 0),
    )


def test_SerialModeUsesOneSequentialPhase():
    """Verify that serial mode uses one sequential phase."""

    phases = BuildPhases(serialOnly=True, workers=4)
    assert len(phases) == 1
    assert phases[0].name == "serial-all"
    assert phases[0].workers == 0
    assert phases[0].markerExpression is None


def test_JunitAggregationSeparatesFailuresTimeoutsAndSkips(tmpPath):
    """Verify that JUnit aggregation separates failures timeouts and skips."""

    reportPath = tmpPath / "report.xml"
    reportPath.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite>
  <testcase name="pass" />
  <testcase name="skip"><skipped message="not applicable" /></testcase>
  <testcase name="fail"><failure message="assertion failed" /></testcase>
  <testcase name="slow"><failure message="Timeout (&gt;0.1s) from pytest-timeout." /></testcase>
</testsuite></testsuites>
""",
        encoding="utf-8",
    )
    assert ParseJunitReport(reportPath) == {
        "total": 4,
        "passed": 1,
        "failed": 1,
        "skipped": 1,
        "timeout": 1,
        "process_errors": 0,
    }


def test_AggregateSchemaIsIndependentOfPhaseCompletionOrder():
    """Verify that aggregate schema is independent of phase completion order."""

    first = PhaseResult("parallel", 0, 3, 2, 0, 1, 0, 0.2, 0)
    second = PhaseResult("serial", 1, 2, 0, 1, 0, 1, 0.1, 0)
    expected = {
        "duration": 0.5,
        "failed": 1,
        "passed": 2,
        "process_errors": 0,
        "skipped": 1,
        "timeout": 1,
        "total": 5,
    }
    assert AggregateResults((first, second), 0.5) == expected
    assert AggregateResults((second, first), 0.5) == expected


def test_ParallelAndSerialPhasesRunInDifferentProcesses(tmpPath):
    """Verify that parallel and serial phases run in different processes."""

    evidenceRoot = tmpPath / "evidence"
    evidenceRoot.mkdir()
    moduleTemplate = """
import os
from pathlib import Path
import time

def test_RecordWorker():
    time.sleep(0.2)
    evidenceRoot = Path({evidenceRoot!r})
    (evidenceRoot / ("parallel-" + str(os.getpid()))).write_text("worker", encoding="utf-8")
"""
    serialModule = """
import os
from pathlib import Path
import pytest

@pytest.mark.serial
def test_RecordSerialProcess():
    evidenceRoot = Path({evidenceRoot!r})
    (evidenceRoot / ("serial-" + str(os.getpid()))).write_text("serial", encoding="utf-8")
"""
    completedProcess = RunSyntheticSuite(
        tmpPath,
        {
            "test_worker_a.py": moduleTemplate.format(evidenceRoot=str(evidenceRoot)),
            "test_worker_b.py": moduleTemplate.format(evidenceRoot=str(evidenceRoot)),
            "test_serial.py": serialModule.format(evidenceRoot=str(evidenceRoot)),
        },
        "--jobs",
        "2",
        "--timeout",
        "5",
    )
    summary = ParseSummary(completedProcess)
    parallelEvidence = tuple(evidenceRoot.glob("parallel-*"))
    serialEvidence = tuple(evidenceRoot.glob("serial-*"))

    assert completedProcess.returncode == 0, completedProcess.stdout + completedProcess.stderr
    assert summary["total"] == 3
    assert summary["passed"] == 3
    assert len(parallelEvidence) == 2, "Two loadscope modules must execute in distinct worker processes."
    assert len(serialEvidence) == 1
    assert serialEvidence[0].name.removeprefix("serial-") not in {
        path.name.removeprefix("parallel-") for path in parallelEvidence
    }


@pytest.mark.parametrize("method", ("default", "thread") if os.name == "posix" else ("default",))
def test_TimeoutIsReportedSeparatelyAndFailsTheRun(tmpPath, method):
    """Distinguish a reported deadline from a worker killed by the thread timer."""

    marker = '@pytest.mark.timeout(0.1, method="thread")\n' if method == "thread" else ""
    target = tmpPath / "suite"
    reports = tmpPath / "evidence"

    completedProcess = RunSyntheticSuite(
        target,
        {"test_timeout.py": f"import time\nimport pytest\n\n{marker}def test_Slow():\n    time.sleep(2)\n"},
        "--jobs",
        "1",
        "--timeout",
        "0.1",
        "--evidence-directory",
        str(reports),
    )
    summary = ParseSummary(completedProcess)

    assert completedProcess.returncode != 0
    assert summary["failed"] == summary["passed"] == 0
    assert summary["total"] == 1

    if os.name != "posix" or method == "thread":
        # The thread timer exits the worker before pytest can emit a failure (ADR-0007).
        report = (reports / "parallel.xml").read_text(encoding="utf-8")
        assert "crashed while running" in report and "test_Slow" in report
        assert (summary["timeout"], summary["process_errors"]) == (0, 1)

    else:
        assert (summary["timeout"], summary["process_errors"]) == (1, 0)


def test_FailFastDoesNotRunTheLaterSerialPhase(tmpPath):
    """Verify that fail fast does not run the later serial phase."""

    serialEvidence = tmpPath / "serial-ran"
    completedProcess = RunSyntheticSuite(
        tmpPath,
        {
            "test_failure.py": "def test_Failure():\n    assert False, 'expected synthetic failure'\n",
            "test_serial.py": (
                "from pathlib import Path\nimport pytest\n\n"
                "@pytest.mark.serial\n"
                "def test_Serial():\n"
                f"    Path({str(serialEvidence)!r}).write_text('ran', encoding='utf-8')\n"
            ),
        },
        "--jobs",
        "1",
        "--timeout",
        "5",
        "--fail-fast",
    )
    summary = ParseSummary(completedProcess)

    assert completedProcess.returncode != 0
    assert summary["failed"] == 1
    assert not serialEvidence.exists(), "Fail-fast must not hide the failure by starting a later phase."


def test_CollectionErrorReturnsNonZeroProcessError(tmpPath):
    """Verify that collection error returns nonzero process error."""

    completedProcess = RunSyntheticSuite(
        tmpPath,
        {"test_broken.py": "def test_Broken(:\n    pass\n"},
        "--jobs",
        "1",
        "--timeout",
        "5",
    )
    summary = ParseSummary(completedProcess)

    assert completedProcess.returncode != 0
    assert summary["process_errors"] >= 1


def test_CollectionSkipsCountOnceAndMatchSequentialExecution(tmpPath):
    """A skipped module collected by both phases is one skipped unit, not two."""

    files = {
        "test_pass.py": "def test_Passes():\n    assert 2 + 2 == 4\n",
        "test_optional.py": "import pytest\npytest.skip('optional fixture', allow_module_level=True)\n",
    }
    evidenceDirectory = tmpPath / "reports"
    suiteDirectory = tmpPath / "suite"
    parallel = RunSyntheticSuite(suiteDirectory, files, "--jobs", "2", "--evidence-directory", str(evidenceDirectory))
    serial = RunSyntheticSuite(suiteDirectory, files, "--serial")
    parallelSummary = ParseSummary(parallel)
    serialSummary = ParseSummary(serial)

    assert parallel.returncode == serial.returncode == 0
    assert parallelSummary["skipped"] == serialSummary["skipped"] == 1
    assert parallelSummary["total"] == serialSummary["total"] == 2
    assert sorted(path.name for path in evidenceDirectory.iterdir()) == ["parallel.xml", "serial.xml"]


def test_ExistingEvidenceDirectoryIsNotOverwritten(tmpPath):
    """Reject reuse before executing tests or replacing existing evidence."""

    evidenceDirectory = tmpPath / "evidence"
    evidenceDirectory.mkdir()
    sentinel = evidenceDirectory / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")
    result = RunSyntheticSuite(tmpPath / "suite", {"test_fail.py": "raise AssertionError('must not collect')\n"}, "--evidence-directory", str(evidenceDirectory))

    assert result.returncode == 2 and "evidence directory error" in result.stderr
    assert sentinel.read_text() == "keep" and "TEST_PHASE" not in result.stdout


@pytest.mark.parametrize("arguments", [("--serial",), ("--jobs", "1")])
@pytest.mark.parametrize(("content", "skips"), [
    pytest.param("# No collected tests.\n", 0, id="empty"),
    pytest.param("import pytest\npytest.skip('dependency missing', allow_module_level=True)\n", 1, id="collection"),
    pytest.param("import pytest\n\ndef test_Optional():\n    pytest.skip('unavailable')\n", 1, id="runtime"),
])
def test_EmptyAggregateCannotQualifyRelease(tmpPath, arguments, content, skips):
    """Reject empty and wholly skipped suites without losing the skipped case count."""

    result = RunSyntheticSuite(tmpPath / "suite", {"test_empty.py": content}, *arguments)
    summary = ParseSummary(result)

    assert result.returncode != 0, "Empty test evidence cannot pass a release check"
    assert summary["total"] == summary["skipped"] == skips, "Retain each skipped case exactly once"
    assert summary["process_errors"] == 1, "The empty run must be visible in the report"


def test_CollectionWorkerLossCannotBeHiddenByPassingSerialTests(tmpPath):
    """Distinguish a worker lost during collection from a genuinely unused marker phase."""

    content = """
import os
import pytest

if os.environ.get("FUZZYROUTINES_TEST_PHASE") == "parallel" and "PYTEST_XDIST_WORKER" in os.environ:
    os._exit(47)


def test_Required():
    \"\"\"Represent work that should have been scheduled on the lost worker.\"\"\"

    assert True


@pytest.mark.serial
def test_Independent():
    \"\"\"Allow the independent serial phase to finish successfully.\"\"\"

    assert True
"""
    result = RunSyntheticSuite(tmpPath / "suite", {"test_worker.py": content}, "--jobs", "1")
    summary = ParseSummary(result)

    assert result.returncode != 0, "One passing serial test must not mask a lost worker"
    assert summary["process_errors"] == 1 and summary["passed"] == 1, "Retain the crash and the passing test"
