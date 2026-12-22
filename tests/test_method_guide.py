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


def test_MethodGuideInputsAndOutputs():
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
        namespace = {}
        exec(compile(code, "which-method.md", "exec"), namespace)
        assert tuple(round(value * 100) for value in namespace["actual"]) == (46, 20, 46)
