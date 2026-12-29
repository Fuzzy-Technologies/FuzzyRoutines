# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Smoke-test verified wheel and sdist installs on the active OS and Python.

Each probe runs in a fresh virtual environment outside the checkout, with
spaces and non-ASCII characters in the artifact, interpreter and working paths.
The wheel and sdist are installed as an ordinary consumer would install them;
the NumPy extra gets its own environment. Usage after a reproducible build:

    python tools/verify_installed_platform.py --artifacts dist --output smoke.json
"""

import argparse
import hashlib
import importlib.util
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import sysconfig
import tomllib
import venv
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory


def VerifiedArtifacts(directory, revision):
    """Require both distributions, the expected source revision and matching hashes."""

    if (directory / "source-revision.txt").read_text(encoding="utf-8").strip() != revision:
        raise ValueError("Distributions were built from a different Git revision")

    manifest = (directory / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    checksums = {name: digest for digest, name in (line.split("  ", 1) for line in manifest)}

    if len(manifest) != 2 or len(checksums) != 2:
        raise ValueError("Expected one checksum per distribution")

    artifacts = {}

    for kind, pattern in (("wheel", "*.whl"), ("sdist", "*.tar.gz")):
        paths = tuple(directory.glob(pattern))

        if len(paths) != 1:
            raise ValueError(f"Expected exactly one {kind} in {directory}")

        artifact = paths[0]
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()

        if checksums.get(artifact.name) != digest:
            raise ValueError(f"Distribution hash mismatch: {artifact.name}")

        artifacts[kind] = (artifact, digest)

    return artifacts


def DistributionVersion(directory, revision, sourceVersion, artifacts):
    """Validate numbered build evidence before using a version different from the checkout."""

    report = json.loads((directory / "reproducibility.json").read_text(encoding="utf-8"))

    if report["source_revision"] != revision:
        raise ValueError("Build report and checkout revisions differ")

    expected = sourceVersion
    fields = {"build_ref", "build_number", "package_version"}

    if fields.intersection(report):
        if not fields.issubset(report):
            raise ValueError("Incomplete numbered build evidence")

        # The script can be invoked directly or as a module. Copied consumer probes need neither import.
        if __package__:
            from tools.build_version import BuildVersion

        else:
            from build_version import BuildVersion

        expected = BuildVersion(sourceVersion, report["build_ref"], report["build_number"])

        if report["package_version"] != expected:
            raise ValueError("Build version differs from the branch and run number")

    if (artifacts["wheel"][0].name != f"fuzzyroutines-{expected}-py3-none-any.whl"
            or artifacts["sdist"][0].name != f"fuzzyroutines-{expected}.tar.gz"):
        raise ValueError("Distribution filenames differ from the expected build version")

    return expected


def ProbeHistoricalScale():
    """Check all five historical winners and the modern-to-legacy confidence parity."""

    from fuzzyroutines import CreateUniversalFuzzyScale, UniversalFuzzyScalePolicy
    from fuzzyroutines.FuzzyRoutines import UniversalFuzzyScale

    modern = CreateUniversalFuzzyScale()
    legacy = UniversalFuzzyScale()
    policy = UniversalFuzzyScalePolicy()
    winners = []

    references = ((0, "Min", 1), (0.2, "Low", 0.5), (0.5, "Med", 1), (0.7, "High", 1), (1, "Max", 1))

    for coordinate, term, confidence in references:
        result = modern.Fuzzify(coordinate, policy)
        winner = legacy.Fuzzy(coordinate)
        grade = winner["fSet"].mFunction.mju(coordinate)

        assert [item.name for item in result.selectedTerms] == [term], f"Modern historical winner changed at {coordinate}"
        assert winner["name"] == term, f"Legacy historical winner changed at {coordinate}"
        assert result.confidence == grade, f"Modern and legacy confidence differ at {coordinate}"
        assert math.isclose(result.confidence, confidence, rel_tol=0, abs_tol=1e-12), (
            f"Historical confidence changed at {coordinate}"
        )
        winners.append(term)

    return winners


def ProbeInference():
    """Evaluate the analytical two-rule examples from ADR-0017."""

    from fuzzyroutines import (
        ContinuousUniverse,
        IntegrationDomain,
        LinguisticTerm,
        NegationPolicy,
        ScalarFuzzySet,
        SNormPolicy,
        TNormPolicy,
    )
    from fuzzyroutines.inference import (
        ConstantConsequent,
        FuzzyVariable,
        InferencePolicy,
        MamdaniModel,
        MamdaniRule,
        SugenoModel,
        SugenoRule,
        TermCondition,
    )

    def Low(coordinate):
        """Return the decreasing unit ramp."""

        return 1 - coordinate

    unit = ContinuousUniverse(0, 1, True, True)
    terms = (LinguisticTerm("low", ScalarFuzzySet(unit, Low)), LinguisticTerm("high", ScalarFuzzySet(unit, float)))
    inputs = (FuzzyVariable("risk", terms),)
    low, high = TermCondition("risk", "low"), TermCondition("risk", "high")
    conjunction, disjunction = TNormPolicy("logic"), SNormPolicy("logic")
    policy = InferencePolicy(conjunction, disjunction, NegationPolicy("standard"))
    coordinates = {"risk": 0.25}
    mamdani = MamdaniModel(inputs, FuzzyVariable("response", terms), (
        MamdaniRule("low", low, "low"), MamdaniRule("high", high, "high"),
    ), policy, conjunction, disjunction).Evaluate(coordinates, IntegrationDomain(0, 1))
    sugeno = SugenoModel(inputs, (
        SugenoRule("low", low, ConstantConsequent(0.2)), SugenoRule("high", high, ConstantConsequent(0.8)),
    ), policy, unit).Evaluate(coordinates)

    assert math.isclose(mamdani.value, 37 / 96, rel_tol=0, abs_tol=1e-12), (
        "Mamdani centroid differs from the analytical reference"
    )
    assert math.isclose(sugeno.value, 7 / 20, rel_tol=0, abs_tol=1e-12), (
        "Sugeno average differs from the analytical reference"
    )

    return {"mamdani": mamdani.value, "sugeno": sugeno.value}


def ProbeNumpy(expected):
    """Check optional imports, explicit missing-extra guidance and array execution."""

    from fuzzyroutines import CreateUniversalFuzzyScale, Gaussian
    from fuzzyroutines.batches import EvaluateMembershipBatch, FuzzifyBatch

    assert "numpy" not in sys.modules, "Importing the core or batch API eagerly imported NumPy"
    present = importlib.util.find_spec("numpy") is not None
    assert present == bool(expected), "NumPy availability disagrees with the requested installation"

    if not expected:
        operations = (
            (EvaluateMembershipBatch, Gaussian(0, 1), [0, 1]),
            (FuzzifyBatch, CreateUniversalFuzzyScale(), [0.2]),
        )

        for operation, membership, coordinates in operations:
            try:
                operation(membership, coordinates)

            except ImportError as error:
                assert "fuzzyroutines[numpy]" in str(error), "Missing NumPy error lacks extra installation guidance"

            else:
                raise AssertionError("Batch execution succeeded without NumPy")

        return None

    import numpy

    assert numpy.__version__ == expected, "The installed NumPy version differs from the requested baseline"
    grades = EvaluateMembershipBatch(Gaussian(0, 1), [0, 1])
    numpy.testing.assert_allclose(grades, [1, math.exp(-0.5)], rtol=0, atol=1e-12)
    scale = FuzzifyBatch(CreateUniversalFuzzyScale(), [0.2])
    assert scale.selected.tolist() == [[False, True, False, False, False]], "NumPy batch disagrees with the historical Low winner"

    return numpy.__version__


def Probe(expected, extra):
    """Prove consumer paths and installed origin before testing public behavior."""

    import fuzzyroutines

    workdir = Path.cwd()
    prefix = Path(sys.prefix).resolve()
    origin = Path(fuzzyroutines.__file__).resolve()
    purelib = Path(sysconfig.get_path("purelib")).resolve()
    assert " " in str(workdir) and not str(workdir).isascii(), "Consumer path must exercise spaces and Unicode"
    assert prefix == (workdir / "venv").resolve(), "Consumer is not using the fresh virtual environment"
    assert origin.is_relative_to(purelib) and purelib.is_relative_to(prefix), (
        "Core import escaped the installed site-packages"
    )
    assert version("fuzzyroutines") == expected, "Installed metadata differs from the expected build version"

    return {
        "working_directory": str(workdir),
        "package_origin": str(origin),
        "package_version": expected,
        "historical_winners": ProbeHistoricalScale(),
        "inference": ProbeInference(),
        "numpy": ProbeNumpy(extra),
    }


def InstallAndProbe(directory, artifact, release, extra=""):
    """Install a local distribution and execute the copied probe in isolated mode."""

    directory.mkdir()
    distribution = directory / artifact.name
    shutil.copyfile(artifact, distribution)
    probe = directory / "probe.py"
    shutil.copyfile(__file__, probe)
    environment = directory / "venv"
    venv.EnvBuilder(with_pip=True).create(environment)
    interpreter = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    requirements = [str(distribution)]

    if extra:
        constraints = directory / "constraints.txt"
        constraints.write_text(f"numpy=={extra}\n", encoding="utf-8")
        requirements = ["--constraint", str(constraints), "--only-binary=:all:", f"fuzzyroutines[numpy] @ {distribution.as_uri()}"]

    pip = [str(interpreter), "-I", "-m", "pip", "--disable-pip-version-check"]
    subprocess.run([*pip, "install", "--no-cache-dir", *requirements], cwd=directory, check=True)
    subprocess.run([*pip, "check"], cwd=directory, check=True)
    report = subprocess.check_output(
        [str(interpreter), "-I", str(probe), "--probe", release, extra],
        cwd=directory, encoding="utf-8",
    )

    evidence = json.loads(report)

    if not extra:
        offlineProbe = Path(__file__).resolve().with_name("verify_offline_discovery.py")
        observed = subprocess.check_output(
            [str(interpreter), "-I", str(offlineProbe)], cwd=directory, encoding="utf-8",
        )
        evidence["offline_discovery"] = json.loads(observed)

    return evidence


def CheckWorkflowReplay(interpreter, directory, checkout, release):
    """Run the shipped examples twice with only the installed package and copied inputs."""

    work = directory / "workflow consumer"
    work.mkdir()

    for relative in (
        "examples/advanced_workflows.py", "examples/scale_design.py", "examples/workflows.py",
        "examples/neural/run.py", "research/factor_bounds.py", "examples/workflows.json",
    ):
        target = work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checkout / relative, target)

    def Run(*options):
        """Expose the copied examples under isolation without the library checkout."""

        launcher = (
            "import runpy, sys; from pathlib import Path; "
            "sys.path.append(str(Path.cwd())); "
            "runpy.run_module('examples.advanced_workflows', run_name='__main__')"
        )
        result = subprocess.run(
            [str(interpreter), "-I", "-c", launcher, *options], cwd=work, capture_output=True,
            check=True, timeout=60,
        )

        return json.loads(result.stdout)

    report = Run("--numpy", "--export", "saved request")
    recovered = Run("--replay", "saved request")["replay"]

    return ValidateReplay(report, recovered, release)


def ValidateReplay(report, recovered, release):
    """Compare installed ordered labels, no-match, target and bounded command to fixed controls."""

    batch = report["batchLabels"]
    scales = batch["scales"]
    rows = scales["historical"]["rows"]
    if batch["numpyVerified"] is not True:
        raise ValueError("Missing batch comparison")

    if [(row["id"], row["selected"]) for row in rows[:3]] != [
        ("first", ["High"]), ("second", ["Med"]), ("perturbed", ["High"]),
    ]:
        raise ValueError("Historical labels or row order changed")

    if scales["linear"]["rows"][3]["tied"] != ["Low", "Med"]:
        raise ValueError("Expected the exact tie")

    gap = scales["points"]["rows"][4]

    if gap["selected"] != [] or gap["isMatch"] is not False:
        raise ValueError("Uncovered input must abstain")

    target = report["fixedEncoding"]

    if (target["targetScore"], target["targetTerm"]) != (7 / 16, "Med"):
        raise ValueError("Fixed target changed")

    if recovered != report["replay"]:
        raise ValueError("The fresh process did not reproduce the saved input and trace")

    if recovered["identity"]["packageVersion"] != release or recovered["runtimeVersion"] != release:
        raise ValueError("Wrong installation")

    decision = recovered["decision"]

    if (decision["raw"], decision["command"], decision["constraint"]) != (5 / 8, 1 / 2, "capacity"):
        raise ValueError("Incorrect application of the independent limit")

    if [rule["contribution"] for rule in decision["rules"]] != [0, 1 / 64, 27 / 64, 12 / 64]:
        raise ValueError("Incorrect rule contributions")

    return {
        "projectSha256": recovered["identity"]["projectSha256"], "numpyVerified": True,
        "raw": decision["raw"], "command": decision["command"], "targetTerm": target["targetTerm"],
    }


def CheckProjectCommands(directory, wheel, checkout):
    """Reuse the verified NumPy environment only after all isolation probes passed."""

    interpreter = directory / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    requirements = f"fuzzyroutines[config,plot,yaml] @ {wheel.as_uri()}"
    pip = [str(interpreter), "-I", "-m", "pip", "--disable-pip-version-check"]
    subprocess.run(
        [*pip, "install", "--only-binary=:all:", "-c", str(checkout / "docs/requirements-plots.txt"), requirements],
        cwd=directory, check=True,
    )
    subprocess.run([*pip, "check"], cwd=directory, check=True)
    subprocess.run(
        [str(interpreter), "-I", str(checkout / "tools/verify_installed_cli.py"),
         "--expect-config", "--expect-yaml", "--expect-plot"],
        cwd=directory, check=True,
    )

    return interpreter


def Main():
    """Run the three consumer cases and write evidence only after all pass."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--numpy-version", default="2.3.5")
    parser.add_argument("--probe", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.probe:
        print(json.dumps(Probe(*args.probe)))

        return

    if args.artifacts is None or args.output is None or not args.numpy_version:
        parser.error("--artifacts, --output and a nonempty NumPy version are required")

    checkout = Path(__file__).resolve().parents[1]
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, encoding="ascii").strip()
    artifacts = VerifiedArtifacts(args.artifacts.resolve(), revision)
    project = tomllib.loads((checkout / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    expected = DistributionVersion(args.artifacts, revision, project["version"], artifacts)
    cases = {}

    with TemporaryDirectory(prefix="fuzzy install \N{GREEK CAPITAL LETTER OMEGA} ") as directory:
        consumer = Path(directory).resolve()

        if consumer.is_relative_to(checkout):
            raise ValueError("The temporary consumer directory must be outside the source checkout")

        scenarios = (("wheel", "wheel", ""), ("sdist", "sdist", ""), ("wheel-numpy", "wheel", args.numpy_version))

        for case, kind, extra in scenarios:
            artifact, digest = artifacts[kind]
            print(f"Installed distribution smoke: {case}", flush=True)
            result = InstallAndProbe(consumer / case, artifact, expected, extra)
            cases[case] = {"artifact": artifact.name, "sha256": digest, **result}

        directory = consumer / "wheel-numpy"
        interpreter = CheckProjectCommands(directory, artifacts["wheel"][0], checkout)
        cases["wheel-numpy"]["workflow_replay"] = CheckWorkflowReplay(interpreter, directory, checkout, expected)
        cases["wheel-numpy"]["subsequent_project_checks"] = ["json", "yaml", "png", "jpeg", "svg"]

    report = json.dumps({
        "source_revision": revision, "platform": platform.platform(), "python": sys.version,
        "cases": cases,
    }, indent=2, sort_keys=True)
    args.output.write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    Main()
