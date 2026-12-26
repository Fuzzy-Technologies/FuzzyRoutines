# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify indexed public imports and aliases from an isolated installation."""

import argparse
import importlib
import importlib.metadata
import inspect
import json
import sys
from pathlib import Path

OPTIONAL_BACKENDS = frozenset({"jsonschema", "matplotlib", "numpy", "referencing", "sklearn", "yaml"})


class BlockOptionalImports:
    """Detect accidentally eager imports even when a backend is unavailable."""

    def find_spec(self, fullname, path=None, target=None):
        """Fail the import probe if a backend is requested."""

        if fullname.partition(".")[0] in OPTIONAL_BACKENDS:
            raise RuntimeError(f"public import requested optional backend {fullname}")



def Resolve(importStatement, member=None):
    """Resolve a public import and its optional member in the installation."""

    module, symbol = importStatement.removeprefix("from ").split(" import ")
    source = importlib.import_module(module)

    if not Path(source.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError(f"public module resolved outside the installation: {module}")

    value = getattr(source, symbol)

    return inspect.getattr_static(value, member) if member else value


def Main(arguments=None):
    """Print independently verified installed discovery counts."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--with-sklearn", dest="withSklearn", action="store_true")
    options = parser.parse_args(arguments)
    index = json.loads((options.directory / "api-index.json").read_bytes())
    version = importlib.metadata.version(index["package"])

    if index["packageVersion"] != version:
        raise RuntimeError(f"discovery version {index['packageVersion']} differs from installed {version}")

    aliases = 0
    estimators = []
    sys.meta_path.insert(0, BlockOptionalImports())

    try:
        with (options.directory / index["entriesFile"]).open("rb") as stream:
            entries = {}

            for name, (offset, length) in index["symbols"].items():
                stream.seek(offset)
                entries[name] = json.loads(stream.read(length))

            for name, entry in entries.items():
                canonical = entries[entry["canonical"]]
                if name.startswith("fuzzyroutines.sklearn_integration."):
                    if entry.get("importExtras") != ["sklearn"] or entry["extras"] != ["sklearn"]:
                        raise RuntimeError(f"incorrect estimator import requirements: {name}")
                    estimators.append((entry, canonical))
                    continue

                if entry.get("importExtras"):
                    raise RuntimeError(f"unexpected optional import: {name}")
                imported = Resolve(entry["import"], entry["member"])
                target = Resolve(canonical["import"], canonical["member"])

                if imported is not target:
                    raise RuntimeError(f"public import or alias mismatch: {name}")

                aliases += entry["canonical"] != name

    finally:
        sys.meta_path.pop(0)

    if not estimators:
        raise RuntimeError("no indexed estimator imports")

    if options.withSklearn:
        for entry, canonical in estimators:
            if Resolve(entry["import"], entry["member"]) is not Resolve(canonical["import"], canonical["member"]):
                raise RuntimeError(f"estimator alias mismatch: {entry['canonical']}")
            aliases += entry is not canonical

    deferred = 0 if options.withSklearn else len(estimators)
    print(json.dumps({
        "packageVersion": version, "symbols": len(index["symbols"]) - deferred,
        "aliases": aliases, "deferredEstimatorImports": deferred,
    }))


if __name__ == "__main__":
    Main()
