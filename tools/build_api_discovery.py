# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Build and check a versioned offline API index using static contracts."""

import argparse
import ast
import inspect
import json
import re
import tomllib
from importlib.util import resolve_name as ResolveName
from pathlib import Path

from tools.documentation_gates import _HeadingAnchors, _IsRendered, _ParseDirectives
from tools.locale_documentation import (
    CanonicalHash,
    DiscoverCanonicalUnits,
    _FindTopLevelNode,
    _IsOverload,
    _IsPropertySetter,
    _LiteralExports,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = 1
GUIDE_BYTE_BUDGET = 5000
INDEX_FILENAME = "api-index.json"
ENTRIES_FILENAME = "api-entries.jsonl"
EXAMPLE_ROW = re.compile(r"^\| `(fuzzyroutines\.[\w.]+)`\s*\| (.*?)\s*\|$")
EXAMPLE_LINK = re.compile(r"\[[\w-]+, block ([1-9]\d*)\]\(([^()]+)\)")
PYTHON_FENCE = re.compile(r"```python\n(.*?)```", re.DOTALL)
DOC_SECTION = re.compile(r"^(Args|Attributes|Raises|Returns|Notes|Examples):$", re.MULTILINE)
DOC_FIELD = re.compile(r"^\s{4}(\*{0,2}[\w.]+)(?: \([^\n]*\))?: ", re.MULTILINE)


def ReadToml(path):
    """Read a UTF-8 project manifest."""

    return tomllib.loads(path.read_text(encoding="utf-8"))


def JsonBytes(value):
    """Encode stable UTF-8 JSON with no incidental whitespace."""

    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def SplitDocstring(body):
    """Preserve published Google-style contract prose and structured fields."""

    sections = DOC_SECTION.split(inspect.cleandoc(body))
    result = {"overview": sections[0].strip()}

    for name, value in zip(sections[1::2], sections[2::2], strict=True):
        if name in {"Args", "Attributes", "Raises"}:
            fields = DOC_FIELD.split(value)
            result[name] = {
                field.lstrip("*"): " ".join(text.split())
                for field, text in zip(fields[1::2], fields[2::2], strict=True)
            }

        elif name != "Examples":
            result[name] = value.strip()

    return result


def LoadExamples(contentRoot):
    """Resolve block numbers in the existing, execution-checked example index."""

    indexPath = contentRoot / "guides/example-index.md"
    pageCounts = {}
    references = {}

    for line in indexPath.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue

        row = EXAMPLE_ROW.fullmatch(line)

        if row is None:
            raise ValueError(f"malformed public example row: {line}")

        name, links = row.groups()

        if name in references:
            raise ValueError(f"duplicate example for {name}")

        references[name] = []

        for link in links.split("; "):
            match = EXAMPLE_LINK.fullmatch(link)

            if match is None:
                raise ValueError(f"invalid example for {name}: {link}")

            number, relativePath = match.groups()
            path = (indexPath.parent / relativePath).resolve()

            if not path.is_relative_to(contentRoot.resolve()) or not path.is_file():
                raise ValueError(f"missing example page for {name}: {relativePath}")

            if path not in pageCounts:
                fences = PYTHON_FENCE.findall(path.read_text(encoding="utf-8"))
                pageCounts[path] = len(fences)

            if int(number) > pageCounts[path]:
                raise ValueError(f"missing example block for {name}: {link}")

            references[name].append({"page": path.relative_to(contentRoot).as_posix(), "block": int(number)})

    return references


def PublicInventory(projectRoot, manifest):
    """Require the literal-export and authored surfaces to match inventory hashes."""

    discovered = {
        unit.identifier.removeprefix("symbol:"): unit
        for unit in DiscoverCanonicalUnits(projectRoot, manifest) if unit.kind == "symbol"
    }
    records = [
        unit for unit in ReadToml(projectRoot / manifest["unitManifest"])["units"]
        if unit["kind"] == "symbol"
    ]
    inventory = {unit["id"].removeprefix("symbol:"): unit for unit in records}

    if len(inventory) != len(records) or discovered.keys() != inventory.keys():
        raise ValueError(
            f"symbol inventory mismatch: missing {sorted(discovered.keys() - inventory.keys())}, "
            f"stale {sorted(inventory.keys() - discovered.keys())}"
        )

    for name, unit in discovered.items():
        record = inventory[name]

        if record["sourcePath"] != unit.sourcePath or record["sourceHash"] != CanonicalHash(unit):
            raise ValueError(f"stale symbol contract: {name}")

    return discovered


def ExportBindings(projectRoot, surfaces, inventory):
    """Resolve public aliases through AST-backed export bindings."""

    bindings = {}

    for surface in sorted(surfaces, key=lambda surface: -len(surface["module"])):
        module = surface["module"]
        source = projectRoot / surface["source"]
        syntax = ast.parse(source.read_text(encoding="utf-8"))
        exports = {}

        if surface["mode"] in {"exports", "adapters"}:
            package = module if source.name == "__init__.py" else module.rpartition(".")[0]

            for node in syntax.body:
                if not isinstance(node, ast.ImportFrom) or not node.module:
                    continue

                targetModule = ResolveName("." * node.level + node.module, package)
                exports.update({
                    alias.asname or alias.name: (targetModule, alias.name)
                    for alias in node.names
                })

        if surface["mode"] == "adapters" and set(_LiteralExports(syntax, source)) != {
            name.removeprefix(module + ".") for name in inventory
            if name.startswith(module + ".") and "." not in name.removeprefix(module + ".")
        }:
            raise ValueError(f"historical literal exports differ from the inventory: {module}")

        for name, unit in inventory.items():
            if name in bindings or not name.startswith(module + "."):
                continue

            head, _, tail = name.removeprefix(module + ".").partition(".")
            targetModule, targetName = exports.get(head, (module, head))
            targetName += "." + tail if tail else ""
            publicTarget = f"{targetModule}.{targetName}"
            canonical = publicTarget if publicTarget in inventory else name

            if module == "fuzzyroutines" and publicTarget not in inventory and targetModule != module:
                raise ValueError(f"root alias has no public target: {name} -> {publicTarget}")

            node = _FindTopLevelNode(projectRoot / unit.sourcePath, targetName.partition(".")[0])
            bindings[name] = (module, head, tail, canonical, node)

    return bindings


def ClassFields(node, docs):
    """Extract public typed attributes and property fields from a class."""

    fields = {}

    for member in node.body:
        if isinstance(member, ast.AnnAssign) and isinstance(member.target, ast.Name):
            name = member.target.id

            if not name.startswith("_"):
                fields[name] = {
                    "type": ast.unparse(member.annotation),
                    "description": docs.get("Attributes", {}).get(name, ""),
                }

                if member.value is not None:
                    fields[name]["default"] = ast.unparse(member.value)

        elif isinstance(member, ast.FunctionDef) and not member.name.startswith("_") and any(
            isinstance(decorator, ast.Name) and decorator.id == "property" for decorator in member.decorator_list
        ):
            fields[member.name] = {
                "type": ast.unparse(member.returns) if member.returns is not None else None,
                "description": (ast.get_docstring(member) or "").split("\n", 1)[0],
            }

    return fields


def ConstructorSignature(node, fields):
    """Describe explicit constructors and implicit dataclass constructors."""

    constructor = next(
        (item for item in node.body if isinstance(item, ast.FunctionDef) and item.name == "__init__"),
        None,
    )

    if constructor is not None:
        return f"{node.name}({ast.unparse(constructor.args)})"

    isDataclass = any(
        isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Name)
        and decorator.func.id == "dataclass" for decorator in node.decorator_list
    )

    if not isDataclass:
        return None

    parameters = []

    for item in node.body:
        if not isinstance(item, ast.AnnAssign) or not isinstance(item.target, ast.Name):
            continue

        name = item.target.id

        if name not in fields:
            return None

        field = fields[name]
        default = f" = {field['default']}" if "default" in field else ""
        parameters.append(f"{name}: {field['type']}{default}")

    return f"{node.name}({', '.join(parameters)})"


