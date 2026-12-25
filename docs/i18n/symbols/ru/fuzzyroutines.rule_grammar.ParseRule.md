<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Разбирает одно полное правило в UTF-8 и возвращает черновик без вычислений.

Args:
    source: Байты правила в пределах ограничений на размер, число токенов и вложенность.

Returns:
    Синтаксический черновик с точными диапазонами исходного текста. Имена разрешаются при связывании черновика с моделью.

Raises:
    InvalidParameterTypeError: Исходный текст передан не в байтах.
    RuleTextError: Нарушено правило грамматики или ограничение черновика.
