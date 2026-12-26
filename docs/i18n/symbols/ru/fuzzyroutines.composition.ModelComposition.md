<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Вычисляет скалярные модели по порядку, связывая их входы с точными внешними идентификаторами.

Attributes:
    outputs: Непустой кортеж привязок в порядке вычисления.
    failurePolicy: Явно выбранная политика `"fail-fast"` или `"per-output"`.
    inputIds: Обязательные внешние идентификаторы входов в порядке первого появления, без повторов.
