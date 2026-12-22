<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# FuzzyRoutines offline quick start

Installed artifact version: `@VERSION@`.

Use the [task guide](api-cheatsheet.en.md) to choose an operation. The
[API index](api-index.json) locates imports, signatures, inputs, result fields
and errors in [UTF-8 records](api-entries.jsonl). Each offset and length counts
bytes. The records' `reference` and `examples` paths identify English website
sources. The task guide labels its external links as moving documentation.
Extras named in the guide or index require separate installation.

To classify 24 °C, use `LinguisticScale.Fuzzify`. Run the following in a fresh
directory with the installed package, for example in a Python session started
with `python -I`. It reads the API record and runs the bundled
[temperature example](temperature.py.txt). The version checks also apply to
pre-releases.

```python
@RECIPE@
```

The grades are `Comfort = 2/3` and `Warm = 0.125`. The selected term is
`Comfort`. Each grade measures compatibility with a term definition.

Change the example filename to [abstention.py.txt](abstention.py.txt). With a
severity input of 65, the grades are `Low = 0`, `Moderate = 0.4`, and
`High = 0.28125`. The default policy selects `Moderate`. With a minimum
confidence of `0.45`, `isMatch` is `False` and `selectedTerms` is empty.
The grades remain available. Check `isMatch` before using a selected term.

The [published 2.1.0 guide](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.1.0/docs/site/content/en/agent-quickstart.md)
is an external historical reference. Use the bundled guide for the installed
artifact. The [Russian adaptation](quick-start.ru.md) uses the same examples.
