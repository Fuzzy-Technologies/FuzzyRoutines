# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Collect isolated installed-consumer observations with no expected answers."""

import ast
import importlib
import importlib.metadata
import importlib.util
import json
import platform
import sys
import sysconfig
from functools import partial
from importlib.resources import files
from pathlib import Path

WEAK_COORDINATE = 0.17136488563972438
WEIGHTS = (0.40, 0.25, 0.20, 0.15)
SCORES = ((0.8, 0.6, 0.5, 0.2), (0.2, 0.8, 0.6, 0.4))
INDEXED_SYMBOLS = (
    "fuzzyroutines.linguistic.LinguisticScale.Fuzzify",
    "fuzzyroutines.linguistic.FuzzificationPolicy",
    "fuzzyroutines.operators.TNormPolicy",
    "fuzzyroutines.operators.SNormPolicy",
    "fuzzyroutines.presets.CreateUniversalFuzzyScale",
)


def DenyExternalAccess(checkout, event, arguments):
    """Block network/process operations and reads from the checkout."""

    if event.startswith("socket.") or event in {"subprocess.Popen", "os.exec", "os.system", "os.posix_spawn"}:
        raise PermissionError(f"isolated consumer rejected {event}")

    if event == "open" and isinstance(arguments[0], (str, bytes)):
        filename = arguments[0].decode() if isinstance(arguments[0], bytes) else arguments[0]

        if Path(filename).resolve().is_relative_to(checkout):
            raise PermissionError("isolated consumer rejected an open in the checkout")


def ObserveDiscovery(distribution, rootHelp):
    """Inspect installed metadata and resource names without opening sources."""

    keywords = ("guide", "quick-start", "llms", "cheatsheet", "api-index", "discovery")
    description = distribution.metadata.get_payload() or ""
    files = distribution.files or ()
    guides = sorted(
        str(path) for path in files
        if path.parts[0] == "fuzzyroutines" and path.suffix != ".py"
        and any(keyword in path.name.casefold() for keyword in keywords)
    )

    return {
        "agentProjectUrl": any(
            "agent" in value.partition(",")[0].casefold()
            for value in distribution.metadata.get_all("Project-URL", ())
        ),
        "onlineAgentGuideInDescription": "agent-quickstart" in description,
        "bundledDiscoveryResources": guides,
        "rootDiscoveryPointer": any(keyword in rootHelp.casefold() for keyword in keywords),
    }


def ObserveIndexedImports(version):
    """Resolve actual installed API byte-offset records and inspect their public imports."""

    offline = files("fuzzyroutines").joinpath("offline")
    index = json.loads(offline.joinpath("api-index.json").read_bytes())

    if index["packageVersion"] != version or index["entriesFile"] != "api-entries.jsonl":
        raise ValueError("installed index must identify its version and bundled entry file")

    observations = {}
    imports = {}

    with offline.joinpath(index["entriesFile"]).open("rb") as stream:
        for symbol in INDEXED_SYMBOLS:
            offset, length = index["symbols"][symbol]
            stream.seek(offset)
            entry = json.loads(stream.read(length))
            statement, = ast.parse(entry["import"]).body

            if (
                not isinstance(statement, ast.ImportFrom) or statement.level
                or not statement.module or not statement.module.startswith("fuzzyroutines.")
                or len(statement.names) != 1
            ):
                raise ValueError(f"invalid indexed import for {symbol}")

            importedName = statement.names[0].name
            value = getattr(importlib.import_module(statement.module), importedName)
            target = getattr(value, entry["member"]) if entry["member"] is not None else value

            if not callable(target):
                raise TypeError(f"indexed operation is not callable: {symbol}")

            imports[importedName] = value
            observations[symbol] = {"import": entry["import"], "member": entry["member"], "extras": entry["extras"]}

    return observations, imports


def ObserveClassification(result):
    """Retain policy, selected and tied terms and every ordered membership."""

    ranked = sorted(result.memberships, key=lambda item: item.grade, reverse=True)

    return {
        "isMatch": result.isMatch,
        "isTie": result.isTie,
        "confidence": result.confidence,
        "memberships": [[item.term.name, item.grade] for item in result.memberships],
        "selectedTerms": [term.name for term in result.selectedTerms],
        "tiedTerms": [term.name for term in result.tiedTerms],
        "runnerUp": ranked[1].term.name if len(ranked) > 1 else None,
        "margin": ranked[0].grade - ranked[1].grade if len(ranked) > 1 else None,
        "policy": {
            "tiePolicy": result.policy.tiePolicy,
            "tieTolerance": result.policy.tieTolerance,
            "minimumConfidence": result.policy.minimumConfidence,
        },
    }


def ObserveInvalidInputs(scale):
    """Record the public exception type for deliberately invalid coordinates."""

    results = {}

    for label, value in (("bool", True), ("nan", float("nan")), ("outside", -0.01)):
        try:
            scale.Fuzzify(value)

        except (TypeError, ValueError) as error:
            results[label] = type(error).__name__

        else:
            results[label] = None

    return results


