<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Статистика активации одного правила, включая строки без скалярного выхода.

Attributes:
    ruleId: Точное имя правила.
    evaluatedSampleCount: Число наблюдений с известной степенью активации.
    firedSampleCount: Число наблюдений со строго положительной степенью активации.
    maximumFiringStrength: Наибольшая степень активации с учётом веса правила или `None`, если она неизвестна для всех наблюдений.
