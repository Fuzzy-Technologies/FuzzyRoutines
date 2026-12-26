<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0040 Calculator diagnostics reports

## Context

The installed calculator can load strict v1 models and plot scalar rule
traces and responses. A repeatable audit needs the structural findings and
sample provenance in a machine-readable report and a concise terminal view.
Diagnostic findings can be intentional in one application and unacceptable in
another.

## Decision

`diagnose` runs structural inspection on the selected bound model. It also
runs a scalar audit when given a bounded grid or a table with all non-fixed
input coordinates. Malformed declarations fail before evaluation. The
existing loader validates project and model references and the existing plot
commands accept witness coordinates and optional user-specified output paths.
Mamdani uses the configured centroid or geometric selection. Sugeno uses the
normalized weighted average. There are no settings that edit model files or
write plots from a diagnostics invocation.

JSON uses the calculator v1 `{resultVersion, command, result}` envelope and
one report per invocation. `result.kind` is `mamdani` or `sugeno`.
`result.structural` is an ordered finding list. Its records expose `code`,
`severity`, `rule`, `relatedRule` and a descriptive `message`. `result.sampled`
can be null. Otherwise it holds the sampling plan, operator and output
settings, category counts, observations, rule coverage, and input sensitivity.
`inputOrder` and `ruleOrder` specify the wire identifiers in declaration order.
Firing vectors use `ruleOrder`. Each directional witness includes both source
IDs, coordinates and outputs, and other fixed inputs. All observations and
witnesses use report-level operators. Directional steps and tolerances use
exact rational strings to preserve finite scalar differences larger than
binary64 range. Details in diagnostic messages may change.

`--format text` prints the same findings, sample counts, coverage and
witnesses in a terminal-readable view. Text is intended for readers.
The ordinary calculator exit categories apply to failed commands, with stderr
JSON and empty stdout. A completed audit returns zero even if it records
findings, insufficient evidence or individual failures. Automation can
interpret report fields according to its own policy.

## Evidence

The two models in `examples/rule_audit_project.json` differ only in T-norm.
On the declared 9-by-9 grid, minimum has six candidate violations along `x`.
The same test with product has zero. Both have zero along `y`. A fixture with
zero-weight and duplicate rules exercises structural findings. A separate
Mamdani scenario distinguishes a domain-invalid coordinate and no firing.
