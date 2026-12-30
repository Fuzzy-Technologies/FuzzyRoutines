<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Проверяет и сохраняет упорядоченные конечные границы на единичном отрезке.

Args:
    lower: Минимальная допустимая степень, включительно.
    upper: Максимальная допустимая степень, включительно.

Raises:
    InvalidParameterTypeError: Граница не является вещественным числом или задана логическим значением.
    InvalidParameterError: Граница неконечна.
    InvalidDomainError: Границы перепутаны или выходят за единичный отрезок.
