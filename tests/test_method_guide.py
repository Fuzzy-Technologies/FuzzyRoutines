# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Validate the bilingual method guide against independent arithmetic."""

import re
import runpy
from math import isclose
from pathlib import Path

from fuzzyroutines import SNormPolicy, TNormPolicy
from tools.build_api_discovery import BuildDiscovery
from tools.release_content import PublishedVersion

_ROOT = Path(__file__).resolve().parents[1]
_CONTENT = _ROOT / "docs/site/content"


def test_MethodGuideDualFamilies():
    """Check table cells, identities, duality and saturation on both pages."""

    for locale in ("en", "ru"):
        page = (_CONTENT / locale / "guides/which-method.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| `([a-z]+)` +\| +([0-9.]+) +\| +([0-9.]+) +\|", page, re.MULTILINE)
        expected = {"logic": (40, 70), "algebraic": (28, 82), "boundary": (10, 100), "drastic": (0, 100)}
        assert [row[0] for row in rows] == list(expected), "Every operator pair must occur once in recipe order"

        for family, left, right in rows:
            conjunction = TNormPolicy(family)
            disjunction = SNormPolicy(family)
            actual = conjunction.Evaluate(0.4, 0.7), disjunction.Evaluate(0.4, 0.7)

            for value, printed, hundredths in zip(actual, (left, right), expected[family], strict=True):
                assert isclose(value, hundredths / 100, abs_tol=1e-14, rel_tol=0), "Independent grade changed"
                assert isclose(value, float(printed), abs_tol=1e-14, rel_tol=0), "Incorrect table cell"

            for x in (0, 0.4, 1):
                assert isclose(conjunction.Evaluate(x, 1), x, abs_tol=1e-14, rel_tol=0)
                assert isclose(disjunction.Evaluate(x, 0), x, abs_tol=1e-14, rel_tol=0)
                dual = 1 - conjunction.Evaluate(1 - x, 0.3)
                assert isclose(disjunction.Evaluate(x, 0.7), dual, abs_tol=1e-14, rel_tol=0)


def test_MethodGuideInputsAndOutputs(tmpPath):
    """Match the same input to three response models and two scalar decisions."""

    report = runpy.run_path(str(_ROOT / "examples/inference.py"))["Run"]()
    assert tuple(report["inputs"].values()) == (0.25,)
    guides = BuildDiscovery()

    for locale in ("en", "ru"):
        root = _CONTENT / locale
        assert "(guides/which-method.md)" in (root / "agent-quickstart.md").read_text(encoding="utf-8")
        assert f"/{locale}/guides/which-method/" in guides[f"api-cheatsheet.{locale}.md"].decode()
        page = (root / "guides/which-method.md").read_text(encoding="utf-8")

        for key, literal, reference in (
            ("mamdani", "37/96", 37 / 96), ("sugenoZero", "0.35", 7 / 20), ("sugenoFirst", "0.25", 1 / 4),
        ):
            assert f"`{literal}`" in page and isclose(report[key]["value"], reference, rel_tol=0, abs_tol=1e-12)

        (code,) = re.findall(r"```python\n(.*?)```", page, re.DOTALL)
        script = tmpPath / f"which-method-{locale}.py"
        script.write_text(code, encoding="utf-8")
        namespace = runpy.run_path(str(script))
        assert tuple(round(value * 100) for value in namespace["actual"]) == (46, 20, 46)


def test_MethodGuideSelectionLimits():
    """Reproduce the two policy changes and geometric references in both languages."""

    design = runpy.run_path(str(_ROOT / "examples/scale_design.py"))["Run"]()
    policies = design["historicalPolicies"]
    historical = policies["historical"]
    assert historical["selectedTerms"] == ["Min"] and 0 < historical["confidence"] < 2 / 1000
    assert policies["cutoff"]["memberships"] == historical["memberships"]
    assert not policies["cutoff"]["isMatch"] and policies["cutoff"]["policy"]["minimumConfidence"] == 0.1
    assert policies["toleranceTie"]["isTie"] and policies["toleranceTie"]["selectedTerms"] == ["Low"]
    assert policies["toleranceTie"]["policy"]["tieTolerance"] == 0.001
    geometry = runpy.run_path(str(_ROOT / "examples/defuzzification.py"))["Run"]()["asymmetric"]

    for locale in ("en", "ru"):
        root = _CONTENT / locale / "guides"
        guide = (root / "which-method.md").read_text(encoding="utf-8")
        assert f'`{design["weakScore"]}`' in guide
        for anchor in ("scale-design.md#weak-winner", "centroid.md#defuzzification-choices"):
            page, identifier = anchor.split("#")
            assert f"({anchor})" in guide and "{#" + identifier + "}" in (root / page).read_text(encoding="utf-8")
        for method, ratio in (("centroid", "37/88"), ("bisector", "13/32"), ("mom", "5/16")):
            numerator, denominator = map(int, ratio.split("/"))
            assert f"`{ratio}`" in guide
            assert isclose(geometry[method], numerator / denominator, abs_tol=1e-12, rel_tol=0)


def test_WorkflowRoutes():
    """Follow both entry points and check the same workflow order and reference values."""

    for locale, suffix in (("en", ".md"), ("ru", ".ru.md")):
        root = _CONTENT / locale
        for path in ("agent-quickstart.md", "api/modern/yaml.md"):
            assert "guides/which-method.md#ten-workflows)" in (root / path).read_text(encoding="utf-8")
        page = (root / "guides/which-method.md").read_text(encoding="utf-8").split("{#ten-workflows}")[1]
        rows = re.findall(r"^(\d+)\. (.*)$", page, re.MULTILINE)
        # Markdown restarts a list after an intervening paragraph.
        assert "\n".join(f"{number}. {line}" for number, line in rows) in page
        assert [int(number) for number, line in rows] == list(range(1, 11))
        for index, key in enumerate(("2/3", "0.45", "min(1, 1 − 0.5)", "37/96", "0.37", "0.375",
                                     "numpy", "0.4375", "rule-audits.md", "0.625")):
            assert key in rows[index][1]
        for name in ("workflow-scenario-map", "portable-workflows", "advanced-workflows"):
            recipe = "docs/recipes/" + name + suffix
            assert (_ROOT / recipe).is_file()
            assert f"/blob/v{PublishedVersion(_ROOT)}/{recipe})" in page
