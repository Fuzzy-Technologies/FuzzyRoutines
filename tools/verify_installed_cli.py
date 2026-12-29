# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Probe the installed calculator from a temporary directory outside the checkout."""

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory


def _Record(payload: bytes) -> dict[str, object]:
    """Require exactly one sorted JSON object followed by LF."""

    record = json.loads(payload)
    assert isinstance(record, dict), "The calculator must return an object."
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert payload == (canonical + "\n").encode("utf-8"), "Machine output must be deterministic UTF-8."
    assert record.get("resultVersion") == 1, "The calculator must report the v1 result format."

    return record


def _CheckFailure(result: subprocess.CompletedProcess[bytes], code: int, category: str) -> dict[str, object]:
    """Require the declared diagnostic on stderr and no partial stdout."""

    assert (result.returncode, result.stdout) == (code, b""), (
        f"Expected {category} exit {code}, got {result.returncode}: {result.stdout!r} {result.stderr!r}"
    )
    error = _Record(result.stderr)["error"]
    assert isinstance(error, dict) and error.get("category") == category, "The diagnostic category must match its exit."

    return error


def _CheckShellRecipes(executable: Path, work: Path, environment: dict[str, str], *, plot: bool) -> None:
    """Verify the published POSIX and PowerShell commands in an isolated directory."""

    base = Path(__file__).resolve().parents[1]
    (work / "workflows.yaml").write_bytes((base / "examples/workflows.yaml").read_bytes())
    commands = (
        "fuzzyroutines fuzzify --project workflows.yaml --model measure --scale room --x 24",
        "fuzzyroutines infer --project workflows.yaml --evaluation fan",
        "fuzzyroutines infer --project workflows.yaml --evaluation score",
        "fuzzyroutines plot --project workflows.yaml --rules --evaluation fan --output fan.svg",
    )
    for language in ("en", "ru"):
        guide = base / "docs/site/drafts" / language / "guides/calculator-cli.md"
        assert "\n".join(commands) in guide.read_text(encoding="utf-8"), "Keep both command sequences executable"

    env = {**environment, "PATH": str(executable.parent) + os.pathsep + environment.get("PATH", ""), "MPLBACKEND": "Agg"}

    def Shell(command: str) -> subprocess.CompletedProcess[bytes]:
        """Run constant commands only and preserve the native program exit code."""

        if os.name == "nt":
            args = ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command + "\nexit $LASTEXITCODE"]

        else:
            args = ["/bin/sh", "-c", command]

        return subprocess.run(args, cwd=work, env=env, capture_output=True, timeout=60, check=False)

    results = []
    for command in commands[:4 if plot else 3]:
        process = Shell(command)
        assert process.returncode == 0 and not process.stderr, process.stderr
        results.append(json.loads(process.stdout)["result"])
    assert results[0]["selectedTerms"] == ["comfort"]
    assert abs(results[0]["memberships"][0]["grade"] - 2 / 3) < 1e-12
    assert abs(results[1]["value"] - 37 / 96) < 1e-10
    assert abs(results[2]["value"] - 0.37) < 1e-12

    if plot:
        assert results[3]["format"] == "svg" and "<svg" in (work / "fan.svg").read_text(encoding="utf-8")

    bad = Shell("fuzzyroutines infer --project workflows.yaml --model fan --input demand=oops")
    assert bad.returncode == 2 and not bad.stdout
    error = json.loads(bad.stderr)["error"]
    assert error["category"] == "usage" and "oops" in error["message"]


