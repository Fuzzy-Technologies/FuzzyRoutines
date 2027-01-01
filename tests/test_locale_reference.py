# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Focused rendering-boundary tests for source-owned multilingual documentation."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.build_locale_reference import (
    AuthoredSymbolPath,
    BuildLocale,
    ReadInputs,
    RewriteExternalLinks,
    StageLocale,
)
from tools.locale_documentation import CanonicalUnit, ValidationReport
from tools.locale_site_hook import on_page_context as OnPageContext
from tools.locale_site_hook import on_page_markdown as OnPageMarkdown

PROJECTROOT = Path(__file__).resolve().parents[1]


def test_AliasTranslationsResolveToOnePhysicalObject():
    """Root exports and the historical facade must attach to the real static source."""

    for identifier, source, expected in (
        ("symbol:fuzzyroutines.Gaussian", "fuzzyroutines/membership.py", "fuzzyroutines.membership.Gaussian"),
        ("symbol:fuzzyroutines.FuzzyRoutines.MFunction.parameters", "fuzzyroutines/_legacy/membership.py", "fuzzyroutines._legacy.membership.MFunction.parameters"),
    ):
        assert AuthoredSymbolPath(CanonicalUnit(identifier, "symbol", source, "", "")) == expected

    assert AuthoredSymbolPath(CanonicalUnit("module:fuzzyroutines", "module", "fuzzyroutines/__init__.py", "", "")) == "fuzzyroutines"


def test_ExternalPageLinksFollowStableRoutesAndRetainSourceReferences():
    """Moving a source page into the site must not break its mathematical references."""

    text = "[model](../MATHEMATICAL_MODEL.md#scalar) [test](../../tests/test_domain.py) [local](#note)"
    result = RewriteExternalLinks(text, "docs/mathematics/alpha-cuts.md", "mathematics/alpha-cuts.md", {"docs/MATHEMATICAL_MODEL.md": "mathematics/model.md"})
    assert "[model](model.md#scalar)" in result
    assert "https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/tests/test_domain.py" in result
    assert "[local](#note)" in result

    translated = RewriteExternalLinks("[модель](../../../../MATHEMATICAL_MODEL.md#scalar)", "docs/site/content/ru/mathematics/alpha-cuts.md", "mathematics/alpha-cuts.md", {"docs/MATHEMATICAL_MODEL.md": "mathematics/model.md"})
    assert translated == "[модель](model.md#scalar)"


def test_PreviewBannerAndLanguageSwitchKeepTheCurrentPage():
    """A translation preview cannot look approved or send a language switch home."""

    configuration = SimpleNamespace(extra={"localeRoot": "/FuzzyRoutines/api/latest", "localePreviewBanner": "Draft translation"})
    page = SimpleNamespace(url="guides/alpha-cuts/")
    context = {"page": page}
    assert OnPageContext(context, page=page, config=configuration, nav=None) is context
    assert [(item["lang"], item["link"]) for item in configuration.extra["alternate"]] == [
        ("en", "/FuzzyRoutines/api/latest/en/guides/alpha-cuts/"),
        ("ru", "/FuzzyRoutines/api/latest/ru/guides/alpha-cuts/"),
    ]
    rendered = OnPageMarkdown("# Page", page=page, config=configuration, files=None)
    assert "Draft translation" in rendered
    assert rendered.endswith("# Page")


def test_StagingRetainsSharedFigureBytesAndNeverApprovesADraft(tmpPath):
    """Use the translated prose and the exact same scientific asset without promotion."""

    sourceRoot = tmpPath / "source"
    assets = sourceRoot / "docs/site/content/en/assets"
    assets.mkdir(parents=True)
    (assets / "figure.svg").write_bytes(b"<svg>English labels</svg>")
    translation = sourceRoot / "docs/site/content/ru/index.md"
    translation.parent.mkdir(parents=True)
    translation.write_text("# Русский текст\n", encoding="utf-8")
    unit = CanonicalUnit("page:index", "page", "docs/site/content/en/index.md", "", "# English\n")
    record = {"translations": {"ru": {"path": "docs/site/content/ru/index.md", "state": "draft"}}}
    report = ValidationReport((), {"page:index": {"ru": "draft"}})
    content, _, evidence = StageLocale(sourceRoot, tmpPath / "output", "ru", {"branding": {"assetRoot": "docs/site/content/en/assets"}}, (unit,), {"page:index": record}, report)
    assert (content / "index.md").read_text(encoding="utf-8") == "# Русский текст\n"
    assert (content / "assets/figure.svg").read_bytes() == (assets / "figure.svg").read_bytes()
    assert evidence["approved"] is False


