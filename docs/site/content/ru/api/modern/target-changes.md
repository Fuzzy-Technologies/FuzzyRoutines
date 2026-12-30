<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Ранжирование наблюдений с выходом в заданном интервале

`RankTargetChanges` находит проверенные совпадения среди объявленных
наблюдений с помощью [конечного поиска по цели](target-queries.md).
Совпадения упорядочиваются по взвешенной величине изменения входов.
Для каждого входа задайте положительный масштаб в его единицах и
неотрицательную стоимость изменения на один масштаб. При нулевой
стоимости изменение входа сохраняется в трассировке, но не влияет
на расстояние. Невязка выражается в единицах выхода модели.

## Срез с двумя равноудалёнными альтернативами

Базовое наблюдение имеет `x = 0`. На обоих концах среза выход достигает
исходной цели `0.75`. Модуль изменения входа `1` делится на масштаб `2`
и умножается на стоимость `3`. Расстояние до каждого конца равно `1.5`.

| Наблюдение          | Изменение со знаком | Скалярный выход | Невязка | Расстояние |
| ------------------- | ------------------: | --------------: | ------: | ---------: |
| Левая альтернатива  | -1                  | 0.75            | 0       | 1.5        |
| База                | 0                   | 0.25            | 0.5     | 0          |
| Правая альтернатива | +1                  | 0.75            | 0       | 1.5        |

```python
from fractions import Fraction

from fuzzyroutines import (
    ContinuousUniverse, LinguisticTerm, NegationPolicy, ScalarFuzzySet,
    SNormPolicy, TNormPolicy,
)
from fuzzyroutines.inference import (
    ConstantConsequent, FuzzyVariable, InferencePolicy, SugenoModel,
    SugenoRule, TermCondition,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.target_changes import RankTargetChanges, TargetChange, TargetChanges

signed = ContinuousUniverse(-1, 1, True, True)
center = LinguisticTerm("center", ScalarFuzzySet(signed, PiecewiseLinearMembership(((-1, 0), (0, 1), (1, 0)))))
outer = LinguisticTerm("outer", ScalarFuzzySet(signed, PiecewiseLinearMembership(((-1, 1), (0, 0), (1, 1)))))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = SugenoModel((FuzzyVariable("x", (center, outer)),), (
    SugenoRule("low", TermCondition("x", "center"), ConstantConsequent(Fraction(1, 4))),
    SugenoRule("high", TermCondition("x", "outer"), ConstantConsequent(Fraction(3, 4))),
), policy, ContinuousUniverse(0, 1, True, True))

report: TargetChanges = RankTargetChanges(
    model, {"x": 0}, Fraction(3, 4), Fraction(3, 4), axisScales={"x": 2}, axisCosts={"x": 3},
    dataset=(("right", {"x": 1}), ("left", {"x": -1}), ("same", {"x": 0})),
)
first: TargetChange = report.changes[0]
assert report.status == "ranked" and report.nearestTieCount == 2
assert tuple(change.sampleId for change in report.changes) == ("right", "left")
assert report.baselineResidual == Fraction(1, 2) and first.residual == 0
assert first.distance == Fraction(3, 2) and first.outputDelta == Fraction(1, 2)
assert first.enteredInterval and first.changedRuleIds == ("high", "low")
```

Набор допустимых наблюдений сохраняет совместные сочетания входов.
Ранжирование использует только объявленные строки или точки сетки.
При неполном поиске более близким может оказаться необработанное наблюдение
или наблюдение с неопределённым выходом. В отчёте это отличается от полного
поиска без совпадений. Изменения правил описывают записанную трассировку
двух наблюдений. Вход в расширенный допуском диапазон и вход в исходный
замкнутый интервал учитываются отдельно.

::: fuzzyroutines.target_changes
    options:
      members:
        - RankTargetChanges
        - TargetChange
        - TargetChanges
