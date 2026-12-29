<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Вычисляет значение кривой для конечной вещественной доли на отрезке $[0, 1]$.

Args:
    share: Доля наблюдаемой опоры, на которой проявляется свойство.

Returns:
    Точная рациональная степень выполнения для заданных значений.

Raises:
    InvalidParameterTypeError: Доля не является вещественным числом или задана логическим значением.
    InvalidParameterError: Доля неконечна.
    InvalidDomainError: Доля вне отрезка $[0, 1]$.
