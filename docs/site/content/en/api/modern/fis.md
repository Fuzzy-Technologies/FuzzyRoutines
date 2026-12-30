<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->


# Read a bounded text FIS model

Use `ParseFis` to inspect one UTF-8 FIS 2.0 document and its source locations.
For Sugeno, `BuildSugenoFis` binds those records to native inference.
`LoadSugenoFis` performs both steps. All three take data in memory and use the
core package. They are tested on synthetic fixtures. MATLAB compatibility
remains unverified.

The supported profile uses numbered inputs, outputs and membership functions,
flat AND/OR rules, and multiplicative rule weights. Input shapes include
regular triangles, trapezoids, Gaussian curves and sigmoids. Trapezoids allow a
zero-width plateau. Repeated endpoint shoulders are outside the profile.
A zero input index omits the condition, a negative index uses standard
complement, and a zero consequent index omits only this rule's contribution to that output. Sugeno permits constant
and affine consequents with coefficients in input order followed by the
intercept. `noFiring="raise"` selects the native undefined-output behavior.

The example has one output, so the result is a scalar model. A multi-output
document yields a [fail-fast named composition](composition.md) with positional
IDs such as `input1` and `output1`. Source display names and rule positions
remain in the document. For native interchange, use [configuration v1](configuration.md).

```python
from fuzzyroutines.fis import BuildSugenoFis, FisError, LoadSugenoFis, ParseFis
from fuzzyroutines.inference import SugenoModel

encoded = b"""[System]
Name='load demo'
Type='sugeno'
Version=2.0
NumInputs=1
NumOutputs=1
NumRules=2
AndMethod='min'
OrMethod='max'
ImpMethod='prod'
AggMethod='sum'
DefuzzMethod='wtaver'
[Input1]
Name='load'
Range=[0 4]
NumMFs=2
MF1='low':'trimf',[0 1 3]
MF2='high':'trimf',[1 3 4]
[Output1]
Name='response'
Range=[0 10]
NumMFs=2
MF1='constant response':'constant',[2]
MF2='affine response':'linear',[2 1]
[Rules]
1, 1 (1) : 1
2, 2 (0.5) : 1
"""

document = ParseFis(encoded)
name = document.system.name
assert (name.value, name.location.path, name.location.line) == ("load demo", "System.Name", 2)
assert (document.rules[1].location.path, document.rules[1].location.line) == ("Rules[2]", 27)

imported = BuildSugenoFis(document, noFiring="raise")
assert isinstance(imported.model, SugenoModel)
result = imported.model.Evaluate({"load": 2})
assert result.value == 3 and result.rules[1].firingStrength == 0.25

failure = None
try:
    LoadSugenoFis(encoded.replace(b"(0.5)", b"(1.5)"), noFiring="raise")
except FisError as error:
    failure = error

assert failure is not None
assert (failure.category, failure.path, failure.line) == ("invalid_number", "Rules[2].Weight", 27)
```

::: fuzzyroutines.fis
    options:
      members:
        - ParseFis
        - BuildSugenoFis
        - LoadSugenoFis
        - FisDocument
        - FisVariable
        - FisMembership
        - FisRule
        - FisLocation
        - FisError
        - SugenoFisImport
