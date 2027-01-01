<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Нечёткая доля свойства в окне наблюдений

`EvaluateRelativeQuantifier` помогает оценить, насколько верно утверждение
«Большинство показаний датчика высокие». Функция принимает степени принадлежности
для упорядоченного окна. Каждое допустимое наблюдение с известной степенью даёт вклад,
пропорциональный его степени принадлежности. При степени $0.5$ вклад
равен половине веса. Если у допустимого наблюдения степень равна нулю,
в знаменателе остаётся полный вес наблюдения.
Полученная доля показывает распространённость нечёткого свойства. Подсчёт
пересечений порога и поиск непрерывных серий требуют других операций.

Задайте смысл слова «большинство» явной кривой `RelativeQuantifier`. У каждой
кривой есть конечные точки $(0,0)$ и $(1,1)$. Доли в узлах строго возрастают,
а степени выполнения не убывают. `"linear"` задаёт линейную интерполяцию между
узлами. В режиме `"step"` значение левого узла сохраняется до следующего узла,
в котором сразу применяется новое значение.

Степени принадлежности, координаты узлов, доли и длительности участвуют в
расчётах в виде точных дробей. Если вещественное число не задано дробью и у
него нет метода для получения точной дроби, преобразование в число с плавающей
точкой должно сохранить значение. Иначе возникает ошибка `InvalidParameterError`.
Так округление не переносит долю через точку скачка.

Для доли по выборке используйте равные веса. Для доли по времени каждому
наблюдению задайте положительную длительность в одной единице измерения.
Интервалы и способ учёта разрывов определяет вызывающая сторона. Функция
сохраняет порядок и идентификаторы. Чтобы оценить раннее окно, возьмите
один и тот же префикс наблюдений и длительностей.

Пропущенная степень (`None`) исключает наблюдение, если маска его разрешает.
Маска со значением `False` имеет приоритет: такой пропуск учитывается только
среди исключённых маской. Обе категории уменьшают покрытие заданного окна.
Некорректное значение вызывает ошибку даже при исключении маской. Покрытие по
выборке равно доле допустимых наблюдений с известной степенью среди всех наблюдений. Покрытие по
времени рассчитывается по длительностям при их наличии для непустого окна.
Степень выполнения относится только к наблюдаемой части окна. Если в расчёт не вошло ни одно
наблюдение, доля и степень выполнения равны `None`. Известная нулевая степень
остаётся числом.

```python
from fractions import Fraction

from fuzzyroutines.temporal import (
    EvaluateRelativeQuantifier, GradeObservation, RelativeQuantifier, TemporalQuantifierResult,
)

most = RelativeQuantifier(((0, 0), (Fraction(1, 2), 0), (Fraction(3, 4), 1), (1, 1)))
readings = (
    GradeObservation("sensor-1", 1),
    GradeObservation("sensor-2", Fraction(1, 2)),
    GradeObservation("sensor-3", 0),
    GradeObservation("sensor-4", None),
)
samples: TemporalQuantifierResult = EvaluateRelativeQuantifier(readings, most)
seconds: TemporalQuantifierResult = EvaluateRelativeQuantifier(readings, most, durationWeights=(2, 1, 1, 2))
prefix = EvaluateRelativeQuantifier(readings[:2], most)
gap = EvaluateRelativeQuantifier(readings[3:], most)

assert samples.share == Fraction(1, 2), "Equal sample weights give half membership"
assert samples.sampleCoverage == Fraction(3, 4), "Only three readings have grades"
assert seconds.share == Fraction(5, 8), "Known grades contribute 2.5 over four seconds"
assert seconds.durationCoverage == Fraction(2, 3), "Only four of six seconds are observed"
assert seconds.satisfaction == Fraction(1, 2), "Apply the declared most curve to the share"
assert prefix.share == Fraction(3, 4) and prefix.satisfaction == 1, "The prefix uses only its two readings"
assert gap.share is None and gap.reason == "no-eligible-observations", "The missing window is unknown"
```

::: fuzzyroutines.temporal
    options:
      members:
        - EvaluateRelativeQuantifier
        - GradeObservation
        - RelativeQuantifier
        - TemporalQuantifierResult
