<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Author readable rules

Each UTF-8 rule has a v1 ID, a quoted display name, an antecedent, a
consequent, and a required weight in `[0, 1]`. Use JSON strings for the
exact, case-sensitive names of input variables and terms. `NOT` binds more
tightly than `AND`, and `AND` more tightly than `OR`. Parentheses preserve
explicitly grouped subtrees and the operand order.

```text
RULE alarm "Alarm" IF "Risk" IS "High" THEN TERM "Urgent" WEIGHT 1
RULE hold "Hold" IF "Sensor" IS "Level \"A\"" THEN CONSTANT 0.25 WEIGHT 0.5
RULE adjust "Adjust" IF NOT "Risk" IS "Low" AND ("Sensor" IS "Stable" OR "Load" IS "High") THEN AFFINE(0.25, "Load": -0.5, "Risk": 0.75) WEIGHT 0.8
```

`TERM` selects a Mamdani output term. `CONSTANT` and `AFFINE` apply to
Sugeno models. An affine rule lists its intercept and ordered input
coefficients. Omitted inputs contribute zero. A repeated input is an error,
and an explicit `-0` remains in the coefficient record. Constant values
must be in the model's output universe.

`ParseRule` builds an inert `RuleDraft`. `FormatRule` writes canonical UTF-8
with a final LF. `BindRule` resolves a draft against a loaded or assembled
`ModelConfiguration`. It returns a `BoundRule` with a typed `rule` and a
`ToWire()` method that returns an independent copy of the structured v1
rule. `FormatConfiguredRule(configuration, ruleId)` exports a configured
rule by its exact ID.

```python
from fuzzyroutines.rule_grammar import FormatRule, ParseRule, RuleTextError

source = b'RULE adjust "Adjust" IF "Risk" IS "High" THEN AFFINE(0.25,"Risk":-0) WEIGHT 1'
draft = ParseRule(source)
canonical = FormatRule(draft)
assert draft.identifier == "adjust" and draft.name == "Adjust"
idStart, idEnd = draft.identifierSpan
nameStart, nameEnd = draft.nameSpan
assert source[idStart:idEnd] == b"adjust" and source[nameStart:nameEnd] == b'"Adjust"'
assert canonical == source.replace(b',"Risk":-0', b', "Risk": -0') + b"\n"
assert FormatRule(ParseRule(canonical)) == canonical

bad = source.replace(b' THEN', b' XOR THEN')
try:
    ParseRule(bad)
except RuleTextError as error:
    assert (error.category, error.offset) == ("malformed-input", bad.index(b"XOR"))
else:
    raise AssertionError("Expected an unsupported operator to fail.")
```

## Load a project

Put complete rule strings beside structured objects in an inline model's
`inference.rules` array, in declaration order. Load JSON with
`LoadProject(encoded, readableRules=True)` or pass `formatName="yaml"` for
strict YAML. Install `fuzzyroutines[config]` for JSON or `fuzzyroutines[config,yaml]`
for YAML. The model still owns the variables, scales, operator policies,
and output universe. Rule IDs and names must be unique within its rule base.
`DumpProject` emits structured v1 rules, suitable for the default loader.

A rule is bounded to 65,536 UTF-8 bytes, 4,096 tokens, 64 levels of nesting,
and 64 antecedent nodes on any path. Canonical output has the same limits.
Diagnostics distinguish malformed input, exceeded limits, unresolved
bindings, and invalid rule semantics. For a project rule, `ConfigurationError`
gives the array location in `pointer` and a zero-based UTF-8 byte `offset`
within the decoded rule string. Source-free export reports `offset=None`.

Examples of rejected input include `XOR`, `VERY`, `"Low" + "Min"`, an
unknown name such as `"HIGH"` when the declared name is `"High"`, and
`WEIGHT 1e-999`. Loading and binding perform no evaluation, unit conversion,
or resource lookup.

::: fuzzyroutines.rule_grammar
    options:
      members:
        - ParseRule
        - RuleDraft
        - FormatRule
        - BindRule
        - BoundRule
        - FormatConfiguredRule
        - RuleTextError
