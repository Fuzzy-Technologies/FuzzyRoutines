# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check the calculator's v1 envelopes, wire IDs and command-line streams."""

import json
from contextlib import redirect_stderr as RedirectStderr
from contextlib import redirect_stdout as RedirectStdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pytest

from fuzzyroutines._cli import Main

_FIXTURES = Path(__file__).resolve().parents[1] / "docs" / "schemas" / "config-v1" / "fixtures"


def _Run(*arguments: str) -> tuple[int, str, str]:
    """Capture the CLI's exit code and its independently routed streams."""

    stdout, stderr = StringIO(), StringIO()

    with RedirectStdout(stdout), RedirectStderr(stderr):
        code = Main(arguments)

    return code, stdout.getvalue(), stderr.getvalue()


class StandaloneCalculatorTests(TestCase):
    """Exercise CLI orchestration around known codec fixtures and failures."""

    def test_HelpAndVersionArePlainTextWithoutConfiguration(self) -> None:
        """Keep plain text informational and free from required extras."""

        for option, prefix in (("--help", "usage: fuzzyroutines"), ("--version", "fuzzyroutines ")):
            code, stdout, stderr = _Run(option)
            self.assertEqual((code, stderr), (0, ""), "Informational commands must succeed silently on stderr.")
            self.assertTrue(stdout.startswith(prefix), "Informational output must be plain text.")

    def test_InferenceHelpSeparatesModelRulesFromTermEncoding(self) -> None:
        """Explain how to provide an observation even with wrapped help text."""

        with patch.dict("os.environ", {"COLUMNS": "55"}):
            code, stdout, stderr = _Run("infer", "--help")

        self.assertEqual((code, stderr), (0, ""))
        message = " ".join(stdout.split()).replace("- ", "-")
        for phrase in (
            "rules and numeric consequents", "--input ID=NUMBER", "exact term ID", "--term-input ID=TERM",
            "--encoding representative-centroid", "representative windows and a centroid policy",
        ):
            self.assertIn(phrase, message)

    def test_ValidationAndHistoricalScaleKeepWireIds(self) -> None:
        """Round-trip Unicode paths and historical term ordering through the CLI."""

        with TemporaryDirectory() as directory:
            path = Path(directory) / "шкала α.json"
            path.write_bytes((_FIXTURES / "valid-historical-scale.json").read_bytes())

            # Codec schema validation is independently tested with the optional
            # extra. This dispatch test retains real parsing and scalar evaluation.
            with patch("fuzzyroutines.configuration.CheckConfigStructure"):
                arguments = ("--project", str(path))
                code, stdout, stderr = _Run("validate", *arguments)
                self.assertEqual((code, stderr), (0, ""), "Valid standalone JSON must validate.")
                self.assertEqual(stdout, '{"command":"validate","result":{"kind":"model","schemaVersion":1},"resultVersion":1}\n')
                code, stdout, stderr = _Run(
                    "membership", *arguments, "--scale", "universal", "--term", "high", "--x", "0.75",
                )
                self.assertEqual((code, stderr), (0, ""), "Historical membership must evaluate.")
                self.assertEqual(json.loads(stdout)["result"], {
                    "coordinate": 0.75, "grade": 1.0, "scale": "universal", "term": "high",
                })
                code, stdout, stderr = _Run("fuzzify", *arguments, "--scale", "universal", "--x", "0.75")
                self.assertEqual((code, stderr), (0, ""), "Historical fuzzification must succeed.")
                result = json.loads(stdout)["result"]
                self.assertEqual([item["term"] for item in result["memberships"]], ["min", "low", "med", "high", "max"])
                self.assertEqual((result["match"], result["selectedTerms"]), (True, ["high"]))

    def test_StandaloneInferencePreservesTracesAndNoFiring(self) -> None:
        """Retain external IDs and report zero firing on the evaluation stream."""

        project = json.loads((_FIXTURES / "valid-project.json").read_bytes())

        with TemporaryDirectory() as directory, patch("fuzzyroutines.configuration.CheckConfigStructure"):
            for name, expected, ruleIds in (
                ("weighted", 0.296875, ["base", "increase"]), ("centroid", 0.5, ["respond"]),
            ):
                model = project["models"][name]
                path = Path(directory) / "model.json"
                path.write_text(json.dumps(model), encoding="utf-8")
                arguments = ("infer", "--project", str(path), "--input", "risk=0.25")
                code, stdout, stderr = _Run(*arguments, "--explain")
                self.assertEqual((code, stderr), (0, ""), "Both scalar rule engines must evaluate.")
                result = json.loads(stdout)["result"]
                self.assertAlmostEqual(result["value"], expected)
                self.assertEqual([row["rule"] for row in result["trace"]["rules"]], ruleIds)
                self.assertEqual(result["trace"]["inputGrades"][0]["input"], "risk")
                self.assertNotIn("trace", json.loads(_Run(*arguments)[1])["result"])

                for rule in model["inference"]["rules"]:
                    rule["weight"] = 0

                path.write_text(json.dumps(model), encoding="utf-8")
                code, stdout, stderr = _Run(*arguments)
                self.assertEqual((code, stdout), (4, ""), "Zero firing must not emit a partial result.")
                self.assertEqual(json.loads(stderr)["error"]["category"], "evaluation")

    def test_UsagePrecedesIoAndCodecErrorsKeepPointers(self) -> None:
        """Distinguish syntax, file access and malformed configuration failures."""

        for token in ("+1", "01", "1e-999", "1e999", "NaN", " 1"):
            code, stdout, stderr = _Run("membership", "--project", "absent.json", "--scale", "s", "--term", "t", "--x", token)
            self.assertEqual((code, stdout), (2, ""), f"{token!r} must fail before file access.")
            self.assertEqual(json.loads(stderr)["error"]["category"], "usage")

        code, stdout, stderr = _Run("fuzzify", "--project", "absent.json", "--scale", "s", "--x", "-1e-2")
        self.assertEqual((code, stdout), (5, ""), "A valid negative exponent must reach file access.")
        self.assertEqual(json.loads(stderr)["error"]["category"], "io")

        with TemporaryDirectory() as directory:
            path = Path(directory) / "malformed.json"
            path.write_bytes(b'{"kind":"model","kind":"model"}')
            code, stdout, stderr = _Run("validate", "--project", str(path))

        self.assertEqual((code, stdout), (3, ""), "Malformed JSON must report configuration failure.")
        error = json.loads(stderr)["error"]
        self.assertEqual((error["category"], error["detailCategory"], error["pointer"]),
                         ("configuration", "malformed-document", "/kind"))

    def test_TermInputRequiresAnExplicitEncodingAndUniqueBindings(self) -> None:
        """Reject malformed and duplicate term bindings before accessing the document."""

        for options in (
            ("--term-input", "risk=high"),
            ("--encoding", "representative-centroid"),
            ("--term-input", "risk=high", "--encoding", "unknown"),
            ("--term-input", "risk=", "--encoding", "representative-centroid"),
            ("--input", "risk=0.25", "--term-input", "risk=high", "--encoding", "representative-centroid"),
            ("--term-input", "risk=high", "--term-input", "risk=high", "--encoding", "representative-centroid"),
        ):
            code, stdout, stderr = _Run("infer", "--project", "absent.json", *options)
            self.assertEqual((code, stdout), (2, ""), f"{options!r} must fail before file access.")
            self.assertEqual(json.loads(stderr)["error"]["category"], "usage")

    def test_RepresentativeCentroidRetainsExactWireIds(self) -> None:
        """Encode a wire term and preserve separate numeric bindings and failures."""

        model = json.loads((_FIXTURES / "valid-project.json").read_bytes())["models"]["weighted"]
        model["inference"]["inputs"].append({"id": "other", "name": "Other", "scale": "risk"})
        model["memberships"]["rising"] = {"family": "triangle", "parameters": {"left": 0, "peak": 0.5, "right": 1}}
        scale = model["scales"]["risk"]
        scale["representatives"] = {
            "windows": {"high": {"left": 0, "right": 1}},
            "policy": {"absoluteTolerance": 1e-12, "relativeTolerance": 1e-10, "maximumDepth": 20},
        }

        with TemporaryDirectory() as directory, patch("fuzzyroutines.configuration.CheckConfigStructure"):
            path = Path(directory) / "model.json"
            path.write_text(json.dumps(model), encoding="utf-8")
            arguments = ("infer", "--project", str(path), "--input", "other=0.25", "--explain")
            encoding = ("--encoding", "representative-centroid")
            numeric = _Run(*arguments, "--input", "risk=0.5")
            term = _Run(*arguments, "--term-input", "risk=high", *encoding)
            self.assertEqual((term[0], term[2]), (0, ""), "A declared representative must evaluate.")
            self.assertEqual(term, numeric, "The symmetric triangle must encode to 0.5.")
            self.assertEqual(json.loads(term[1])["result"]["value"], 0.75)

            for binding in ("risk=High", "Risk=high"):
                code, stdout, stderr = _Run(*arguments, "--term-input", binding, *encoding)
                self.assertEqual((code, stdout), (2, ""), f"{binding!r} must match exact wire IDs.")
                self.assertEqual(json.loads(stderr)["error"]["category"], "usage")

            for rule in model["inference"]["rules"]:
                rule["weight"] = 0

            path.write_text(json.dumps(model), encoding="utf-8")
            code, stdout, stderr = _Run(*arguments, "--term-input", "risk=high", *encoding)
            self.assertEqual((code, stdout), (4, ""), "An encoded input with no firing must fail atomically.")
            self.assertEqual(json.loads(stderr)["error"]["category"], "evaluation")

            del scale["representatives"]
            path.write_text(json.dumps(model), encoding="utf-8")
            code, stdout, stderr = _Run(*arguments, "--term-input", "risk=high", *encoding)
            self.assertEqual((code, stdout), (4, ""), "Missing representative windows must fail atomically.")
            error = json.loads(stderr)["error"]
            self.assertEqual(error["category"], "evaluation")
            self.assertIn("representative windows", error["message"])

    def test_OptionalCodecFailureIsReportedAsCapability(self) -> None:
        """Use a stable capability diagnostic when the lazy validator is absent."""

        with patch("fuzzyroutines.configuration.CheckConfigStructure", side_effect=ImportError("Install fuzzyroutines[config].")):
            code, stdout, stderr = _Run("validate", "--project", str(_FIXTURES / "valid-historical-scale.json"))

        self.assertEqual((code, stdout), (6, ""), "Missing optional validation must not leak a traceback.")
        self.assertEqual(json.loads(stderr)["error"]["category"], "capability")


