# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise installed discovery and scalar examples with external access blocked."""

import contextlib
import io
import json
import pydoc
import re
import sys
import sysconfig
from importlib.metadata import distribution
from importlib.resources import files
from math import isclose
from pathlib import Path

CHECKOUT = Path(__file__).resolve().parents[1]
OPTIONAL_BACKENDS = {"jsonschema", "matplotlib", "numpy", "referencing", "yaml"}


def Require(condition, message):
    """Report a failed consumer invariant regardless of Python optimization."""

    if not condition:
        raise RuntimeError(message)


def DenyExternalAccess(event, arguments):
    """Prevent network access, subprocesses, checkout reads and optional imports."""

    if event.startswith("socket.") or event in {"subprocess.Popen", "os.exec", "os.system", "os.posix_spawn"}:
        raise PermissionError(f"offline discovery rejected {event}")

    if event == "import" and arguments[0].partition(".")[0] in OPTIONAL_BACKENDS:
        raise ImportError(f"offline discovery attempted optional import {arguments[0]}")

    if event == "open" and isinstance(arguments[0], (bytes, str)):
        name = arguments[0].decode() if isinstance(arguments[0], bytes) else arguments[0]

        if Path(name).resolve().is_relative_to(CHECKOUT):
            raise PermissionError("offline discovery attempted to read the checkout")


def RunGuideExample(guide, filename):
    """Execute the actual quick-start block and retain its observed results."""

    recipe, = re.findall(r"```python\n(.*?)```", guide, re.DOTALL)
    namespace = {}
    stdout = io.StringIO()

    with contextlib.redirect_stdout(stdout):
        exec(compile(recipe.replace("temperature.py.txt", filename), "<installed quick start>", "exec"), namespace)

    record = namespace["entry"]
    Require(record["import"] == "from fuzzyroutines.linguistic import LinguisticScale", "classification import")
    Require(record["member"] == "Fuzzify" and record["extras"] == [], "scalar classification contract")

    return namespace["results"], stdout.getvalue()


def Main():
    """Find both guides via installed metadata and verify the examples from a fresh directory."""

    Require(sys.flags.isolated and sys.prefix != sys.base_prefix, "use python -I in a separate environment")
    Require(not Path.cwd().is_relative_to(CHECKOUT), "start outside the checkout")
    sys.addaudithook(DenyExternalAccess)

    import fuzzyroutines

    dist = distribution("fuzzyroutines")
    origin = Path(fuzzyroutines.__file__).resolve()
    Require(origin.parent.parent == Path(sysconfig.get_path("purelib")).resolve(), "installed origin")
    Require(origin == dist.locate_file("fuzzyroutines/__init__.py").resolve(), "distribution origin")
    Require(all("; extra ==" in item for item in dist.requires or ()), "unexpected base dependency")
    helpText = pydoc.render_doc(fuzzyroutines, renderer=pydoc.plaintext)
    Require("importlib.resources" in helpText and "quick-start.en.md" in helpText, "package help pointer")
    description = dist.metadata.get_payload()
    Require("fuzzyroutines/offline/quick-start.en.md" in description, "metadata description pointer")
    resources = files(fuzzyroutines).joinpath("offline")
    results = {}

    for locale in ("en", "ru"):
        name = f"quick-start.{locale}.md"
        metadataPath = next(path for path in dist.files if path.as_posix() == f"fuzzyroutines/offline/{name}")
        guide = dist.locate_file(metadataPath).read_text(encoding="utf-8")
        Require(guide == resources.joinpath(name).read_text(encoding="utf-8"), "metadata/resource parity")
        Require(f"`{dist.version}`" in guide, "quick start version")
        temperature, temperatureOutput = RunGuideExample(guide, "temperature.py.txt")
        risk, riskOutput = RunGuideExample(guide, "abstention.py.txt")
        grades = temperature["grades"]
        result = temperature["result"]
        Require(isclose(grades["Comfort"], 2 / 3, rel_tol=0.0, abs_tol=1e-14), "temperature comfort grade")
        Require(grades["Warm"] == 0.125 and result.isMatch, "temperature warm grade and match")
        Require([term.name for term in result.selectedTerms] == ["Comfort"], "temperature selection")
        cautious = risk["cautious"]
        Require(isclose(cautious.confidence, 0.4, rel_tol=0.0, abs_tol=1e-14), "severity maximum grade")
        Require(risk["grades"]["High"] == 0.28125 and risk["grades"]["Low"] == 0, "severity grades")
        Require(not cautious.isMatch and not cautious.isTie and not cautious.selectedTerms, "severity abstention")
        Require(cautious.memberships == risk["result"].memberships, "abstention preserves grades")
        results[locale] = {"temperature": temperatureOutput.splitlines(), "abstention": riskOutput.splitlines()}

    print(json.dumps({"version": dist.version, "origin": str(origin), "results": results}))


if __name__ == "__main__":
    Main()
