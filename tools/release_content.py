# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Bind install instructions to the distribution or the verified public release.

The working tree describes the stable installation. Only temporary Git exports
carry candidate descriptions and undated citations. Release checks read both
final archives independently of the packaging backend.
"""

import argparse
import json
import re
import tarfile
import tomllib
import zipfile
from datetime import date
from email.parser import Parser
from pathlib import Path

from tools.verify_pypi_release import CandidateFiles

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/Fuzzy-Technologies/FuzzyRoutines"
PROJECT = "https://pypi.org/project/fuzzyroutines"
AGENT_GUIDE = "https://fuzzy-technologies.com/FuzzyRoutines/api/latest/en/agent-quickstart/"
STABLE = r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
PIN = re.compile(r"(?i)\bfuzzyroutines(?:\[[\w,.-]+\])?[ \t]*==[ \t]*([\w.+-]+)")
PLACEHOLDER = re.compile(r"@[A-Z][A-Z_]*@|\{\{[^}\n]+\}\}|\$\{(?:PACKAGE_)?VERSION\}")
LIVE_GUIDES = (
    "quick-start", "agent-quickstart", "guides/centroid", "guides/inference",
    "guides/linguistic-encoding", "guides/neural-integration", "guides/numpy-batches",
    "guides/plot-export", "guides/scale-design", "guides/universal-fuzzy-scale", "guides/which-method",
)


def _Require(actual: object, expected: object, location: str, field: str) -> None:
    """Identify the exact failed field without dumping the entire description."""

    if actual != expected:
        raise ValueError(f"{location} {field}: expected {expected!r}, got {actual!r}")


def PublishedVersion(root: Path = PROJECT_ROOT) -> str:
    """Read the stable baseline from the checked-in, dated project citation."""

    citation = (root / "CITATION.cff").read_text(encoding="utf-8")
    versions = re.findall(rf'^version: "({STABLE})"$', citation, re.MULTILINE)

    if len(versions) != 1 or f"url: {PROJECT}/{versions[0]}/" not in citation.splitlines():
        raise ValueError("CITATION.cff [en] must identify one stable project version and its matching URL")

    return versions[0]


def _VersionedText(source: str, published: str, version: str, revision: str) -> str:
    """Retarget current onboarding tokens only, leaving independent historical versions intact."""

    development = ".dev" in version
    reference = revision if development else f"v{version}"
    token = re.compile(rf"(?<![\w.])v?{re.escape(published)}(?!\w|\.\d)")

    def Retarget(match: re.Match[str]) -> str:
        """Map source tags to an immutable ref and bare versions to package identity."""

        return reference if match.group().startswith("v") else version

    return token.sub(Retarget, source)


def _Citation(source: str, version: str, revision: str, released: date | None = None) -> str:
    """Omit the publication date until an actual published release is verified."""

    target = f"{REPOSITORY}/commit/{revision}" if ".dev" in version else f"{PROJECT}/{version}/"
    result = re.sub(r"^date-released: .*\n", "", source, flags=re.MULTILINE)
    stamp = "" if released is None else f'\ndate-released: "{released.isoformat()}"'
    result = re.sub(r"^version: .*$", f'version: "{version}"{stamp}', result, flags=re.MULTILINE)

    return re.sub(r"^url: .*$", f"url: {target}", result, flags=re.MULTILINE)


def _Support(root: Path, text: str, version: str) -> str:
    """Keep package claims and tested interpreter versions in agreement."""

    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    versions = [
        classifier.rsplit(" ", 1)[1] for classifier in project["classifiers"]
        if re.fullmatch(r"Programming Language :: Python :: \d+\.\d+", classifier)
    ]
    workflow = (root / ".github/workflows/release-pypi.yml").read_text(encoding="utf-8")
    matrices = re.findall(r"^        python-version: (\[.*\])$", workflow, re.MULTILINE)
    _Require(len(matrices), 2, "release-pypi.yml", "candidate and published verification matrices")

    for matrix in matrices:
        _Require(versions, json.loads(matrix), "release-pypi.yml", "supported Python versions")

    caption = f"FuzzyRoutines {version} supports CPython " + " and ".join(versions) + "."
    text, count = re.subn(r"FuzzyRoutines [\d.dev]+ supports CPython [\d. and]+\.(?= CPython)", caption, text)
    _Require(count, 1, "README.md [en]", "Python support statement count")
    badge = f"**CPython {versions[0]}–{versions[-1]} ·"
    text, count = re.subn(r"\*\*CPython [\d.]+–[\d.]+ ·", badge, text)
    _Require(count, 1, "README.md [en]", "Python support badge count")

    return text


def RenderDescription(root: Path, version: str, revision: str) -> str:
    """Use the verified README example and resolve its version, command and source links."""

    if not re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:dev)?(?:0|[1-9]\d*)", version) or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Expected a candidate version and a full source commit")

    published = PublishedVersion(root)
    source = (root / "README.md").read_text(encoding="utf-8")
    _Require(set(PIN.findall(source)), {published}, "README.md [en]", "published install pin")
    text = _Support(root, _VersionedText(source, published, version, revision), version)

    if ".dev" in version:
        text = text.replace(
            f"The PyPI instructions below reproduce the published\n{version} release.",
            f"This development build comes from commit `{revision}`.",
        ).replace(
            f"Install [FuzzyRoutines {version} from PyPI]({PROJECT}/{version}/)",
            "From the directory containing the downloaded development wheel, install it",
        ).replace(
            f"pip install fuzzyroutines=={version}", f"pip install ./fuzzyroutines-{version}-py3-none-any.whl",
        ).replace(
            f"install exactly {version} from PyPI", "install the downloaded wheel shown above",
        ).replace(
            f"`{revision}` tag", f"`{revision}` commit",
        ).replace(
            f"See the [{version} release]({REPOSITORY}/releases/tag/{revision})\nfor the verified distributions and checksums.",
            f"See the [source revision]({REPOSITORY}/commit/{revision}) for this build.",
        ).replace("match the source tag", "match the source commit")

    return text


def PrepareExport(root: Path, revision: str) -> None:
    """Prepare a fresh export after build numbering, before either backend reads metadata."""

    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    _Require(project.get("readme"), "README.md", "pyproject.toml [en]", "readme")
    description = RenderDescription(root, version, revision)
    citation = root / "CITATION.cff"
    content = _Citation(citation.read_text(encoding="utf-8"), version, revision)
    (root / "README.md").write_text(description, encoding="utf-8", newline="\n")
    citation.write_text(content, encoding="utf-8", newline="\n")


def _CheckMetadata(raw: bytes, location: str, version: str, revision: str, project: dict) -> str:
    """Check fields consumed by PyPI rather than inferring them from archive names."""

    metadata = Parser().parsestr(raw.decode("utf-8").replace("\r\n", "\n"))
    _Require(metadata.get_all("Version"), [version], location, "Version")
    _Require(metadata.get_all("Name"), ["fuzzyroutines"], location, "Name")
    _Require(metadata.get_all("Requires-Python"), [project["requires-python"]], location, "Requires-Python")
    namespace = "Programming Language :: Python :: "
    expected = sorted(field for field in project["classifiers"] if field.startswith(namespace))
    actual = sorted(field for field in metadata.get_all("Classifier", []) if field.startswith(namespace))
    _Require(actual, expected, location, "Python classifiers")
    guides = [url for url in metadata.get_all("Project-URL", []) if url.startswith("Agent Quick Start,")]
    _Require(guides, [f"Agent Quick Start, {AGENT_GUIDE}"], location, "Agent Quick Start")
    urls = sorted(f"{label}, {url}" for label, url in project["urls"].items())
    _Require(sorted(metadata.get_all("Project-URL", [])), urls, location, "Project-URL")
    text = metadata.get_payload()
    _Require(PLACEHOLDER.findall(text), [], location, "unresolved template")
    development = ".dev" in version
    reference = revision if development else f"v{version}"
    command = f"./fuzzyroutines-{version}-py3-none-any.whl" if development else f"fuzzyroutines=={version}"
    _Require(re.findall(r"^python -m pip install (.+)$", text, re.MULTILINE), [command], location, "install command")
    _Require(set(PIN.findall(text)), set() if development else {version}, location, "package pins")
    _Require(re.findall(r"Use FuzzyRoutines ([\w.]+) and", text), [version], location, "agent prompt")
    _Require(re.findall(r"install exactly ([\w.]+) from PyPI", text), [] if development else [version], location, "agent install")
    _Require(re.findall(r"/blob/([^/]+)/examples/agent_recipe\.py", text), [reference], location, "example ref")
    _Require(re.findall(r"/releases/tag/([^)]+)\)", text), [] if development else [reference], location, "release tag")
    _Require(re.findall(rf"{re.escape(PROJECT)}/([^/]+)/", text), [] if development else [version], location, "PyPI URL")

    if development and (f"v{version}" in text or "/releases/tag/" in text):
        raise ValueError(f"{location} expected development source {revision}, got a release tag")

    return text.rstrip("\n")


def VerifyArchives(directory: Path, version: str, revision: str, root: Path = PROJECT_ROOT) -> None:
    """Reject stale or contradictory descriptions, guides, offline indexes or citations."""

    from tools.packaged_discovery import BuildPackagedDiscovery

    sourceRevision = (directory / "source-revision.txt").read_text(encoding="utf-8").strip()
    _Require(sourceRevision, revision, "source-revision.txt", "source commit")
    wheel = directory / f"fuzzyroutines-{version}-py3-none-any.whl"
    sdist = directory / f"fuzzyroutines-{version}.tar.gz"
    prefix = f"fuzzyroutines-{version}/"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    expected = RenderDescription(root, version, revision).rstrip("\n")
    expectedCitation = _Citation((root / "CITATION.cff").read_text(encoding="utf-8"), version, revision)

    with zipfile.ZipFile(wheel) as binary, tarfile.open(sdist, "r:gz") as source:
        metadata = f"fuzzyroutines-{version}.dist-info/METADATA"
        members = source.getnames()
        _Require(binary.namelist().count(metadata), 1, metadata, "member count")
        _Require([name for name in binary.namelist() if name.endswith(".dist-info/METADATA")], [metadata], metadata, "metadata paths")

        def ReadSource(path: str) -> bytes:
            """Read the regular file at the expected sdist path without extracting it."""

            name = prefix + path
            _Require(members.count(name), 1, name, "member count")
            entry = source.getmember(name)

            if not entry.isfile():
                raise ValueError(f"{name} must be a regular file")

            return source.extractfile(entry).read()

        for label, raw in ((metadata, binary.read(metadata)), ("PKG-INFO", ReadSource("PKG-INFO"))):
            location = f"{label} [en]"
            content = _CheckMetadata(raw, location, version, revision, project)

            if content != expected:
                actualLines = content.splitlines()
                expectedLines = expected.splitlines()
                line = next(i for i in range(max(len(actualLines), len(expectedLines))) if
                            actualLines[i:i + 1] != expectedLines[i:i + 1])
                _Require(actualLines[line:line + 1], expectedLines[line:line + 1], location, f"line {line + 1}")

        _Require(ReadSource("README.md").decode().rstrip("\n") == expected, True, "README.md [en]", "sdist description")
        _Require(ReadSource("CITATION.cff").decode(), expectedCitation, "CITATION.cff [en]", "citation")

        packaged = tomllib.loads(ReadSource("pyproject.toml").decode())["project"]
        _Require(packaged["version"], version, "pyproject.toml [en]", "sdist version")
        _Require(packaged["urls"], project["urls"], "pyproject.toml [en]", "sdist project URLs")

        for file, expectedPayload in BuildPackagedDiscovery(root, version).items():
            path = f"fuzzyroutines/offline/{file}"
            _Require(binary.namelist().count(path), 1, path, "member count")
            payload = binary.read(path)
            locale = "ru" if ".ru." in file else "en"
            location = f"{path} [{locale}]"
            _Require(payload == ReadSource(path), True, location, "identical wheel and sdist payload")
            content = payload.decode()
            _Require(PLACEHOLDER.findall(content), [], location, "unresolved template")

            if file.endswith(".json"):
                _Require(json.loads(content)["packageVersion"], version, location, "packageVersion")

            elif file.startswith("api-cheatsheet"):
                _Require(PIN.findall(content), [version], location, "offline package pin")

            elif file.startswith("quick-start."):
                _Require(PIN.findall(content), [], location, "unexpected offline installation pins")
                _Require(re.findall(r"\bpip(?:3)?\s+install\b[^\n]*", content), [], location, "unexpected installation commands")
                _Require(f"`{version}`" in content, True, location, f"version {version}")
                _Require(re.findall(r"^expected = '([^']+)'$", content, re.MULTILINE), [version], location, "example guard")

            # Identical archives can share the same stale executable or API entry.
            _Require(payload == expectedPayload, True, location, "canonical offline content")


def _CheckOnlineReferences(path: str, text: str, version: str, locale: str) -> None:
    """Check current executable instructions and both locale-specific company links."""

    location = f"{path} [{locale}]"
    for field, pattern in (
        ("expected version", r"""--expect-version(?:[ \t]+|=)["']?([\w.+-]+)"""),
        ("installed version", r"""(?:installed|version\(["']fuzzyroutines["']\))\s*==\s*["']([^"']+)["']"""),
        ("source ref", r"Fuzzy-Technologies/FuzzyRoutines/(?:blob/)?([^/ \n]+)/(?:examples/|docs/requirements-plots\.txt)"),
    ):
        expected = f"v{version}" if field == "source ref" else version

        for value in re.findall(pattern, text):
            _Require(value, expected, location, field)

    if path in ("docs/index.html", "docs/ru/index.html"):
        company = "https://fuzzy-technologies.com/" + ("ru/" if locale == "ru" else "")
        links = re.findall(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>\s*(?:<strong>)?Fuzzy Technologies\b', text)
        _Require(links, [company, company], location, "company links")


def StagePublished(
    root: Path, directory: Path, evidence: Path, released: date, output: Path, *, revision: str,
) -> None:
    """Stage online instructions separately after both public downloads have been verified.

    The output is a review directory, never a deployment. Translation approval
    records deliberately remain untouched and must be renewed for changed text.
    """

    report = json.loads(evidence.read_text(encoding="utf-8"))
    version = report["version"]
    files = CandidateFiles(directory, version)
    _Require(report["artifacts"], files, str(evidence), "public and approved bytes")
    _Require(report["releaseUrl"], f"{PROJECT}/{version}/", str(evidence), "published URL")
    VerifyArchives(directory, version, revision, root)
    published = PublishedVersion(root)
    paths = ["README.md", "docs/index.html", "docs/ru/index.html", "docs/llms.txt"]
    paths.extend(f"docs/site/content/{locale}/{guide}.md" for locale in ("en", "ru") for guide in LIVE_GUIDES)
    pending = {}

    for path in paths:
        source = (root / path).read_text(encoding="utf-8")
        text = RenderDescription(root, version, revision) if path == "README.md" else _VersionedText(source, published, version, revision)

        locale = "ru" if "/ru/" in path else "en"
        _CheckOnlineReferences(path, text, version, locale)

        if path in paths[:4] or PIN.search(source):
            _Require(set(PIN.findall(text)), {version}, f"{path} [{locale}]", "published install pin")

            if path in paths[:4] or path.endswith(("/quick-start.md", "/agent-quickstart.md", "/numpy-batches.md")):
                # The quick start also links to an explicitly labelled migration baseline.
                versions = re.findall(rf"{re.escape(PROJECT)}/([\w.]+)/", text)
                expected = [version, "2.0.0"] if path.endswith("/quick-start.md") else [version]
                _Require(versions, expected, f"{path} [{locale}]", "published PyPI URLs")

        pending[path] = text

    current = (root / "docs/current-status.md").read_text(encoding="utf-8")
    heading, divider, history = current.partition("\n## ")
    pending["docs/current-status.md"] = _VersionedText(heading, published, version, revision) + divider + history
    pending["CITATION.cff"] = _Citation((root / "CITATION.cff").read_text(encoding="utf-8"), version, revision, released)
    output.mkdir(parents=True, exist_ok=False)

    for path, text in pending.items():
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")


def Main(arguments: list[str] | None = None) -> None:
    """Verify final candidate bytes or stage a reviewed post-publication update."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    modes = parser.add_subparsers(dest="mode", required=True)
    verify = modes.add_parser("verify")
    verify.add_argument("--version", required=True)
    verify.add_argument("--revision", required=True)
    stage = modes.add_parser("stage-published")
    stage.add_argument("--revision", required=True, help="Independently approved source commit")
    stage.add_argument("--evidence", type=Path, required=True)
    stage.add_argument("--released", type=date.fromisoformat, required=True)
    stage.add_argument("--output", type=Path, required=True)
    options = parser.parse_args(arguments)

    if options.mode == "verify":
        VerifyArchives(options.artifacts, options.version, options.revision)
        print(f"Verified release content for {options.version} at {options.revision}")

    else:
        StagePublished(PROJECT_ROOT, options.artifacts, options.evidence, options.released, options.output, revision=options.revision)
        print(f"Staged current installation references for review in {options.output}")


if __name__ == "__main__":
    Main()
