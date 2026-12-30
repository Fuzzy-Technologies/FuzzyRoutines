<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Поиск входов с заданным диапазоном выхода

`QueryTargets` проверяет сетку или набор допустимых наблюдений с помощью
[скалярного аудита](rule-audits.md). Подходит результат, который лежит
в замкнутом интервале или выходит за его границу в пределах
`absoluteTolerance`. Невязка равна расстоянию до исходного интервала.
Допуск задают в единицах выхода модели с учётом требуемой точности.
Для модели Мамдани отдельно укажите интервал интегрирования центроида.

Размер всей выборки должен укладываться в `maxEvaluations` (до 10 000 строк).
Параметр `scanLimit` позволяет проверить только начальную часть выборки.
Параметр `maxMatches` ограничивает число сохранённых примеров и дополнительных
скалярных проверок. В примере два наблюдения дают заданный результат. Оба
учитываются, хотя сохраняется только первое. В последней строке не сработало
ни одно правило, поэтому покрытие неполное.

```python
from fractions import Fraction

from fuzzyroutines import (
    ContinuousUniverse, LinguisticTerm, NegationPolicy, ScalarFuzzySet,
    SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.inference import (
    AffineConsequent, FuzzyVariable, InferencePolicy, SugenoModel,
    SugenoRule, TermCondition,
)
from fuzzyroutines.target_queries import QueryTargets, TargetMatch, TargetQuery

unit = ContinuousUniverse(0, 1, True, True)
active = LinguisticTerm("active", ScalarFuzzySet(unit, Triangle(0, 0.5, 1)))
rule = SugenoRule("track", TermCondition("x", "active"), AffineConsequent(0, (("x", 1),)))
logic = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
model = SugenoModel((FuzzyVariable("x", (active,)),), (rule,), logic, unit)
rows = (("west", {"x": 0.5}), ("east", {"x": 0.5}), ("idle", {"x": 0}))
report: TargetQuery = QueryTargets(model, 0.5, 0.5, dataset=rows, maxEvaluations=3, maxMatches=1)
hit: TargetMatch = report.matches[0]
assert hit.sampleId == "west" and hit.residual == 0, "Keep the first matching ID"
assert report.exhausted and report.matchCount == 2 and report.matchesTruncated, "Count both hits"
assert report.coverage == Fraction(2, 3) and report.failures[0].status == "no-firing", "Expose the gap"
assert model.Evaluate(dict(hit.inputs)).value == hit.output, "Reproduce the witness"
```

::: fuzzyroutines.target_queries
    options:
      members:
        - QueryTargets
        - TargetMatch
        - TargetQuery
