<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Offline API discovery

```sh
python -m tools.build_api_discovery --output _build/api-discovery
python -m tools.build_api_discovery --output _build/api-discovery --check
```

The generated guides start with representative tasks. Use the English guide
or its Russian adaptation. Both use the same API imports, calls and executable
English examples. Links to the online reference use the moving `latest`
route. The wheels and source archives include the reference and the
quick-start guides for the version declared by their distribution metadata.
Start with `help(fuzzyroutines)` or locate
`fuzzyroutines/offline/quick-start.en.md` in the installed distribution files.
The source archive carries the generated payload so it can build a wheel
without the checkout or the documentation toolchain.

## Machine format

`api-index.json` declares schema version 1, the distribution name and package
version, optional dependency declarations, and the available symbol names.
Each `symbols` value gives the offset and length in bytes of one UTF-8 JSON
record in `entriesFile`. Read the file in binary mode.

```python
import json
from pathlib import Path

root = Path("_build/api-discovery")
index = json.loads((root / "api-index.json").read_bytes())
with (root / index["entriesFile"]).open("rb") as records:
    offset, length = index["symbols"]["fuzzyroutines.inference.SugenoModel.Evaluate"]
    records.seek(offset)
    entry = json.loads(records.read(length))
print(entry["import"], entry["signature"], entry["output"])
```

Records include the lookup import, optional member, canonical name,
compatibility status, migration destinations, signature and contract prose.
Annotations and class fields determine result types and fields. Google-style
sections supply argument domains or units, exceptions and result semantics.
A null type indicates a missing source annotation, including on historical
operations. Empty exception and no-result lists indicate the absence of an
explicit extracted contract. Read the linked reference for inherited behavior
and any applicable limitations. A migration destination is a related modern
operation with its own contract.

The `extras` list covers the documented operation, including all supported
formats. An `importExtras` entry requires those extras before importing
the symbol or a member of its class. The optional estimator uses scikit-learn
base classes. The installed import check validates its entries separately
after verifying core imports with optional backends blocked.
When present, `extrasByFormat` gives the smaller installation for a
specific format. The full installed run checks every task link, including
examples that fall outside the two printed references for a symbol.

Example references identify an English documentation path and a one-based
Python block number. The documentation gate executes and checks the original
example index, including the configurations selected with the NumPy, JSON and
YAML extras. The compact generator reads source and example metadata without
importing FuzzyRoutines. The separate installed check resolves every advertised
import and alias with optional backend imports blocked.

## Context measurement

The comparison uses UTF-8 source file sizes. Estimated tokens are
`ceil(bytes / 4)`, a coarse size proxy with no model-specific accuracy claim.
The comparable paths were Agent Quick Start, Quick Start, and the reference
pages for operators, fuzzy sets, linguistic scales, inference, batches and
configuration. These reference sizes count Markdown source, including
mkdocstrings directives. Rendered signatures and docs would add context.
The v2.1.0 tag has no configuration page.

| Context loaded                                   | Bytes   | Estimated tokens |
| ------------------------------------------------ | ------: | ---------------: |
| v2.1.0 Agent Quick Start and Quick Start         | 16,530  | 4,133            |
| v2.1.0 start and available reference pages       | 20,254  | 5,064            |
| Candidate start and reference pages              | 24,161  | 6,041            |
| English task guide                               | 3,744   | 936              |
| Russian task guide                               | 4,753   | 1,189            |
| Name index and a single Sugeno evaluation entry  | 15,939  | 3,985            |
| Single Sugeno evaluation entry after name lookup | 1,830   | 458              |
| Full index and entry payload                     | 351,947 | 87,987           |

The budget is 5,000 bytes per task guide. The 241 entry records can be read
individually or scanned in JSON Lines order. The full payload is about 88,000
estimated tokens, so this task does not generate a second monolithic
`llms-full.txt`. These sizes measure retrieval payloads. Discovery time and
agent success require the paired evaluation in #469.