def Main(arguments: Sequence[str] | None = None) -> int:
    """Check one clean wheel environment with the declared configuration extras."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--expect-config", dest="expectConfig", action="store_true", help="exercise commands using the real validator",
    )
    parser.add_argument(
        "--expect-yaml", dest="expectYaml", action="store_true", help="exercise both v1 document kinds in YAML",
    )
    parser.add_argument(
        "--expect-plot", dest="expectPlot", action="store_true", help="render installed project presets",
    )
    options = parser.parse_args(arguments)

    if options.expectPlot and not (options.expectConfig and options.expectYaml):
        parser.error("--expect-plot needs --expect-config and --expect-yaml")

    installed = distribution("fuzzyroutines")
    installedRoot = Path(str(installed.locate_file(""))).resolve()
    assert installedRoot.is_relative_to(Path(sys.prefix).resolve()), "The distribution must be in the active environment."
    executable = Path(sys.executable).with_name("fuzzyroutines.exe" if os.name == "nt" else "fuzzyroutines")
    assert executable.is_file(), "The wheel must install the calculator entry point."
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    environment["PYTHONNOUSERSITE"] = "1"
    environment["PYTHONUTF8"] = "1"
    fixtureRoot = Path(__file__).resolve().parents[1] / "docs" / "schemas" / "config-v1" / "fixtures"

    with TemporaryDirectory(prefix="fuzzyroutines-cli-") as directory:
        work = Path(directory)

        def Run(*command: str) -> subprocess.CompletedProcess[bytes]:
            """Invoke the console script without source import overrides."""

            return subprocess.run(
                (executable, *command), cwd=work, env=environment, capture_output=True,
                timeout=60 if command[0] == "plot" else 15, check=False,
            )

        helpResult = Run("--help")
        inferHelp = Run("infer", "--help")

        for result in (helpResult, inferHelp):
            assert (result.returncode, result.stderr) == (0, b""), "Help must succeed without a diagnostic."
            text = b" ".join(result.stdout.split())
            assert b"usage: fuzzyroutines" in text, "Help must describe the installed command."
            assert b"Labels alone cannot define a Sugeno model" in text, "Help must distinguish labels from a model."

        versionResult = Run("--version")
        assert (versionResult.returncode, versionResult.stdout.splitlines(), versionResult.stderr) == (
            0, [f"fuzzyroutines {installed.version}".encode("ascii")], b"",
        ), "The console version must match the installed distribution."

        for flags, reference in ((("--help",), helpResult), (("infer", "--help"), inferHelp), (("--version",), versionResult)):
            module = subprocess.run(
                (sys.executable, "-I", "-m", "fuzzyroutines", *flags),
                cwd=work, env=environment, capture_output=True, timeout=15, check=False,
            )
            assert (module.returncode, module.stdout, module.stderr) == (0, reference.stdout, b""), (
                "The installed module and console entry points must agree."
            )

        scalePath = work / "историческая шкала α.json"
        scalePath.write_bytes((fixtureRoot / "valid-historical-scale.json").read_bytes())

        if not options.expectConfig:
            error = _CheckFailure(Run("validate", "--project", scalePath.name), 6, "capability")
            assert "fuzzyroutines[config]" in str(error.get("message")), "Missing config must have installation guidance."

            return 0

        command = ("membership", "--project", scalePath.name, "--scale", "universal", "--term", "high", "--x", "0.75")
        result = Run(*command)
        assert (result.returncode, result.stderr) == (0, b""), f"Installed historical membership failed: {result.stderr!r}"
        assert _Record(result.stdout) == {
            "command": "membership",
            "result": {"coordinate": 0.75, "grade": 1.0, "scale": "universal", "term": "high"},
            "resultVersion": 1,
        }, "The historical fixture must retain its wire IDs and scalar grade."
        assert Run(*command).stdout == result.stdout, "Repeated invocations must produce the same bytes."

        projectPath = work / "набор моделей β.json"
        projectPath.write_bytes((fixtureRoot / "valid-project.json").read_bytes())
        projectArgs = ("--project", projectPath.name)
        validation = Run("validate", *projectArgs)
        assert (validation.returncode, validation.stderr) == (0, b""), validation.stderr
        assert _Record(validation.stdout)["result"] == {"kind": "project", "schemaVersion": 1}, (
            "A complete project must validate and preserve its envelope kind."
        )
        inference = Run("infer", *projectArgs)
        assert (inference.returncode, inference.stderr) == (0, b""), inference.stderr
        evaluation = _Record(inference.stdout)["result"]
        assert isinstance(evaluation, dict) and evaluation["value"] == 0.296875, "Use the declared default evaluation."
        assert [rule["rule"] for rule in evaluation["trace"]["rules"]] == ["base", "increase"], (
            "Default traces must retain the declared order and IDs."
        )
        assert Run("infer", *projectArgs, "--evaluation", "quarter").stdout == inference.stdout, (
            "The same named scenario must reproduce the default output bytes."
        )
        _CheckFailure(Run("infer", *projectArgs, "--model", "centroid", "--evaluation", "quarter"), 2, "usage")

        project = json.loads(projectPath.read_bytes())
        yamlPath = work / "набор моделей β.YML"

        if options.expectYaml:
            from fuzzyroutines.yaml_configuration import ConvertProjectJsonToYaml

            yamlPath.write_bytes(ConvertProjectJsonToYaml(projectPath.read_bytes()))
            yamlResult = Run("infer", "--project", yamlPath.name, "--evaluation", "quarter")
            assert (yamlResult.returncode, yamlResult.stdout, yamlResult.stderr) == (0, inference.stdout, b""), (
                "Equivalent JSON and YAML scenarios must produce the same result bytes."
            )
            modelPath = work / "отдельная модель α.yaml"
            modelPath.write_text(json.dumps(project["models"]["weighted"]), encoding="utf-8")
            modelResult = Run("infer", "--project", modelPath.name, "--input", "risk=0.25", "--explain")
            assert (modelResult.returncode, modelResult.stdout, modelResult.stderr) == (0, inference.stdout, b""), (
                "YAML must also support an equivalent standalone model."
            )

        else:
            yamlPath.write_bytes(b"---\nkind: project\n")
            error = _CheckFailure(Run("validate", "--project", yamlPath.name), 6, "capability")
            assert "fuzzyroutines[config,yaml]" in str(error.get("message")), "Missing YAML must have installation guidance."

        if options.expectYaml:
            _CheckShellRecipes(executable, work, environment, plot=options.expectPlot)

        if options.expectPlot:
            from xml.etree import ElementTree

            from PIL import Image

            example = Path(__file__).resolve().parents[1] / "docs/adr/evidence/0025/plot-project.json"
            document = work / "температура α.yaml"
            document.write_bytes(ConvertProjectJsonToYaml(example.read_bytes()))

            for extension in ("png", "jpg", "svg"):
                target = work / f"график β.{extension}"
                extra = ("--background", "#FFFFFF") if extension == "jpg" else ()
                plotted = Run("plot", "--project", document.name, "--output", target.name, *extra)
                assert (plotted.returncode, plotted.stderr) == (0, b""), plotted.stderr
                expectedFormat = "jpeg" if extension == "jpg" else extension
                assert _Record(plotted.stdout)["result"] == {"output": target.name, "format": expectedFormat}

                if extension == "svg":
                    assert ElementTree.parse(target).getroot().tag.endswith("}svg"), "Expected SVG markup"
                    assert "#ff8c9d" in target.read_text(encoding="utf-8").lower(), "Configured color was lost"

                else:
                    with Image.open(target) as image:
                        assert image.format == expectedFormat.upper() and min(image.size) > 0
                        image.verify()

        project["models"]["centroid"]["scales"]["risk"]["universe"] = "missing"
        projectPath.write_text(json.dumps(project), encoding="utf-8")
        error = _CheckFailure(Run("infer", *projectArgs), 3, "configuration")
        assert (error.get("detailCategory"), error.get("pointer")) == (
            "unresolved-reference", "/models/centroid/scales/risk/universe",
        ), "An invalid unused model must fail validation with its original pointer."
        model = project["models"]["weighted"]

        for rule in model["inference"]["rules"]:
            rule["weight"] = 0

        modelPath = work / "правила β.json"
        modelPath.write_text(json.dumps(model), encoding="utf-8")
        _CheckFailure(Run("infer", "--project", modelPath.name, "--input", "risk=0.25"), 4, "evaluation")

    return 0


if __name__ == "__main__":
    raise SystemExit(Main())
