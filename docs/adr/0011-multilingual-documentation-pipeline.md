<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0011: Multilingual Documentation Pipeline

- Status: Accepted on merge
- Date: 2026-09-18
- Related planning task: #205
- Depends on: [ADR-0010](0010-api-documentation-architecture.md)
- Detailed contract: [Multilingual documentation architecture](../architecture/multilingual-documentation-pipeline.md)
- Supersedes: none

## Context

FuzzyRoutines publishes English documentation and a reviewed Russian adaptation
without placing translated docstrings in Python source or allowing translations
to remain silently current after the English contract changes. The selected
MkDocs, Material, mkdocstrings-python, and Griffe stack in ADR-0010 provides the
static-discovery and site-generation foundation, but it does not define
translation identity, review state, drift detection, or fallback behavior.

The pipeline must preserve several invariants:

- English source docstrings and English Markdown are canonical;
- translated prose is native editorial content, not a mechanical replacement
  of English words;
- mathematical claims, formulas, examples, and terminology receive human
  subject-matter review;
- every translation is bound to the exact English source revision it reviewed;
- missing or stale translations are visible states, never silently published
  as current;
- the architecture can be reused by another Fuzzy Technologies Python project
  without importing FuzzyRoutines.

This ADR designs the pipeline and tracked metadata. It does not bulk-translate
existing pages, generate production sites, or select the final Pages deployment
layout reserved for Task #206.

## Decision

### Canonical language and locale keys

English is the canonical source and default publication language. The active
publication locales are:

| Locale  | Language             | Role                         |
|---------|----------------------|------------------------------|
| `en`    | English              | Canonical source             |
| `ru`    | Russian              | Reviewed native translation  |

Locale keys are stable identifiers used in paths, manifests, navigation, and
search indexes. A future locale requires an explicit manifest and glossary; it
must not reuse or silently alias one of these keys.

Starting with 2.2, publication generates routes for English and Russian. A
locale removed from the inventory has no generated pages or redirects. Tagged
release sources preserve the documentation published with those releases.

### Source and translation ownership

Canonical inputs remain:

- English Google-style docstrings and Python annotations in the installed
  package;
- English Markdown pages in the production documentation source;
- stable identifiers, manifests, locale glossaries, and reviewed translations;
- MkDocs configuration, theme assets, and pinned documentation dependencies.

The Russian adaptation lives outside Python source. Generated HTML,
generated search indexes, and generated fallback pages remain disposable build
outputs under `_build/` and are never edited or committed.

### Shared scientific figures

Scientific figures use one canonical SVG set with English text inside the
images: titles, axis labels, legends, annotations, and units. English and Russian
documentation reuse these same bytes. There are no
translated SVG variants or separate generation runs per locale.

Captions, surrounding explanations, and descriptive Markdown alternatives are
translated and reviewed with their pages. They explain the English labels and
give the numerical conclusions without requiring the reader to see the image.
Locale builds may copy the canonical files into their output directories; the
rendered-language parity gate must verify that those copies match the source.
English text embedded in a shared figure is intentional, not a missing prose
translation. Scientific accuracy remains subject to the same review rules.

### Stable identity

Every translatable unit has one permanent ASCII identifier:

- narrative pages use `page:<hierarchical-id>`, for example
  `page:mathematics.fuzzy-set.operations`;
- public API symbols use their fully qualified Python name prefixed with
  `symbol:`, for example
  `symbol:fuzzyroutines.fuzzysets.ScalarFuzzySet`;
- terminology entries use `concept:<hierarchical-id>`, for example
  `concept:fuzzy-set.positive-support`.

Task #297 extends the inventory with `module:<qualified-module-name>` for
module-level English docstrings, including the package root. These are separate
documentation units, not additional callable API symbols. Projects opt in with
`includeModuleDocstrings = true`. Module overviews then receive the same source
hash, translation, and human-review requirements as pages and symbol bodies;
they cannot silently remain English inside a translated API page. This also
binds overview-only source edits without changing executable-example counts.

