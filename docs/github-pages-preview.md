<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# GitHub Pages preview

The FuzzyRoutines product page is a static site in `docs/`. It does not require Jekyll, Node.js, a CDN, or external runtime assets. The generated API reference uses the version-pinned MathJax browser asset selected by ADR-0010; API generation itself remains reproducible after dependencies are provisioned.

## Local preview

The product page shares fonts, illustration assets and the image viewer with
the generated API reference. Build and serve the complete deployment tree
below so the local preview matches production.

Run the deterministic site checks with:

```console
python -m pytest tests/test_pages_site.py tests/test_pages_publication.py
```

The checks verify required metadata, local files, same-page fragments, HTTPS-only external links, locale publication and fallback boundaries, version navigation, and the publication boundary.

To preview the complete deployment artifact, first build the strict installed-package API reference and then compose the Pages tree:

```console
python tools/build_api_reference.py
python tools/compose_pages_site.py --locale-root _build/api-reference/locales
python -m http.server 8000 --directory _build/pages/site
```

The complete routes are:

- `/` for the default English product overview and `/ru/` for the Russian overview;
- `/api/latest/en/` for the canonical English reference;
- `/api/latest/ru/` for the Russian reference or an explicit link to the corresponding English page;
- `/api/versions/` for the current package version and tagged documentation sources.

## Publication boundary

Pull requests build a downloadable review preview and the official Pages artifact. The deployment job runs only on a push to `master`. Package publication follows its own workflow.

The repository owner must select **GitHub Actions** as the Pages source once. Thereafter the workflow publishes to <https://fuzzy-technologies.github.io/FuzzyRoutines/> when an approved documentation change reaches `master`.
