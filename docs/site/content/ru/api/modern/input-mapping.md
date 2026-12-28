<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Аффинное преобразование входных данных

`AffineInputMapping` переводит измерение в координату непрерывного
универсального множества шкалы, заданного конечным замкнутым интервалом.
При создании отображения укажите границы замкнутого физического диапазона
и обозначения единиц измерения для исходных и целевых координат. Для
безразмерных координат используйте обозначение `1`. При каждом вызове
передавайте объявленное обозначение нужной единицы. Величины в других
единицах преобразуйте заранее.

| Наблюдение       | Физический диапазон | Универсальное множество  | Координата |
| ---------------- | ------------------- | ------------------------ | ---------- |
| 30 °C            | 10–50 °C            | $[0, 1]$                 | 0.5        |
| 60 кН            | 0–80 кН             | $[-1, 1]$                | 0.5        |
| 400 баллов риска | 200–1000 баллов     | $[0, 1]$                 | 0.25       |

Обратное отображение для каждого примера точно восстанавливает наблюдение.
Граничные точки отображаются точно. Результаты во внутренних точках
округляются до binary64, что может ограничить точность обратного
преобразования. Отсутствующее
наблюдение вызывает `MissingObservationError`. Значение за пределами
диапазона вызывает `InvalidDomainError`.

```python
from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.exceptions import InvalidDomainError
from fuzzyroutines.input_mapping import AffineInputMapping, MissingObservationError
from fuzzyroutines.presets import CreateUniversalFuzzyScale, UniversalFuzzyScalePolicy

historical = CreateUniversalFuzzyScale()
unitInterval = historical.terms[0].fuzzySet.universe
assert isinstance(unitInterval, ContinuousUniverse)
loadDomain = ContinuousUniverse(-1, 1, leftClosed=True, rightClosed=True)

temperature = AffineInputMapping(10, 50, unitInterval, "°C", "1")
load = AffineInputMapping(0, 80, loadDomain, "kN", "1")
risk = AffineInputMapping(200, 1000, unitInterval, "points", "1")
for mapping, observation, expected in ((temperature, 30, 0.5), (load, 60, 0.5), (risk, 400, 0.25)):
    coordinate = mapping.Forward(observation, unit=mapping.sourceUnit)
    assert coordinate == expected
    assert mapping.Inverse(coordinate, unit=mapping.targetUnit) == observation

coordinate = temperature.Forward(30, unit="°C")
result = historical.Fuzzify(coordinate, UniversalFuzzyScalePolicy())
assert tuple(term.name for term in result.selectedTerms) == ("Med",)

rejections = []
for observation, expectedError in ((None, MissingObservationError), (51, InvalidDomainError)):
    try:
        temperature.Forward(observation, unit="°C")
    except expectedError as error:
        rejections.append(error)

    else:
        raise AssertionError("Expected the observation to be rejected.")
```

Перед сохранением входных данных сценария v1 переведите наблюдения в
координаты шкалы. Код примера приведён в разделе
[переносимой конфигурации проекта](yaml.md).

::: fuzzyroutines.input_mapping
