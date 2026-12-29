<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Среднее с весами по убывающим рангам

`EvaluateOwa` вычисляет [упорядоченное взвешенное среднее](https://doi.org/10.1109/21.87068)
по полному набору степеней с идентификаторами факторов. Задайте каждому рангу
неотрицательный вес. Первый вес относится к наибольшему значению, второй к
следующему по величине и так далее. Именованные веса привязаны к факторам.
Ранговые веса относятся к позициям в отсортированном ряду, даже когда факторы
меняются местами. Сортировка требует $O(n\log n)$ сравнений, отчёт содержит
$O(n)$ записей. Стоимость арифметики также зависит от размера дробей.

Сумма рациональных весов должна в точности равняться единице. Если хотя бы
один вес задан числом с плавающей точкой, точная сумма переданных значений
может отличаться от единицы не более чем на $2^{-52}$. Эта сумма используется
для нормирования весов. Сравнения, произведения и суммы вычисляются над
точными дробями. Для точных десятичных значений используйте `Fraction`, а при
необходимости округления до binary64 явно преобразуйте результат.

При точном равенстве степеней сохраняется исходный порядок. Для каждого
ранга, начиная с единицы, сохраняются идентификатор и исходная позиция.
Перестановка равных степеней может перераспределить ранговые веса между
идентификаторами. Совокупный вес и вклад группы равных степеней сохраняются,
поэтому скалярный результат не меняется. Общий вклад равных степеней
можно прочитать в записи группы.

Заданный набор факторов должен быть непустым и полным, включая степени на
рангах с нулевым весом. Для другого набора задайте собственные ранговые веса.
Для воспроизводимого переноса сохраните порядок исходных факторов и запишите
каждую степень и каждый вес целым числителем и положительным знаменателем.

```python
from fractions import Fraction

from fuzzyroutines.owa import EvaluateOwa, OwaRank, OwaResult, OwaTieGroup

grades = (
    ("temperature", Fraction(1, 10)),
    ("vibration", Fraction(19, 20)),
    ("current", Fraction(1, 10)),
    ("pressure", Fraction(1, 10)),
)
weights = (Fraction(3, 5), Fraction(1, 4), Fraction(1, 10), Fraction(1, 20))
result: OwaResult = EvaluateOwa(grades, weights)
uniform = EvaluateOwa(grades, (Fraction(1, 4),) * 4)
first: OwaRank = result.ranks[0]
low: OwaTieGroup = result.tieGroups[1]

assert result.value == Fraction(61, 100), "Higher rank weight favors the peak"
assert uniform.value == Fraction(5, 16), "Uniform rank weights give the arithmetic mean"
assert (first.factorId, first.rank, first.effectiveWeight) == ("vibration", 1, Fraction(3, 5))
assert (low.firstRank, low.lastRank, low.contribution) == (2, 4, Fraction(1, 25))
assert EvaluateOwa(grades[::-1], weights).tieGroups == result.tieGroups
```

::: fuzzyroutines.owa
    options:
      members:
        - EvaluateOwa
        - OwaRank
        - OwaResult
        - OwaTieGroup
