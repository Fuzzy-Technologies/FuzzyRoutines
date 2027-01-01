<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Вычисляет значение кривой для конечной вещественной доли на отрезке $[0, 1]$.

Args:
    share: Средневзвешенная степень принадлежности по допустимым наблюдениям с известной степенью.

Returns:
    Точная рациональная степень выполнения для заданных значений.

Raises:
    InvalidParameterTypeError: Доля не является вещественным числом или задана логическим значением.
    InvalidParameterError: Доля неконечна или её не удалось представить точной дробью.
    InvalidDomainError: Доля вне отрезка $[0, 1]$.