def FindMember(node, tail):
    """Resolve an inventoried member without conflating overloads and setters."""

    if not tail:
        return node

    return next(
        member for member in node.body
        if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)) and member.name == tail
        and not _IsPropertySetter(member) and not _IsOverload(member)
    )


def ReturnFields(annotation, sourceModule, classFields):
    """Resolve declared outputs, including union members, by source scope."""

    if annotation is None:
        return {}

    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return ReturnFields(annotation.left, sourceModule, classFields) | ReturnFields(
            annotation.right, sourceModule, classFields,
        )

    if not isinstance(annotation, ast.Name):
        return {}

    name = annotation.id
    matches = [
        symbol for symbol in classFields if symbol.rsplit(".", 1)[-1] == name
        and not symbol.startswith("fuzzyroutines.FuzzyRoutines.")
    ]
    local = f"{sourceModule}.{name}"
    canonical = local if local in classFields else matches[0] if len(matches) == 1 else None

    return {canonical: classFields[canonical]} if canonical else {}


def BuildEntries(inventory, bindings, examples, directives, contentRoot, settings, extras):
    """Join canonical public identifiers with typed and documented contracts."""

    classes = {}

    for name, (_, _, tail, canonical, node) in bindings.items():
        if not tail and canonical == name and isinstance(node, ast.ClassDef):
            classes[name] = ClassFields(node, SplitDocstring(inventory[name].body))

    entries = {}

    for name, unit in inventory.items():
        module, head, tail, canonical, owner = bindings[name]
        node = FindMember(owner, tail)
        docs = SplitDocstring(unit.body)
        isClass = isinstance(node, ast.ClassDef)
        isCallable = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        alternatives = settings["modernAlternatives"].get(name, [])
        importExtras = settings["importExtras"].get(module, [])
        required = settings["callExtras"].get(name, [])
        if importExtras:
            required = sorted(set(required).union(importExtras))
        isLegacy = module == "fuzzyroutines.FuzzyRoutines"

        if any(target not in inventory or target.startswith("fuzzyroutines.FuzzyRoutines.") for target in alternatives):
            raise ValueError(f"invalid modern alternative for {name}")

        if sorted(set(required)) != required or set(required) - extras.keys():
            raise ValueError(f"invalid optional extras for {name}")

        rendered = next(
            directive for directive in directives if _IsRendered(canonical, (directive,))
        )
        anchor = rendered.path.relative_to(contentRoot).as_posix() + "#" + canonical
        sourceModule = unit.sourcePath.removesuffix(".py").replace("/", ".")
        annotation = node.returns if isCallable else None
        outputFields = ReturnFields(annotation, sourceModule, classes)
        outputType = ast.unparse(annotation) if annotation is not None else None
        constructor = None

        if isClass:
            outputType = canonical
            outputFields = {canonical: classes[canonical]} if classes[canonical] else {}
            constructor = ConstructorSignature(node, classes[canonical])

        absence = [
            text for text in (
                docs.get("Returns", ""), docs.get("Raises", {}).get("UndefinedResultError", ""),
                *(field["description"] for fields in outputFields.values() for field in fields.values()),
            )
            if re.search(r"`None`|no match|no firing|firing strengths are zero|zero.non-finite", text, re.IGNORECASE)
        ]
        entries[name] = {
            "canonical": canonical,
            "import": f"from {module} import {head}",
            "member": tail or None,
            "status": "compatibility" if isLegacy else "supported",
            "modernAlternatives": alternatives,
            "purpose": docs["overview"].split("\n", 1)[0],
            "signature": unit.signature,
            "constructor": constructor,
            "inputs": docs.get("Args", docs.get("Attributes", {}) if isClass else {}),
            "output": {"type": outputType, "description": docs.get("Returns", ""), "fields": outputFields},
            "raises": docs.get("Raises", {}),
            "noResult": absence,
            "contractNotes": [text for text in (docs["overview"], docs.get("Notes", "")) if text],
            "extras": required,
            "reference": anchor,
            "examples": examples[name],
        }

        if importExtras:
            entries[name]["importExtras"] = importExtras

        if module == "fuzzyroutines.project_configuration" and "yaml" in required and "formatName" in unit.signature:
            entries[name]["extrasByFormat"] = {"json": ["config"], "yaml": ["config", "yaml"]}

    return entries


