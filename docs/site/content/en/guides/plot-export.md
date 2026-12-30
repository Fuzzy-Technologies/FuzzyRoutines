<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Scientific plot export {#scientific-plot-export}

Install FuzzyRoutines 2.2.339 from PyPI with the `plot` extra to use
`fuzzyroutines.plotting`. The base installation supports ordinary scalar
calculations.

```bash
python -m pip install 'fuzzyroutines[plot]==2.2.339'
```

Export a scale to SVG with an explicit dimensionless axis label. The temporary
directory makes the example safe to run again. `CreateUniversalFuzzyScale()`
supplies the built-in historical preset. A separate export demonstrates how
to inspect a failed sample.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import CreateUniversalFuzzyScale, DiscreteUniverse, ScalarFuzzySet
from fuzzyroutines.plotting import ExportMembershipPlot, PlotSamplingError

def UnavailableGrade(coordinate):
    """Report an unavailable observation at the requested coordinate."""

    raise ValueError(f"No observation at {coordinate}")

scale = CreateUniversalFuzzyScale()
with TemporaryDirectory() as temporaryDirectory:
    folder = Path(temporaryDirectory)
    figure = ExportMembershipPlot(
        scale, folder / "membership.svg", coordinateLabel="Normalized coordinate x",
    )
    assert figure.read_bytes().startswith(b"<?xml")

    incomplete = ScalarFuzzySet(DiscreteUniverse((0, 1)), UnavailableGrade)
    failedFigure = folder / "missing.svg"
    try:
        ExportMembershipPlot(incomplete, failedFigure)
    except PlotSamplingError as error:
        sampleFailure = error
    else:
        raise AssertionError("An unavailable scalar sample must fail the export.")

    assert isinstance(sampleFailure.__cause__, ValueError) and not failedFigure.exists()
```

[![Five historical membership curves span the normalized coordinate from 0 to 1, each on a grade axis from 0 to 1.](../assets/figures/plot-export-scale.svg)](../assets/figures/plot-export-scale.svg)

The scale export writes `membership.svg`. The missing-grade call raises
`PlotSamplingError` with the original `ValueError` and leaves `missing.svg`
absent. The error is the result of that call.

- Supply a finite `displayWindow=(left, right)` for an unbounded universe.
  A window controls what you see. Support and integration bounds retain their
  separate mathematical meanings.
- `sampleCount` sets the base grid per visible continuous segment. The exporter
  includes known knots and draws discrete values and custom functions of unknown
  continuity as unconnected markers. A finite grid gives display resolution.
- `PiecewiseLinearMembership` keeps every visible knot and follows the model's
  boundary policy. A nonzero endpoint under zero extension splits the path
  wherever both sides are visible. When a narrow region cannot fit the base
  grid, the path uses the available endpoints and exact visible knots.
  For very narrow windows, the renderer rescales the horizontal positions
  and labels both ends in the original units. If distinct samples on a path
  still coincide after rescaling, export fails before writing the file.
- `DiscreteMembershipTable` with its discrete universe plots one marker per
  visible declared point, including points with zero grade.
- Use `.png` or `.svg` with `transparent=True` for a clear background. JPEG
  needs an opaque `background` such as `"#121829"`. SVG text stays editable by
  default. Use `svgTextAsPaths=True` to export glyph outlines.
- The parent directory must already exist. Set `overwrite=True` to replace an
  existing export after successful rendering. Choose a destination suffix and
  an optional `formatName` that agree.
- `termColors` accepts opaque `#RRGGBB` overrides keyed by exact term name.
  Terms without overrides retain their original palette positions.

See the [API reference](../api/modern/plotting.md) for the scalar failure contract.

## Observe a coordinate and show an alpha threshold {#observation-and-alpha}

Pass `observation` to draw a vertical marker, the exact scalar grades and
one bar per term in declaration order. The coordinate must belong to every
term universe and the visible window. Use `observationPolicy` for selection.
The bars and curve markers keep the same colors, including your overrides.

Pass `alpha` to draw the weak threshold and highlight qualifying points.
Discrete marks are exact within the window, including grades equal to
`alpha`. Continuous marks are sampled. The caption records the clipped
analysis domain and actual number of evaluated coordinates for each term.
The threshold line and the samples do not locate exact region endpoints.

Here both measured grades are `0.5`. The minimum-confidence policy abstains
at equality while the inclusive alpha threshold includes equal grades.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import ContinuousUniverse, FuzzificationPolicy, LinguisticScale, LinguisticTerm, ScalarFuzzySet, Triangle
from fuzzyroutines.plotting import ExportMembershipPlot

universe = ContinuousUniverse(0.0, 40.0, True, True)
scale = LinguisticScale((
    LinguisticTerm("Cool", ScalarFuzzySet(universe, Triangle(0, 10, 30))),
    LinguisticTerm("Warm", ScalarFuzzySet(universe, Triangle(10, 30, 40))),
))
policy = FuzzificationPolicy(tiePolicy="all", minimumConfidence=0.5)
with TemporaryDirectory() as temporaryDirectory:
    path = ExportMembershipPlot(
        scale, Path(temporaryDirectory) / "observation.svg", observation=20, observationPolicy=policy,
        alpha=0.5, sampleCount=5, coordinateLabel="Temperature (°C)",
    )
    svg = path.read_text(encoding="utf-8")
    assert "No match" in svg and "Cool: sampled [0.0, 40.0], 5 samples" in svg
```

[![At 20 °C both curves and both bars show grade 0.5. The dashed alpha line includes the tie, and the observation label reads No match.](../assets/figures/plot-export-observation.svg)](../assets/figures/plot-export-observation.svg)

The vertical line marks the observation at 20 °C, while the horizontal line
marks the threshold on the grade axis. The side panel shows the exact two
grades even though the selection policy abstains.

## Plot rule contributions {#rule-contributions}

`ExportRulePlot` evaluates a scalar Mamdani or Sugeno model for one observation.
It uses the same `plot` extra and PNG, JPEG and SVG options. Supply exact runtime
input names. Use `ruleIds` to preserve project identifiers alongside descriptive
rule names.

With minimum activation the original Mamdani consequent and its clipped shape
share each panel. Product activation scales the original shape. The last
panel shows the actual aggregate and, when requested, the centroid and its
integration interval. Consequents of unknown continuity and discontinuous
operator results use unconnected samples. Sugeno shows firing and normalized
strengths, evaluated consequences and signed weighted contributions in rule
order.

At load 0.25 the active rule fires at 0.5 and the disabled rule at zero.
The clipped symmetric triangle has centroid 0.5.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.inference import FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, TermCondition
from fuzzyroutines.rule_plots import ExportRulePlot

universe = ContinuousUniverse(0, 1, True, True)
middle = LinguisticTerm("Middle", ScalarFuzzySet(universe, Triangle(0, 0.5, 1)))
conjunction, disjunction = TNormPolicy("logic"), SNormPolicy("logic")
policy = InferencePolicy(conjunction, disjunction, NegationPolicy("standard"))
condition = TermCondition("load", "Middle")
model = MamdaniModel(
    (FuzzyVariable("load", (middle,)),),
    FuzzyVariable("response", (middle,)),
    (MamdaniRule("Adjust", condition, "Middle"), MamdaniRule("Reserve", condition, "Middle", weight=0)),
    policy, conjunction, disjunction,
)
domain = IntegrationDomain(0, 1)
inputs = {"load": 0.25}
result = model.Evaluate(inputs, domain)
assert tuple(rule.firingStrength for rule in result.rules) == (0.5, 0)
assert result.value is not None and abs(result.value - 0.5) < 1e-12

with TemporaryDirectory() as temporaryDirectory:
    figure = ExportRulePlot(
        model, inputs, Path(temporaryDirectory) / "rules.svg",
        integrationDomain=domain, ruleIds=("adjust", "reserve"),
    )
    svg = figure.read_text(encoding="utf-8")
    assert "adjust (Adjust)" in svg and "reserve (Reserve)" in svg and 'id="centroid"' in svg
    mobileFigure = ExportRulePlot(
        model, inputs, Path(temporaryDirectory) / "rules-mobile.svg",
        integrationDomain=domain, ruleIds=("adjust", "reserve"), mobile=True,
    )
    assert 'id="centroid"' in mobileFigure.read_text(encoding="utf-8")
```

[![The wide rule export shows Adjust clipped at 0.5, Reserve at zero and the aggregate centroid at response 0.5.](../assets/figures/plot-export-rules.svg)](../assets/figures/plot-export-rules.svg)

[![Narrow rule export with stacked panels, readable rule IDs, the same firing levels and the same centroid at 0.5.](../assets/figures/plot-export-rules-mobile.svg)](../assets/figures/plot-export-rules-mobile.svg)

`mobile=True` narrows the layout and wraps the headers. Both exports retain
the same grades, response coordinates, rule IDs and centroid. Open either
image at its original size for the editable SVG labels.

Without `integrationDomain` the Mamdani diagram contains the aggregate.
The `displayWindow` controls visible coordinates. When no rule fires, the
diagnostic figure displays each rule with strength zero. A numerical or
domain failure shows the evaluation error instead of an inferred output.
Sampling and publication errors propagate and preserve existing files.

## Inference response plots {#inference-response-plots}

Use one axis for a curve with other inputs fixed, or two axes for a heatmap.
Each axis tuple gives inclusive bounds and a sample count. Axis declaration
order sets the horizontal and vertical directions. Use the same plot extra
for both figures.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import ContinuousUniverse, LinguisticTerm, NegationPolicy, ScalarFuzzySet, SNormPolicy, SShoulder, TNormPolicy
from fuzzyroutines.inference import AffineConsequent, FuzzyVariable, InferencePolicy, SugenoModel, SugenoRule, TermCondition
from fuzzyroutines.response_plots import ExportResponsePlot

unit = ContinuousUniverse(0, 1, True, True)
active = LinguisticTerm("Active", ScalarFuzzySet(unit, SShoulder(0, 1)))
inputs = (FuzzyVariable("Signal", (active,)), FuzzyVariable("Load", (active,)))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
consequent = AffineConsequent(0, (("Signal", 0.75), ("Load", 0.25)))
rule = SugenoRule("Respond", TermCondition("Signal", "Active"), consequent)
model = SugenoModel(inputs, (rule,), policy, unit)

with TemporaryDirectory() as temporaryDirectory:
    folder = Path(temporaryDirectory)
    curve = ExportResponsePlot(
        model, folder / "curve.svg", axes={"Signal": (0, 1, 21)}, fixedInputs={"Load": 0.25},
        inputUnits={"Signal": "mV", "Load": "N"}, outputUnit="mA",
    )
    heatmap = ExportResponsePlot(
        model, folder / "heatmap.png", axes={"Signal": (0, 1, 21), "Load": (0, 1, 11)},
        inputUnits={"Signal": "mV", "Load": "N"}, outputUnit="mA", maxEvaluations=250,
    )
    assert curve.read_bytes().startswith(b"<?xml")
    assert heatmap.read_bytes().startswith(b"\x89PNG")
```

[![Response curve with Signal in mV increasing along the horizontal axis, Load fixed at 0.25 N and the sample at Signal zero marked as undefined.](../assets/figures/plot-export-curve.svg)](../assets/figures/plot-export-curve.svg)

[![Response heatmap with Signal in mV on the horizontal axis and Load in N on the vertical axis. The zero-Signal column is masked, and the brightest cell is at Signal 1 and Load 1.](../assets/figures/plot-export-heatmap.png)](../assets/figures/plot-export-heatmap.png)

The SVG curve has 21 display coordinates. For the valid point at 0.5 mV it
shows 0.4375 mA. The PNG heatmap evaluates 21 Signal values by 11 Load values.
Its colorbar gives the response in mA, with 1 mA at the upper-right corner.
Signal zero fires no rule at any load, so the first heatmap column is masked.

For Mamdani response plots, supply an explicit `integrationDomain` for
centroid evaluation. Each plot states its grid, fixed inputs and masked
sample counts. Gaps and categorical cells identify invalid, undefined or
numerically failed samples. A plot with no valid samples shows the masks.
The limit is 10,000 model calls and can be lowered with `maxEvaluations`.
Sampling does not establish monotonicity or global coverage.

## Keep an exported file {#keep-an-exported-file}

Install `fuzzyroutines[config,plot]` for the JSON project fixture and the
Matplotlib and Pillow exporters. Run from the repository root. This command
evaluates the `centroid` model at `risk=0.25` and writes a narrow SVG with the
project's normalized output coordinate on the horizontal axis and membership
grade on the vertical axis. The setup comes from the [checked-in project fixture](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/5328762e335aab3ba32a47aa2922223a2a9731f7/docs/schemas/config-v1/fixtures/valid-project.json).

```bash
python -m pip install 'fuzzyroutines[config,plot]==2.2.339'
mkdir -p plot-output
python -m fuzzyroutines plot --project docs/schemas/config-v1/fixtures/valid-project.json \
  --model centroid --rules --input risk=0.25 --mobile --output plot-output/mamdani-trace.svg
```

`plot-output/mamdani-trace.svg` remains after the command exits. A second run
refuses an existing file by default. Append `--overwrite` to replace it after
the new export succeeds.