def test_GriffeTranslationChangesDocumentationWithoutExecutingOrChangingTheApi(tmpPath):
    """Static discovery must preserve signatures/source and never execute project code."""

    griffe = pytest.importorskip("griffe")
    source = tmpPath / "sample.py"
    source.write_text('"""Canonical module overview."""\nraise RuntimeError("project import is forbidden")\n\ndef Calculate(value: float = 1.0) -> float:\n    """Canonical English documentation."""\n    return value\n', encoding="utf-8")
    translationMap = tmpPath / "translations.json"
    translationMap.write_text(json.dumps({"sample": "Описание модуля.", "sample.Calculate": "Русское описание."}), encoding="utf-8")
    extensions = griffe.load_extensions({str(PROJECTROOT / "tools/locale_griffe_extension.py"): {"translationMap": str(translationMap)}})
    module = griffe.load("sample", search_paths=[tmpPath], extensions=extensions, allow_inspection=False)
    function = module["Calculate"]
    assert module.docstring.value == "Описание модуля."
    assert function.docstring.value == "Русское описание."
    assert function.parameters["value"].default == "1.0"
    assert str(function.returns) == "float"
    assert "Canonical English documentation." in function.source


def test_OnlyKnownRedundantConstructorSummariesCanBeSuppressed(tmpPath):
    """New constructor facts must never disappear behind translated class prose."""

    pytest.importorskip("griffe")
    from tools.locale_griffe_extension import LocaleDocstrings

    translationMap = tmpPath / "translations.json"
    classPath = "fuzzyroutines._legacy.membership.MFunction"
    translationMap.write_text(json.dumps({classPath: "Переведённый контракт класса."}), encoding="utf-8")
    extension = LocaleDocstrings(translationMap=str(translationMap))
    obj = SimpleNamespace(name="__init__", path=classPath + ".__init__", parent=SimpleNamespace(path=classPath), docstring=SimpleNamespace(value="Initialize and validate a historical membership function."))
    extension.on_instance(node=None, obj=obj, agent=None)
    assert obj.docstring.value == ""
    obj.docstring.value = "Additional constructor constraint."
    with pytest.raises(ValueError, match="needs explicit translation inventory"):
        extension.on_instance(node=None, obj=obj, agent=None)


def test_TranslatedRealApiRetainsConstructorContracts(tmpPath):
    """Check the affected real constructor and all static translation hooks, without a full site build."""

    griffe = pytest.importorskip("griffe")
    project, units, records, report = ReadInputs(PROJECTROOT)
    _, translationMap, _ = StageLocale(PROJECTROOT, tmpPath, "ru", project, units, records, report)
    extensions = griffe.load_extensions({str(PROJECTROOT / "tools/locale_griffe_extension.py"): {"translationMap": str(translationMap)}})
    module = griffe.load("fuzzyroutines", search_paths=[PROJECTROOT], extensions=extensions, allow_inspection=False)
    constructor = module["membership.MembershipFunction.__init__"]
    assert constructor.docstring.value == ""
    assert "**parameters:" in constructor.parent.docstring.value
    assert "ValueError:" in constructor.parent.docstring.value
    assert str(constructor.parameters["family"].annotation) == "str"
    diagnostic = module["_config_json.ConfigurationError.__init__"]
    translations = json.loads(translationMap.read_text(encoding="utf-8"))
    for path in ("temporal.RelativeQuantifier.__init__", "temporal.RelativeQuantifier.__call__", "temporal.GradeObservation.__init__"):
        expected = translations[f"fuzzyroutines.{path}"]
        assert module[path].docstring.value == expected
        assert "Args:" in expected and "Raises:" in expected

    assert diagnostic.docstring.value == "", "Only the duplicate constructor summary should disappear."
    assert diagnostic.parent.docstring.value == translations["fuzzyroutines._config_json.ConfigurationError"]

    for field in ("category", "pointer"):
        assert f"{field}:" in diagnostic.parent.docstring.value
        assert str(diagnostic.parameters[field].annotation) == "str"

    batch = module["sugeno_batches.EvaluateSugenoBatch"]
    assert "Вычисляет правила Сугено" in batch.docstring.value
    assert "featureNames" in batch.docstring.value
    assert str(batch.returns) == "SugenoBatchResult"


