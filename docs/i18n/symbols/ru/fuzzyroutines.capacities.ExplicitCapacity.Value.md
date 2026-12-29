<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Возвращает точное значение ёмкости для любого подмножества именованных критериев.

Args:
    subset: Различные идентификаторы объявленных критериев в произвольном порядке.

Returns:
    Нормированное значение ёмкости в замкнутом интервале от нуля до единицы.

Raises:
    InvalidParameterTypeError: Недопустимый тип подмножества или идентификатора.
    InvalidParameterError: Подмножество содержит повторяющийся или неизвестный идентификатор.
