<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Пакетный вывод Сугено

Импортируйте необязательную операцию из `fuzzyroutines.sugeno_batches`. [Пример](../../guides/sugeno-batches.md) показывает привязку столбцов по именам, маску допустимости и режимы трассировки.

Память для результата и временных вычислений учитывается отдельно. Для N строк, T объявленных термов и R правил массивы результата с полной трассировкой занимают `26N + 8NT + 41NR + 8R` байт, включая базовые поля и сводку. Размер блока ограничивает временные вычисления.

::: fuzzyroutines.sugeno_batches
    options:
      members:
        - EvaluateSugenoBatch
        - SugenoBatchResult
        - SugenoBatchTrace
        - SugenoBatchFullTrace
