<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Write a type-1 text FIS

`DumpFis` returns UTF-8 bytes with LF line endings. `WriteFis` validates
the whole system before staging a file in the destination directory.
Both use the [bounded reading profile](fis.md). The round trip below
uses the Python reader. Verification in MATLAB remains pending.

## Check the value after export

At load 3 both triangles have grade 1/2. Multiplying by the rule weights
gives firing strengths 3/8 and 1/8. The constant gives 1 and the affine
consequent gives 5. Their normalized weighted average is 2. In the file
the linear coefficient precedes the intercept.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import (
    ContinuousUniverse,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
    Triangle,
)
from fuzzyroutines.fis import LoadSugenoFis
from fuzzyroutines.fis_writer import DumpFis, WriteFis
from fuzzyroutines.inference import (
    AffineConsequent,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    SugenoModel,
    SugenoRule,
    TermCondition,
)

domain = ContinuousUniverse(0, 6, True, True)
terms = (
    LinguisticTerm("low", ScalarFuzzySet(domain, Triangle(0, 2, 4))),
    LinguisticTerm("high", ScalarFuzzySet(domain, Triangle(2, 4, 6))),
)
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
rules = (
    SugenoRule("base", TermCondition("load", "low"), ConstantConsequent(1), 0.75),
    SugenoRule("rise", TermCondition("load", "high"), AffineConsequent(-1, (("load", 2),)), 0.25),
)
model = SugenoModel((FuzzyVariable("load", terms),), rules, policy, ContinuousUniverse(-2, 12, True, True))
data = DumpFis(model, name="controller", outputName="power", discardMetadata=True)
restored = LoadSugenoFis(data, noFiring="raise")
assert isinstance(restored.model, SugenoModel)
assert restored.document.outputs[0].memberships[1].parameters == (2, -1)
assert restored.model.Evaluate({"load": 3}).value == model.Evaluate({"load": 3}).value == 2

with TemporaryDirectory() as directory:
    path = WriteFis(Path(directory) / "controller.fis", restored.document, discardMetadata=True)
    assert path.read_bytes() == data
```

## Check representability

- Supply a system `name` for native models. Every variable needs a finite
  closed range. Scalar Sugeno requires `outputName`. Missing input
  coefficients become zero in the full affine vector.
- Write the literals of each flat AND or OR in input declaration order.
  FIS fixes that order. Reordering products can change whether a rule fires
  near floating-point underflow. Reordered affine coefficients require a
  finite bound on the sum of absolute terms over the input ranges to
  exclude intermediate overflow.
- For scalar Mamdani, pass an `integrationDomain` equal to the full output
  range. In a composition, each Mamdani output keeps its own terms and
  its centroid interval must cover exactly its full output range.
- For a [named composition](composition.md), use one family, fail-fast
  evaluation, identical ordered input bindings, terms and operators.
  Give the full `ruleOrder`. Each output follows that order and may skip
  rows. Shared rows must agree on premises, connector and weight.
- Pass a document from `ParseFis` alone to retain original display names
  and unused Sugeno terms. Embedded quotes, control characters, callbacks,
  repeated endpoint shoulders and parameters that cannot be represented
  exactly as binary64 are rejected. `FisError.path` identifies the field.

Keep the [native project](configuration.md) for rule and routing IDs,
units and presentation. `discardMetadata=True` acknowledges that the text
omits such metadata, comments and original formatting. The profile has
no numeric fallback for an undefined result.

Use an existing directory and a `.fis` suffix. The default publication
creates a hard link and fails if the name is taken or hard links are
unavailable. Only `overwrite=True` allows atomic replacement.

::: fuzzyroutines.fis_writer
    options:
      members:
        - DumpFis
        - WriteFis
