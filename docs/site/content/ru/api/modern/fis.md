<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->


# Чтение модели из текстового формата FIS

`ParseFis` читает один документ FIS 2.0 в UTF-8 и сохраняет места полей в
исходном тексте. Для Сугено `BuildSugenoFis` связывает эти записи с моделью
вывода. `LoadSugenoFis` выполняет оба шага. Все три функции работают с
данными в памяти и входят в базовый пакет. Профиль проверен на синтетических
примерах. Совместимость с MATLAB пока не подтверждена.

Входы, выходы и функции принадлежности нумеруются. Условия одного правила
связаны одной операцией AND или OR. Вес правила умножается на степень
выполнения условия. Для входов поддерживаются треугольники, трапеции,
гауссовы кривые и сигмоиды. Плато трапеции может иметь нулевую длину.
Плечи с повторяющимися крайними узлами в профиль не входят.

Нулевой индекс входного терма исключает условие, а отрицательный задаёт
стандартное дополнение. Нулевой индекс заключения исключает вклад этого
правила только в соответствующий выход. В модели Сугено заключением служит
константа или аффинная функция. Сначала идут коэффициенты в порядке входов,
затем свободный член. При `noFiring="raise"` действуют правила скалярной
модели для неопределённого выхода.

В примере один выход, поэтому получается скалярная модель. Для нескольких
выходов создаётся [именованная композиция](composition.md), которая
останавливается при первой ошибке. Её идентификаторы определены позицией,
например `input1` и `output1`. Документ сохраняет исходные имена и позиции
правил. Для обмена нативными моделями используйте
[конфигурацию v1](configuration.md).

```python
from fuzzyroutines.fis import BuildSugenoFis, FisError, LoadSugenoFis, ParseFis
from fuzzyroutines.inference import SugenoModel

encoded = b"""[System]
Name='load demo'
Type='sugeno'
Version=2.0
NumInputs=1
NumOutputs=1
NumRules=2
AndMethod='min'
OrMethod='max'
ImpMethod='prod'
AggMethod='sum'
DefuzzMethod='wtaver'
[Input1]
Name='load'
Range=[0 4]
NumMFs=2
MF1='low':'trimf',[0 1 3]
MF2='high':'trimf',[1 3 4]
[Output1]
Name='response'
Range=[0 10]
NumMFs=2
MF1='constant response':'constant',[2]
MF2='affine response':'linear',[2 1]
[Rules]
1, 1 (1) : 1
2, 2 (0.5) : 1
"""

document = ParseFis(encoded)
name = document.system.name
assert (name.value, name.location.path, name.location.line) == ("load demo", "System.Name", 2)
assert (document.rules[1].location.path, document.rules[1].location.line) == ("Rules[2]", 27)

imported = BuildSugenoFis(document, noFiring="raise")
assert isinstance(imported.model, SugenoModel)
result = imported.model.Evaluate({"load": 2})
assert result.value == 3 and result.rules[1].firingStrength == 0.25

failure = None
try:
    LoadSugenoFis(encoded.replace(b"(0.5)", b"(1.5)"), noFiring="raise")
except FisError as error:
    failure = error

assert failure is not None
assert (failure.category, failure.path, failure.line) == ("invalid_number", "Rules[2].Weight", 27)
```

::: fuzzyroutines.fis
    options:
      members:
        - ParseFis
        - BuildSugenoFis
        - LoadSugenoFis
        - FisDocument
        - FisVariable
        - FisMembership
        - FisRule
        - FisLocation
        - FisError
        - SugenoFisImport
