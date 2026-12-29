<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Вычисляет высоту нечёткого множества — точную верхнюю грань значений функции принадлежности.

Дискретное универсальное множество перебирается полностью. Для непрерывного множества используются сохранённые точные сведения, современная аналитическая [MembershipFunction][fuzzyroutines.membership.MembershipFunction], зарегистрированная функция из прежнего API [MFunction][fuzzyroutines.FuzzyRoutines.MFunction] или встроенная кусочно-линейная функция, поддерживаемая [DeriveProperties][fuzzyroutines.properties.DeriveProperties]. Максимум по конечной выборке не используется в качестве точной высоты.

Args:
    fuzzySet: Скалярное нечёткое множество, для которого запрашивается точная высота.

Returns:
    Точная верхняя грань степеней принадлежности.

Raises:
    TypeError: `fuzzySet` не является скалярным нечётким множеством.
    ValueError: Точную высоту на непрерывном универсальном множестве определить невозможно.
