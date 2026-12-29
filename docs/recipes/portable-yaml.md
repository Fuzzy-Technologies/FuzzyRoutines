<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Edit a portable YAML project

[Русский](portable-yaml.ru.md)

Install the matching 2.2 wheel with `[config,yaml]`. Save
[calculator.yaml](../../examples/calculator.yaml) as UTF-8 in the current
directory. Each of the three named models has its own definitions. The
historical scale preserves the original five memberships and last-tie policy.
Run these commands from a POSIX shell or PowerShell.

```sh
fuzzyroutines validate --project calculator.yaml
fuzzyroutines membership --project calculator.yaml --model historical --scale universal --term med --x 0.5
fuzzyroutines fuzzify --project calculator.yaml --model historical --scale universal --x 0.5
fuzzyroutines infer --project calculator.yaml --evaluation fan
fuzzyroutines infer --project calculator.yaml --evaluation score
```

Validation identifies a v1 project. At 0.5 the middle term has grade 1
and the selected ID is `med`. The Mamdani fan centroid is `37/96` within
1e-10. The Sugeno contributions are 0.12 and 0.25, giving 0.37 within 1e-12.

Edit a copy. Change only `evaluations.fan.inputs.demand` from 0.25 to
0.5 and save as `edited.yaml`. Validate it again, then run
`fuzzyroutines infer --project edited.yaml --evaluation fan`. Both rules
now fire at 0.5 and symmetry gives 0.5. The original stays unchanged.
The following optional Python equivalent loads the source, edits its v1
data and writes a freshly validated YAML snapshot to a new file.

```python
import json
from pathlib import Path
from fuzzyroutines.project_configuration import DumpProject, LoadProject

project = LoadProject(Path("calculator.yaml").read_bytes(), formatName="yaml")
data = json.loads(DumpProject(project))
data["evaluations"]["fan"]["inputs"]["demand"] = 0.5
edited = LoadProject(json.dumps(data).encode("utf-8"))
with Path("edited.yaml").open("xb") as target:
    target.write(DumpProject(edited, formatName="yaml"))
```

In a copy, setting `schemaVersion` to 99 fails validation (exit 3).
Using `--x 2` on the historical scale fails evaluation (exit 4).
Read the error on stderr. Neither case produces a successful result.
See [project snapshots](../site/content/en/api/modern/yaml.md).
