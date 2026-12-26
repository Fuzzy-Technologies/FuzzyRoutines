<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Sugeno rule batches

Import this optional operation from `fuzzyroutines.sugeno_batches`. See the [worked batch example](../../guides/sugeno-batches.md) for named columns, status masks and trace costs.

Trace retention and working memory are distinct. With N rows, T declared terms and R rules, full trace retains `26N + 8NT + 41NR + 8R` bytes of array data including base and summary fields. The chunk size limits temporary work per chunk.

::: fuzzyroutines.sugeno_batches
    options:
      members:
        - EvaluateSugenoBatch
        - SugenoBatchResult
        - SugenoBatchTrace
        - SugenoBatchFullTrace
