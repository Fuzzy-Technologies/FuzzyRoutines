<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Проверяет один текстовый документ FIS с ограничениями на размер.

Args:
    encoded: Данные в UTF-8 для одной системы FIS 2.0 поддерживаемого профиля.

Returns:
    Проверенные записи с исходными позициями полей и порядком объявлений.

Raises:
    FisError: Кодировка, синтаксис, размер или данные модели нарушают ограничения профиля.
