<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0032: Supported Python matrix for FuzzyRoutines 2.2

- Status: Proposed
- Date: 2026-11-06
- Related Task: [#380](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/380)
- Related Feature: [#356](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/356)
- Retains the runtime boundary in [ADR-0006](0006-packaging-versioning-release-policy.md)

## Context

The current [package metadata](../../pyproject.toml) sets `Requires-Python` to
`>=3.13`. The documented and tested release matrix covers CPython 3.13 and
3.14. The open-ended metadata bound does not establish support for a future
interpreter, a free-threaded build, or an alternative implementation.

### Consumer evidence

- **TKSBrokerAPI.** At `b963c54039f013d432220186ae35a22359c5a773`, the
  [package declaration](https://github.com/Fuzzy-Technologies/TKSBrokerAPI/blob/b963c54039f013d432220186ae35a22359c5a773/setup.py)
  permits Python 3.9 and later. The
  [container recipe](https://github.com/Fuzzy-Technologies/TKSBrokerAPI/blob/b963c54039f013d432220186ae35a22359c5a773/deploy/Dockerfile)
  specifies Python 3.11. Its
  [requirements](https://github.com/Fuzzy-Technologies/TKSBrokerAPI/blob/b963c54039f013d432220186ae35a22359c5a773/requirements.txt)
  permit FuzzyRoutines 1.0.3 and later, subject to resolver compatibility.
  FuzzyRoutines 2.x requires a newer interpreter than the container recipe
  supplies. Deployment versions and migration results on either supported
  Python remain unknown.
- **FuzzyRoutines public TKSBrokerAPI replay.** The
  [pinned replay](../performance/public-consumer-batch-replay.md) ran on
  CPython 3.14.8 with NumPy 2.3.5 and matched all 30 upstream expected
  labels and rounded percentages. It exercises extracted test inputs.
  Production runtime and application-level behavior remain unknown.
- **Private FMA and robot consumers.** The
  [migration record](../migration/consumer-scale-boundary.md) identifies
  the integration gap. Runtime versions, dependency locks, and
  application-level results are unavailable.
- **FuzzyClassificator lineage.** The
  [consumer inventory](../compatibility/legacy-consumers.md) records
  historical API use. Runtime versions, current maintenance, and
  installation evidence remain unknown.

## Language and dependency constraints

- The package uses [PEP 695](https://peps.python.org/pep-0695/) type alias and
  type-parameter syntax, including in [membership](../../fuzzyroutines/membership.py)
  and [inference](../../fuzzyroutines/inference.py). Python 3.11 and earlier
  cannot parse those modules. Lowering metadata to accommodate the
  container recipe would require source and typing changes as well as
  application-level testing.
- On the reviewed base `81992dddd8417588072d60ce2c03e0b94a2a9f88`,
  CPython 3.12.14 compiled all 24 package files and passed a narrow
  dependency-free source check. CPython 3.13.17 passed the same source
  check. The check constructs the modern historical scale, imports the
  historical facade, classifies 0.5 as `Med`, and confirms that the imports
  leave NumPy unloaded. A source smoke does not exercise wheel installation,
  the full mathematical and compatibility gates, or consumer environments.
- An offline wheel built from that base with setuptools 84.0.0 retained
  `Requires-Python: >=3.13`. A standard pip dry-run on CPython 3.12.14
  rejected the wheel on this requirement. A clean offline install on
  CPython 3.13.17 passed the same scalar smoke from outside the checkout.
- The scalar package declares no mandatory runtime dependencies. The optional
  NumPy floor is 2.3.5, whose [upstream release notes](https://numpy.org/doc/stable/release/2.3.5-notes.html)
  include Python 3.12. The minimum alone does not establish coverage for the
  resolver-selected version, wheels on every platform, typing, or development
  and documentation tooling.
- The [2.1 release evidence](../audits/2026-10-19-release-acceptance.md) records
  isolated builds and installs on both supported Python versions. This
  historical evidence identifies working release gates. A 2.2 candidate
  needs its own results.

## Decision

Keep CPython 3.13 and 3.14 as the supported 2.2 matrix and retain
`Requires-Python >=3.13`. The historical Python 3.11 consumer recipe and the
CPython 3.12 source smoke do not justify changing either boundary. Maintain
the historical public API and scale semantics in accordance with
[ADR-0001](0001-backward-compatibility-contract.md) and
[ADR-0016](0016-linguistic-encodings-and-historical-preset.md).

A separate matrix expansion proposal should identify a maintained consumer
with an exact interpreter, platform, and dependency lock that requires the
new cell. Record isolated sdist and wheel builds and installs, the base and
optional-dependency matrices, strict typing, deterministic scalar and
historical-scale tests, and a reproducible consumer integration run. Review
those results before changing metadata, classifiers, documentation, or CI.

### CPython 3.15 reassessment on 2026-12-22

[Task #471](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/471)
keeps 3.15 experimental. The current
[consumer metadata](https://github.com/Fuzzy-Technologies/TKSBrokerAPI/blob/aff953060b856d6aaaa820f56c7c9f2a917257e8/pyproject.toml)
requires Python 3.14 or later. Its [container](https://github.com/Fuzzy-Technologies/TKSBrokerAPI/blob/aff953060b856d6aaaa820f56c7c9f2a917257e8/deploy/Dockerfile)
uses 3.14-slim and its [requirements](https://github.com/Fuzzy-Technologies/TKSBrokerAPI/blob/aff953060b856d6aaaa820f56c7c9f2a917257e8/requirements.txt)
select FuzzyRoutines 2.1.0 or later within 2.x. This supersedes the older
deployment recipe above. The production lock and interpreter remain unknown.

On Linux x86-64, [develop at d14c5d4](https://github.com/Fuzzy-Technologies/FuzzyRoutines/commit/d14c5d4f40decc32588c64714f78d152c9dc46ce)
still builds with metadata version 2.1.0. CPython 3.13.18, 3.14.11 and 3.15.3
produced identical wheels. The sdist gzip bytes differed on 3.15 while
the decompressed tar streams matched. Run the locked build with
`python -m tools.reproducible_artifacts --output-directory dist`.
Install each distribution separately in a fresh environment, run
`python -I -m pip check` and exercise the historical scale, Mamdani and
Sugeno probes outside the repository. Repeat the wheel install with
`--only-binary=:all:` for each of the five optional cases below.

- Core wheel and sdist, JSON config, YAML, resolver-selected NumPy 2.5.5
  and all three extras together passed on all three interpreters.
  Config used jsonschema 4.26.0 and referencing 0.37.0. YAML used PyYAML 6.0.5.
- The NumPy 2.3.5 minimum installed on 3.13 and 3.14. It had no usable
  binary on 3.15. A wheel-only dependency check on that interpreter also
  rejected the plotting lock at NumPy 2.3.5 and the documentation lock at
  MarkupSafe 3.0.3. Source builds of these dependencies were not evaluated.
- All three interpreters passed the four installed consumer typing checks
  with the pinned typing dependencies and `python -m tools.typecheck --installed`.
- On 3.15 the locked source typing check passed for 33 modules. The full
  test runner recorded 2,019 passes, six failures and 15 skips. All six
  failures were agent recipe tests encountering the 3.13/3.14 version
  guard. Keep this guard while support is under evaluation.

Recheck interpreter-specific minimums and documentation pins, then run the
installed typing and full documentation gates with a real 2.2 candidate.
Windows and macOS on 3.15, optional research dependencies, and the final
consumer replay are still unverified. Do not expand classifiers or the
supported CI matrix until those results have been reviewed.

### Installed candidate comparison on 2026-12-26

Keep CPython 3.15 **experimental**. The Linux x86-64 comparison used
[116c1e13](https://github.com/Fuzzy-Technologies/FuzzyRoutines/commit/116c1e1327d7e4e41778961cbeb5f84974ab0b83)
with the [recorded distribution hashes](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/432#issuecomment-8095354118).
On 3.13.5, 3.14.11 and 3.15.3, both installation paths passed dependency
checks, scalar and historical comparisons, the weak-winner and portable
workflow examples, CLI, headless output and optional transformer checks.
Current wheels for NumPy 2.5.5 and scikit-learn 1.10.0 worked across all
three interpreters.

On 3.15, binary resolution still failed for NumPy 2.3.5, scikit-learn 1.8.0
and the documentation pin MarkupSafe 3.0.3. The example interpreter guard
correctly exited with status 2. The locked build reproduced the wheel
and the uncompressed source archive. Gzip output differed across versions.
No dependency pins or classifiers change. Revisit the minimum versions,
rebuild the full documentation and repeat installed and regression gates
on Linux, Windows and macOS before promoting 3.15. Research environments
and deployment-specific locks remain outside this result.

## Reproduce the source check

Run from the reviewed checkout under each interpreter. This checks source
behavior only and does not require a package install.

```bash
python - <<'PY'
import sys
from pathlib import Path

from fuzzyroutines import CreateUniversalFuzzyScale
from fuzzyroutines.FuzzyRoutines import UniversalFuzzyScale

paths = sorted(Path("fuzzyroutines").rglob("*.py"))
for path in paths:
    compile(path.read_bytes(), str(path), "exec")

assert CreateUniversalFuzzyScale().terms
assert UniversalFuzzyScale().Fuzzy(0.5)["name"] == "Med"
assert "numpy" not in sys.modules
print(sys.version.split()[0], len(paths))
PY
```

For an equivalent installed check, run the import and assertions from
outside the checkout with the supported interpreter in a clean environment.
On 3.12, `python -m pip install --no-index --no-deps --dry-run <wheel>`
checks the declared floor without modifying the environment.
