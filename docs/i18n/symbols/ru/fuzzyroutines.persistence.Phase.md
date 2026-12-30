<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

Фаза фиксированной длины со своим каналом степеней на общей шкале времени.

Attributes:
    name: Уникальное имя фазы в последовательности.
    observations: По одной оценке степени для каждой позиции исходного окна.
    threshold: Нижний порог для каждой степени в фазе.
    sampleCount: Точное число последовательных строк фазы.
    inclusive: Учитывается ли степень, равная порогу.
    minDuration: Минимальное время от первой до последней строки фазы.
