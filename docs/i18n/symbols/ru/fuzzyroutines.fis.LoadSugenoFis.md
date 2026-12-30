<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Разбирает текст FIS с ограничениями на размер и создаёт нативную модель Сугено.

Args:
    encoded: Данные в UTF-8 для одной системы Сугено в формате FIS.
    noFiring: Явное согласие с нативным исключением при неопределённом выходе.

Returns:
    Исходные записи и скалярная модель или упорядоченная композиция.

Raises:
    FisError: Документ выходит за пределы поддерживаемого профиля Сугено.
