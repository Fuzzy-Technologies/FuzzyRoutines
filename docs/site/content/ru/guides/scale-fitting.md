<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Настроить и сохранить лингвистическую шкалу {#scale-fitting}

Выберите термы, квантили и допустимый диапазон измерений. Сначала разделите
наблюдения на выборки. Для временного ряда обучайте шкалу на более раннем
периоде и оценивайте на более позднем. Передайте в
[`FitQuantileScale`](../api/modern/scale-fitting.md) только обучающие данные.
Используйте ту же зафиксированную шкалу для отложенных и будущих наблюдений.

## Проверить достаточность данных {#check-support}

Оставшиеся наблюдения сортируются с сохранением повторов. Для $n$
наблюдений позиция квантиля $q$ равна $(n-1)q$ при нумерации от нуля.
Между двумя соседними наблюдениями значение интерполируется линейно, а
полученный пик округляется до binary64. Крайние квантили `0` и `1`
выбирают наименьшее и наибольшее оставшиеся значения.

По умолчанию требуются два оставшихся наблюдения. Число различных
значений должно быть не меньше числа термов. Если квантили дают совпадающие
пики, измените квантили или сократите число термов. Постоянная выборка даёт
однотермовую шкалу со степенью один во всём универсуме при достаточном
числе наблюдений.

По умолчанию обучающее значение вне диапазона вызывает ошибку. Укажите
`outlierPolicy="discard"`, чтобы исключить такие наблюдения при настройке.
Значения внутри диапазона сохраняются. При оценке любая координата за
пределами замкнутого универсума шкалы по-прежнему вызывает ошибку области
определения.

## Оценить и сохранить шкалу {#evaluate-and-save}

В примере четыре значения используются для настройки и два более поздних
отсчёта для оценки. Пики шкалы равны `1.5`, `3` и `5`. Первый отложенный
отсчёт имеет одинаковую степень для среднего и верхнего термов. Второй выше
всех обучающих значений, но остаётся в заданном универсуме, где степень
верхнего терма равна единице. Степень показывает, насколько значение
соответствует терму. Для вероятностной интерпретации нужна отдельная модель
или калибровка.

Для экспорта и загрузки нужен дополнительный компонент `config`. Имена
термов должны соответствовать требованиям v1 к длине и символам Unicode.
Задайте явные идентификаторы для универсума, шкалы и термов.

```python
from fuzzyroutines.configuration import AssembleModel, DumpModel, LoadModel, ScaleDefinition
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.scale_fitting import FitQuantileScale

labels = ("low", "mid", "high")
training = (0, 2, 4, 8)
heldOut = (4, 9)
scale = FitQuantileScale(training, labels, (0.25, 0.5, 0.75), lower=0, upper=10)

memberships = {}
for label, term in zip(labels, scale.terms, strict=True):
    membership = term.fuzzySet.membershipFunction
    assert isinstance(membership, PiecewiseLinearMembership)
    memberships[label] = membership

model = AssembleModel(
    {"loadRange": scale.terms[0].fuzzySet.universe},
    memberships,
    {"load": ScaleDefinition(scale, "loadRange", labels, labels)},
)
encoded = DumpModel(model)
restored = LoadModel(encoded).scales["load"].scale

for reading, expected in zip(heldOut, ((0, 0.5, 0.5), (0, 0, 1)), strict=True):
    assert tuple(item.grade for item in scale.Fuzzify(reading).memberships) == expected
    assert tuple(item.grade for item in restored.Fuzzify(reading).memberships) == expected
```

Сохраните `encoded` как JSON-файл в UTF-8 для повторного использования
модели. Если потребуется повторить настройку, храните обучающую выборку и
параметры настройки отдельно.
