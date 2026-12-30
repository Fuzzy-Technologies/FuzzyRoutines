<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Преобразование текстовой FIS в модель Мамдани

`LoadMamdaniFis` читает байты UTF-8. Если исходный проверенный документ уже
получен через `ParseFis`, передайте его в `BuildMamdaniFis`. Поддерживаемый
профиль первого типа сохраняет термы, порядок условий, веса правил и
диапазоны выходов. Нативный центроид вычисляется на каждом заданном
замкнутом отрезке. Неподдерживаемые операторы и непроверенные повторяющиеся
крайние узлы вызывают `FisError` с указанием места в источнике.

Для единственного выхода используются исходные имена входов. Несколько
выходов образуют [`ModelComposition`](composition.md) с упорядоченными
идентификаторами входов `input1`, `input2` и выходов `output1`, `output2` и
далее. Нулевой индекс заключения исключает правило только из данной
компоненты. В остальных компонентах сохраняется исходный номер правила.
Отображаемые имена остаются в исходном документе.

Обязательный параметр `noFiring="raise"` выбирает нативную обработку
неопределённого выхода. При отсутствии срабатываний и нулевой площади
возникает `UndefinedResultError` с разными сообщениями. При нескольких
выходах ошибка содержит идентификатор первой неудачной компоненты и
исходное исключение в качестве причины.

## Отдельные области интегрирования

В синтетическом примере два терма отсекаются на отрезке `[0, 1]`, а один
симметричный терм — на `[10, 20]`. При входе $1/4$ площадь первого
агрегированного множества равна $1/2$, первый момент равен $37/192$, а
центроид равен $37/96$. Второе множество симметрично относительно 15.

```python
from fuzzyroutines.fis import ParseFis
from fuzzyroutines.inference import MamdaniResult
from fuzzyroutines.mamdani_fis import BuildMamdaniFis, LoadMamdaniFis, MamdaniFisImport

encoded = b"""[System]
Name='Two response shapes'
Type='mamdani'
Version=2.0
NumInputs=1
NumOutputs=2
NumRules=2
AndMethod='min'
OrMethod='max'
ImpMethod='min'
AggMethod='max'
DefuzzMethod='centroid'
[Input1]
Name='Observation'
Range=[0 1]
NumMFs=2
MF1='low':'trimf',[-1 0 1]
MF2='high':'trimf',[0 1 2]
[Output1]
Name='Response'
Range=[0 1]
NumMFs=2
MF1='low':'trimf',[-1 0 1]
MF2='high':'trimf',[0 1 2]
[Output2]
Name='Flow rate'
Range=[10 20]
NumMFs=1
MF1='center':'trimf',[10 15 20]
[Rules]
1, 1 0 (1) : 1
2, 2 1 (1) : 1
"""
parsed = ParseFis(encoded)
imported: MamdaniFisImport = BuildMamdaniFis(parsed, noFiring="raise")
assert LoadMamdaniFis(encoded, noFiring="raise").document == parsed

records = imported.Evaluate({"input1": 0.25})
assert isinstance(records, tuple)
command, flow = records
assert (command.outputId, flow.outputId) == ("output1", "output2")
assert isinstance(command.outcome, MamdaniResult) and isinstance(flow.outcome, MamdaniResult)
assert command.outcome.value is not None and abs(command.outcome.value - 37 / 96) < 1e-9
assert flow.outcome.value is not None and abs(flow.outcome.value - 15) < 1e-9
assert tuple(rule.name for rule in flow.outcome.rules) == ("rule2",)
```

В примере нативный непрерывный центроид сверяется с синтетической
геометрией. Для проверки с MATLAB Fuzzy Logic Toolbox нужны отдельные данные.

::: fuzzyroutines.mamdani_fis
    options:
      members:
        - BuildMamdaniFis
        - LoadMamdaniFis
        - MamdaniFisImport
