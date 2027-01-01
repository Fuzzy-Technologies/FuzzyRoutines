<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Суммирует одиночные и внутренние парные коэффициенты именованного подмножества.

Args:
    subset: Различные идентификаторы объявленных критериев в произвольном порядке.

Returns:
    Точное нормированное значение ёмкости без развёртывания всех подмножеств.

Raises:
    InvalidParameterTypeError: Недопустимый тип подмножества или идентификатора.
    InvalidParameterError: Подмножество содержит повторяющийся или неизвестный идентификатор.
