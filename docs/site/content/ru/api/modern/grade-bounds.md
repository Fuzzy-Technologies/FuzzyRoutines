<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Границы монотонной комбинации степеней

`EvaluateGradeBounds` вычисляет заданное выражение в нижней и верхней
вершинах прямоугольной области допустимых степеней. Ссылка может указывать
на любой применимый фактор, в том числе с нулевым весом в среднем. В среднем
используются исходные веса применимых факторов. Доступны бинарные операции
минимума, максимума, произведения и вероятностной суммы $x+y-xy$.

Все поддерживаемые узлы непрерывны и не убывают по каждому аргументу на
единичном интервале. При увеличении аргумента на $\delta\ge 0$ произведение
увеличивается на $\delta y$, а вероятностная сумма на $\delta(1-y)$, если
второй аргумент равен $y$. Минимум и максимум сохраняют порядок, а веса
среднего неотрицательны. Эти свойства сохраняются при композиции узлов.
В декартовом произведении интервалов достижимы обе границы и все значения
между ними. При дополнительных ограничениях прямоугольная область даёт
внешние границы, а её вершины могут не удовлетворять ограничениям. Например,
$4x(1-x)$ достигает внутреннего максимума, равного единице, при $x=1/2$ и
равно нулю на концах. Такой функции среди поддерживаемых узлов нет.

Степени с наблюдениями фиксируются. Для других применимых факторов берётся
заданный интервал или $[0,1]$ по умолчанию. Интервал из одной точки позволяет
явно задать предположение, сохраняя исходное покрытие наблюдениями.
Политика `abstain` требует наблюдения по каждому фактору, на который есть
ссылка, и каждому применимому фактору с положительным весом, используемому
в среднем. При отсутствии результата отчёт указывает причину. Для условия
$x\ge t$ нижняя граница с $\ell\ge t$ даёт `at-or-above`. Верхняя граница
с $u<t$ даёт `below`. В остальных случаях результат сравнения остаётся
`undecided`.

```python
from fractions import Fraction

from fuzzyroutines.factor_evidence import FactorEvidence
from fuzzyroutines.grade_bounds import (
    EvaluateGradeBounds, GradeBoundTrace, GradeBoundWitness, GradeBounds, GradeCombination,
    GradeInterval, GradeReference, WeightedGradeMean,
)

factors = (
    FactorEvidence("flow", Fraction(4, 5), 40, "observed"),
    FactorEvidence("load", None, 25, "missing"),
    FactorEvidence("heat", Fraction(1, 2), 20, "observed"),
    FactorEvidence("ambient", Fraction(1, 5), 15, "observed"),
)
interaction = GradeCombination("probabilistic-sum", GradeReference("load"), GradeReference("heat"))
critical = GradeCombination("min", GradeReference("flow"), interaction)
expression = GradeCombination("max", WeightedGradeMean(), critical)
result: GradeBounds = EvaluateGradeBounds(
    factors, expression, policy="bounds", dependence="independent", threshold=Fraction(7, 10),
)
assert result.observedEvidence.coverage == Fraction(3, 4), "Use the original applicable mass"
assert result.observedEvidence.value == Fraction(3, 5), "Observed-only mean uses measured mass"
assert result.bounds == GradeInterval(Fraction(1, 2), Fraction(4, 5))
assert result.thresholdStatus == "undecided"
lower: GradeBoundWitness | None = result.lowerWitness
assert lower is not None
trace: GradeBoundTrace = lower.trace
assert trace.branches[0].denominator == 100, "Complete corner mean uses all applicable weights"
assert trace.branches[1].value == Fraction(1, 2), "Retain the critical branch at the lower corner"
```

::: fuzzyroutines.grade_bounds
    options:
      members:
        - EvaluateGradeBounds
        - GradeBoundTrace
        - GradeBoundWitness
        - GradeBounds
        - GradeCombination
        - GradeInterval
        - GradeReference
        - WeightedGradeMean
