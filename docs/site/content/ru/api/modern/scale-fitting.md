<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Настройка шкалы по квантилям

`FitQuantileScale` размещает пики термов в квантилях обучающей выборки внутри
заданного замкнутого универсума. Метод возвращает `LinguisticScale` с доступными
для просмотра кусочно-линейными термами. Между пиками соседние термы плавно
переходят друг в друга, а крайние термы продолжаются до границ универсума.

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
