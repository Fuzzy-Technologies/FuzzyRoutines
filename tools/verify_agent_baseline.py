# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check deterministic baseline or candidate acceptance in a clean installation."""

import argparse
import hashlib
import io
import json
import math
import re
import runpy
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = 1e-14
WEAK_GRADES = (0.0018154086996311112, 0.0010349515608476636, 0.0, 0.0, 0.0)
BASELINE_DISCOVERY = {
    "agentProjectUrl": False,
    "onlineAgentGuideInDescription": True,
    "bundledDiscoveryResources": [],
    "rootDiscoveryPointer": False,
}
_CANDIDATE_IMPORTS = {
    "fuzzyroutines.linguistic.LinguisticScale.Fuzzify": ("from fuzzyroutines.linguistic import LinguisticScale", "Fuzzify"),
    "fuzzyroutines.linguistic.FuzzificationPolicy": ("from fuzzyroutines.linguistic import FuzzificationPolicy", None),
    "fuzzyroutines.operators.TNormPolicy": ("from fuzzyroutines.operators import TNormPolicy", None),
    "fuzzyroutines.operators.SNormPolicy": ("from fuzzyroutines.operators import SNormPolicy", None),
    "fuzzyroutines.presets.CreateUniversalFuzzyScale": ("from fuzzyroutines.presets import CreateUniversalFuzzyScale", None),
}


def Require(condition, label):
    """Keep acceptance failures active under Python optimization."""

    if not condition:
        raise ValueError(f"deterministic agent acceptance failed: {label}")


def Near(actual, expected, label):
    """Compare observed values using the declared absolute tolerance."""

    Require(
        isinstance(actual, (int, float)) and not isinstance(actual, bool)
        and math.isclose(actual, expected, rel_tol=0.0, abs_tol=TOLERANCE),
        f"{label} expected {expected}, observed {actual}",
    )


def VerifyClassification(report):
    """Check weak coverage, explicit abstention, ties and invalid inputs."""

    weak = report["weak"]
    names, grades = zip(*weak["memberships"], strict=True)
    Require(names == ("Min", "Low", "Med", "High", "Max"), "historical term order")

    for name, actual, expected in zip(names, grades, WEAK_GRADES, strict=True):
        Near(actual, expected, f"{name} grade")

    Near(weak["confidence"], WEAK_GRADES[0], "weak confidence")
    Near(weak["margin"], 0.0007804571387834477, "top-two margin")
    Require(weak["runnerUp"] == "Low", "weak runner-up")
    Require(weak["selectedTerms"] == weak["tiedTerms"] == ["Min"], "weak winner")
    Require(weak["isMatch"] is True and weak["isTie"] is False, "weak flags")
    Require(
        weak["policy"] == {"tiePolicy": "last", "tieTolerance": 0, "minimumConfidence": 0},
        "historical exact-last policy",
    )

    for result, threshold in zip(report["abstention"], (0.1, WEAK_GRADES[0]), strict=True):
        Near(result["policy"]["minimumConfidence"], threshold, "abstention threshold")
        Require(result["isMatch"] is False and result["isTie"] is False, "policy abstention flags")
        Require(result["memberships"] == weak["memberships"], "abstention preserves memberships")
        Require(result["selectedTerms"] == result["tiedTerms"] == [], "abstention clears terms")

    tie = report["tie"]
    Require(tie["isMatch"] is True and tie["isTie"] is True, "true tie flags")
    Require(tie["selectedTerms"] == tie["tiedTerms"] == ["first", "second"], "true tie selection")
    Near(tie["margin"], 0.0, "true tie margin")
    single = report["singleTermZero"]
    Require(single["isMatch"] is False and single["selectedTerms"] == [], "zero-coverage abstention")
    Require(single["runnerUp"] is None and single["margin"] is None, "single-term runner-up")
    Require(report["strong"]["selectedTerms"] == ["High"] and not report["strong"]["isTie"], "strong classification")
    Near(report["strong"]["confidence"], 1.0, "strong coverage")
    Require(
        report["invalidInputs"] == {
            "bool": "InvalidParameterTypeError", "nan": "InvalidParameterError", "outside": "InvalidDomainError",
        },
        "invalid input diagnostics",
    )


