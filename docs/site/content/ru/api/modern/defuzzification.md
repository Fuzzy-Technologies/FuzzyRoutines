<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Дефаззификация {#defuzzification}

## Практические примеры {#worked-examples}

В разделе [о численной точности центроида](../../guides/centroid.md) приведены независимые расчёты по площади и её первому моменту.

::: fuzzyroutines.defuzzification
    options:
      members:
        - CentroidConvergenceError
        - CentroidPolicy
        - Centroid
        - Defuzzify

## Дискретные массы и равные максимумы {#explicit-methods}

Метод задаётся явно. Для дискретного множества масса каждой объявленной
точки равна степени принадлежности в этой точке. Метод `bisector` возвращает
наименьшую координату, в которой накопленная масса достигает как минимум половины
общей массы. Среднее координат максимумов может лежать между точками.

Для непрерывного множества передайте третьим аргументом `IntegrationDomain`
с конечным замкнутым интервалом интегрирования. При вычислении среднего координат
максимумов (`mom`) вес каждого плато с максимальной степенью принадлежности
равен его длине. Перекрывающиеся участки учитываются один раз. Если все точки
максимума изолированы, их координаты усредняются с равными весами.
При нулевой площади результат метода `bisector` не определён.
Для метода `centroid` на непрерывном множестве `Defuzzify` вызывает `Centroid`.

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
