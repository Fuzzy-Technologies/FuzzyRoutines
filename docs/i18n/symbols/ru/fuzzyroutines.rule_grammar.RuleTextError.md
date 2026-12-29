<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Диагностика текстового правила, где категория и позиция заданы независимо от текста сообщения.

Attributes:
    category: Одна из категорий `malformed-input`, `exceeded-limit`, `unresolved-binding` или `invalid-rule-semantics`.
    offset: Смещение в байтах UTF-8 от начала исходного текста, его длина в байтах при ошибке на конце текста или `None` при экспорте типизированного правила.