def ObserveScores(scale, policy, tNorm, sLogic, sAlgebraic):
    """Compose the explicit synthetic scoring rule using public operators."""

    def Evaluate(values):
        """Record the weighted, interaction and final score for one vector."""

        a, b, c, _ = values
        contributions = [weight * grade for weight, grade in zip(WEIGHTS, values, strict=True)]
        weighted = sum(contributions)
        interaction = tNorm.Evaluate(a, sAlgebraic.Evaluate(b, c))
        score = sLogic.Evaluate(weighted, interaction)

        return {
            "weighted": weighted,
            "interaction": interaction,
            "score": score,
            "contributions": contributions,
            "classification": ObserveClassification(scale.Fuzzify(score, policy)),
        }

    return {
        "complete": [Evaluate(values) for values in SCORES],
        "missing": [Evaluate((0.8, index / 100, 0.5, 0.2)) for index in range(101)],
        "completeness": sum(WEIGHTS[:1] + WEIGHTS[2:]),
    }


def Main():
    """Discover installed metadata and exercise public scalar operations."""

    checkout = Path(sys.argv[1]).resolve()
    consumerDirectory = Path.cwd()

    if (
        not sys.flags.isolated or sys.prefix == sys.base_prefix
        or Path.cwd().is_relative_to(checkout)
        or any(not path or Path(path).resolve().is_relative_to(checkout) for path in sys.path)
    ):
        raise RuntimeError("consumer requires an isolated environment outside the checkout")

    sys.addaudithook(partial(DenyExternalAccess, checkout))
    import fuzzyroutines
    from fuzzyroutines import (
        ContinuousUniverse,
        CreateUniversalFuzzyScale,
        FuzzificationPolicy,
        LinguisticScale,
        LinguisticTerm,
        ScalarFuzzySet,
        SNormPolicy,
        TNormPolicy,
        UniversalFuzzyScalePolicy,
    )

    distribution = importlib.metadata.distribution("fuzzyroutines")
    origin = Path(fuzzyroutines.__file__).resolve()
    purelib = Path(sysconfig.get_path("purelib")).resolve()

    if not origin.is_relative_to(purelib) or origin != distribution.locate_file("fuzzyroutines/__init__.py").resolve():
        raise RuntimeError(f"unexpected installed origin: {origin}")

    profile = sys.argv[2] if len(sys.argv) > 2 else "baseline"

    if profile == "candidate":
        indexed, imports = ObserveIndexedImports(distribution.version)
        scale = imports["CreateUniversalFuzzyScale"]()
        fuzzification = imports["FuzzificationPolicy"]
        conjunction = imports["TNormPolicy"]("logic")
        disjunction = imports["SNormPolicy"]

    else:
        indexed = None
        scale = CreateUniversalFuzzyScale()
        fuzzification = FuzzificationPolicy
        conjunction = TNormPolicy("logic")
        disjunction = SNormPolicy

    policy = UniversalFuzzyScalePolicy()
    weak = scale.Fuzzify(WEAK_COORDINATE, policy)
    universe = ContinuousUniverse(0, 1, True, True)
    first = LinguisticTerm("first", ScalarFuzzySet(universe, lambda x: x))
    second = LinguisticTerm("second", ScalarFuzzySet(universe, lambda x: 1 - x))
    tie = LinguisticScale((first, second)).Fuzzify(0.5, fuzzification(tiePolicy="all"))
    single = LinguisticScale((first,)).Fuzzify(0.0)
    report = {
        "python": platform.python_version(),
        "interpreter": platform.python_implementation(),
        "os": platform.platform(),
        "consumerDirectory": str(consumerDirectory),
        "origin": str(origin),
        "packageVersion": distribution.version,
        "distributions": sorted(
            [item.metadata["Name"].casefold(), item.version]
            for item in importlib.metadata.distributions(path=[str(purelib)])
        ),
        "extrasPresent": [
            name for name in ("numpy", "yaml", "jsonschema", "referencing", "matplotlib", "PIL", "sklearn", "torch")
            if importlib.util.find_spec(name)
        ],
        "discovery": ObserveDiscovery(distribution, fuzzyroutines.__doc__ or ""),
        "weak": ObserveClassification(weak),
        "strong": ObserveClassification(scale.Fuzzify(0.75, policy)),
        "abstention": [
            ObserveClassification(scale.Fuzzify(WEAK_COORDINATE, fuzzification(tiePolicy="last", minimumConfidence=value)))
            for value in (0.1, weak.confidence)
        ],
        "tie": ObserveClassification(tie),
        "singleTermZero": ObserveClassification(single),
        "invalidInputs": ObserveInvalidInputs(scale),
        "scores": ObserveScores(scale, policy, conjunction, disjunction("logic"), disjunction("algebraic")),
    }

    if indexed is not None:
        report["indexedImports"] = indexed

    print(json.dumps(report, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    Main()
