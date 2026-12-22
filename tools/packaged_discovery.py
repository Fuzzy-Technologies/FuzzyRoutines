# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Generate and carry the installed offline documentation through distribution builds."""

import json
from pathlib import Path
from textwrap import dedent

from setuptools.command.build_py import build_py as BuildPy

from tools.build_api_discovery import ENTRIES_FILENAME, INDEX_FILENAME, PYTHON_FENCE, BuildDiscovery
from tools.reproducible_artifacts import ReproducibleSdist

OFFLINE_PATH = Path("fuzzyroutines/offline")
EXAMPLES = {
    "temperature.py.txt": "quick-start.md",
    "abstention.py.txt": "guides/risk.md",
}
LOCALES = ("en", "ru")
RESOURCE_NAMES = (
    INDEX_FILENAME, ENTRIES_FILENAME, *EXAMPLES,
    *(f"api-cheatsheet.{locale}.md" for locale in LOCALES),
    *(f"quick-start.{locale}.md" for locale in LOCALES),
)


def VersionGuard(version):
    """Emit the same exact-version check in the quick start and runnable examples."""

    return dedent(f"""\
        from importlib.metadata import version

        installed = version("fuzzyroutines")
        expected = {version!r}
        if installed != expected:
            raise SystemExit(f"Offline example requires fuzzyroutines {{expected}}; installed {{installed}}")
        """)


def GuideRecipe(version):
    """Select the classification API from its versioned record and run a resource."""

    return (
        "import json\nfrom importlib.resources import as_file as AsFile, files\nfrom runpy import run_path as RunPath\n"
        + VersionGuard(version)
        + dedent("""\

            root = files("fuzzyroutines").joinpath("offline")
            try:
                index = json.loads(root.joinpath("api-index.json").read_bytes())
                if index["packageVersion"] != installed:
                    raise SystemExit(f"Offline index is for {index['packageVersion']}; installed {installed}")

                name = "fuzzyroutines.linguistic.LinguisticScale.Fuzzify"
                offset, length = index["symbols"][name]
                with root.joinpath(index["entriesFile"]).open("rb") as records:
                    records.seek(offset)
                    entry = json.loads(records.read(length))

                print(entry["import"])
                print(entry["signature"])
                with AsFile(root.joinpath("temperature.py.txt")) as script:
                    results = RunPath(str(script))
            except FileNotFoundError as error:
                raise SystemExit(f"Missing FuzzyRoutines offline resource: {error.filename or error}") from None
            """)
    ).rstrip()


def BuildPackagedDiscovery(projectRoot, version):
    """Generate an exact-version payload from the canonical guides and API contracts."""

    resources = BuildDiscovery(projectRoot, packageVersion=version)
    templates = projectRoot / "docs/api-evaluation"
    recipe = GuideRecipe(version)

    for locale in LOCALES:
        template = (templates / f"offline-quick-start.{locale}.md.in").read_text(encoding="utf-8")
        resources[f"quick-start.{locale}.md"] = (
            template.replace("@VERSION@", version).replace("@RECIPE@", recipe).encode("utf-8")
        )

    content = projectRoot / "docs/site/content"

    for filename, page in EXAMPLES.items():
        english = PYTHON_FENCE.findall((content / "en" / page).read_text(encoding="utf-8"))[:1]
        russian = PYTHON_FENCE.findall((content / "ru" / page).read_text(encoding="utf-8"))[:1]

        if not english or english != russian:
            raise ValueError(f"offline example must be self-contained and agree in EN/RU: {page}")

        resources[filename] = (
            f'"""Run the scalar example from {page}."""\n\n'
            + VersionGuard(version)
            + "\n"
            + english[0]
        ).encode("utf-8")

    return resources


def WritePackagedDiscovery(targetRoot, version, projectRoot=Path(".")):
    """Generate from checkout sources or carry the sdist's exact-version payload."""

    projectRoot = projectRoot.resolve()

    if (projectRoot / "docs/site/api-discovery.toml").is_file():
        resources = BuildPackagedDiscovery(projectRoot, version)

    else:
        source = projectRoot / OFFLINE_PATH
        resources = {name: (source / name).read_bytes() for name in RESOURCE_NAMES}
        index = json.loads(resources[INDEX_FILENAME])

        if index["packageVersion"] != version:
            raise ValueError(f"offline payload is for {index['packageVersion']}; build metadata is {version}")

    destination = targetRoot / OFFLINE_PATH
    destination.mkdir(parents=True, exist_ok=True)

    for name in RESOURCE_NAMES:
        (destination / name).write_bytes(resources[name])


class BuildPyWithDiscovery(BuildPy):
    """Write generated resources to the wheel staging tree."""

    def run(self):
        """Keep packaging data generation out of editable imports and source trees."""

        super().run()

        if not self.editable_mode and not self.dry_run:
            WritePackagedDiscovery(Path(self.build_lib), self.distribution.get_version())


class SdistWithDiscovery(ReproducibleSdist):
    """Carry generated files in the reproducible source tarball."""

    def make_release_tree(self, base_dir, files):
        """Write the payload into the sdist staging tree without the website."""

        super().make_release_tree(base_dir, files)

        if not self.dry_run:
            WritePackagedDiscovery(Path(base_dir), self.distribution.get_version())