def test_ProjectSelectorsControlDefaultAndExplicitInference(tmpPath):
    """Enforce scenario precedence, explicit overrides and exact project IDs."""

    pytest.importorskip("jsonschema")
    path = tmpPath / "project.json"
    project = json.loads((_FIXTURES / "valid-project.json").read_bytes())
    project["evaluations"]["centred"] = {"model": "centroid", "inputs": {"risk": 0.25}, "trace": False}
    path.write_text(json.dumps(project), encoding="utf-8")
    command = ("infer", "--project", str(path))
    code, stdout, stderr = _Run(*command, "--evaluation", "centred")
    assert (code, stderr) == (0, ""), stderr
    assert json.loads(stdout)["result"] == {"kind": "mamdani", "method": "adaptive-simpson", "value": 0.5}

    code, stdout, stderr = _Run(*command, "--model", "weighted", "--evaluation", "quarter", "--input", "risk=0.8")
    assert (code, stderr) == (0, ""), stderr
    overridden = json.loads(stdout)["result"]
    assert overridden["value"] == pytest.approx(0.848)
    assert overridden["trace"]["inputGrades"] == [{"input": "risk", "term": "high", "grade": pytest.approx(0.92)}]

    code, stdout, stderr = _Run(*command, "--input", "risk=0.8")
    assert (code, stderr) == (0, ""), stderr
    assert json.loads(stdout)["result"] == {key: value for key, value in overridden.items() if key != "trace"}

    for selectors in (("--model", "centroid"), ("--model", "Weighted"), ("--evaluation", "Quarter")):
        code, stdout, stderr = _Run(*command, *selectors)
        assert (code, stdout) == (2, ""), selectors
        assert json.loads(stderr)["error"]["category"] == "usage"


