<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Исключение при отклонении конфигурации. Содержит стабильную категорию ошибки и указатель JSON Pointer.

Attributes:
    category: Причина отклонения документа или исходного объекта в машиночитаемом виде.
    pointer: Указатель по RFC 6901 или пустая строка, если ошибка относится ко всему документу.