Identifiers survive file moves, title edits, translated headings, and URL
changes. Identifiers are never translated or recycled for a different concept.
Qualified Python symbol names follow actual compatibility decisions: a rename
creates a new symbol identifier and the old identifier remains as an alias or
retired record rather than being rewritten in translation history.

### Hash-bound translation state

Each page, symbol or opted-in module unit records a SHA-256 hash of a deterministic canonical
English payload. The payload includes schema version, stable identifier, unit
kind, public signature when applicable, and newline-normalized English content.
The exact serialization is defined in the detailed contract.

A translation manifest records the English `sourceHash` it reviewed. A
translation is current only when:

1. its recorded source hash equals the freshly computed English source hash;
2. its state is `approved`;
3. its required approval records identify the reviewers authorized below and bind
   the same source and translation hashes;
4. required terminology and executable-example checks pass.

Any English change creates a hash mismatch and deterministically changes the
translation state to `stale`. Editing a translation does not update its reviewed
source hash automatically.

### Manifests, glossaries, and review

One project manifest declares project-neutral inputs and supported locales. One
unit manifest records stable IDs, canonical sources, translation paths, hashes,
states, and review evidence. Locale glossaries bind stable concept IDs to
preferred terms, disallowed ambiguous alternatives, context, and authoritative
references.

Allowed translation states are `missing`, `draft`, `review`, `approved`,
`stale`, and `retired`. Automation may compute `missing` and `stale`, but it may
not grant `approved`. The scoped delegations below require an actual review.

Every approved translation requires editorial review. Units containing
mathematical claims, formulas, numerical tolerances, parameter semantics, or
executable examples additionally require a human mathematical/technical
reviewer by default. Machine translation or AI drafting alone is never review
evidence. A maintainer delegation is limited to the exact pairs, reviewer
and roles in its release record. Earlier decisions, including the
[2.1 acceptance](../audits/2026-10-19-release-acceptance.md), retain their
original scope.

### Scoped maintainer delegation for Russian 2.3

On 2026-12-30 Timur Gilmullin delegated editorial and mathematical
review of Russian 2.3 pairs to separate AI reviewers. The delegation is
limited to pairs actually read and accepted in both roles. Each reviewer
must be independent of the author. Record both hashes, role, AI identity
and UTC time in the [unit manifest](../i18n/units.toml). A change to either
text requires fresh review. These records do not represent personal review
by the maintainer. Both [release readings](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/572)
remain separate. This does not authorize a merge, upload or publication.

### Scoped maintainer delegation for Russian 2.2.0

