<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Citing a FuzzyRoutines release

For reproducible research, cite the version you used. The repository's
[citation file](../CITATION.cff) describes the
[published 2.2.339 distribution](https://pypi.org/project/fuzzyroutines/2.2.339/)
and its [tagged source](https://github.com/Fuzzy-Technologies/FuzzyRoutines/releases/tag/v2.2.339).
Use the exact release URL and, when needed to reproduce a result, record the
source commit and distribution hash. The
[current documentation](https://fuzzy-technologies.com/FuzzyRoutines/api/latest/en/)
tracks the project over time.

## Maintainer checklist

1. Follow the [release policy](adr/0006-packaging-versioning-release-policy.md)
   for the approved version and tag. Check the citation's authors and SPDX
   license against `pyproject.toml` and the tagged source. For an approved
   release update the citation to the exact version and version-specific
   landing page. Confirm the release date from the publication record.
2. Validate `CITATION.cff` against the
   [CFF 1.2.0 schema](https://citation-file-format.github.io/1.2.0/schema.json).
   Inspect the built wheel's `METADATA` and the sdist's `PKG-INFO` for the
   version, author, license and project URLs, and verify that the sdist
   contains the citation file. Check that the homepage and documentation
   links resolve.
3. If the maintainers approve a DOI deposit, archive the exact released
   version and verify that the published record matches its tag and metadata.
   Cite that version's DOI for reproducibility. A concept DOI identifies all
   versions together. Add a `doi` field only after the version DOI resolves to
   the matching published record. Until then, cite the version-specific URL.

## Как ссылаться на релиз

Указывайте версию, которую использовали. Для 2.2.339 доступны
[дистрибутив на PyPI](https://pypi.org/project/fuzzyroutines/2.2.339/)
и [исходный код по тегу](https://github.com/Fuzzy-Technologies/FuzzyRoutines/releases/tag/v2.2.339).
Для воспроизведения результатов при необходимости запишите хеш коммита и
контрольную сумму дистрибутива. Если для версии опубликован DOI, проверьте,
что он ведёт к записи именно об этой версии. До этого используйте ссылку на
конкретный релиз.
