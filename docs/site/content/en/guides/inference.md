<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# From fuzzy rules to a response

Suppose a monitor reports normalized risk $x=0.25$. We want a response intensity
between zero and one. Two rules say: **if risk is low, response is low**;
**if risk is high, response is high**. Both may fire at once.

Mamdani rules contribute **fuzzy output sets**. We combine their shapes and find
the balance point of the resulting area. Sugeno rules contribute **numbers**,
possibly calculated from the inputs. We take their firing-strength-weighted
average. The input logic can be identical while the output models differ.

The if-part is the **antecedent**, the then-part the **consequent**. The antecedent
grade $A_i(\mathbf{x})$ is recorded as `antecedentGrade`. Multiplying it by the
rule weight $w_i$ gives the firing strength $\alpha_i$ (`firingStrength`). These
are equal for unit weights. Here, a rule fires when $\alpha_i>0$.

This illustration uses two simple ramps, $\mu_L(x)=1-x$ and $\mu_H(x)=x$, on
$[0,1]$. They give grades $(0.75,0.25)$ at $x=0.25$. These are degrees of
membership, not event probabilities. This example is not the historical
[Universal Fuzzy Scale](universal-fuzzy-scale.md) and does not retune its terms.

## Mamdani: combine shapes, then find their centroid

![Four stages of Mamdani inference](../assets/figures/inference-mamdani.svg)

For this model, unit rule weights preserve the input grades. Minimum activation
clips the two output ramps at their firing strengths $0.75$ and $0.25$. Maximum aggregation
keeps the upper envelope:

$$
\alpha_i=w_i A_i(\mathbf{x}),\qquad
\mu_{\mathrm{out}}(y)=\max_i\min(\alpha_i,\mu_{B_i}(y)).
$$

The crisp response is the centroid over the explicitly chosen interval $D$:

$$
y^*=\frac{\int_D y\mu_{\mathrm{out}}(y)\,\mathrm{d}y}
{\int_D\mu_{\mathrm{out}}(y)\,\mathrm{d}y}.
$$

At $x=0.25$, the envelope is $0.75$ until $y=0.25$, then $1-y$ until
$y=0.75$, then $0.25$. Its area is $1/2$ and first moment is $37/192$;
therefore $y^*=37/96\approx0.385417$. This is a response intensity, not a
probability that an alert is correct.

```python
from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy,
)
from fuzzyroutines.inference import (
    FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, TermCondition,
)

universe = ContinuousUniverse(0, 1, True, True)
terms = (
    LinguisticTerm("low", ScalarFuzzySet(universe, lambda x: 1 - x)),
    LinguisticTerm("high", ScalarFuzzySet(universe, lambda x: x)),
)
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = MamdaniModel(
    (FuzzyVariable("risk", terms),), FuzzyVariable("response", terms),
    (
        MamdaniRule("low response", TermCondition("risk", "low"), "low"),
        MamdaniRule("high response", TermCondition("risk", "high"), "high"),
    ),
    policy, TNormPolicy("logic"), SNormPolicy("logic"),
)
result = model.Evaluate({"risk": 0.25}, IntegrationDomain(0, 1))
print(round(result.value, 6))  # 0.385417
print(tuple(rule.firingStrength for rule in result.rules))  # (0.75, 0.25)
```

Without `IntegrationDomain`, `Evaluate` returns the aggregate and activated sets
without calculating a centroid. `result.rules[i].activatedSet` and
`result.outputSet` can be sampled to explain a decision. AND, OR and NOT are
represented by `AllOf`, `AnyOf` and `NotCondition`; antecedent conjunction,
output activation and output aggregation have separate policies.

## Sugeno: combine weighted numbers

![Sugeno constant and affine rule contributions](../assets/figures/inference-sugeno.svg)

Zero-order Sugeno rules return constants, for example $(0.2,0.8)$.
First-order rules return affine functions, for example $(x/2,0.5+x/2)$:

$$
z_i=b_i+\sum_j a_{ij}x_j,\qquad
\bar\alpha_i=\frac{\alpha_i}{\sum_k\alpha_k},\qquad
z=\sum_i\bar\alpha_i z_i.
$$

An affine function is a linear combination of inputs plus a constant; $b_i$
may be nonzero. This is the meaning of `AffineConsequent`.

For the same input and firing strengths, the constant model gives
$0.75\cdot0.2+0.25\cdot0.8=0.35$. The affine model gives
$0.75\cdot0.125+0.25\cdot0.625=0.25$. The outlined bars show each rule's
consequence; the filled bars show its weighted contribution. Their sum is the
result. There is no output-area centroid in this calculation.

