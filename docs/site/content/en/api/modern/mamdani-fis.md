<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Map a text Mamdani FIS to native inference

`LoadMamdaniFis` reads UTF-8 bytes. If you already have the original validated
document from `ParseFis`, pass it to `BuildMamdaniFis`. The admitted type-1
profile keeps the original terms, premise order, rule weights and output
ranges. The native centroid integrates over each declared closed range.
Unsupported operators and unverified repeated endpoints raise a located
`FisError`.

A single output uses the original input names. Multiple outputs use
[`ModelComposition`](composition.md) with ordered IDs `input1`, `input2`
and `output1`, `output2`, as applicable. A zero consequent index skips
that output and leaves the original rule number on every remaining component.
The source document retains the display names.

The required `noFiring="raise"` selects native undefined-output behavior.
No firing and zero area raise `UndefinedResultError` with different messages.
For multiple outputs the first failure is reported with its output ID and
the native exception as its cause.

## Separate centroid domains

The synthetic example clips two terms on `[0, 1]` and one symmetric term on
`[10, 20]`. At input $1/4$, the first aggregate has area $1/2$ and first moment
$37/192$, giving centroid $37/96$. The second aggregate is symmetric about 15.

```python
from fuzzyroutines.fis import ParseFis
from fuzzyroutines.inference import MamdaniResult
from fuzzyroutines.mamdani_fis import BuildMamdaniFis, LoadMamdaniFis, MamdaniFisImport

encoded = b"""[System]
Name='Two response shapes'
Type='mamdani'
Version=2.0
NumInputs=1
NumOutputs=2
NumRules=2
AndMethod='min'
OrMethod='max'
ImpMethod='min'
AggMethod='max'
DefuzzMethod='centroid'
[Input1]
Name='Observation'
Range=[0 1]
NumMFs=2
MF1='low':'trimf',[-1 0 1]
MF2='high':'trimf',[0 1 2]
[Output1]
Name='Response'
Range=[0 1]
NumMFs=2
MF1='low':'trimf',[-1 0 1]
MF2='high':'trimf',[0 1 2]
[Output2]
Name='Flow rate'
Range=[10 20]
NumMFs=1
MF1='center':'trimf',[10 15 20]
[Rules]
1, 1 0 (1) : 1
2, 2 1 (1) : 1
"""
parsed = ParseFis(encoded)
imported: MamdaniFisImport = BuildMamdaniFis(parsed, noFiring="raise")
assert LoadMamdaniFis(encoded, noFiring="raise").document == parsed

records = imported.Evaluate({"input1": 0.25})
assert isinstance(records, tuple)
command, flow = records
assert (command.outputId, flow.outputId) == ("output1", "output2")
assert isinstance(command.outcome, MamdaniResult) and isinstance(flow.outcome, MamdaniResult)
assert command.outcome.value is not None and abs(command.outcome.value - 37 / 96) < 1e-9
assert flow.outcome.value is not None and abs(flow.outcome.value - 15) < 1e-9
assert tuple(rule.name for rule in flow.outcome.rules) == ("rule2",)
```

This example checks the native continuous centroid against synthetic geometry.
Qualification against MATLAB Fuzzy Logic Toolbox requires separate evidence.

::: fuzzyroutines.mamdani_fis
    options:
      members:
        - BuildMamdaniFis
        - LoadMamdaniFis
        - MamdaniFisImport
