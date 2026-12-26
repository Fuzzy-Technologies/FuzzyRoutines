<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0025: Fuzzy calculator command contract

- Status: Proposed for 2.2
- Date: 2026-11-06
- Task: [#389](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/389)
- Feature: [#359](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/359)
- Builds on: [ADR-0016](0016-linguistic-encodings-and-historical-preset.md), [ADR-0017](0017-scalar-fuzzy-rule-inference.md), and [ADR-0021](0021-versioned-project-configuration.md)

## Context

People and automation need a small installed calculator with stable results,
visible choices, and actionable errors. The existing scalar API owns fuzzy
semantics. A CLI invocation selects data, binds inputs and renders results
using the same model and policies.

## Decision

Install the `fuzzyroutines` entry point. Select a local v1 model or project
envelope with the required `--project PATH` on every operation. Dispatch
`.json` to the JSON codec and `.yaml` or `.yml` to the optional safe YAML
codec when installed. Unsupported suffixes and unavailable capabilities fail
explicitly. Relative paths resolve against the caller's working directory.
Validation reads only the specified document. There is no expression parser,
plugin resolution, shell expansion by the calculator, or implicit resource
loading.

The syntax below puts options after the command. Square brackets indicate
optional arguments, and an ellipsis indicates a repeatable option.

```text
fuzzyroutines membership --project PATH [--model NAME] --scale ID --term ID --x NUMBER
fuzzyroutines fuzzify --project PATH [--model NAME] --scale ID --x NUMBER
fuzzyroutines infer --project PATH [--model NAME] [--evaluation ID] [--input ID=NUMBER ...] [--term-input ID=TERM ... --encoding representative-centroid] [--explain]
fuzzyroutines infer-batch --project PATH [--model NAME] --input PATH --format json|csv [--on-error fail-fast|row] [--backend scalar|numpy]
fuzzyroutines validate --project PATH
fuzzyroutines plot --project PATH [--model NAME] [--plot ID | --scale ID] --output PATH [--background COLOR] [--overwrite]
fuzzyroutines plot --project PATH [--model NAME] --rules [--evaluation ID] [--input ID=NUMBER ...] [--mobile] --output PATH [--background COLOR] [--overwrite]
fuzzyroutines plot --project PATH [--model NAME] --response --axis ID=LEFT:RIGHT:COUNT [--axis ID=LEFT:RIGHT:COUNT] [--input ID=NUMBER ...] [--mobile] --output PATH [--background COLOR] [--overwrite]
```

`NAME` and `ID` select exact, case-sensitive configuration IDs. A standalone
model needs no selector and rejects `--model`, `--evaluation` and `--plot`.
A project resolves the effective model in this order:

1. An explicit `--model`.
2. The model referenced by an explicit `--evaluation` or `--plot`.
3. The project's declared `defaults.model`.

An explicit model and a named scenario or preset must agree when combined.
An absent selection fails even for a singleton project. An unknown explicit
ID fails without falling back. An explicit `--scale` and an explicit
`--plot` are mutually exclusive.

- **Membership** evaluates the selected term at the supplied coordinate. It
  returns its ID, coordinate and scalar grade.
- **Fuzzify** classifies the coordinate under the scale's declared policy.
  If omitted, use the scalar API's default. Return every term grade in scale
  order, confidence, tied and selected IDs, and match status. A no-match
  classification is a successful result with empty selections.
- **Infer** executes the selected model's existing scalar inference. An
  explicit `--evaluation` supplies the base inputs. Otherwise, explicit input
  options form the entire binding, or, if none are supplied, use the project's
  declared `defaults.evaluation` when it applies to the selected model.
  A mismatched default is inapplicable. Explicit input options override a
  named scenario per ID. An unknown ID, a duplicate ID across input options,
  or any missing final input fails. `--explain` enables the trace. In its
  absence, use the selected scenario's trace flag or false without a scenario.
- **Infer-batch** evaluates explicitly supplied numeric rows. It accepts a
  local file or reads stdin when `--input -` is supplied. The selected model
  provides the input schema. Each row provides a complete binding and uses
  the model's declared evaluation policy. Saved evaluations and their trace
  flags do not apply. The default `scalar` backend uses the same Mamdani or
  Sugeno evaluation as `infer`. Explicit `numpy` uses the public
  `EvaluateSugenoBatch` for eligible Sugeno models as defined in ADR-0023.
  An unavailable dependency returns exit `6`. An unsupported model returns
  exit `2`. No backend fallback occurs.
- **Validate** checks the entire envelope, including unused models, and
  returns its kind and schema version on success. It never runs inference
  or renders a plot. Other commands also validate the entire envelope before
  selecting their target.
- **Plot** uses the explicitly selected preset or scale. When neither is
  supplied, use the declared default plot if it applies to the selected
  model. A plot without a preset or scale fails. Use preset title, axis label
  and colors when selected. Append the selected model's declared universe
  units in parentheses to the axis label. Unspecified term colors retain their
  palette slots. Require an explicit output path with
  `.png`, `.jpg`, `.jpeg`, or `.svg` suffix, matched case-insensitively.
  JPEG requires `--background COLOR` for both `.jpg` and `.jpeg`. The color
  must be an opaque `#RRGGBB` token: a literal `#` followed by exactly six
  ASCII hexadecimal digits. Quote the token in the shell. The renderer
  composites the canvas and axes over that color before RGB encoding, as
  specified by ADR-0022. Missing or invalid JPEG colors and use of the flag
  with PNG or SVG are usage errors before any rendering or output write.
  A pre-existing output fails unless `--overwrite` is supplied. The plot
  task owns the remaining format and sampling policies. No rendering occurs
  when support is unavailable. The destination directory must exist. A scale
  with one term renders a single membership function. A continuous membership
  scale needs a bounded universe.
- **Plot rules** selects one scalar inference trace. The `--rules`, `--response`,
  `--plot` and `--scale` targets are mutually exclusive. `--evaluation` is
  allowed for a project's rule trace and supplies its starting inputs.
  `--input` overrides those inputs by wire ID. Without an explicit scenario,
  supply every input directly. The figure shows stable rule IDs, firing
  evidence, and the Mamdani aggregate and centroid when configured, or the
  Sugeno consequents and contributions. An evaluation failure diagnosed in the
  figure remains an explicit diagnostic, with no invented output values.
- **Plot response** takes one inclusive grid axis for a response curve or two
  ordered axes for a heatmap. Each bound uses the shared number grammar. Each
  axis needs increasing bounds and an integer count of at least two. The
  product of counts must not exceed 10,000. Bind every input once as an axis
  or a fixed `--input`. Mamdani requires the selected model's configured
  centroid interval. The axes and fixed values use project universe units
  when supplied. Invalid, undefined and numerical samples are masked and
  counted in the figure. A sampled grid provides observations at its declared
  coordinates. Both inference plot modes share the same publication and
  format options as membership plots. `--mobile` selects a narrow layout for
  these two modes while preserving the evaluated samples and trace values.

Numeric tokens use the JSON number grammar and ADR-0021's finite binary64
conversion policy. Each resulting input coordinate must belong to its
declared universe. `--term-input` requires the explicit
`--encoding representative-centroid` policy and the input scale's declared
representative windows and centroid policy. Select a term by ID and pass its
resolved exact label to the ADR-0016 scalar encoding. The resulting coordinate
goes through the same input validation as a numeric coordinate. Missing
windows, unknown terms, undefined centroids, and an encoding flag with no
term inputs fail. A term is an identifier in a configured scale. An argument
like `--input 'risk=Low + Min'` is invalid. There is no term arithmetic or
implicit mapping from labels to numbers.

### Streams and exit status

Single-result machine operations emit one UTF-8 JSON object followed by LF. A success object
on stdout has `resultVersion: 1`, `command`, and `result`. Within
`result`, use the command-specific fields below. Keys use ASCII ordering and
arrays retain declaration order. Numbers are finite. Locale, color, and
terminal settings cannot change machine output. An error leaves stdout empty
and emits one object on stderr with `resultVersion: 1` and `error`. The
error contains a stable `category`, diagnostic `message`, and, for codec
errors, the codec's `pointer` and finer `detailCategory`. The pointer is
empty for an envelope-level error. Diagnostic wording is not stable. No
traceback is part of the machine contract. Help and version emit plain text
on stdout and return zero.

- `membership` returns `scale`, `term`, `coordinate`, and `grade`.
- `fuzzify` returns `scale`, `coordinate`, `memberships` (ordered
  `{term, grade}` records), `confidence`, `tiedTerms`, `selectedTerms`,
  and `match`.
- `infer` returns `kind`, `method` and `value`. For Mamdani with no scalar
  selection, `value` is null and `method` is `fuzzy-set`. The `centroid`
  block retains its `adaptive-simpson` method and numerical policy. With an
  explicit `defuzzification` block, apply `bisector`, `som`, `mom` or `lom`
  to the aggregate on the declared window and report that method ID and its
  scalar result. The aggregate evaluator stays in memory. If enabled,
  `trace` has `inputGrades` (ordered `{input, term, grade}` records) and
  `rules` (ordered records with `rule` ID, `antecedentGrade`, `weight` and
  `firingStrength`). A Sugeno rule record also carries `consequentValue`,
  `normalizedStrength`, and `contribution`. No trace key is emitted when off.
- `infer-batch` returns one JSON Lines record per successful or reported
  failed row, in input order. Each record has `resultVersion: 1`,
  `command: "infer-batch"`, and `row` containing a zero-based `index` and
  the supplied string `id`, if available. A successful record carries the
  same `result` fields as `infer` with its trace disabled. A failed
  record carries `error` with `category`, `detailCategory`, and `message`.
- `validate` returns `kind` and `schemaVersion`.
- `plot` returns `output` (the supplied path) and `format` (one of
  `png`, `jpeg`, or `svg`). The file is the only plot payload.

Exit codes and error categories are stable:

- `0` for success.
- `2`, `usage`, for invalid arguments, number syntax or conversion, and
  invalid or incomplete target or input bindings.
- `3`, `configuration`, for malformed, unsupported or semantically
  invalid envelopes, preserving the codec diagnostic.
- `4`, `evaluation`, for domain violations, no firing, undefined
  representative or defuzzification results, numerical failures, and renderer errors
  on otherwise valid requests. A successfully published diagnostic plot or
  response plot with masked points returns `0` and its output path.
- `5`, `io`, for file access, output conflicts and write failures.
- `6`, `capability`, for missing optional codec or renderer support.

Process requests in command syntax, file access and validation, selection and
binding, then evaluation or rendering order. Report the first failure. No
failed command emits a partial successful JSON result.

### Batch input and row policy

The explicit `--format` applies to either source. Both formats use UTF-8
and accept at most 1,048,576 bytes and 4,096 data rows. The command checks
the table before producing output and evaluates NumPy rows in bounded
chunks. A JSON table has exactly two members, `columns` and `rows`. The
former is an array of column names and the latter is an array of positional
row arrays. CSV uses comma separators, double-quoted fields, and a header
containing the same names. Both formats require each case-sensitive model
input ID exactly once, in any column order.

An optional first column named `$id` carries a nonempty string, preserved
verbatim on the corresponding result or error. IDs may repeat. The index
always identifies the input record, even when a row ID is unavailable.
Quoted multiline CSV fields occupy a single record. An empty table with
a valid schema emits zero records.

JSON coordinates are number tokens. CSV coordinates use the same JSON
number grammar and finite binary64 conversion as `infer`. JSON null and
an empty CSV coordinate are missing values. Wrong widths, bad row IDs,
missing values, and invalid numbers are row errors with category
`usage`. Domain violations, undefined results including no firing, and
numerical errors are row errors with category `evaluation`. Coordinates
are neither clipped nor imputed. Malformed input, invalid columns, limit
violations, and backend availability or eligibility errors fail the
invocation in either mode.

By default, `--on-error fail-fast` reports the first failing row on
stderr with its `row` identity, returns exit `2` or `4`, and leaves
stdout empty. With `--on-error row`, a completely processed table exits
`0` with one result or error per input row on stdout and empty stderr.
Global failures have no row identity and retain their standard exit
category.

### Acceptance cases

Run the evaluation cases against the tracked
[project fixture](../schemas/config-v1/fixtures/valid-project.json) from
the repository root. The plot commands use the [temperature project](evidence/0025/plot-project.json). The YAML invocation assumes an equivalent v1 project
file supplied by the caller once the optional codec is installed.

```sh
fuzzyroutines validate --project docs/schemas/config-v1/fixtures/valid-project.json
fuzzyroutines membership --project docs/schemas/config-v1/fixtures/valid-project.json --scale risk --term high --x 0.25
fuzzyroutines fuzzify --project docs/schemas/config-v1/fixtures/valid-project.json --model weighted --scale risk --x 0.25
fuzzyroutines infer --project docs/schemas/config-v1/fixtures/valid-project.json --evaluation quarter --explain
fuzzyroutines infer --project model.yaml --model weighted --input risk=0.8 --explain
printf '%s\n' '$id,risk' 'quarter,0.25' 'outside,1.1' | fuzzyroutines infer-batch --project docs/schemas/config-v1/fixtures/valid-project.json --input - --format csv --on-error row
mkdir -p 'plot output'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --output 'plot output/temperature.png'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --plot temperature --output 'plot output/temperature.jpg' --background '#101820'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --scale temperature --output 'plot output/temperature.svg'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --output 'plot output/missing-background.jpeg'
```

Validation returns project v1. Membership and fuzzification return the
fixture's high grade of `0.125` at `0.25`. The quarter evaluation fires
`base` and `increase` at `0.875` and `0.125`, yielding a Sugeno value
of `0.296875`. With explicit risk `0.8`, the
equivalent project yields approximately `0.848`. An explicit
`--model centroid --evaluation quarter` fails with usage exit `2`. The
fixture with [an unresolved reference](../schemas/config-v1/fixtures/invalid-semantic-reference.json)
fails with configuration exit `3` and the underlying reference pointer.
Re-running the plot command against the same path without `--overwrite`
fails with I/O exit `5`.

The batch command returns the value `0.296875` with row ID `quarter` at
index `0` and an `outside-domain` evaluation error with row ID `outside`
at index `1`. Repeating it with `--backend numpy` preserves both outcomes
when the NumPy extra is installed. Omitting `--on-error row` returns exit
`4` and the error record on stderr.

With the renderer installed and a fresh output path, the JPEG command with
`#101820` exits `0`, writes an opaque RGB JPEG, and emits
`{"command":"plot","result":{"format":"jpeg","output":"plot output/temperature.jpg"},"resultVersion":1}`
on stdout followed by LF. The missing-background command exits `2`, leaves
stdout empty, emits a JSON error on stderr with `error.category` equal to
`usage`, and does not create `missing-background.jpeg`.

The [defuzzification example](../../examples/defuzzification_project.json)
stores the same Mamdani output with each selection method. At `load = 0.5`
the `bisector` model emits `method: "bisector"` and `value: 0.40625`.
The `tied-mom` model emits `method: "mom"` and `value: 0.5`. Its mean
lies in the gap between the equal peaks. An explain request retains the
ordinary firing trace for either model. The same model declarations work
in YAML projects and scalar batches.

## Consequences

The installed evaluation and model inspection implementation belongs to
[#390](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/390), with
bounded tabular inference in [#391](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/391),
the JSON codec in [#385](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/385)
and renderer in [#394](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/394).
Project-file plotting belongs to [#395](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/395).
Executable examples and the EN/RU guides follow
[ADR-0010](0010-api-documentation-architecture.md) and
[ADR-0011](0011-multilingual-documentation-pipeline.md).
