<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Вклад одного фактора в выбранное среднее с сохранением исходного порядка.

Attributes:
    factor: Проверенные исходные данные, включая исключённые показания.
    reason: Причина включения или исключения при выбранной политике. Возможные значения — `included`, `inapplicable`, `zero-weight`, `missing`, `unobserved` и `abstained`.
    weightedGrade: Произведение веса на оценку для включённого фактора, иначе `None`.
    contribution: Взвешенная оценка, делённая на суммарный вес выбранных факторов, иначе `None`.
