# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2019-2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Compatibility entry point for legacy ``python setup.py`` tooling.

Project metadata and the canonical package version live in ``pyproject.toml``.
"""

import sys
from pathlib import Path

from setuptools import setup


# The PEP 517 backend runs setup.py without placing the source tree on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    setup()

finally:
    sys.path.pop(0)
