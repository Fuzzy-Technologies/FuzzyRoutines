<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Формирует канонический текст UTF-8 для разобранного черновика с завершающим переводом строки.

Args:
    draft: Черновик, полученный через `ParseRule` без вычислений.

Returns:
    Полное правило в пределах грамматики с сохранением порядка поддеревьев и значений binary64.

Raises:
    InvalidParameterTypeError: Аргумент не является черновиком правила.
    RuleTextError: Канонический текст превышает один из пределов.
