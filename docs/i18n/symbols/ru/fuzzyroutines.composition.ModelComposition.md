<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Вычисляет выходы скалярных моделей в заданном порядке. Входные координаты передаются по точным внешним идентификаторам.

Attributes:
    outputs: Непустой кортеж привязок в порядке вычисления.
    failurePolicy: Явно выбранная политика `"fail-fast"` или `"per-output"`.
    inputIds: Обязательные внешние идентификаторы входов в порядке первого появления, без повторов.
