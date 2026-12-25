<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Композиция моделей с именованными выходами

`ModelComposition` вычисляет несколько независимых
[скалярных моделей](inference.md) для одного наблюдения и возвращает
результаты с трассировками в порядке объявления выходов. Порядок ключей
наблюдения на вычисление не влияет.

В `OutputBinding` указывают все имена входов скалярной модели в порядке
их объявления. Каждому имени соответствует внешний идентификатор вида
`[A-Za-z][A-Za-z0-9_-]{0,63}` с учётом регистра. Одинаковый внешний
идентификатор явно связывает входы с одной координатой. Идентификаторы
выходов подчиняются тем же правилам и должны быть уникальны. Входы и выходы
образуют отдельные пространства имён. `composition.inputIds` перечисляет
обязательные входы в порядке их первого появления.

До вызова любой компоненты композиция проверяет полный набор входов и
конечность вещественных координат. Затем каждая модель применяет ограничения
своего универсального множества. При политике `"fail-fast"` ошибка
вычисления вызывает `CompositionEvaluationError` с идентификатором выхода
и исходным исключением в качестве причины. При `"per-output"` ошибочный
выход содержит `OutputFailure`, а вычисление следующих выходов продолжается.
Неожиданные исключения пользовательских функций распространяются при обеих
политиках. Допустимы 1–64 выхода, до 256 разных внешних входов и до 4096 пар
привязки входов.

Явный `IntegrationDomain` у привязки Мамдани задаёт интервал вычисления
центроида. Без интервала результат содержит агрегированное множество и его
трассировку. Для поддерживаемой геометрии к `outcome.outputSet` можно
применить другой метод через [`Defuzzify`](defuzzification.md).

## Общий вход риска

Одно наблюдение риска определяет отклик Мамдани и оценку Сугено.

```python
from fractions import Fraction
from math import isclose as IsClose

from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy,
)
from fuzzyroutines.composition import (
    CompositionEvaluationError, FailureCategory, FailurePolicy,
    ModelComposition, OutputBinding, OutputFailure,
)
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.inference import (
    ConstantConsequent, FuzzyVariable, InferencePolicy, MamdaniModel,
    MamdaniResult, MamdaniRule, SugenoModel, SugenoResult, SugenoRule,
    TermCondition,
)
from fuzzyroutines.point_membership import PiecewiseLinearMembership

universe = ContinuousUniverse(0, 1, True, True)
terms = (
    LinguisticTerm("low", ScalarFuzzySet(universe, PiecewiseLinearMembership(((0, 1), (1, 0))))),
    LinguisticTerm("high", ScalarFuzzySet(universe, PiecewiseLinearMembership(((0, 0), (1, 1))))),
)
variables = (FuzzyVariable("risk", terms),)
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
low = TermCondition("risk", "low")
high = TermCondition("risk", "high")
mamdani = MamdaniModel(
    variables, FuzzyVariable("response", terms),
    (MamdaniRule("low", low, "low"), MamdaniRule("high", high, "high")),
    policy, TNormPolicy("logic"), SNormPolicy("logic"),
)
sugeno = SugenoModel(
    variables,
    (SugenoRule("low", low, ConstantConsequent(0.2)), SugenoRule("high", high, ConstantConsequent(0.8))),
    policy, universe,
)

domain = IntegrationDomain(0, 1)
routes = (("risk", "riskScore"),)
failurePolicy: FailurePolicy = "fail-fast"
composition = ModelComposition((
    OutputBinding("response", mamdani, routes, domain),
    OutputBinding("score", sugeno, routes),
), failurePolicy)
observation = {"riskScore": Fraction(1, 4)}
response, score = composition.Evaluate(observation)

assert (response.outputId, score.outputId) == ("response", "score"), "Preserve output order"
assert isinstance(response.outcome, MamdaniResult), "Keep the original Mamdani result"
assert isinstance(score.outcome, SugenoResult), "Keep the original Sugeno result"
value = response.outcome.value
assert value is not None and IsClose(value, 37 / 96, rel_tol=0, abs_tol=1e-12), "Match the analytical centroid at quadrature precision"
assert IsClose(score.outcome.value, 7 / 20, rel_tol=0, abs_tol=1e-15), "Match the weighted score within binary64 round-off"
assert tuple(rule.firingStrength for rule in response.outcome.rules) == (0.75, 0.25), "Keep the Mamdani trace"
assert Defuzzify(response.outcome.outputSet, "mom", domain) == Fraction(1, 8), "Find the mean of the maximizing interval"

try:
    composition.Evaluate({"riskScore": 2})
except CompositionEvaluationError as error:
    assert error.outputId == "response", "Stop on the first invalid output"
else:
    raise AssertionError("Out-of-domain values must be rejected")

independent = ModelComposition((
    OutputBinding("response", mamdani, (("risk", "otherRisk"),), domain),
    composition.outputs[1],
), "per-output")
failed, valid = independent.Evaluate({**observation, "otherRisk": 2})
assert isinstance(failed.outcome, OutputFailure), "Record the local failure"
category: FailureCategory = failed.outcome.category
assert category == "domain", "Distinguish a domain violation"
assert valid == score, "Keep the independent score and its trace"
```

::: fuzzyroutines.composition
    options:
      members:
        - CompositionEvaluationError
        - FailureCategory
        - FailurePolicy
        - ModelComposition
        - OutputBinding
        - OutputFailure
        - OutputRecord
