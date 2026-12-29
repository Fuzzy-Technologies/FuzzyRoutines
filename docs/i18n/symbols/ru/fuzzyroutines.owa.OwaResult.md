<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Точное упорядоченное взвешенное среднее и полный отчёт о рангах.

Attributes:
    value: Взвешенное среднее степеней, отсортированных по убыванию.
    ranks: Записи в порядке рангов. Для равных степеней сохранён порядок входов.
    tieGroups: По одной группе на каждое различное значение степени, включая группы из одного фактора.
    suppliedRankWeights: Исходные ранговые веса в виде точных дробей.
    suppliedWeightMass: Сумма исходных весов до нормирования.
