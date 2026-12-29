<!--
SPDX-FileCopyrightText: 2019-2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# FuzzyRoutines Changelog

FuzzyRoutines Changelog — a chronological record of features, mathematical
corrections, compatibility boundaries, tooling, and release-relevant evidence.
The [development protocol](docs/development-evidence-protocol.md#10-changelog-contract)
defines the shared Fuzzy Technologies format.

# Major 2

Major 2 modernizes FuzzyRoutines with explicit mathematical contracts and a
focused modern API while preserving protected historical calls. The CPython
floor and helper-import changes justify the
[selected stable target](docs/release-version-decision.md).

## Minor 2.2

### Patch 339 — v2.2.339 — 2026-12-29

#### Digest

Published [FuzzyRoutines 2.2.339](https://pypi.org/project/fuzzyroutines/2.2.339/)
from [build 339](https://github.com/Fuzzy-Technologies/FuzzyRoutines/actions/runs/52484839217).
This release brings project files, CLI evaluation, scientific plots, rule
diagnostics and Sugeno batches to CPython 3.13 and 3.14.

#### Fixed

- Run the Git Bash tests with the selected Python interpreter and keep
  archive test paths within the Windows path limit.

#### Changed

- Updated online installation commands and citation metadata after
  [qualification](docs/release-readiness.md). The published files retain
  their verified hashes.

### Patch 0 — v2.2.dev0 — 2026-12-28

#### Digest

Prepared on 28 December for final testing. The published stable release
remains 2.1.0. The 2.2 line combines portable projects, a command-line
calculator, scientific plots, rule diagnostics and reusable batch workflows.
See the [English](docs/release-notes-2.2.0.md) and
[Russian](docs/release-notes-2.2.0.ru.md) testing guides for examples and limits.

#### Added

- Define versioned JSON or YAML projects, validate readable rules and
  replay saved evaluations with explanations. Compose named outputs in
  a separate JSON document.
- Build linear and trapezoidal scales or define membership curves by
  points. Fit quantile partitions on training observations and reuse
  them in optional scikit-learn pipelines.
- Inspect rule conflicts, uncovered samples and directional reversals.
  Export curves, observed grades, alpha cuts and response figures.
- Evaluate Sugeno batches with explicit NumPy support. Use the bundled
  English and Russian guides and the compact API lookup offline.

#### Fixed

- Continuous intervals, continuous regions and discrete regions now
  compare and hash coordinates by exact value. A NumPy float at `2**53`
  and the integer `2**53 + 1` remain distinct dictionary keys.
- Windows checkouts preserve wheel member names, reproducible archive
  ordering and LF output for the scale comparison and agent SVG. The
  Sugeno benchmark reports unknown physical memory when the operating
  system does not expose it.

#### Changed

- Release workflow runs build `2.2.devN` from `develop` and `2.2.N` from
  `master`, where `N` is the workflow run number. An annotated release tag
  uses the version and commit from a successful `master` build. Local and
  pull-request builds use `2.2.dev0`.
- Active guides and reference builds cover English and Russian.
  The historical Universal Fuzzy Scale and its selection policy remain
  available without migration.

## Minor 2.1

### Patch 0 — v2.1.0 — 2026-10-19

#### Digest

Published on PyPI and GitHub on 19 October 2026. This release brings agent
onboarding, historical scale factories, explicit linguistic encoding, fuzzy-rule
inference, optional NumPy batches and neural examples. The
[production acceptance](docs/audits/2026-10-19-2.1-production-acceptance.md)
records the annotated tag, approved source, reproducible artifacts and verified
PyPI installations on CPython 3.13 and 3.14.

#### Added

- An optional CPU neural example compares raw, label-centroid and membership
  inputs, with held-out evaluation and a separate membership-output task.
  Pinned training dependencies, recorded experiments and reproducible
  scientific figures accompany the English, Russian and Chinese guides.
- A bounded differentiable Sugeno research prototype checks scalar parity
  and gradients and compares shared-data baselines. Its recorded tradeoffs
  support keeping tensor APIs outside the 2.1 public package; Torch remains
  an optional repository dependency.

- Typed scalar Mamdani and zero/first-order Sugeno rule inference with explicit
  logical operators, rule weights, output policies and immutable traces.
  English, Russian and Simplified Chinese worked examples include reproducible
  stage plots, analytical reference values and explicit no-fire/error behavior.

- A pinned public consumer migration fixture separates membership, label,
  centroid and normalized-output changes across historical and modern releases.
  Installed-candidate checks enforce the published 2.0 boundary while explicitly
  recording that private FMA/robot application migration is still unverified.

- A version-pinned agent quick start in English, Russian and Simplified Chinese,
  a standalone compute/plot recipe with independent mathematical checks, and
  machine-readable inputs, policies, results and execution evidence. The recipe
  also runs against the published 2.0.0 baseline without a repository checkout.
- An immutable modern factory preserves the historical Universal Fuzzy Scale's
  coefficients, term order, selection policy and per-term centroid windows.
- `LinguisticCodec` explicitly encodes labels or full memberships and decodes
  predictions. Its grade-weighted representatives preserve meaningful small
  contributions. A worked example and reproducible graph explain why averaging
  representatives differs from the centroid of an aggregated fuzzy set.
- Explicit optional NumPy batches evaluate built-in membership functions and
  linguistic scales with scalar selection policies, copied arrays and complete
  membership evidence. The default scalar installation remains dependency-free;
  NumPy is installed only through the `numpy` extra.
- Reproducible performance records distinguish synthetic batches from 30 pinned
  public consumer test replays. Paired timing samples and measured resource
  costs feed the figures; neither dataset establishes private application
  throughput or an automatic backend-switching threshold.

#### Changed

- The README opens with installation and a complete runnable example, then
  gives short human/agent routes to the appropriate versioned documentation.
- Russian inference and integration documentation uses reviewed scientific
  terminology, with university sources and explanatory Mamdani/Sugeno figures.
- NumPy first/last tie selection avoids cumulative integer scans while
  preserving complete grades, masks and public result validation.

#### Fixed

- Polynomial centroid integration preserves distinct rational coordinates and
  avoids cancellation on narrow clipped windows. Exact independent references
  cover every polynomial branch and retain centroid containment.
- README documentation links also work from PyPI; candidate NumPy instructions
  install and verify the intended wheel before using the new API. Rendered
  acceptance now covers the new scientific and agent pages in every locale.
- Mamdani centroid integration retains built-in consequent geometry, including
  narrow and disjoint supports, and enforces global estimated-error targets.
- Bounded polynomial centroids recover representable coordinates when their
  intermediate moments underflow or overflow. Sugeno preserves tiny normalized
  strengths with rational arithmetic where necessary; a positive weighted rule
  firing that underflows raises `NumericalError` rather than appearing unfired.

#### Release process

- Completed isolated development and review against the published 2.0.0 baseline,
  maintainer-approved promotion to `master`, protected OIDC publication and
  post-publication byte/hash and clean-install checks on both supported Pythons.

## Minor 2.0

### Patch 0 — v2.0.0 — 2026-10-10

#### Digest

- Modernized scalar fuzzy mathematics with explicit typed APIs, protected
  historical calls, and reproducible package/documentation evidence.
- Added complete English, Russian and Simplified Chinese documentation,
  practical scenarios, and a reconstruction of the historical Universal Fuzzy
  Scale with graphs and cybersecurity/risk applications.

Existing users should read the
[1.0.3 migration notes](docs/migration/1.0.3-to-2.0.0.md).

#### Added

- A corporate-styled product page and API theme use locally hosted Fira Code,
  compact headings and the shared Fuzzy Technologies palette. The quick start
  includes executable code, expected output and clipboard controls. Images
  expand in an accessible in-page viewer; pinned MathJax renders formulas as SVG.

- A dedicated Universal Fuzzy Scale guide preserves the five historical
  levels, coefficients and raw membership curves, reconstructs them with the
  modern API, and verifies grade/classification parity on 1001 coordinates.
  The comparison plot, boundary cases and tie-policy notes are included in
  English, Russian and Simplified Chinese.
- Three-language documentation rendering from the installed package, shared
  English-labelled figures, stable page routes, and source-bound API fragments.
  Include mathematical and migration chapters in the required locale corpus.
  All 258 units per locale have current hash-bound acceptance: maintainer
  acceptance for Russian and explicitly delegated AI scientific/editorial
  acceptance for Chinese, recorded under ADR-0011.
- Protected PyPI publication is followed by actual wheel/sdist byte comparison
  with approved CI candidates, hash-pinned clean installation from the public
  index, and installed examples on both supported Python versions. PR and
  manual dry runs cannot reach publication or this post-publication matrix.

- Canonical English quick start and nine worked scenarios explain physical
  inputs, model assumptions, intermediate grades, policy choices, exact versus
  sampled results, and independently verified area moments. Eleven reproducible
  SVG figures and a membership gallery accompany the calculations; plotting
  dependencies remain documentation-only. Clean-install CI executes every
  canonical English Python snippet and the complete scenario script. Independent
  plot tests check curve data, markers, bars, and rational centroid moments;
  EN/RU/zh-CN share English-labelled SVGs with localized explanatory text.
- A public example index connects all 193 inventoried symbols to 31 standalone
  Python blocks, including result fields, historical methods, error categories
  and typing contracts. Installed wheel/sdist CI checks actual execution and
  canonical root aliases rather than counting imports. Result-record recipes,
  three computation diagrams and an SVG comparing conjunction/disjunction
  complete the canonical English example routes; scientific curve tests now
  check 36 plotted curves against independent references.
- Curated modern root exports provide immutable membership factories and a
  structural custom-callable protocol, explicit continuous/discrete universes,
  numerical integration domains, immutable scalar sets, and scalar policies.
- Set operations include complement, intersection, union, and directed
  difference. Derived properties, alpha-cuts, relations, exact height and
  normalization preserve distinct exact and sampled evidence contracts.
- `Centroid` exposes an explicit integration domain and numerical policy.
  Linguistic terms and ordered scales provide structured lookup, membership scores,
  confidence, explicit no-match/tie policies, and sampled scale diagnostics.
- `fuzzyroutines.exceptions` exposes modern input, domain, and numerical
  error categories. Error names are available through that explicit module;
  the [API inventory](docs/public-api-documentation-inventory.md) records the
  current root surface.
- Inline modern annotations and the `py.typed` marker provide a strict typing
  contract for root and focused imports. Static consumers exercise custom
  callbacks, policy families, immutable results, and return types against both
  source and clean installed wheels on the supported CPython versions.
- Alice project artwork appears in the README and API documentation; the
  compact project sign remains available for package and small-icon contexts.
- Every test declaration now documents its invariant or fixture boundary.
  The existing documentation gate checks modules, classes, methods and nested
  helpers statically, including callbacks and asynchronous functions.

See [PR #273](https://github.com/Fuzzy-Technologies/FuzzyRoutines/pull/273)
for export curation and the
[historical-to-modern guide](docs/migration/historical-to-modern.md) for
supported operation-by-operation migration.

#### Fixed

- Task-closing automation reads standalone completion directives only. Context
  references, negated prose and Markdown examples cannot prematurely close
  unfinished release tasks after a merge.

- The process test runner counts collection-level skipped modules once across
  parallel/serial phases. Optional retained JUnit evidence supports an exact
  sequential/process test-identity comparison; new CI measures line and branch
  coverage for every mathematical module on both supported Python versions.

- Scalar operators reject non-finite, Boolean, non-numeric, and out-of-range
  fuzzy degrees; valid grades lie in `[0, 1]`. Built-in membership coordinates
  must be finite non-Boolean real scalars and may lie outside `[0, 1]`.
  Invalid inputs no longer return silent sentinels or fallback zero;
  composition validates every operand and rejects empty input and unknown
  families.
- Membership construction and replacement require exact finite parameter
  sets and valid family geometry. Bell evaluation no longer mutates its
  parameter mapping. `FuzzyNOT` requires `alpha` in `(0, 1)`;
  `FuzzyNOTParabolic` uses the analytical branch for `[1/4, 3/4]` instead of
  an epsilon-driven scan.
- `FuzzySet.Defuz()` and `defuzValue` use current membership parameters and
  integration bounds. Centroid evaluation uses analytical moments where
  supported and deterministic adaptive quadrature elsewhere; zero area and
  unresolved convergence fail explicitly. Historical zero-area failure is now
  `ValueError` rather than indirect `ZeroDivisionError`. Retained `MFunction.accuracy` no
  longer controls centroid execution.
- Scale validation requires the necessary level fields and rejects name
  collisions under case-insensitive lookup. Historical fuzzification
  evaluates each term once; `UniversalFuzzyScale` avoids a discarded default
  construction.
- Implementation and product documentation identify analytical centroids,
  linguistic fuzzification, and modern typing as implemented capabilities
  rather than future work. Release notes retain the separate exact-candidate
  and human-approval requirements.
- A [project readiness audit](docs/audits/2026-10-05-project-audit.md) records
  source and ADR alignment, reproduced correctness findings, practical usage,
  documentation gaps, and the limits of release evidence.
- ADR-0004 explicitly preserves valid unary norm composition as the identity
  for all supported families, correcting the document's stricter operand
  count. Empty input and invalid values remain rejected; runtime formulas and
  historical signatures are unchanged.
- ADR-0013 records the existing positive float-only tie-boundary accommodation
  precisely: `math.isclose` with `rel_tol=1e-12` and `abs_tol=0` follows the
  inclusive absolute-distance check. Zero tolerance retains exact equality,
  rational/mixed comparisons receive no allowance, and the default policy is
  unchanged. This is a proposed compatibility clarification under
  [Task #281](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/281),
  not a proved numerical error bound or new global epsilon.

Merged PRs and focused regression tests are collected in the
[corrected-bug ledger](docs/compatibility/corrected-bug-ledger.md).

Merged audit follow-ups address:
[Gaussian centroid cancellation on remote intervals](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/282),
[exact rational fuzzification tie comparisons](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/283),
[analytical certificates for overridden evaluators](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/284),
and [extreme finite membership arithmetic](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/285).
The fixes are merged in
[PR #287](https://github.com/Fuzzy-Technologies/FuzzyRoutines/pull/287),
[PR #289](https://github.com/Fuzzy-Technologies/FuzzyRoutines/pull/289), and
[PR #291](https://github.com/Fuzzy-Technologies/FuzzyRoutines/pull/291).
They remain subject to verification on the final stable release candidate.

#### Changed

- CPython 3.13 is the minimum supported runtime; 3.13 and 3.14 form the
  mandatory stable CI matrix. Earlier interpreters are historical evidence.
- PEP 517/518 builds use `setuptools.build_meta` and PEP 621 metadata in
  `pyproject.toml`; `setup.py` is a compatibility shim. Wheel and source
  distribution clean-install checks replace the retired Travis build path.
- The current project-owned tree is Apache-2.0 licensed with `LICENSE`,
  `NOTICE`, SPDX metadata and provenance documentation. The immutable 1.0.3
  baseline remains MIT licensed.
- Deterministic process-based tests, JSON benchmark evidence, installed-package
  API documentation, source-link/coverage checks, and multilingual drift
  controls support review. Reserved translations are not approved translations.
- `MFunction.accuracy` and `FuzzyNOTParabolic`'s `epsilon` argument remain for
  source compatibility but no longer select the numerical algorithms.
- Project-wide naming follows the maintainer-confirmed Python standard:
  `camelCase` variables, parameters and fields, `UPPER_SNAKE_CASE` constants, and
  PascalCase functions and `test_PascalCase` tests. A repository-wide guard
  checks Python files, embedded fixtures and Markdown examples. Historical
  interfaces and external contracts remain protected; earlier development
  plateau keywords are accepted as aliases of `plateauStart`/`plateauEnd`.
  Routine local validation covers affected paths; full regression,
  documentation, typing, and package gates run in PR CI.
- Release readiness requires identical wheel and source-distribution bytes
  from independent builds of the exact candidate, with a fixed environment
  and recorded hashes, alongside clean-install evidence. Build success alone
  does not satisfy this stronger reproducibility gate. The comparison applies
  within the same Python, platform, and pinned build toolchain; archive and CI
  implementation are tracked separately in
  [Task #278](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/278).

Compatibility preserved during modernization:

- ADR-0001's historical imports, operators, classes, methods, identifiers,
  keyword meanings, and parameter order remain supported through
  `fuzzyroutines.FuzzyRoutines`.
- Historical mutable objects, complete-name uppercase lookup, returned level
  dictionary identity, and later-term ties remain available. Pickle identity
  is preserved across facade extraction, with a pre-extraction fixture.
- Modern error categories preserve applicable built-in catches; historical
  adapters retain their concrete built-in failures. See
  [PR #274](https://github.com/Fuzzy-Technologies/FuzzyRoutines/pull/274).
- No protected historical name is removed or newly deprecated by this
  development baseline.

The [compatibility guide](docs/COMPATIBILITY.md) distinguishes ADR-protected
names from the wider currently tested observed surface.

ADR-0015 selects a future optional vectorization strategy. The NumPy prototype
and measurements live outside the package; there is no public NumPy backend or
transparent cache. Executable convexity, symmetric difference, and free-threaded
CPython support remain roadmap work. No universal speed or FMA throughput claim
is made. See [PR #272](https://github.com/Fuzzy-Technologies/FuzzyRoutines/pull/272)
and the [current implementation boundary](docs/current-status.md).

#### Removed

- Historical wildcard imports exclude imported helper modules and now contain
  exactly fifteen supported functions and classes. `math` and `copy` are no
  longer facade attributes; import standard-library modules directly.
- The obsolete Travis publishing path is retired.

#### Security

- Routine PR workflows build and verify artifacts without publishing packages.
- The protected PyPI Trusted Publishing workflow and human release gate are
  documented; their presence does not mean a stable release is approved.

# Major 1

Major 1 is the historical FuzzyRoutines line. Its immutable baseline predates
modernization and retains its original MIT license.

## Minor 1.0

### Patch 3 — v1.0.3 — 2019-09-01

#### Digest

- Published the historical 1.0.3 wheel, now used with its immutable repository
  tag as the modernization comparison baseline.

The [provenance record](docs/baseline/fuzzyroutines-1.0.3-provenance.md)
records the publication date, artifact hash, MIT license, Python classifier,
and Travis build lineage. This is a provenance summary, not a reconstruction
of undocumented historical changes; the baseline remains unchanged.
