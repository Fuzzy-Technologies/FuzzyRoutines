<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Convert a text FIS from the command line

Use `fis validate` to check a UTF-8 FIS 2.0 file and list its inputs, outputs
and rule count. Use `fis convert` to exchange the model with configuration v1.
Keep the original file. The examples below use synthetic data and native
Python evaluation. Both directions still need verification in MATLAB.

Run the commands from the source checkout in a Bash shell with the
`config` and `yaml` extras installed. The filename extension selects the
format. Each conversion needs `--discard-metadata` because source formatting
and some names have no equivalent in the destination. Existing files require
`--overwrite`. The input and output must identify different files.

## One Sugeno output through YAML

The [Sugeno reader](../api/modern/fis.md) supports constant and affine
consequents. At `input1=2` the example gives **4**. Export selects
`fisModel` from the generated project. Supply `--output-name` for scalar
Sugeno. Scalar Mamdani uses its own output variable name.

```bash
fisScratch=$(mktemp -d)
fisFixture=docs/adr/evidence/0028/weighted-response.fis

python -m fuzzyroutines fis validate --input "$fisFixture" --no-firing raise
python -m fuzzyroutines fis convert --input "$fisFixture" --output "$fisScratch/response.yaml" \
  --no-firing raise --discard-metadata
python -m fuzzyroutines infer --project "$fisScratch/response.yaml" --input input1=2
python -m fuzzyroutines fis convert --input "$fisScratch/response.yaml" --output "$fisScratch/response.fis" \
  --model fisModel --name weighted_response --output-name response --discard-metadata
python -m fuzzyroutines fis validate --input "$fisScratch/response.fis" --no-firing raise
```

## Two Mamdani outputs through JSON

The [Mamdani reader](../api/modern/mamdani-fis.md) uses each output's own
integration interval. At `input1=0.25`, the first rule contributes only to
`output1`. The second rule has weight `0.5` and contributes to both outputs.
Expect the centroids $527/1464$ (about 0.35997) and $11$, in that order.

```bash
fisScratch=$(mktemp -d)
fisFixture=tests/fixtures/fis/mamdani-two-outputs.fis

python -m fuzzyroutines fis validate --input "$fisFixture" --no-firing raise
python -m fuzzyroutines fis convert --input "$fisFixture" --output "$fisScratch/responses.json" \
  --no-firing raise --discard-metadata
python -m fuzzyroutines compose --project "$fisScratch/responses.json" --input input1=0.25
python -m fuzzyroutines fis convert --input "$fisScratch/responses.json" --output "$fisScratch/responses.fis" \
  --name 'Two response shapes' --rule-order rule1 --rule-order rule2 --discard-metadata
python -m fuzzyroutines fis validate --input "$fisScratch/responses.fis" --no-firing raise
```

## What can travel in both directions

- Use flat type-1 rules with AND (`min`, `prod`) or OR (`max`, `probor`).
  Mamdani uses `min` or `prod` for implication, `max` or `probor` for aggregation
  and `centroid` for defuzzification. Sugeno uses `prod`, `sum` and `wtaver`.
  With `--no-firing raise`, a missing response raises a native inference error.
- A scalar project can use JSON or YAML. For multiple outputs use a
  [JSON composition](../api/modern/composition.md) with `fail-fast`,
  shared input routing, one model family and matching operators. In a Sugeno
  composition, each output name must match `[A-Za-z][A-Za-z0-9_-]{0,63}`.
- For a composition, supply `--rule-order` once per rule in the original
  shared order.
  Each component must agree with that order for the rules it uses.
  The [writer](../api/modern/fis-writer.md) checks representability.
  Named units and custom centroid settings cannot be exported.

Read the JSON result on standard output. On failure check standard error
and the exit code. Codes 2–6 indicate usage, configuration, evaluation,
file access and missing capabilities, respectively. FIS profile errors include
`detailCategory`, `path` and `line` (null when no source line applies).
If exit code 5 reports `already published`, the destination was written
but its temporary hard link could not be removed. Check both paths in
the message before retrying.
