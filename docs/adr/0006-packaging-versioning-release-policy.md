<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0006: Packaging, Versioning, and Release Policy

- Status: Accepted on merge
- Date: 2026-09-14
- Related planning task: #13
- Release execution milestone: M6

## Context

FuzzyRoutines 1.0.3 is built through a Travis-coupled `setup.py` path with
dynamic CI-derived version text and historical DevOpsHQ/PyPI metadata. The
modernization release must produce reproducible wheels and source distributions
without coupling routine test CI to package publication.

The legacy release provenance is recorded in
`docs/baseline/fuzzyroutines-1.0.3-provenance.md`.

## Decision

### Build standard

The supported build interface is PEP 517/518 with a checked-in
`pyproject.toml`. The initial backend is `setuptools.build_meta`; changing
the backend requires a separate ADR.

`setup.py` may remain temporarily as a compatibility shim for legacy tooling,
but it must not be a second owner of project version or release metadata once
the PEP 517 baseline lands.

### Version ownership

Builds read the package version from PEP 621 `[project].version` in the
build tree’s `pyproject.toml`. The numbered build policy below defines the
version in exported 2.2 source trees.

- Versions comply with PEP 440.
- The first modernization development line is `2.0.0.devN`.
- The first public modernization release is `2.0.0`.
- Routine CI must build and install artifacts but must never publish them.
- A runtime `__version__` is not introduced by packaging work alone; if it
  becomes public API, it must be covered by the compatibility contract.

A release artifact and Git tag must carry the same normalized version.

### Supported Python policy

FuzzyRoutines 2.x requires **CPython 3.13 or later**. Mandatory CI verifies
each supported stable release: Python 3.13 and 3.14.

Python 3.12 and earlier are historical-baseline evidence only, not supported
v2 runtimes. The historical Python 3.6 claim remains provenance and is not a
2.x support promise. This is an intentional v2 compatibility boundary.

A future CPython prerelease (currently 3.15) may be exercised by a separate
non-blocking canary only after it is available in CI. It is not a release
promise before its final upstream release.

Free-threaded CPython is also outside the initial compatibility promise. It
must receive its own mathematical-concurrency tests and performance evidence
before it becomes a supported execution mode.

New numerical dependencies must be maintained releases that support the
required CPython matrix. The project will not constrain them for end-of-life
runtimes; the selection of a numerical backend remains a separate,
source-backed mathematical implementation decision.

Raising the floor later is an intentional compatibility change and requires
release-note and version-policy review.

### Release flow

1. A release candidate is built from `develop` or the approved release branch.
2. CI verifies tests, wheel build, sdist build, and clean-install import smoke.
3. A human approves the release version and changelog.
4. An annotated `vX.Y.Z` tag identifies the exact source.
5. The release workflow builds the tagged source, verifies artifact metadata,
   creates GitHub release evidence, and publishes through PyPI Trusted
   Publishing.
6. Artifact hashes, tag, workflow run, and GitHub release URL are recorded.

Publication is unavailable to ordinary pull-request workflows.

### Numbered builds for the 2.2 line

The checkout version is `2.2.dev0`. Pushes and manual runs on `develop` and
`master` build and verify distributions without publication. The existing
`.github/workflows/release-pypi.yml` workflow provides `github.run_number` as
`N` without an offset. Reproducible builds stamp only the Git exports with
`2.2.devN` for `develop` and `2.2.N` for `master`.

After approval, an annotated `v2.2.N` tag must identify the exact commit of
the successful `master` run numbered `N`. The tag run rebuilds using that
original number and compares both distributions with the verified `master`
artifacts. The protected tag and publishing approvals above still apply.
See the [publishing runbook](../trusted-publishing-runbook.md).

### Credentials and legacy CI

PyPI API tokens and Travis encrypted secrets are obsolete credential paths.
They must not be copied to GitHub secrets or source. The Travis deployment
configuration remains only until its replacement mechanics are verified by
Tasks #44 and #45; Task #46 then removes or disables it safely.

## Consequences

- Task #44 implements the packaging baseline on a fresh branch from
  `develop`; the existing exploratory packaging branch is evidence only and
  must be reconciled, not merged blindly.
- Task #45 verifies wheel and sdist clean installation under CPython 3.13 and
  3.14 without publication.
- Task #46 retires the old Travis deployment path only after replacement
  evidence exists.
- M6 owns actual release execution, GitHub release, and PyPI publication.

## Acceptance and supersession

This amendment becomes effective only when its review PR is approved and
merged. Any different build backend, version source, supported-Python floor,
or publication mechanism must amend or supersede this ADR before
implementation.
