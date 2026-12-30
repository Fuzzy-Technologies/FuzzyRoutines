<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Stream Mamdani observations in chunks

`EvaluateMamdaniBatch` takes an ordered iterable of `(sampleId, inputs)`
tuples. Each mapping belongs to one scalar evaluation. The iterator computes
the current row before asking for the next and stops reading at each chunk
boundary. Empty input yields no chunks. The last chunk may be short.

Choose strings containing a non-whitespace character or integers for IDs.
Boolean IDs are invalid. Repeated IDs keep their zero-based source positions.
Here the integer `7` selects a trace and the string `"7"` does not. The
symmetric activated triangle has centroid zero at either successful input.

```python
from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.inference import (
    FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, TermCondition,
)
from fuzzyroutines.mamdani_batches import EvaluateMamdaniBatch, MamdaniBatchRow

span = ContinuousUniverse(-1, 1, True, True)
middle = LinguisticTerm("mid", ScalarFuzzySet(span, Triangle(-1, 0, 1)))
logic = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = MamdaniModel(
    (FuzzyVariable("x", (middle,)),), FuzzyVariable("y", (middle,)),
    (MamdaniRule("center", TermCondition("x", "mid"), "mid"),),
    logic, logic.conjunction, logic.disjunction,
)
rows = ((key, {"x": x}) for key, x in ((7, 0.5), ("edge", 1), ("7", 0)))
stream = EvaluateMamdaniBatch(
    model, rows, integrationDomain=IntegrationDomain(-1, 1), chunkSize=2, traceIds=(7,),
)
first, last = stream
record: MamdaniBatchRow = first[0]
assert record.value == 0 and record.trace is not None
assert record.trace.rules[0].firingStrength == 0.5
assert first[1].value is None and first[1].failure == "UndefinedResultError"
assert len(last) == 1 and last[0].index == 2 and last[0].trace is None
```

## Failures and memory

Call settings are validated before iteration. A malformed tuple, a bad ID,
a non-mapping payload or a source error stops iteration and discards the
unfinished chunk. Earlier chunks remain available to their recipients.
For a well-formed row, missing coordinates, invalid grades, no firing, zero
area and convergence failures keep their scalar exception names and messages.
No firing and zero area both use `UndefinedResultError`. No value or trace
is substituted. Callbacks raising a documented scalar error are subject to
the same handling. Other callback exceptions propagate.

For chunk size $B$ and $S$ selected IDs, allow $O(B+S)$ record references
plus diagnostics, one active scalar evaluation and the selected results in
the current chunk. A selected result retains all input grades, rules and
activated sets. Collecting all $N$ rows costs $O(N)$ records **plus** all
selected traces, including repeated matches. Process each chunk and release
it to bound retention.

The [measurement](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/565)
did not qualify general acceleration. This [interface](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/567)
uses the same adaptive centroid even with NumPy installed.
[Sugeno batches](sugeno-batches.md) keep their own raise and mask policies.

::: fuzzyroutines.mamdani_batches
    options:
      members:
        - EvaluateMamdaniBatch
        - MamdaniBatchRow
