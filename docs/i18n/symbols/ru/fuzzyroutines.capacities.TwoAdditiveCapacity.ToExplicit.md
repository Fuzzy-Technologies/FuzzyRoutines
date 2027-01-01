<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Развёртывает ёмкость в пределах ограничения на размер явного представления.

Returns:
    Эквивалентная явная ёмкость с тем же порядком критериев.

Raises:
    InvalidParameterError: Более 12 критериев превысили бы ограничение на размер явной таблицы. Предел проверяется до развёртывания подмножеств.
