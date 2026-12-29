<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# JSON configuration

Install `fuzzyroutines[config]` to load and save standalone v1 JSON models.
`LoadModel` reads UTF-8 bytes into immutable scale, Mamdani, or Sugeno
definitions. `AssembleModel` binds existing runtime objects to explicit IDs,
and `DumpModel` returns canonical bytes. The caller manages file access
and invokes evaluation explicitly. Project envelopes are covered by the
project format and use a separate API contract.

A `ConfigurationError` supplies a category and an RFC 6901 JSON Pointer.
The exporter rejects custom evaluators and source numbers that would lose
precision. The validator loads on demand, so scalar use needs no extra.

## Point-defined memberships

Use `discrete_table` with `parameters.points` or `piecewise_linear` with
`parameters.knots` and `parameters.boundary`. Both arrays contain numeric
`[coordinate, grade]` pairs in strictly increasing coordinate order. The curve
requires at least two knots and an explicit `error`, `zero`, or `clamp` policy.
A term using a table requires a discrete universe with the same coordinates.

`AssembleModel` accepts the existing immutable point objects. Coordinates and
grades must be exactly representable as finite binary64 for export. The loader
reconstructs them as Python floats, including source integers or fractions
whose values fit exactly. The same fields apply to inline models in JSON and
YAML projects. See [point membership](point-membership.md).

## Inference model example

This example shares one scale across Mamdani and Sugeno bindings. The
Mamdani rule fires at 0.5, giving a centroid of 0.5 and a smallest maximum
of 0.25 under the alternative binding. A Mamdani binding can store either
`centroid` or `defuzzification`. The latter applies to supported linear
geometry with minimum or product activation and maximum aggregation.
The calculator applies the stored choice. In Python, evaluate the scalar
model and pass its aggregate to `Defuzzify` for the geometric methods.
The Sugeno branch also loads a project with an exported rule string and a
rule bound from text. Equal firing strengths give the exact output `0.5`.
See [readable rules](rule-grammar.md) for the authoring syntax.

```python
import json

from fuzzyroutines import (
    CentroidPolicy, ContinuousUniverse, IntegrationDomain, LinguisticScale,
    LinguisticTerm, NegationPolicy, ScalarFuzzySet, SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.configuration import (
    AssembleModel, ConfigurationError, DumpModel, LoadModel, MamdaniBinding,
    MamdaniCentroid, MamdaniDefuzzification, ScaleDefinition, ScaleRepresentatives, SugenoBinding,
)
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.inference import (
    ConstantConsequent, FuzzyVariable, InferencePolicy, MamdaniModel,
    MamdaniRule, SugenoModel, SugenoRule, TermCondition,
)
from fuzzyroutines.project_configuration import DumpProject, LoadProject
from fuzzyroutines.rule_grammar import BindRule, FormatConfiguredRule, ParseRule

universe = ContinuousUniverse(0, 1, True, True)
membership = Triangle(0, 0.5, 1)
term = LinguisticTerm("Middle", ScalarFuzzySet(universe, membership))
window = IntegrationDomain(0, 1)
centroidPolicy = CentroidPolicy()
scale = ScaleDefinition(
    LinguisticScale((term,)), "unit", ("middle",), ("triangle",),
    representatives=ScaleRepresentatives((window,), centroidPolicy),
)
variable = FuzzyVariable("Risk", (term,))
output = FuzzyVariable("Response", (term,))
condition = TermCondition("Risk", "Middle")
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
mamdani = MamdaniModel(
    (variable,), output, (MamdaniRule("Respond", condition, "Middle"),),
    policy, TNormPolicy("logic"), SNormPolicy("logic"),
)
sugeno = SugenoModel(
    (variable,), (SugenoRule("Respond", condition, ConstantConsequent(0.25)),), policy, universe,
)
inputs = (("risk", "scale"),)
rules = ("respond",)
bindings = (
    MamdaniBinding(mamdani, inputs, rules, "response", "scale", MamdaniCentroid(window, centroidPolicy)),
    MamdaniBinding(
        mamdani, inputs, rules, "response", "scale",
        defuzzification=MamdaniDefuzzification(domain=window, method="som"),
    ),
    SugenoBinding(sugeno, inputs, rules, "unit"),
)

for binding in bindings:
    model = AssembleModel({"unit": universe}, {"triangle": membership}, {"scale": scale}, inference=binding)
    encoded = DumpModel(model)
    loaded = LoadModel(encoded)
    assert DumpModel(loaded) == encoded
    inference = loaded.inference

    if isinstance(inference, MamdaniBinding) and inference.centroid is not None:
        result = inference.model.Evaluate({"Risk": 0.25}, inference.centroid.domain, inference.centroid.policy)
        assert result.value is not None and abs(result.value - 0.5) < 1e-12

    elif isinstance(inference, MamdaniBinding):
        choice = inference.defuzzification
        assert choice is not None and choice == MamdaniDefuzzification(domain=window, method="som")
        result = inference.model.Evaluate({"Risk": 0.25})
        assert Defuzzify(result.outputSet, choice.method, choice.domain) == 0.25

    else:
        assert isinstance(inference, SugenoBinding)
        result = inference.model.Evaluate({"Risk": 0.25})
        assert result.value == 0.25

        draft = ParseRule(b'RULE adjust "Adjust" IF "Risk" IS "Middle" THEN CONSTANT 0.75 WEIGHT 1')
        added = BindRule(draft, loaded)
        inlineModel = json.loads(encoded)
        inlineModel["inference"]["rules"] = [FormatConfiguredRule(loaded, "respond").decode(), added.ToWire()]
        authored = json.dumps({"kind": "project", "schemaVersion": 1, "models": {"risk": inlineModel}}).encode()
        snapshot = LoadProject(authored, readableRules=True)
        configured = snapshot.SelectModel("risk").inference
        assert isinstance(configured, SugenoBinding) and configured.model.rules[1] == added.rule
        assert configured.model.Evaluate({"Risk": 0.25}).value == 0.5
        structured = DumpProject(snapshot)
        assert DumpProject(LoadProject(structured)) == structured

    assert result.rules[0].firingStrength == 0.5

try:
    LoadModel(b'{"kind":"model","kind":"model"}')
except ConfigurationError as error:
    assert (error.category, error.pointer) == ("malformed-document", "/kind")
else:
    raise AssertionError("Expected duplicate JSON keys to fail.")
```

::: fuzzyroutines.configuration
    options:
      members:
        - LoadModel
        - DumpModel
        - AssembleModel
        - ModelConfiguration
        - ScaleDefinition
        - ScaleRepresentatives
        - MamdaniBinding
        - MamdaniCentroid
        - MamdaniDefuzzification
        - SugenoBinding
        - ConfigurationError