def test_OnePageLocaleBuildRendersTranslatedApiAndPreservesStableAnchors(tmpPath):
    """Exercise real MkDocs/Griffe wiring on one small page instead of a full local gate."""

    pytest.importorskip("mkdocs")
    locale = "ru"
    pageTitle = "Расчёт"
    description = "Вычислить значение без изменения входных данных."
    sourceRoot = tmpPath / "source"
    assets = sourceRoot / "docs/site/content/en/assets"
    assets.mkdir(parents=True)
    (assets / "figure.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    toolRoot = sourceRoot / "tools"
    toolRoot.mkdir()
    for name in ("locale_site_hook.py", "locale_griffe_extension.py"):
        (toolRoot / name).write_bytes((PROJECTROOT / "tools" / name).read_bytes())
    modulePath = sourceRoot / "sample.py"
    modulePath.write_text('raise RuntimeError("forbidden import")\n\ndef Calculate(value: float = 1.0) -> float:\n    """Canonical explanation."""\n    return value\n', encoding="utf-8")
    configuration = sourceRoot / "docs/site/mkdocs.yml"
    configuration.write_text(f'''site_name: Fixture
repo_url: https://github.com/Fuzzy-Technologies/FuzzyRoutines
strict: true
theme:
  name: material
nav:
  - Overview: index.md
markdown_extensions: [attr_list, toc]
plugins:
  - search
  - mkdocstrings:
      handlers:
        python:
          paths: [{sourceRoot.as_posix()}]
          options:
            show_root_heading: true
''', encoding="utf-8")
    pageTranslation = sourceRoot / f"docs/site/content/{locale}/index.md"
    pageTranslation.parent.mkdir(parents=True)
    pageTranslation.write_text(f"# {pageTitle} {{#calculation}}\n\n![{pageTitle}](../en/assets/figure.svg)\n\n::: sample.Calculate\n", encoding="utf-8")
    symbolTranslation = sourceRoot / "docs/i18n/ru-calculate.md"
    symbolTranslation.parent.mkdir()
    symbolTranslation.write_text(description, encoding="utf-8")
    units = (
        CanonicalUnit("page:index", "page", "docs/site/content/en/index.md", "", "# Calculation\n\n::: sample.Calculate\n"),
        CanonicalUnit("symbol:sample.Calculate", "symbol", "sample.py", "", "Canonical explanation."),
    )
    records = {
        unit.identifier: {"translations": {locale: {"path": path.relative_to(sourceRoot).as_posix(), "state": "draft"}}}
        for unit, path in zip(units, (pageTranslation, symbolTranslation), strict=True)
    }
    report = ValidationReport((), {unit.identifier: {locale: "draft"} for unit in units})
    outputRoot = tmpPath / "output"
    BuildLocale(sourceRoot, outputRoot, locale, {"branding": {"assetRoot": "docs/site/content/en/assets"}}, units, records, report)
    rendered = (outputRoot / locale / "site/index.html").read_text(encoding="utf-8")
    assert '<html lang="ru"' in rendered
    assert 'id="calculation"' in rendered
    assert 'id="sample.Calculate"' in rendered
    assert description in rendered
    assert "Версия для рецензирования" in rendered
    assert 'src="assets/figure.svg"' in rendered
    search = json.loads((outputRoot / locale / "site/search/search_index.json").read_text(encoding="utf-8"))
    assert search["config"]["lang"] == ["ru"]
    assert any(description in item["text"] for item in search["docs"])