def test_ProjectSingletonStillNeedsAModelForEvaluation(tmpPath):
    """Validate a singleton project but require an explicit selection to evaluate it."""

    pytest.importorskip("jsonschema")
    path = tmpPath / "singleton.json"
    model = json.loads((_FIXTURES / "valid-historical-scale.json").read_bytes())
    path.write_text(json.dumps({"kind": "project", "schemaVersion": 1, "models": {"historical": model}}), encoding="utf-8")
    arguments = ("--project", str(path))
    assert _Run("validate", *arguments)[0] == 0
    command = ("membership", *arguments, "--scale", "universal", "--term", "high", "--x", "0.75")
    code, stdout, stderr = _Run(*command)
    assert (code, stdout) == (2, "") and json.loads(stderr)["error"]["category"] == "usage"
    code, stdout, stderr = _Run(*command, "--model", "historical")
    assert (code, stderr) == (0, ""), stderr
    assert json.loads(stdout)["result"]["grade"] == 1.0


def test_FailedOutputPipeUsesTheIoExitStatus():
    """Reject a broken result stream while a JSON diagnostic can still be written."""

    import os
    import subprocess
    import sys

    pytest.importorskip("jsonschema")
    readEnd, writeEnd = os.pipe()
    os.close(readEnd)

    with os.fdopen(writeEnd, "wb") as target:
        result = subprocess.run(
            (sys.executable, "-m", "fuzzyroutines", "validate", "--project", str(_FIXTURES / "valid-project.json")),
            stdout=target, stderr=subprocess.PIPE, timeout=30, check=False,
        )

    assert result.returncode == 5, result.stderr
    diagnostic = json.loads(result.stderr)
    assert diagnostic["resultVersion"] == 1
    assert diagnostic["error"]["category"] == "io"
    assert diagnostic["error"]["message"]
