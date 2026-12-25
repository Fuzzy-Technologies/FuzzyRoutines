<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Преобразует координату целевого универсума обратно в физическую величину.

Args:
    coordinate: Конечное число с точным представлением в binary64 из замкнутого целевого универсума. Передайте `None` для отсутствующей координаты.
    unit: Точное обозначение объявленной единицы координаты шкалы.

Returns:
    Округлённое наблюдение в замкнутом физическом диапазоне.

Raises:
    MissingObservationError: Координата отсутствует.
    InvalidParameterTypeError: Тип координаты или единицы недопустим.
    InvalidParameterError: Значение координаты или единицы недопустимо.
    InvalidDomainError: Координата выходит за пределы целевого универсума.
