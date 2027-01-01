<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Сохраняет неизменяемую копию кривой и проверяет её нормировку.

Args:
    knots: Упорядоченные пары координат кривой, включая обе крайние точки.
    interpolation: Способ интерполяции между узлами. В точке скачка действует новое значение.

Raises:
    InvalidParameterTypeError: Узел не является парой вещественных чисел.
    InvalidParameterError: Значение неконечно или способ интерполяции неизвестен.
    InvalidDomainError: Недопустимое значение, крайняя точка или порядок узлов.
