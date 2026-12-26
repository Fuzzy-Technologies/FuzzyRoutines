<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Fuzzy calculator {#standalone-json-calculator}

Use the installed `fuzzyroutines` command to validate v1 models and projects,
evaluate one membership grade, classify a coordinate, or run scalar Mamdani
or Sugeno inference. Use `.json`, `.yaml`, or `.yml` files for the model
or project. For batches, supply observations separately as JSON or CSV.

Run `python -m fuzzyroutines` with the same arguments to use the current
interpreter when several Python environments are installed.

Run `fuzzyroutines infer --help` to choose an input format. A label identifies
a term. A Sugeno model also needs rules with constant or affine consequents.
Use `--input ID=NUMBER` for a measured value. To convert a term to a coordinate,
use the exact term ID in `--term-input ID=TERM` with `--encoding representative-centroid`.
The input scale must declare representative windows and a centroid policy.

## Install the command {#install}

In a fresh CPython 3.13 or 3.14 environment, point `FUZZYROUTINES_WHEEL`
to the absolute path of the reviewed wheel containing this CLI. Install its
`config` extra for schema validation. Help and version write plain text to
stdout and also work with the base wheel. Version prints the wheel's metadata
version. Install `[config,yaml]` for YAML files.

```bash
: "${FUZZYROUTINES_WHEEL:?Set the absolute path to the reviewed CLI wheel}"
python -m pip install "${FUZZYROUTINES_WHEEL}[config]"
fuzzyroutines --help
fuzzyroutines --version
```

## Four commands in POSIX shells and PowerShell {#console-recipes}

Install the matching 2.2 wheel with `[config,yaml,plot]`. Download just
[workflows.yaml](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/examples/workflows.yaml)
and run each line from its directory. The first three commands also work
without the plot extra.

```sh
fuzzyroutines fuzzify --project workflows.yaml --model measure --scale room --x 24
fuzzyroutines infer --project workflows.yaml --evaluation fan
fuzzyroutines infer --project workflows.yaml --evaluation score
fuzzyroutines plot --project workflows.yaml --rules --evaluation fan --output fan.svg
```

1. Classify 24 °C. Expect `comfort` with grade `2/3` and `warm` at `1/8`.
2. Compute the Mamdani fan duty. Expect `37/96` within 1e-10.
3. Inspect the Sugeno score. The two contributions sum to `0.37` within 1e-12.
4. Save the fan rule diagram. Expect SVG output in a fresh `fan.svg` file.

Try `fuzzyroutines infer --project workflows.yaml --model fan --input demand=oops`.
The parser reports `usage` on stderr and exits with code 2.
Replace `oops` with the JSON number `0.25` to reproduce the second command.

## Create a model {#model}

Save this Sugeno model from a POSIX shell. Keep the quotes around the Unicode
file name, which contains a space. Each command resolves relative paths from
the working directory.

```bash
cat > 'модель α.json' <<'JSON'
{
  "kind": "model",
  "schemaVersion": 1,
  "universes": {"unit": {"kind": "continuous", "left": 0, "right": 1, "leftClosed": true, "rightClosed": true}},
  "memberships": {"triangle": {"family": "triangle", "parameters": {"left": 0, "peak": 0.5, "right": 1}}},
  "scales": {
    "risk": {
      "universe": "unit",
      "terms": [{"id": "middle", "name": "Middle", "membership": "triangle"}],
      "representatives": {
        "windows": {"middle": {"left": 0, "right": 1}},
        "policy": {"absoluteTolerance": 1e-12, "relativeTolerance": 1e-10, "maximumDepth": 20}
      }
    }
  },
  "inference": {
    "kind": "sugeno",
    "inputs": [{"id": "risk", "name": "Risk", "scale": "risk"}],
    "policy": {"conjunction": "logic", "disjunction": "logic", "negation": {"family": "standard"}},
    "rules": [{
      "id": "balanced",
      "name": "Balanced",
      "antecedent": {"kind": "term", "input": "risk", "term": "middle"},
      "consequent": {"kind": "constant", "value": 0.25},
      "weight": 1
    }],
    "outputUniverse": "unit"
  }
}
JSON
```

The triangle peaks at 0.5 and has grade 0.5 at 0.25. The single rule returns
0.25 whenever it fires. Membership grades are degrees of membership.

## Evaluate from the shell {#evaluate}

`--project` supplies the file even when it holds a standalone model. Use the
case-sensitive IDs `risk` and `middle`. `Middle` is its display label.
A standalone model has no `--model` or `--evaluation` selector.

```bash
fuzzyroutines validate --project 'модель α.json'
fuzzyroutines membership --project 'модель α.json' --scale risk --term middle --x 0.25
fuzzyroutines fuzzify --project 'модель α.json' --scale risk --x 0.25
fuzzyroutines infer --project 'модель α.json' --input 'risk=0.5'
```

Each line below is a separate result on stdout, in command order. Machine
results use sorted keys and one trailing LF. Arrays retain model order.

```json
{"command":"validate","result":{"kind":"model","schemaVersion":1},"resultVersion":1}
{"command":"membership","result":{"coordinate":0.25,"grade":0.5,"scale":"risk","term":"middle"},"resultVersion":1}
{"command":"fuzzify","result":{"confidence":0.5,"coordinate":0.25,"match":true,"memberships":[{"grade":0.5,"term":"middle"}],"scale":"risk","selectedTerms":["middle"],"tiedTerms":["middle"]},"resultVersion":1}
{"command":"infer","result":{"kind":"sugeno","method":"normalized-weighted-average","value":0.25},"resultVersion":1}
```

## Select a project model or evaluation {#project-selection}

With a v1 project, use `--model` to choose a case-sensitive model ID.
An explicit `--evaluation` selects its model unless you also provide the
same model ID. With neither option, the command uses `defaults.model`
when declared. A one-model project still needs a selection.

The example assumes a YAML project called `проект β.yaml` with a saved
evaluation named `quarter`. Explicit inputs override that named evaluation
by input ID. Without a named evaluation, explicit inputs form the entire
binding. If you supply neither, inference uses the declared default
evaluation when it belongs to the selected model. `--explain` enables the
trace, and saved evaluations can request it directly.

```bash
fuzzyroutines validate --project 'проект β.yaml'
fuzzyroutines infer --project 'проект β.yaml' --evaluation quarter
fuzzyroutines infer --project 'проект β.yaml' --evaluation quarter --input 'risk=0.8' --explain
```

## Encode a term explicitly {#representatives}

`--term-input` selects a term ID on the input's scale and requires
`--encoding representative-centroid`. For this symmetric triangle, the
declared window `[0, 1]` gives the representative 0.5. The encoded
coordinate undergoes the same domain validation as a numeric input.
Supply each input once, either numerically or by term. Add `--explain`
to inspect the ordered membership and rule evidence.

```bash
fuzzyroutines infer --project 'модель α.json' --term-input 'risk=middle' --encoding representative-centroid --explain
```

```json
{"command":"infer","result":{"kind":"sugeno","method":"normalized-weighted-average","trace":{"inputGrades":[{"grade":1.0,"input":"risk","term":"middle"}],"rules":[{"antecedentGrade":1.0,"consequentValue":0.25,"contribution":0.25,"firingStrength":1.0,"normalizedStrength":1.0,"rule":"balanced","weight":1.0}]},"value":0.25},"resultVersion":1}
```

## Run a batch {#batch}

Read from a file with `--input PATH` or from stdin with `--input -`.
Specify `--format json` or `--format csv` for either source. Both formats
accept UTF-8 input of up to 1,048,576 bytes and 4,096 data rows. Declare
each case-sensitive input ID once. The optional first column `$id`
preserves caller-supplied string IDs, including repeats.

```bash
printf '%s\n' '$id,risk' 'quarter,0.25' 'outside,1.1' |
  fuzzyroutines infer-batch --project 'модель α.json' --input - --format csv --on-error row
```

The equivalent JSON input is
`{"columns":["$id","risk"],"rows":[["quarter",0.25],["outside",1.1]]}`.
JSON null and empty CSV coordinates count as missing values. Numeric
coordinates use the same domain and finite number rules as `infer`.
Each row supplies its entire binding, without inputs from a saved evaluation.

The example exits `0` and writes two JSON Lines records to stdout. Index
`0` has the ID `quarter` and the value `0.25`. Index `1` has the ID
`outside` and an `outside-domain` evaluation error. Handle each record's
`result` or `error` field. With the default `--on-error fail-fast`, the
same input exits `4`, leaves stdout empty, and sends the diagnostic with
the failing row's identity to stderr. Malformed input, invalid headers,
and exceeded limits fail either policy for the whole invocation.

The default `--backend scalar` supports Mamdani and Sugeno. Install the
`numpy` extra alongside `config` and pass `--backend numpy` to evaluate an
eligible Sugeno model through the public NumPy batch API. Batch output is
trace-free.

## Export membership figures {#plot}

Install `[config,plot]` for JSON plots or `[config,yaml,plot]` for YAML
plots. The renderer works without a graphical session.

From the repository root, render the [temperature project](../../../../adr/evidence/0025/plot-project.json).
Create the parent directory and quote paths with spaces.

```bash
mkdir -p 'plot output'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --output 'plot output/temperature.png'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --plot temperature --output 'plot output/temperature.jpg' --background '#101820'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --model weather --scale temperature --output 'plot output/temperature.svg'
```

A preset supplies the model, scale, title, axis label, and any term colors.
The project appends the selected universe's declared units to the axis label.
Without `--plot` or `--scale`, a project uses the default plot when it belongs
to the selected model. Use `--scale` for a standalone model or for a project
scale without its preset. Scales with one term produce a single membership
curve. Continuous plot sampling needs a bounded universe.

The filename suffix selects the format. Both `.jpg` and `.jpeg` require a
quoted opaque `--background '#RRGGBB'`. Add `--overwrite` to replace an
existing figure atomically. The command writes the figure to the given path
and returns one JSON record. For the SVG command above, the record is

```json
{"command":"plot","result":{"format":"svg","output":"plot output/temperature.svg"},"resultVersion":1}
```

## Diagnose inference rules {#diagnostics}

Run `diagnose` on a validated scalar model or select one model from a
project. Without a sample source it reports structural findings, including
zero-weight rules, duplicates and potentially conflicting consequences.
The ordinary v1 loader still rejects invalid model references before
inspection. Use `--axis ID=LEFT:RIGHT:COUNT` for an inclusive grid or
`--dataset PATH` for observed rows. Each non-sampled model input needs a
fixed `--input ID=NUMBER`. Set `--direction ID=nondecreasing`,
`ID=nonincreasing` or `ID=unchecked`. Omitted directions are unchecked.
`--absolute-tolerance` and `--relative-tolerance` default to zero.

The dataset uses the same JSON table or CSV format as `infer-batch`.
JSON is the default, `--dataset-format csv` selects CSV, and `--dataset -`
reads stdin. A first `$id` column supplies unique string row IDs. Without it,
IDs are zero-based source indices. Columns supply the non-fixed inputs once.
The table is capped at 1,048,576 bytes and 4,096 rows. Grid products are capped
at 10,000 points. `--max-evaluations` can lower either sample limit.

```bash
fuzzyroutines diagnose --project examples/rule_audit_project.json --model minimum \
  --axis x=0:1:9 --axis y=0:1:9 --direction x=nonincreasing --direction y=nonincreasing \
  --format text
fuzzyroutines diagnose --project examples/rule_audit_project.json --model product \
  --axis x=0:1:9 --axis y=0:1:9 --direction x=nonincreasing --direction y=nonincreasing
```

The example models differ only in conjunction. Minimum gives six violations
in 72 adjacent `x` pairs. Product gives zero violations on the same grid.
Both report zero `y` violations. A completed report exits `0` with or without
findings, including individual samples without scalar output. Use
`result.structural` and `result.sampled.inputSensitivity` to enforce your
own acceptance criteria. The default JSON is a single calculator v1 record.
The sampled report includes input and rule wire IDs, the sampling plan,
operator settings, sample outcomes, coverage and directional witnesses.
`ruleOrder` aligns the firing vectors. Exact output differences and
comparison tolerances are strings of the form `n` or `n/d`. Sample coordinates
and scalar outputs use the calculator's JSON number encoding. `--format text`
prints a readable summary. A checked direction with zero comparable pairs
is `insufficient`.

Use the existing plot views to examine a witness. Pass the witness's fixed
inputs and varied axis to `plot --response`. Pass all coordinates from one
endpoint to `plot --rules`. For example, the minimum model increases from
`11/32` to `29/80` as `x` goes from 0 to `1/8` at `y=3/4`.

```bash
fuzzyroutines plot --project examples/rule_audit_project.json --model minimum \
  --response --axis x=0:1:9 --input y=0.75 --output response.svg
fuzzyroutines plot --project examples/rule_audit_project.json --model minimum \
  --rules --input x=0.125 --input y=0.75 --output contributions.svg
```

Plotting uses the optional `plot` extra and explicit destinations. The
sampled diagnostics do not write files or modify the model. A clean sampled
direction describes only the evaluated pairs.

## Compose named outputs {#compose}

Use `compose` with the separately versioned JSON composition envelope to evaluate
several independent scalar models on one named observation. See the
[fan and alert recipe](../../../../recipes/named-outputs.md) for reporting,
round-tripping the envelope and drawing a labelled component.

## Handle failures in scripts {#errors}

Exit `0` indicates success. A failed invocation leaves stdout empty and
writes one JSON object to stderr. Handle the exit status and `error.category`.
Diagnostic wording can change.

- `2` (`usage`) covers invalid options, numbers or bindings.
- `3` (`configuration`) covers invalid or unsupported configuration. Codec
  errors include `detailCategory` and an RFC 6901 `pointer`.
- `4` (`evaluation`) covers a domain violation, undefined representative,
  or inference with no firing rule.
- `5` (`io`) covers a file access failure.
- `6` (`capability`) covers missing optional support.

At coordinate 0 the only term has grade zero, so this model exits `4`.

```bash
fuzzyroutines infer --project 'модель α.json' --input 'risk=0'
```

```json
{"error":{"category":"evaluation","message":"inference is undefined because no rule fires"},"resultVersion":1}
```

With a base wheel installed without `[config]`, `validate` on the valid
model exits `6` and writes this diagnostic.

```json
{"error":{"category":"capability","message":"Install fuzzyroutines[config] to validate model configuration."},"resultVersion":1}
```

With `[config]` installed, a duplicated `kind` key produces exit `3`.
The pointer identifies the duplicate field.

```bash
printf '{"kind":"model","kind":"model"}\n' > 'ошибка α.json'
fuzzyroutines validate --project 'ошибка α.json'
```

```json
{"error":{"category":"configuration","detailCategory":"malformed-document","message":"Duplicate JSON object key.","pointer":"/kind"},"resultVersion":1}
```

See the [JSON configuration API](../../../content/en/api/modern/configuration.md) for the
Python equivalents of model loading and saving.