def BuildGuide(settings, locale, entries, version, siteUrl, contentRoot):
    """Render one concise task view using the same canonical imports."""

    strings = settings[locale]
    headings = " | ".join(strings["headings"])
    lines = [
        f"# {strings['title']}",
        "",
        f"`fuzzyroutines=={version}`",
        "",
        f"| {headings} |",
        "| --- | --- | --- | --- | --- |",
    ]

    for task in settings["tasks"]:
        name = task["symbol"]
        entry = entries[name]
        call = task["call"]
        text = task[locale]
        page, _, anchor = task["example"].partition("#")
        path = contentRoot / page

        if not path.is_file() or (anchor and anchor not in _HeadingAnchors(path)):
            raise ValueError(f"broken guide anchor for {name}: {task['example']}")

        # The printed index is capped at two examples. A newly published
        # guide can displace a valid task link without changing its code.
        if not any(example["page"] == page for example in entry["examples"]):
            block = task.get("block", 0)
            if not 1 <= block <= len(PYTHON_FENCE.findall(path.read_text(encoding="utf-8"))):
                raise ValueError(f"missing task example for {name}: {page}")

        # Use canonical English section identifiers across both guides.
        relativeUrl = page.removesuffix(".md").removesuffix("/index") + "/"
        exampleUrl = siteUrl + relativeUrl + ("#" + anchor if anchor else "")
        imports = "; ".join(dict.fromkeys([entry["import"], *(
            entries[dependency]["import"] for dependency in task.get("imports", [])
        )]))
        lines.append(
            f"| {text['task']} | `{imports}` / `{call}` | {text['inputs']} | "
            f"{text['result']} | [{strings['example']}]({exampleUrl}) |"
        )

    lines.extend(("", strings["note"], "", f"[{strings['index']}](api-index.json)", ""))
    data = "\n".join(lines).encode("utf-8")

    if len(data) > GUIDE_BYTE_BUDGET:
        raise ValueError(f"{strings['title']} ({locale}) exceeds {GUIDE_BYTE_BUDGET} bytes: {len(data)}")

    return data


