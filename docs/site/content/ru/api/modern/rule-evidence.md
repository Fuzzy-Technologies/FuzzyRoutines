<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Сравнение двух наблюдений по срабатыванию правил

`ObserveRuleEvidence` вычисляет результат для входных значений и сохраняет
сведения о срабатывании правил. `CompareRuleEvidence` сопоставляет два
наблюдения для одного экземпляра модели с одним идентификатором.
Идентификаторы строк различают наблюдения с одинаковыми входами. Отчёт
сохраняет скалярный результат модели и отмечает, когда он недоступен.

<https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/553>

## Одинаковые выходы при разной поддержке

В этом примере Сугено при малом входе вклады правил равны $-1/4$ и $1/4$,
а сумма эффективных весов равна $1/2$. При большом входе оба правила
поддерживают один и тот же нулевой консеквент с суммарным эффективным весом
$2$. Оба выхода равны нулю. Только наблюдение с малым входом поддерживает
явно заданную пару противоположных консеквентов.

```python
from fractions import Fraction

from fuzzyroutines import (
    ContinuousUniverse, LinguisticTerm, NegationPolicy, ScalarFuzzySet,
    SNormPolicy, TNormPolicy,
)
from fuzzyroutines.inference import (
    ConstantConsequent, FuzzyVariable, InferencePolicy, SugenoModel,
    SugenoRule, TermCondition,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership
from fuzzyroutines.rule_evidence import (
    CompareRuleEvidence, ObserveRuleEvidence, RuleEvidence,
    RuleEvidenceComparison, RuleObservation, RuleSupport,
)

unit = ContinuousUniverse(0, 1, True, True)
low = LinguisticTerm("low", ScalarFuzzySet(unit, PiecewiseLinearMembership(((0, 1), (1, 0)))))
high = LinguisticTerm("high", ScalarFuzzySet(unit, PiecewiseLinearMembership(((0, 0), (1, 1)))))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = SugenoModel((FuzzyVariable("x", (low, high)),), (
    SugenoRule("negative", TermCondition("x", "low"), ConstantConsequent(Fraction(-1, 2)), Fraction(1, 4)),
    SugenoRule("positive", TermCondition("x", "low"), ConstantConsequent(Fraction(1, 2)), Fraction(1, 4)),
    SugenoRule("zero-a", TermCondition("x", "high"), ConstantConsequent(0)),
    SugenoRule("zero-b", TermCondition("x", "high"), ConstantConsequent(0)),
), policy, ContinuousUniverse(-1, 1, True, True))

left: RuleObservation = ObserveRuleEvidence(model, {"x": 0}, modelId="signed/v1", sampleId="low")
right: RuleObservation = ObserveRuleEvidence(model, {"x": 1}, modelId="signed/v1", sampleId="high")
assert left.rules is not None
negative: RuleEvidence = left.rules[0]
positive: RuleEvidence = left.rules[1]
assert (negative.contribution, positive.contribution) == (Fraction(-1, 4), Fraction(1, 4))
result: RuleEvidenceComparison = CompareRuleEvidence(
    left, right, weakSupportThreshold=Fraction(1, 2),
    opposingConsequents=((negative.consequentId, positive.consequentId),),
)
leftSupport: RuleSupport | None = result.leftSupport
rightSupport: RuleSupport | None = result.rightSupport
assert left.output == right.output == 0
assert result.similarOutput and result.masksDifferentEvidence
assert leftSupport is not None and leftSupport.weak and leftSupport.opposingConsequents
assert rightSupport is not None and rightSupport.opposingConsequents == ()
```

В наблюдениях Сугено сохраняются исходные нормированные веса и вклады со
знаком. Равенство лидеров означает совпадение наибольших эффективных весов.
Степени принадлежности и срабатывания описывают работу модели и не измеряют
причинное влияние.

## Геометрия Мамдани

Задайте замкнутый `IntegrationDomain` и одинаковую сетку для обоих наблюдений.
Для каждого правила на сетке вычисляются степени принадлежности активированного
множества. Активация минимумом отсекает вершину консеквента. Выбранная s-норма
объединяет правила с одинаковыми консеквентами, а итоговый агрегат берётся из
модели. Максимальная разность в узлах выражена в единицах степени
принадлежности. Площадь между полученными агрегатами вычисляется методом
трапеций в единицах выходной координаты. Узкие детали формы могут попадать
между узлами сетки.

Центроид агрегата двух симметричных крайних термов равен $0$, как и центроид центрального треугольника.
Площадь абсолютной разности по выборке равна $1$ в единицах выходной
координаты. Максимальная разность степеней принадлежности в узлах равна $1$.

| Координата              | -1   | -0.5 | 0    | 0.5  | 1    |
| ----------------------- | ---: | ---: | ---: | ---: | ---: |
| Крайние термы           | 1    | 0.5  | 0    | 0.5  | 1    |
| Центральный треугольник | 0    | 0.5  | 1    | 0.5  | 0    |

::: fuzzyroutines.rule_evidence
    options:
      members:
        - CompareRuleEvidence
        - ObserveRuleEvidence
        - RuleEvidence
        - RuleEvidenceComparison
        - RuleObservation
        - RuleSupport