Use `ConstantConsequent(value)` or
`AffineConsequent(intercept, ((inputName, coefficient), ...))` in `SugenoRule`.
`SugenoModel` requires a declared `outputUniverse`. Its trace includes
`consequentValue`, `normalizedStrength` and `contribution` for every rule.

Run the complete [monitoring example](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/v2.2.339/examples/inference.py)
from a `v2.2.339` checkout with FuzzyRoutines 2.2.339 installed.

```bash
python -I examples/inference.py
```

It asserts the three independent reference values and prints JSON with inputs,
firing strengths, consequences and contributions. The example needs neither a
GUI nor plotting dependencies. The graphs can be regenerated with
`python -m tools.generate_inference_figures --output-directory docs/site/content/en/assets/figures`;
`--check` verifies their bytes against the committed versions after installing
`docs/requirements-plots.txt`.

## Compose conditions and inspect rule weights

This standalone example combines risk and load using AND, OR and NOT. With
inputs `risk=0.25` and `load=0.75`, the antecedent grades are `(0.75, 0.25)`.
The first rule's weight `0.5` changes the firing strengths to `(0.375, 0.25)`;
the normalized strengths become `(0.6, 0.4)`. The constant and affine
consequences are `(0.2, 0.625)`, so the response is `0.37`. These illustrative
rules expose the arithmetic; they are not a calibrated monitoring policy.

```python
import math

from fuzzyroutines import (
    ContinuousUniverse, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy,
)
from fuzzyroutines.inference import (
    AffineConsequent, AllOf, Antecedent, AnyOf, ConstantConsequent,
    FuzzyVariable, InferencePolicy, NotCondition,
    SugenoModel, SugenoRule, TermCondition,
)

universe = ContinuousUniverse(0, 1, True, True)
terms = (
    LinguisticTerm("low", ScalarFuzzySet(universe, lambda x: 1 - x)),
    LinguisticTerm("high", ScalarFuzzySet(universe, lambda x: x)),
)
inputs = (FuzzyVariable("risk", terms), FuzzyVariable("load", terms))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
busy = TermCondition("load", "high")
condition: Antecedent = AllOf((TermCondition("risk", "low"), busy))
model = SugenoModel(inputs, (
    SugenoRule("low risk and busy", condition, ConstantConsequent(0.2), weight=0.5),
    SugenoRule("risk or spare capacity", AnyOf((TermCondition("risk", "high"), NotCondition(busy))),
               AffineConsequent(0.5, (("risk", 0.5),))),
), policy, universe)
result = model.Evaluate({"risk": 0.25, "load": 0.75})
assert tuple(rule.antecedentGrade for rule in result.rules) == (0.75, 0.25)
assert tuple(rule.firingStrength for rule in result.rules) == (0.375, 0.25)
assert tuple(rule.consequentValue for rule in result.rules) == (0.2, 0.625)
assert math.isclose(result.value, 0.6 * 0.2 + 0.4 * 0.625, rel_tol=0, abs_tol=1e-15)
assert len(result.inputGrades) == 4
print(round(result.value, 2))  # 0.37
```

## Both disjoint consequents contribute

![Two disjoint consequents and their common centroid](../assets/figures/inference-support.svg)

For fully fired triangles `(0.16, 0.18, 0.20)` and `(0.60, 0.75, 0.90)`,
the areas are `0.02` and `0.15`. Their independent area balance gives
`(0.02 × 0.18 + 0.15 × 0.75) / 0.17 = 1161/1700`, about `0.68294117647`.
Using only the large triangle would incorrectly give `0.75`.
Mamdani compositions retain trusted built-in shape boundaries and linear
clipping points as initial quadrature knots. They remain numerical results;
arbitrary callbacks do not acquire an analytical certificate.

Under maximum aggregation, one consequent can be completely covered by another;
only the upper envelope determines the centroid. Both disjoint supports in this
example remain part of that envelope.

## Contracts that matter in an application

Each model has named scalar inputs and one scalar output. Supply exactly the
declared input names and finite in-universe coordinates. All-zero firing raises
`UndefinedResultError`; no previous result or default response is substituted.
The centroid and bisector require positive area. Centroid evaluation integrates
the aggregate under `CentroidPolicy` and raises `CentroidConvergenceError` if
quadrature fails to converge. Sampling arbitrary callbacks cannot certify the
absence of narrow features between evaluated coordinates.

