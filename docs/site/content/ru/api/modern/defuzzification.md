<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Дефаззификация {#defuzzification}

## Практические примеры {#worked-examples}

[Точность центроида](../../guides/centroid.md) выводит независимые эталоны моментов площади.

::: fuzzyroutines.defuzzification
    options:
      members:
        - CentroidConvergenceError
        - CentroidPolicy
        - Centroid
        - Defuzzify

## Дискретные массы и равные максимумы {#explicit-methods}

Выберите метод явно. Масса каждой точки равна её степени принадлежности.
Биссектриса возвращает первую координату, где накопилась хотя бы половина
массы. Среднее по максимумам может попасть между точками. Для непрерывного
множества передайте третьим аргументом замкнутый интервал. Плато учитываются
по длине, отдельные пики учитываются лишь при отсутствии плато.
Если площадь нулевая, биссектриса не определена.
Правила вычисления непрерывного центроида сохраняются.

```python
from fractions import Fraction
from fuzzyroutines import ScalarFuzzySet
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.point_membership import DiscreteMembershipTable

table = DiscreteMembershipTable(((0, Fraction(1, 4)), (2, 1), (10, 1)))
output = ScalarFuzzySet(table.universe, table)
assert Defuzzify(output, "centroid") == Fraction(16, 3)
assert Defuzzify(output, "bisector") == 2
assert [Defuzzify(output, mode) for mode in ("som", "mom", "lom")] == [2, 6, 10]
```
