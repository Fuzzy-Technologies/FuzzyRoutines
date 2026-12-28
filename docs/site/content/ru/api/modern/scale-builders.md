<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Построение ограниченной лингвистической шкалы {#build-a-bounded-linguistic-scale}

Когда соседние термы должны перекрываться, используйте
`fuzzyroutines.scale_builders.BuildLinearScale(terms, lower, upper)`.
Передайте упорядоченные пары «метка, координата вершины» и конечные
границы замкнутого универсального множества. Между соседними вершинами
степень принадлежности одного терма линейно убывает, а другого линейно
возрастает. У крайних термов степень равна единице от вершины до
соответствующей границы множества. Вершина может совпадать с границей.
Если терм один, степень принадлежности равна единице на всём множестве.

Когда каждой координате должен соответствовать ровно один интервал,
используйте
`fuzzyroutines.scale_builders.BuildIntervalScale(labels, boundaries)`.
Границ должно быть на одну больше, чем меток. Внутренняя граница
принадлежит интервалу справа, а верхняя граница входит в последний интервал.

Для трапециевидных функций принадлежности с равноотстоящими центрами
используйте `BuildTrapezoidalScale`. Параметр `plateauFraction` в интервале
`[0, 1)` задаёт отношение ширины внутреннего плато к расстоянию между
центрами. У крайних термов плато вдвое уже. При центрах 0, 20 и 40 °C
и доле 0,5 среднее плато занимает 15–25 °C, а крайние — 0–5 и 35–40 °C.
При нулевой ширине плато функции имеют треугольную форму. Если терм один,
степень принадлежности равна единице на всём интервале. Узлы задаются
точными дробями. Экспорт v1 требует, чтобы каждый узел был точно представим
в формате binary64.

Все три функции возвращают `LinguisticScale` и сохраняют порядок меток.
Координаты вершин и границ должны быть конечными и строго возрастать.
Метки не могут быть пустыми или состоять только из пробелов. Они должны
быть уникальными при сравнении без учёта регистра по правилам Unicode.
При фаззификации координаты вне универсального множества возникает
`InvalidDomainError`.

В каждой точке универсального множества сумма степеней принадлежности
по всем термам равна единице. При сравнении координат и линейной интерполяции
используются точные дробные представления чисел, включая числа с плавающей
точкой и числовые скаляры NumPy.
Для пользовательского вещественного типа без представления в виде отношения
целых используется его значение, приведённое к Python float.

```python
from fractions import Fraction

from fuzzyroutines.scale_builders import BuildIntervalScale, BuildLinearScale, BuildTrapezoidalScale

labels = ("low", "mid", "high")
linear = BuildLinearScale(tuple(zip(labels, (0, 2, 7), strict=True)), -2, 9)
interval = BuildIntervalScale(labels, (-2, 0, 2, 9))
temperature = BuildTrapezoidalScale(labels, 0, 40, plateauFraction=0.5)
unit = BuildTrapezoidalScale(labels, 0, 1, plateauFraction=0.5)
assert temperature.Fuzzify(10).isTie and unit.Fuzzify(0.25).isTie
assert tuple(item.grade for item in temperature.Fuzzify(15).memberships) == (0, 1, 0)

assert tuple(item.grade for item in linear.Fuzzify(3).memberships) == (0, Fraction(4, 5), Fraction(1, 5))
assert tuple(item.grade for item in interval.Fuzzify(2).memberships) == (0, 0, 1)
```

::: fuzzyroutines.scale_builders
    options:
      members:
        - BuildIntervalScale
        - BuildLinearScale
        - BuildTrapezoidalScale
