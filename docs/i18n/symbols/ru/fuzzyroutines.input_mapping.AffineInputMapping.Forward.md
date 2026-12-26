<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Преобразует физическое наблюдение в координату целевого универсума.

Args:
    observation: Конечное число с точным представлением в binary64 из замкнутого физического диапазона. Передайте `None` для отсутствующего наблюдения.
    unit: Точное обозначение объявленной физической единицы.

Returns:
    Округлённая координата в замкнутом целевом универсуме.

Raises:
    MissingObservationError: Наблюдение отсутствует.
    InvalidParameterTypeError: Тип наблюдения или единицы недопустим.
    InvalidParameterError: Значение наблюдения или единицы недопустимо.
    InvalidDomainError: Наблюдение выходит за пределы физического диапазона.
