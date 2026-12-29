<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# ADR-0041 Optional scikit-learn fuzzy transformer

## Context

[Task #422](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/422)
adds an estimator boundary for [Feature #370](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/370).
The scalar scale remains the source of membership and selection semantics.
A pipeline must build each learned partition from its own training fold.

## Decision

Expose `FuzzyTransformer` in `fuzzyroutines.sklearn_integration` behind the
`sklearn` extra. Use scikit-learn's estimator mixins, clone and metadata
conventions. The optional module is outside the root API's imports. The
transformer takes one finite numeric column, expressed as binary64, and
emits one column per scale term in declaration order. Use scikit-learn's
`ColumnTransformer` to compose features with distinct scales.

- A supplied scale is ready for use. Fitting a supplied scale records feature
  metadata. Learning instead uses the explicit quantile recipe of ADR-0038.
- The estimator commits the valid new scale and input metadata after a
  successful fit. Cloning keeps constructor parameters. Changing parameters
  by `set_params` clears the fit and its input metadata.
- The default encoding preserves every grade. The selection encoding uses
  one indicator per term, honoring the explicit tie and abstention policy.
- Record input names through scikit-learn. Output names prefix the original
  term labels with the fitted input name or `x0` and a `__` separator.
- Trusted Python estimator serialization preserves the frozen scale and
  feature names within the same dependency environment. Existing v1 model
  export can serialize supported scale geometry independently of the estimator.

## Evidence

The tests exercise the supported estimator API, compare full vectors with
manual ramps, and reproduce ties and abstention. A three-fold pipeline fits
different endpoint peaks in each training fold. A serialization round trip
preserves predictions, feature names, and the learned membership definition.
