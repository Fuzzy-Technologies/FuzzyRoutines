<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Длительность серий и порядок фаз

Высокое значение может снижаться. Рост с 0,1 до 0,2 заметен и тогда, когда
оба значения ниже порога. В окнах `11110000` и `10101010`
[доля свойства](temporal.md) равна $1/2$. При пороге $0.5$ самая длинная
серия в первом окне содержит четыре наблюдения, а во втором — одно.

Время задают в одних единицах в строго возрастающем порядке. Совпадающие
метки и обратный ход времени вызывают ошибку. Порядок наблюдений сохраняется.
Строки с одинаковыми идентификаторами различаются по позиции. Пропущенная
степень, запрет маски или шаг времени больше `maxGap` прерывают серию.
Шаг, равный пределу, допустим. Оба крайних наблюдения входят в серию.
Длительность равна $t_{end}-t_{start}$. Для одной точки она равна нулю.
Последней строке не приписывается время после наблюдения.

В примере датчик фиксирует переход от прохладного состояния к горячему.
Высокая степень сохраняется два измерения подряд. Пропуск отделяет последнее
высокое значение от этой серии. Время задано в секундах.

```python
from fuzzyroutines.persistence import (
    GradeTransition, MatchPhases, MeasurePersistence, ObservationSpan,
    PersistenceResult, Phase, PhaseMatch,
)
from fuzzyroutines.temporal import GradeObservation

times = (0, 1, 3, 4, 8)
hot = tuple(GradeObservation(i, grade) for i, grade in enumerate((0.25, 0.75, 1, None, 1)))
cool = tuple(GradeObservation(i, grade) for i, grade in enumerate((0.75, 0.25, 0, None, 0)))
report: PersistenceResult = MeasurePersistence(hot, timestamps=times, threshold=0.5, maxGap=2)
first: ObservationSpan = report.runs[0]
entry: GradeTransition = report.transitions[0]
assert (first.start, first.end, first.duration) == (1, 3, 2), "Measure elapsed seconds"
assert report.longestRun == 2 and report.runs[1].duration == 0, "Keep the last point isolated"
assert entry.delta == 0.5 and entry.crossing == "enter", "Report change independently of level"
pattern = (Phase("cool", cool, 0.5, 1), Phase("hot", hot, 0.5, 2, minDuration=2))
matches = tuple(MatchPhases(pattern, timestamps=times, maxGap=2))
match: PhaseMatch = matches[0]
assert len(matches) == 1 and match.duration == 3, "Include the step between phases"
assert match.phases[1][1].observations == hot[1:3], "Keep the supporting sensor readings"
```

`MeasurePersistence` ограничивает серии заданным окном. Новые наблюдения
могут продлить последнюю серию. Чтобы повторить расчёт для закрытого окна,
используйте прежние срезы наблюдений и времени. `MatchPhases` проверяет
соседние блоки фиксированной длины в заданном порядке. В каждой позиции
проверяется только канал требуемой фазы. Ограничение на шаг действует и между
фазами. Полные совпадения могут перекрываться и сохраняются при добавлении
новых данных. Незавершённая последовательность фаз не считается совпадением. Выводы относятся только
к точкам наблюдения.

::: fuzzyroutines.persistence
    options:
      members:
        - GradeTransition
        - MatchPhases
        - MeasurePersistence
        - ObservationSpan
        - PersistenceResult
        - Phase
        - PhaseMatch