On 2026-12-28 Timur Gilmullin delegated scientific, technical and editorial
acceptance of the Russian adaptation to AIna-Dev for FuzzyRoutines 2.2.0
([release task #434](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/434)).
This exception to human review covers the 135 original `ru` pairs in the
[acceptance record](../audits/2026-12-28-ru-2.2-acceptance.md) and the 31
pairs reviewed afresh in its [terminology supplement](../audits/2026-12-28-ru-2.2-acceptance.md#terminology-supplement).
The maintainer selected “носитель нечёткого множества” for `positiveSupport`.
The supplement replaces five of the original pairs and 26 earlier approvals.
The [table alignment review](../audits/2026-12-28-ru-2.2-acceptance.md#table-alignment-review)
covers only the three replacement pairs after Markdown formatting.
AIna-Dev is recorded as AI in both required roles for each unit. These records
do not assert personal review by the maintainer or two independent sign-offs.

The English contract, role requirements, timestamps, both hashes, protected
content and executable checks remain mandatory. Refer disputed wording or
ambiguous technical meaning to the maintainer before accepting the unit.
A change to either text requires fresh review. This grants no authority to
merge, publish, accept future pairs or activate another locale.

### Scoped review of Russian installation changes for 2.2.339

Timur Gilmullin authorized AIna-Dev (AI) to review the 11 changed EN/RU
guide pairs for publication of 2.2.339. The [publication supplement](../audits/2026-12-28-ru-2.2-acceptance.md#publication-of-22339)
identifies the exact pairs and records the editorial and mathematical/technical
checks. The same reviewer performed both roles. Any subsequent change to a
pair requires fresh review. This exception grants no future approval.

### Scoped maintainer delegation for zh-CN 2.0.0

This historical record concerns a retired locale.
On 2026-10-10, maintainer Timur Gilmullin explicitly delegated the Chinese
scientific and editorial acceptance of FuzzyRoutines 2.0.0 to AIna-Dev. For
**only the 258 zh-CN source/translation hash pairs** in the
[delegated acceptance record](../audits/2026-10-10-chinese-delegated-acceptance.md),
AIna-Dev may satisfy the existing editorial and mathematical/technical roles.
The reviewer is recorded explicitly as AI; this does not represent a human or
native-speaker review. The same AI performed both roles, without claiming
independent reviewers. This exception supersedes the human-only sentences above
solely for those recorded pairs and that release. The same existing delegation
also covers the **one newly reviewed UFS hash pair** recorded in the
[post-PR #310 supplement](../audits/2026-10-10-chinese-delegated-acceptance.md#fresh-universal-fuzzy-scale-application-review-after-pr-310),
which explicitly supersedes that unit's historical pair after fresh scientific
and editorial review. No other changed or future pair is approved implicitly.

All existing role, timestamp, canonical-hash, translation-hash, protected-content
and release validations remain mandatory. Russian approval, other projects,
future changed translations and publication authorization are outside this
exception. Ordinary machine translation remains draft preparation; no generic
automatic approval is introduced.

### Locale builds, navigation, search, and fallback

The static site is built once per locale from the same stable page inventory.
Each locale has its own navigation and search index. Locale switchers resolve by
stable page ID or symbol ID, not by translating URLs heuristically.

Missing, draft, review, or stale content is not presented as a current
translation. The locale route renders an explicit fallback page or fragment
that identifies its state and links to the canonical English unit. English
fallback text is marked as English and excluded from the localized search index
where the generator supports fragment exclusion. Navigation never points to a
nonexistent page, and fallback never masquerades as translated content.

### Reuse boundary

The pipeline contract accepts project name, package names, source roots,
locales, site paths, branding assets, and glossary locations as configuration.
Drift detection operates on Markdown and statically discovered Python symbols;
it does not import FuzzyRoutines or depend on fuzzy mathematics. Reusable
implementation and templates belong to Task #207 after the FuzzyRoutines
pipeline has passed its own build and drift gates.

## Consequences

- Canonical English remains close to code and mathematical source material.
- Locale content can evolve editorially without duplicating Python docstrings.
- Hash mismatches make translation debt measurable and fail closed.
- Stable IDs allow file moves and localized titles without breaking locale
  relationships.
- Separate locale indexes prevent Russian and English search results
  from becoming one ambiguous corpus.
- Human mathematical review adds deliberate latency but prevents fluent text
  from being mistaken for validated mathematics.
- Manifests and glossaries add maintained metadata. Task #204 established the
  English API inventory and documentation gates; Task #255 implements locale
  manifests, glossaries, review-state validation, and source-hash drift gates
  before translations can be approved.
- Tasks #203, #204, and #206 establish canonical English generation, English
  quality gates, and Pages publication with honest reserved-locale fallbacks.

## Rejected alternatives

### Translate Python docstrings in place

This would make source files multilingual, duplicate API contracts, complicate
static discovery, and make one language appear authoritative per checkout.

### Use paths or translated titles as identity

Paths and titles change during information-architecture and editorial work.
Binding translations to them would create false deletions and accidental
cross-language mismatches.

### Store translations without source hashes

Timestamps and Git history show when files changed, not whether a translator
reviewed the current English contract. Hash binding is deterministic and can be
checked offline.

### Publish stale translations until someone notices

An apparently complete but obsolete mathematical page is more dangerous than
an explicit English fallback. Stale content must be labelled and excluded from
the current translated corpus.

### Treat machine translation as approval

Language fluency does not prove mathematical correctness, parameter semantics,
or numerical validity. Automated assistance can accelerate drafts but cannot
replace accountable human review.

## Acceptance and supersession

This ADR is **Accepted**. Changes to the canonical language, stable-identity
rules, hash contract, approval model, or fallback semantics require a
superseding ADR. Concrete build tooling may be implemented by later Tasks
without superseding this decision when it preserves these invariants.
