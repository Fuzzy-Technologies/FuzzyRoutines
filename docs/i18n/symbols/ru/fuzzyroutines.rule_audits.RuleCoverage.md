<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Наблюдаемое срабатывание правила, включая строки без скалярного выхода.

Attributes:
    ruleId: Точное имя правила.
    evaluatedSampleCount: Число наблюдений с известной степенью срабатывания.
    firedSampleCount: Число наблюдений со строго положительной степенью срабатывания.
    maximumFiringStrength: Наибольшая взвешенная степень срабатывания или `None`, если степени срабатывания неизвестны.