def CheckTaskExamples(tasks, report):
    """Verify task links against complete installed execution, including unprinted examples."""

    if report["missing"] or report["omittedOptionalPages"] or report["omittedOptionalSymbols"]:
        raise ValueError("task verification requires complete installed example coverage")

    for task in tasks:
        name = task["symbol"]
        page = task["example"].partition("#")[0]
        prefix = "canonical-" + "-".join(Path(page).with_suffix("").parts) + "-"
        matches = [key for key in report["coverage"].get(name, []) if key.startswith(prefix)
                   and key.removeprefix(prefix).isdecimal()]
        if not matches or ("block" in task and prefix + str(task["block"]) not in matches):
            raise ValueError(f"guide example does not execute {name}: {page}")


def BuildDiscovery(projectRoot=PROJECT_ROOT, packageVersion=None):
    """Build exact-version discovery resources without importing the package."""

    manifest = ReadToml(projectRoot / "docs/i18n/project.toml")
    coverage = ReadToml(projectRoot / manifest["apiCoverageManifest"])
    settings = ReadToml(projectRoot / "docs/site/api-discovery.toml")
    metadata = ReadToml(projectRoot / "pyproject.toml")["project"]
    contentRoot = projectRoot / manifest["contentRoot"] / "en"
    inventory = PublicInventory(projectRoot, manifest)
    examples = LoadExamples(contentRoot)

    if inventory.keys() != examples.keys():
        raise ValueError("executed example index differs from the symbol inventory")

    bindings = ExportBindings(projectRoot, coverage["surfaces"], inventory)
    extras = metadata["optional-dependencies"]
    # Optional execution scopes also describe newly registered modules.
    # Apply a scope only to a documented call-time dependency, never to
    # plain records or exceptions that share the same module.
    for scope in coverage["optionalExamples"]:
        for name, unit in inventory.items():
            if name.rpartition(".")[0] not in scope["modules"] or "ImportError:" not in unit.body:
                continue
            requirements = ["config", "yaml"] if scope["extra"] == "yaml" else [scope["extra"]]
            settings["callExtras"].setdefault(name, requirements)

    if settings["importExtras"].keys() - {binding[0] for binding in bindings.values()}:
        raise ValueError("unknown module in import extras")

    settingsNames = set(settings["modernAlternatives"]) | set(settings["callExtras"])

    if bindings.keys() != inventory.keys() or settingsNames - bindings.keys():
        raise ValueError("unknown symbol in API discovery settings or surface")

    directives = _ParseDirectives(contentRoot / "api")
    entries = BuildEntries(inventory, bindings, examples, directives, contentRoot, settings, extras)
    payload = bytearray()
    offsets = {}

    for name, entry in entries.items():
        encoded = JsonBytes(entry)
        offsets[name] = [len(payload), len(encoded)]
        payload.extend(encoded)

    version = metadata["version"] if packageVersion is None else packageVersion
    siteUrl = next(
        line.split(" ", 1)[1]
        for line in (projectRoot / "docs/site/mkdocs.yml").read_text(encoding="utf-8").splitlines()
        if line.startswith("site_url: ")
    )
    index = {
        "schemaVersion": SCHEMA_VERSION,
        "package": metadata["name"],
        "packageVersion": version,
        "entriesFile": ENTRIES_FILENAME,
        "symbols": offsets,
        "extras": extras,
    }
    artifacts = {INDEX_FILENAME: JsonBytes(index), ENTRIES_FILENAME: bytes(payload)}
    artifacts.update({
        f"api-cheatsheet.{locale}.md": BuildGuide(settings, locale, entries, version, siteUrl, contentRoot)
        for locale in ("en", "ru")
    })

    return artifacts


