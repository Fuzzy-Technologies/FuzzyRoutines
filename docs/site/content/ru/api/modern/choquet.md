<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Дискретный интеграл Шоке

`EvaluateChoquet` вычисляет интеграл по одной конечной степени из $[0,1]$
для каждого заданного критерия. Уровни идут по убыванию степени, а при
точном равенстве критерии объединяются в один уровень в порядке объявления
ёмкости. Каждая запись указывает критерии, добавившиеся на этом уровне.
Их объединение по всем записям до текущей включительно даёт верхнее
множество уровня. Интеграл равен сумме произведений ёмкости каждого
множества на перепад до следующей меньшей степени.

Для `TwoAdditiveCapacity` функция `EvaluateTwoAdditiveChoquet` суммирует
произведения одиночных коэффициентов на степени и парных коэффициентов
на минимумы пар. В обоих случаях вычисления идут над точными дробями.
При степенях $(0.8,0.2)$ и одиночных коэффициентах $(0.4,0.3)$ из
нормировки получается парный коэффициент $0.3$. Сумма вкладов прямого
расчёта равна $0.38+0.06=0.44$, а сумма по уровням равна $0.24+0.20=0.44$.

Аддитивная ёмкость даёт взвешенное среднее. Симметричная ёмкость даёт
упорядоченное взвешенное среднее, а ранговые веса равны разностям соседних
значений ёмкости по мощности множества. Для аддитивной ёмкости можно
применять интервальные границы среднего с неотрицательными весами при
совпадении применимых критериев, весов и предположений об интервалах.
Полноту входных степеней обеспечивает отдельно заданная политика данных.

## Изменение знакового парного коэффициента

![При росте парного коэффициента от −0,30 до 0,30 интеграл Шоке убывает от 0,62 до 0,44. На графике пять точек.](../../../en/assets/figures/choquet-interaction.svg)

По горизонтали отложен парный коэффициент (Pair coefficient), по вертикали —
значение интеграла Шоке (Choquet score).

Зафиксируем степени $(0.8,0.2)$ и зададим парный коэффициент $p$. Одиночные
коэффициенты выберем равными $0.55-p/2$ и $0.45-p/2$ для сохранения единичной
суммы. Пять проверенных точек лежат на прямой $0.53-0.30p$. При росте $p$
парный вклад увеличивается. Интеграл уменьшается, потому что в этом семействе
одновременно снижаются одиночные веса. Команда
`python -m research.choquet_interaction_figure` строит общий для обоих языков график.
Параметр `--check` сравнивает результат с сохранённым SVG побайтно.

При задании ёмкости опирайтесь на документированные суждения о группах
критериев. В проверенной 2-аддитивной ёмкости положительный парный
коэффициент моделирует взаимодополнение, а отрицательный — избыточность.
Эти коэффициенты отражают выбор модели. Для выводов о корреляции,
причинности и правилах принятия решений нужны отдельные основания.

```python
from fractions import Fraction

from fuzzyroutines.capacities import TwoAdditiveCapacity
from fuzzyroutines.choquet import (
    ChoquetInteraction, ChoquetLevel, ChoquetResult, ChoquetSingleton, EvaluateChoquet,
    EvaluateTwoAdditiveChoquet, TwoAdditiveChoquetResult,
)

capacity = TwoAdditiveCapacity(("flow", "cooling"), {
    "flow": Fraction(2, 5), "cooling": Fraction(3, 10),
}, (("flow", "cooling", Fraction(3, 10)),))
grades = {"flow": Fraction(4, 5), "cooling": Fraction(1, 5)}
levels: ChoquetResult = EvaluateChoquet(capacity, grades)
terms: TwoAdditiveChoquetResult = EvaluateTwoAdditiveChoquet(capacity, grades)
first: ChoquetLevel = levels.levels[0]
singleton: ChoquetSingleton = terms.singletons[0]
pair: ChoquetInteraction = terms.interactions[0]

assert levels.value == terms.value == Fraction(11, 25), "Both paths give the exact score"
assert first.addedCriteria == ("flow",) and first.contribution == Fraction(6, 25)
assert singleton.contribution == Fraction(8, 25)
assert pair.minimumGrade == Fraction(1, 5) and pair.contribution == Fraction(3, 50)
```

::: fuzzyroutines.choquet
    options:
      members:
        - ChoquetInteraction
        - ChoquetLevel
        - ChoquetResult
        - ChoquetSingleton
        - EvaluateChoquet
        - EvaluateTwoAdditiveChoquet
        - TwoAdditiveChoquetResult
