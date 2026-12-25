<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Возвращает точную верхнюю грань степеней принадлежности, если она доказуема.

Дискретное универсальное множество перебирается полностью. Для непрерывного множества используются сохранённые точные сведения, современная аналитическая [MembershipFunction][fuzzyroutines.membership.MembershipFunction], зарегистрированный исторический вычислитель [MFunction][fuzzyroutines.FuzzyRoutines.MFunction] или встроенная кусочно-линейная функция, поддерживаемая [DeriveProperties][fuzzyroutines.properties.DeriveProperties].

Args:
    fuzzySet: Скалярное нечёткое множество, для которого запрашивается точная высота.

Returns:
    Точная верхняя грань степеней принадлежности.

Raises:
    TypeError: `fuzzySet` не является скалярным нечётким множеством.
    ValueError: Точная непрерывная высота недоступна.
