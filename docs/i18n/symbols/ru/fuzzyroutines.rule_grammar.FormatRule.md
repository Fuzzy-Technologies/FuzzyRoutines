<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Формирует канонический текст UTF-8 для разобранного черновика с завершающим переводом строки.

Args:
    draft: Черновик, полученный через `ParseRule` без вычислений.

Returns:
    Байты полного правила в UTF-8 в пределах ограничений грамматики. Сохраняются группировка и порядок поддеревьев, а также значения binary64.

Raises:
    InvalidParameterTypeError: Аргумент не является черновиком правила.
    RuleTextError: Канонический текст превышает один из пределов.
