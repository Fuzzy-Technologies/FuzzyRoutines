<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Сохраняет идентификатор и маску, проверяет переданную степень.

Args:
    sampleId: Строковый или целочисленный идентификатор наблюдения. Логические значения исключены.
    grade: Известная степень на отрезке $[0, 1]$ или `None` при пропуске.
    eligible: Логическая маска. Степень исключённого наблюдения тоже проверяется.

Raises:
    InvalidParameterTypeError: Неверный тип поля.
    InvalidParameterError: Степень неконечна или её не удалось представить точной дробью.
    InvalidDomainError: Степень вне отрезка $[0, 1]$.
