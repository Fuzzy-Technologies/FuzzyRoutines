<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Настройка шкалы по квантилям

`FitQuantileScale` размещает вершины термов в квантилях обучающей выборки
в пределах заданного замкнутого универсального множества. Функция возвращает
`LinguisticScale` с кусочно-линейными функциями принадлежности, узлы которых
доступны для проверки. Между соседними вершинами степень принадлежности
одного терма линейно убывает, а другого линейно возрастает. У крайних термов
она равна единице от вершины до соответствующей границы множества.

```python
from fuzzyroutines.scale_fitting import FitQuantileScale

scale = FitQuantileScale((0, 2, 4, 8), ("low", "mid", "high"), (0.25, 0.5, 0.75), 0, 10)
assert tuple(item.grade for item in scale.Fuzzify(4).memberships) == (0, 0.5, 0.5)
```

Проверка выборки, оценка на отложенных данных и экспорт в формат v1 приведены
в [руководстве по настройке шкалы](../../guides/scale-fitting.md).

::: fuzzyroutines.scale_fitting
    options:
      members:
        - FitQuantileScale
