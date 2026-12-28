<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Настройка и сохранение лингвистической шкалы {#scale-fitting}

Выберите термы, квантили и допустимый диапазон измерений. Сначала разделите
наблюдения на выборки. Для временного ряда настраивайте шкалу по наблюдениям более раннего периода,
а оценивайте её на наблюдениях более позднего периода. Передайте в
[`FitQuantileScale`](../api/modern/scale-fitting.md) только обучающие данные.
Используйте ту же зафиксированную шкалу для отложенных и будущих наблюдений.

## Достаточность выборки {#check-support}

Наблюдения, принятые для настройки, сортируются с сохранением повторов. Для $n$
наблюдений позиция квантиля $q$ равна $(n-1)q$ при нумерации от нуля.
Между двумя соседними наблюдениями значение интерполируется линейно, а
полученная координата вершины округляется до binary64. Крайние квантили `0` и `1`
выбирают наименьшее и наибольшее оставшиеся значения.

По умолчанию после отбора должны остаться как минимум два наблюдения.
Число различных значений должно быть не меньше числа термов. Если после
округления координаты вершин совпадают, измените квантили или сократите число
термов. Если все наблюдения равны и их достаточно, можно построить шкалу
из одного терма со степенью принадлежности, равной единице на всём
универсальном множестве.

По умолчанию обучающее значение вне диапазона вызывает ошибку. Укажите
`outlierPolicy="discard"`, чтобы исключить такие наблюдения при настройке.
Значения внутри диапазона сохраняются. При оценке любая координата за
пределами замкнутого универсального множества шкалы по-прежнему вызывает
ошибку области определения.

## Оценка и сохранение шкалы {#evaluate-and-save}

В примере четыре значения используются для настройки и два более поздних
отсчёта для оценки. Вершины термов находятся в точках `1.5`, `3` и `5`.
Для первого отложенного отсчёта степени принадлежности к среднему и верхнему
термам равны. Второй отсчёт выше всех обучающих значений и лежит внутри заданного
универсального множества. Его степень принадлежности к верхнему терму равна
единице. Степень показывает, насколько значение
соответствует терму. Для вероятностной интерпретации нужна отдельная модель
или калибровка.

Для экспорта и загрузки нужен дополнительный компонент `config`. Имена
термов должны соответствовать требованиям v1 к длине и символам Unicode.
Задайте явные идентификаторы для универсального множества, шкалы и термов.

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

Для повторного использования модели запишите байты `encoded` в JSON-файл
в кодировке UTF-8. Если потребуется повторить настройку, храните обучающую выборку и
параметры настройки отдельно.