Every Sugeno consequence must be finite and belong to its output universe,
including inactive rules. Overflow raises `NumericalError`; outputs are never
silently clipped. Frozen model containers retain custom membership callables by
reference, so those callables must be pure for repeatable results.

A positive antecedent/weight product that underflows to zero raises
`NumericalError`, separately from true no-fire. When an existing positive firing
strength normalizes into the subnormal range, its `normalizedStrength` retains
an exact `Fraction` under the existing real-scalar contract; its contribution
is rounded only after multiplying the exact ratio by the consequent. Ordinary
traces remain floating-point values. Polynomial centroid moments with unsafe
floating-point intermediates use bounded rational recomputation before taking
the ratio, so a representable center is not lost to moment underflow/overflow.
The adaptive path raises `NumericalError` if a nonzero sampled product or
same-sign moment estimate is rounded to zero; it does not acquire that
analytical fallback.

These fixed rule models do not train parameters or preserve automatic
differentiation graphs. A trained neuro-fuzzy system is a separate model.
The [API reference](../api/modern/inference.md) documents the complete contracts.
To calculate several outputs from a shared observation, use
[named model composition](../api/modern/composition.md).

## Sources

- Mamdani, E. H.; Assilian, S. (1975). [An experiment in linguistic synthesis with a fuzzy logic controller](https://doi.org/10.1016/S0020-7373(75)80002-2).
- Takagi, T.; Sugeno, M. (1985). [Fuzzy identification of systems and its applications to modeling and control](https://doi.org/10.1109/TSMC.1985.6313399).

The small monitoring model and worked numbers above are independently authored
teaching examples; they do not reproduce either paper's experimental plant.

## Export rule traces and response plots

Install `fuzzyroutines[config,plot]`. Run these commands from the repository root
with the checked-in project fixture.

```bash
project=docs/schemas/config-v1/fixtures/valid-project.json
fuzzyroutines plot --project "$project" --rules --evaluation quarter --mobile \
  --output sugeno-rules.svg
fuzzyroutines plot --project "$project" --model centroid --rules --input risk=0.25 \
  --output mamdani-rules.png
fuzzyroutines plot --project "$project" --model centroid --response --axis risk=-0.25:1:6 --mobile \
  --output mamdani-response.jpeg --background '#151722'
fuzzyroutines plot --project "$project" --model weighted --response --axis risk=0:1:5 \
  --output sugeno-response.svg
```

| Plot             | Expected evidence                                                                                                                                                                              |
|------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Sugeno rules     | At the stored `quarter` input, `risk=0.25`, rules `base` and `increase` fire at `0.875` and `0.125`. Their consequents `0.25` and `0.625` contribute `0.21875` and `0.078125`, for `0.296875`. |
| Mamdani rules    | At the explicit fixed input `risk=0.25`, `respond` fires at `0.875`. Minimum activation clips the symmetric consequent and its centroid is `0.5`.                                              |
| Mamdani response | Six samples include both limits and four valid responses of `0.5`. `-0.25` is outside the universe and `1` fires no rule. Both points are masked separately.                                   |
| Sugeno response  | Five samples use the project's `normalized ratio` unit on both axes. The response at `0.25` is `0.296875`.                                                                                     |

Both Mamdani plot modes use the method and integration interval configured in
the project. The `centroid` block configures centroid evaluation.
`defuzzification.method` selects `bisector`, `som`, `mom`, or `lom`. In the
following example, the rule diagram marks `0.40625` and the response curve
reaches that value at its middle sample, `load=0.5`.

```bash
project=examples/defuzzification_project.json
fuzzyroutines plot --project "$project" --model bisector --rules --input load=0.5 \
  --output bisector-rules.svg
fuzzyroutines plot --project "$project" --model bisector --response --axis load=0.25:0.75:3 \
  --output bisector-response.svg
```

With `ExportRulePlot` or `ExportResponsePlot`, choose a
[non-centroid method](../api/modern/defuzzification.md#explicit-methods) by
passing `defuzzificationMethod` and an explicit `integrationDomain` for a
Mamdani model. Omit `centroidPolicy` when choosing an alternative method.

Choose Mamdani when the output membership shapes and their aggregation are
part of the explanation. Choose Sugeno when the model specifies a direct
weighted result with constant or affine consequents. For a two-input heatmap,
repeat `--axis` and bind every remaining input with `--input ID=NUMBER`.
The figure records the grid, fixed inputs and masked failures. Sampled
responses describe the evaluated coordinates. `--mobile` selects a narrow
layout with larger labels for rule and response plots. SVG retains selectable
text and can be enlarged for detail.