def VerifyScores(scores):
    """Check both branches and the missing-input model against arithmetic."""

    expected = (
        ((0.32, 0.15, 0.10, 0.03), (0.60, 0.80, 0.80), "High"),
        ((0.08, 0.20, 0.12, 0.06), (0.46, 0.20, 0.46), "Med"),
    )

    for row, (contributions, values, term) in zip(scores["complete"], expected, strict=True):
        for observed, wanted in zip(row["contributions"], contributions, strict=True):
            Near(observed, wanted, f"{term} weighted contribution")

        for key, wanted in zip(("weighted", "interaction", "score"), values, strict=True):
            Near(row[key], wanted, f"{term} {key}")

        Require(row["classification"]["selectedTerms"] == [term], f"{term} classification")

    Near(scores["completeness"], 0.75, "observed weight")
    missing = scores["missing"]
    Require(len(missing) == 101, "missing-input sample count")
    previous = 0.50

    for index, row in enumerate(missing):
        grade = index / 100
        weighted = 0.45 + 0.25 * grade
        interaction = min(0.8, 0.5 + 0.5 * grade)
        Near(row["weighted"], weighted, f"missing-input weighted at {grade}")
        Near(row["interaction"], interaction, f"missing-input interaction at {grade}")
        Near(row["score"], max(weighted, interaction), f"missing-input score at {grade}")
        Require(0.50 - TOLERANCE <= row["score"] <= 0.80 + TOLERANCE, f"score bounds at {grade}")
        Require(row["score"] + TOLERANCE >= previous, f"score monotonicity at {grade}")
        previous = row["score"]


def VerifyDiscovery(report):
    """Check the version-specific discovery and dependency observations."""

    Require(report["packageVersion"] == "2.1.0", "baseline version")
    Require(report["discovery"] == BASELINE_DISCOVERY, "installed discovery profile")
    _VerifyDependencies(report)


def _VerifyDependencies(report):
    """Require the clean default environment used for comparisons."""

    Require(report["extrasPresent"] == [], "dependency-free scalar environment")
    Require(
        all(name in {"fuzzyroutines", "pip", "setuptools"} for name, _ in report["distributions"]),
        "clean consumer distribution set",
    )


def VerifyBaseline(report):
    """Require known discovery behavior and known numerical controls."""

    VerifyDiscovery(report)
    VerifyClassification(report)
    VerifyScores(report["scores"])


def VerifyCandidateDiscovery(report):
    """Require version-appropriate installed resources and modern scalar imports."""

    discovery = report["discovery"]
    Require(discovery["agentProjectUrl"] and discovery["rootDiscoveryPointer"], "candidate discovery pointers")
    resources = {
        "fuzzyroutines/offline/api-cheatsheet.en.md", "fuzzyroutines/offline/api-cheatsheet.ru.md",
        "fuzzyroutines/offline/api-index.json", "fuzzyroutines/offline/quick-start.en.md",
        "fuzzyroutines/offline/quick-start.ru.md",
    }
    Require(resources <= set(discovery["bundledDiscoveryResources"]), "bundled candidate discovery resources")
    expected = {symbol: {"import": path, "member": member, "extras": []}
                for symbol, (path, member) in _CANDIDATE_IMPORTS.items()}
    Require(report["indexedImports"] == expected, "modern indexed imports")
    _VerifyDependencies(report)


def VerifyCandidate(report):
    """Apply the independent baseline numeric controls to the installed candidate."""

    VerifyCandidateDiscovery(report)
    VerifyClassification(report)
    VerifyScores(report["scores"])


