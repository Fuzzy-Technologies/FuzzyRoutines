<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Пакетный вывод Сугено

Функция пакетного вывода доступна в `fuzzyroutines.sugeno_batches`.
Пакетный режим требует NumPy. [Пример](../../guides/sugeno-batches.md)
показывает привязку столбцов по именам, коды состояния строк, маску
допустимости и режимы трассировки.

Для N строк, T объявленных термов и R правил данные массивов результата
с полной трассировкой занимают `26N + 8NT + 41NR + 8R` байт. В этот объём
входят основные массивы результата и сводка трассировки. Размер блока
ограничивает объём временных массивов, необходимых для вычислений.

::: fuzzyroutines.sugeno_batches
    options:
      members:
        - EvaluateSugenoBatch
        - SugenoBatchResult
        - SugenoBatchTrace
        - SugenoBatchFullTrace