def CheckDiscovery(path, artifacts):
    """Validate exact generated schema, version, entries and guide bytes."""

    index = json.loads((path / INDEX_FILENAME).read_bytes())
    expected = json.loads(artifacts[INDEX_FILENAME])

    for key in ("schemaVersion", "packageVersion", "extras", "symbols"):
        if index.get(key) != expected[key]:
            raise ValueError(f"stale or invalid {INDEX_FILENAME} field {key}")

    for name, data in artifacts.items():
        if (path / name).read_bytes() != data:
            raise ValueError(f"stale or invalid discovery artifact: {name}")


def Main(arguments=None):
    """Write disposable resources or verify existing resources against source."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "_build/api-discovery")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--execution", type=Path, help="complete installed guide coverage report")
    options = parser.parse_args(arguments)
    if options.execution:
        tasks = ReadToml(PROJECT_ROOT / "docs/site/api-discovery.toml")["tasks"]
        CheckTaskExamples(tasks, json.loads(options.execution.read_bytes()))
    artifacts = BuildDiscovery()

    if options.check:
        CheckDiscovery(options.output, artifacts)

    else:
        options.output.mkdir(parents=True, exist_ok=True)

        for name, data in artifacts.items():
            (options.output / name).write_bytes(data)


if __name__ == "__main__":
    Main()