def VerifyArtifact(wheel, installedOrigin):
    """Compare files in the hash-identified wheel with the installation."""

    installedRoot = installedOrigin.parent.parent
    count = 0

    with zipfile.ZipFile(io.BytesIO(wheel)) as artifact:
        for entry in artifact.infolist():
            path = Path(entry.filename)

            if entry.is_dir() or path.name == "RECORD":
                continue

            Require(not path.is_absolute() and ".." not in path.parts, "valid wheel member path")
            installed = installedRoot / path
            Require(
                installed.is_file() and installed.read_bytes() == artifact.read(entry),
                f"installed wheel member {path}",
            )
            count += 1

    Require(count > 0, "nonempty installed wheel")

    return count


def Main(arguments=None):
    """Run isolated consumer observations and retain validated evidence."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True, help="source revision supplied by the wheel builder")
    parser.add_argument("--profile", choices=("baseline", "candidate"), default="baseline")
    parser.add_argument("--artifact-directory", dest="artifactDirectory", required=True, type=Path)
    options = parser.parse_args(arguments)
    wheel = options.wheel.resolve()
    wheelBytes = wheel.read_bytes()
    artifactDirectory = options.artifactDirectory.resolve()
    Require(not artifactDirectory.is_relative_to(PROJECT_ROOT), "artifact directory outside checkout")
    Require(re.fullmatch(r"[a-f0-9]{40}", options.revision), "source revision format")
    Require(hashlib.sha256(wheelBytes).hexdigest() == options.sha256, "wheel SHA-256")
    artifactDirectory.mkdir(parents=True, exist_ok=False)
    helpers = runpy.run_path(str(PROJECT_ROOT / "tools/verify_installed_executables.py"))
    runner, environment = helpers["RunCommand"], helpers["BuildEnvironment"]()
    consumerPath = PROJECT_ROOT / "tools/agent_baseline_consumer.py"
    consumer = consumerPath.read_text(encoding="utf-8")
    name = f"agent-{options.profile}-consumer"
    report = runner(
        name, [sys.executable, "-I", "-c", consumer, str(PROJECT_ROOT), options.profile],
        artifactDirectory,
        environment,
    )
    wheelFiles = VerifyArtifact(wheelBytes, Path(report["origin"]))

    if options.profile == "candidate":
        VerifyCandidate(report)
        discoveryPath = PROJECT_ROOT / "tools/verify_offline_discovery.py"
        discovery = runner("offline-discovery", [sys.executable, "-I", str(discoveryPath)], artifactDirectory, environment)
        Require(discovery["version"] == report["packageVersion"] and discovery["origin"] == report["origin"],
                "offline examples ran against the same candidate")

    else:
        VerifyBaseline(report)
        discoveryPath = None

    evidence = {
        "schemaVersion": 1,
        "profile": options.profile,
        "sourceRevision": options.revision,
        "wheel": {"filename": wheel.name, "sha256": options.sha256, "verifiedFiles": wheelFiles},
        "absoluteTolerance": TOLERANCE,
        "observation": report,
        "commands": {
            "evaluator": [sys.executable, *sys.orig_argv[1:]], "workingDirectory": str(artifactDirectory),
            "consumer": [sys.executable, "-I", "-c", "<agent_baseline_consumer.py>", str(PROJECT_ROOT), options.profile],
            "consumerSourceSha256": hashlib.sha256(consumer.encode("utf-8")).hexdigest(),
            "offlineDiscovery": None if discoveryPath is None else [sys.executable, "-I", str(discoveryPath)],
        },
    }
    evidencePath = artifactDirectory / f"{options.profile}.json"
    evidencePath.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "packageVersion": report["packageVersion"], "sha256": options.sha256,
        "origin": report["origin"], "discovery": report["discovery"], "evidence": str(evidencePath),
    }, sort_keys=True))


if __name__ == "__main__":
    Main()
