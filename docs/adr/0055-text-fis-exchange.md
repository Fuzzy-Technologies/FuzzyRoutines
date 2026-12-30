<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->


# ADR-0055 Controlled two-way exchange of type-1 text FIS

**Proposed** for [#546](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/546).
Native MATLAB evidence is outstanding. No installed reader, writer or
compatibility claim follows from this proposal alone.

## Decision and scope

The owner requested bidirectional exchange in
[#371](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/371).
This supplies the use case required in [ADR-0028](0028-external-model-interchange-profile.md)
and extends its proposed import-only scope. Keep the
[original example and FuzzyLite evidence](evidence/0028/fis-reproduction.md)
unchanged. They do not establish MATLAB behavior. The native
[project](0021-versioned-project-configuration.md) and
[composition](0042-portable-named-outputs.md) remain canonical.

The following table defines qualification targets. Both directions must
preserve each supported field. Restrict writing to the verified intersection.
Read a complete model, validate it, then expose it to the caller. Validate
the entire export before opening a destination.

| FIS field           | Read into Python                                                                                                     | Write to text                                                                                                            |
|---------------------|----------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------|
| System              | One type-1 mamdani or sugeno system, finite declared counts, ordered sections                                        | Emit one system, exact counts and one-based indexes in declaration order                                                 |
| Input and Output    | Preserve names, finite increasing ranges and MF order. Generate stable local IDs by position                         | Require representable names and explicit ranges for every output, including Sugeno                                       |
| trimf and trapmf    | Map increasing knots to Triangle and Trapezoid, including a flat top of zero length                                  | Preserve the complete parameter vector and outlying feet, never clip knots to the declared range                         |
| Shoulders           | Verify the endpoint value. Use exact piecewise linear knots on the closed interval for equivalent repeated endpoints | Require a unique verified shape or preserved native source data. Reject a discontinuity or ambiguity                     |
| gaussmf and sigmf   | Gaussian(center, scale) reverses [sigma center]. Logistic uses [slope midpoint]. Verify constraints and sign         | Invert only the same formula on the same domain. No curve fitting                                                        |
| Antecedent          | One index per input, zero omits it, negative means standard complement. One flat AND or OR per row                   | Preserve input order, one literal per input, 1 for AND and 2 for OR. Reject nested mixtures and empty premises           |
| Rule and consequent | Product weight in [0,1]. Zero output index skips that output. Positive indexes select declared terms                 | Preserve rule order, weight and each output slot. Reject a row with no consequence, output NOT and invalid references    |
| AND and OR          | min or prod, max or probor, with standard negation                                                                   | Require shared logic or algebraic policies per operator, no custom families                                              |
| Mamdani             | min or prod implication, max or probor aggregation, centroid on each output range                                    | Preserve operators and geometry. Require explicit matching centroid domains. No aggregate-only or custom selector export |
| Sugeno              | prod, sum, wtaver. Constant order zero or linear coefficients in input order then bias                               | Require the full coefficient vector, filling absent inputs with zero. Reject weighted sums and callbacks                 |

## Loss and diagnostics

A single output maps to a scalar model. For multiple outputs, carry the
original rule row position into each active component of the
[named composition](0034-named-model-composition.md). Require a common
ordered external input map, identical terms and operator policies, compatible
rule identities, weights and premises. A skipped component contributes no
rule. Reject a component without rules. When writing, require an unambiguous
shared row map. Do not invent a join across independently authored rules,
combine output families, route component outputs into inputs or change
integration settings to force an export.

Preserve display names independently from IDs. Use UTF-8, LF and finite
round-trip decimals with a dot. Quote text once. Until escaping has been
verified in both directions, reject embedded quotes, newlines and control
characters. Vendor formatting and comments are outside model identity.
Require explicit acknowledgement of discarded presentation metadata.
Reject nonempty units or default output policies that the destination
cannot represent. Never substitute a range midpoint for an undefined
native inference. Report no firing and zero area separately. A MATLAB
warning with a numeric fallback is evidence of a policy difference.

Reject binary MAT, trees, type-2 models, executable text, callbacks, unknown
sections or fields, duplicate names or keys, unsupported membership families,
malformed vectors, nonfinite values and inconsistent counts. Treat the
input as inert data. Apply the existing 1 MiB and per-structure limits
before allocation, including expansion to named outputs. Diagnostics carry
a stable category, field path and input line when available, for example
`unsupported_operator` at `System.DefuzzMethod` or `bad_reference` at
`Rules[3].Output[2]`. Preserve the destination on every failure, including
an existing path without explicit overwrite permission.

## Verification before claiming support

Run [CaptureFisEvidence.m](evidence/0055/CaptureFisEvidence.m) in a licensed
MATLAB session with Fuzzy Logic Toolbox. From the repository root use a
new output directory outside this checkout.

```matlab
addpath(fullfile(pwd,"docs","adr","evidence","0055"))
CaptureFisEvidence(fullfile(tempdir,"fr-fis-0055"))
```

Keep the source revision, exact command, MATLAB release, toolbox version,
original text bytes, input order, reported warnings, row-level intermediate
values, output grids and SHA-256 digests of all files. Use only the original
synthetic models constructed by this script for the new evidence. Check
redistribution permission before attaching generated data. Compare a freshly
written and reloaded file with its source object. Repeat on the files emitted
by the installed Python writer, then read the MATLAB exports back into Python.
Use the same inputs, including endpoints, ties, omitted terms, partial
weights, a negated condition and the no-fire case. Qualify additional
matrix entries with separate fixtures before enabling them.

Freeze the following limits before collecting results. Require exact
identities, counts, order, references and support categories. On successful
rows require absolute error at most `1e-12` in grades, firings and aggregate
ordinates and `1e-10 * max(1, outputWidth)` in affine and normalized Sugeno
outputs. Compare Mamdani sampled results at 101 and 1001 points on identical
inclusive grids to `1e-10 * max(1, outputWidth)`. Separately compare the
continuous centroid with independent integration of the clipped envelope
at `1e-9 * outputWidth`. Record both grid errors and their worst rows.
A grid error never excuses a firing mismatch or missing support.

Track the [shared reader](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/425),
[Mamdani geometry](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/547),
[writer](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/548) and
[installed round trips](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/549)
separately. The native evidence and those tests remain open.

## References

[Read a system](https://www.mathworks.com/help/fuzzy/readfis.html) ·
[Write a system](https://www.mathworks.com/help/fuzzy/mamfis.writefis.html) ·
[Rule vectors](https://www.mathworks.com/help/fuzzy/mamfis.addrule.html) ·
[Evaluate intermediates](https://www.mathworks.com/help/fuzzy/mamfis.evalfis.html) ·
[Sampling and no-fire options](https://www.mathworks.com/help/fuzzy/fuzzy.evalfis.evalfisoptions.html)

## Краткий вывод

Владелец запросил двусторонний обмен текстовыми моделями первого типа.
Для каждого поля нужны проверка без потери смысла и воспроизводимый
пример. Для Мамдани отдельно сверяем значения на сетке и непрерывный
центроид. До получения результатов MATLAB совместимость остаётся открытой.
