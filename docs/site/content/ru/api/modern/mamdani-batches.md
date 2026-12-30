<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Обработка наблюдений Мамдани блоками

`EvaluateMamdaniBatch` принимает упорядоченный поток кортежей `(sampleId, inputs)`.
Для каждого набора именованных входов итератор выполняет скалярный вывод,
затем запрашивает следующую строку. На границе блока чтение останавливается.
Пустой поток не даёт ни одного блока. Последний блок может быть неполным.

Для идентификаторов используйте строки хотя бы с одним непробельным символом
или целые числа. Логические значения недопустимы. Строки с одинаковыми
идентификаторами различаются по позиции в исходном потоке, начиная с нуля.
В примере для числа `7` сохраняется трассировка, а для строки `"7"` она
отключена. При обоих успешных вычислениях центроид активированного
симметричного треугольника равен нулю.

```python
from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.inference import (
    FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, TermCondition,
)
from fuzzyroutines.mamdani_batches import EvaluateMamdaniBatch, MamdaniBatchRow

span = ContinuousUniverse(-1, 1, True, True)
middle = LinguisticTerm("mid", ScalarFuzzySet(span, Triangle(-1, 0, 1)))
logic = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = MamdaniModel(
    (FuzzyVariable("x", (middle,)),), FuzzyVariable("y", (middle,)),
    (MamdaniRule("center", TermCondition("x", "mid"), "mid"),),
    logic, logic.conjunction, logic.disjunction,
)
rows = ((key, {"x": x}) for key, x in ((7, 0.5), ("edge", 1), ("7", 0)))
stream = EvaluateMamdaniBatch(
    model, rows, integrationDomain=IntegrationDomain(-1, 1), chunkSize=2, traceIds=(7,),
)
first, last = stream
record: MamdaniBatchRow = first[0]
assert record.value == 0 and record.trace is not None
assert record.trace.rules[0].firingStrength == 0.5
assert first[1].value is None and first[1].failure == "UndefinedResultError"
assert len(last) == 1 and last[0].index == 2 and last[0].trace is None
```

## Ошибки и затраты памяти

Параметры вызова проверяются до начала обхода. Ошибка источника, неверная
структура кортежа и недопустимый идентификатор прерывают обход. Если вместо отображения
имён в координаты передан объект другого типа, обход также прекращается.
Незавершённый блок отбрасывается.
Ранее полученные блоки остаются у вызывающей стороны.
Если структура строки верна, то при пропуске координат, неверных степенях
принадлежности, отсутствии срабатываний, нулевой площади или нарушении
сходимости сохраняются имя класса исключения и сообщение скалярного
вычисления. При отсутствии срабатываний и нулевой площади класс один и тот
же, `UndefinedResultError`. У таких строк нет значения и трассировки.
Так же обрабатываются документированные ошибки скалярного вывода, вызванные
пользовательской функцией. Остальные исключения передаются вызывающему коду.

При размере блока $B$ и числе выбранных идентификаторов $S$ требуется
$O(B+S)$ ссылок на записи, а также память для сообщений об ошибках,
одного текущего скалярного расчёта и выбранных результатов блока.
Выбранный результат сохраняет степени принадлежности входов, все правила
и активированные множества. При накоплении всех $N$ строк потребуется
$O(N)$ записей **плюс** все выбранные трассировки с учётом повторяющихся
идентификаторов. Чтобы ограничить расход памяти, освобождайте блоки
после обработки.

[Замеры](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/565)
не подтвердили требуемого ускорения в общем случае. Этот
[интерфейс](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/567)
использует тот же адаптивный расчёт центроида и при установленном NumPy.
[Пакетный вывод Сугено](sugeno-batches.md) сохраняет свои режимы прерывания
и маскирования ошибок.

::: fuzzyroutines.mamdani_batches
    options:
      members:
        - EvaluateMamdaniBatch
        - MamdaniBatchRow
