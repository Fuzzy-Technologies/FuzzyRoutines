<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Packaging and release notes

## Published baseline and development builds

The published stable package is [FuzzyRoutines 2.1.0](https://pypi.org/project/fuzzyroutines/2.1.0/).
The [production record](audits/2026-10-19-2.1-production-acceptance.md)
identifies its tag, distribution hashes and clean-install checks.
Local and pull-request builds read `2.2.dev0` from `pyproject.toml`.
The [release workflow](trusted-publishing-runbook.md) stamps `2.2.devN` for
`develop` and `2.2.N` for `master`, where `N` is `github.run_number` from
`.github/workflows/release-pypi.yml`. For [2.2 qualification](release-notes-2.2.0.md),
use the matching wheel or source distribution and record its commit and SHA-256.

The [version decision](release-version-decision.md) records why `2.0.0` was the
first stable modernization release under ADR-0006, based on the CPython support
floor and observed helper-import changes. Every subsequent release requires
its own exact-candidate evidence and maintainer approval. See the [development changelog](../CHANGELOG.md) and
[1.0.3 migration notes](migration/1.0.3-to-2.0.0.md) for user-visible impact.

- The package supports CPython 3.13 and 3.14.
- `setuptools.build_meta` is the build backend.
- Package metadata uses the SPDX expression `Apache-2.0`; both `LICENSE` and
  `NOTICE` are included in source and wheel distributions.
- `setup.py` remains only as a legacy command-line compatibility shim; it owns
  neither package metadata nor versioning.
- Routine CI must build and install artifacts but cannot publish a release.
- The former Travis deployment configuration was retired after the protected
  Trusted Publishing replacement was verified under Task #46.
- Any future numerical dependency must support the declared CPython matrix;
  legacy interpreter compatibility is not a dependency-selection constraint.

### Local verification

Ordinary PEP 517 builds remain supported. To reproduce the CI candidates for a
committed source revision, use a new environment with the checked-in build
requirements and a new output directory:

```bash
python -m pip install -r requirements-build.txt
python -m tools.reproducible_artifacts --output-directory dist
(cd dist && sha256sum --check SHA256SUMS)
python -m pip install --force-reinstall dist/fuzzyroutines-*.whl
python -c "from fuzzyroutines.FuzzyRoutines import MFunction; print(MFunction('triangle', a=0, b=1, c=0.5))"
python -m tools.check_license_headers
```

The comparison command builds the current **Git HEAD**, so uncommitted changes
are excluded. To reproduce a numbered branch build, check out its exact commit
and supply the original run number and branch ref. For example, run 123 on
`develop` produces `2.2.dev123`:

```bash
python -m tools.reproducible_artifacts --output-directory dist --build-number 123 --build-ref refs/heads/develop
```

Use `refs/heads/master` for a `master` run. The stamp applies only to the Git
exports that feed the two builds. The checkout keeps its local version.
To test these distributions, run
`python tools/verify_installed_platform.py --artifacts dist --output smoke.json`.
The historical benchmark evidence tool still expects the separate
`package-build-install.yml` artifacts and their original PR provenance.

Use a new output directory to preserve previous build evidence. Development
runs may use focused tests. Full builds, clean-install checks, and regressions
run in pull-request CI.

### Artifact byte reproducibility

Task #278 addresses the source archive timestamp difference found by the M6
packaging audit. `SOURCE_DATE_EPOCH` alone makes setuptools wheels reproducible,
but upstream setuptools does not normalize every sdist tar member and gzip
timestamp. The backend remains `setuptools.build_meta` under ADR-0006. A narrow
`sdist` command extension writes the prepared source tree directly with stable
timestamps, owner fields, permissions, member order, and an unnamed gzip header.
It preserves payload bytes and executable files. There is no archive rewriting
after the build. The extension is included in the source distribution, so a
wheel can also be built from the sdist without a Git checkout.

Both the package and protected release workflows use `requirements-build.txt`
and the same comparison command. They export the source revision into two new
directories, deliberately vary source filesystem timestamps, and build a wheel
and sdist independently in the active locked build environment. The source epoch
is the Git commit timestamp. Artifact names and SHA-256 hashes must agree before
any candidates are selected. The first build's unchanged bytes then pass through
the existing clean-install checks; the protected release uses those same bytes
for provenance and publication.

`dist/reproducibility.json` records the source revision, source epoch, interpreter,
platform, build tool versions, two source timestamp offsets, and both hashes for
each distribution. `SHA256SUMS` hashes only distributions; the JSON report and
source revision are evidence files. A mismatch fails CI and blocks publication.

This is a promise for the same source, source epoch, resolved version,
interpreter, platform, and locked build tools. Hash equality across
different Python or tool versions is not required. These CI builds share a controlled tool environment; they do not
claim that operating systems or future dependency releases are interchangeable.
An ordinary build without `SOURCE_DATE_EPOCH` retains upstream setuptools
behavior and makes no byte reproducibility claim. Set an explicit source epoch
when building manually with `python -m build`; malformed values fail the sdist
command instead of falling back to wall-clock timestamps.

The upstream limitation and supported command customization are documented in
[setuptools issue #2133](https://github.com/pypa/setuptools/issues/2133) and the
[setuptools extension guide](https://setuptools.pypa.io/en/latest/userguide/extension.html).

The protected publication mechanics and required manual platform configuration
are defined in the [PyPI Trusted Publishing runbook](trusted-publishing-runbook.md).
Routine CI still cannot publish artifacts. A production release additionally
requires the complete human-reviewed readiness checklist, a protected annotated
tag, and approval through the `pypi` GitHub environment.
