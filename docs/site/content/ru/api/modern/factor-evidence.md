<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Доля наблюдаемых факторов по весу

В системе охлаждения измерен расход, показания датчика нагрузки отсутствуют,
а температуру воздуха оценили косвенно. Резервный датчик отключён. Суммарный
вес трёх применимых факторов равен шести. В покрытие входит только вес
датчика расхода, даже если в среднем учитывается оценка температуры.

Политика `observed` вычисляет среднее по наблюдениям. Политика `supplied`
учитывает также предположения и заданные вручную замены. При `abstain`
для расчёта нужны наблюдения по всем применимым факторам с положительным
весом. Неприменимые факторы исключаются при любой политике. Пропуск обозначается
`None`. Измеренный ноль учитывается при оценке покрытия. Фактор с нулевым
весом не меняет среднее. Если суммарный вес применимых факторов равен нулю,
покрытие не определено. При нулевом весе выбранных факторов не определено
среднее. В обоих случаях отчёт указывает причину.

```python
from fractions import Fraction

from fuzzyroutines.factor_evidence import (
    FactorContribution, FactorEvidence, FactorSummary, SummarizeFactors,
)

sensors = (
    FactorEvidence("flow", Fraction(3, 4), 2, "observed"),
    FactorEvidence("load", None, 2, "missing"),
    FactorEvidence("ambient", Fraction(1, 4), 2, "assumed"),
    FactorEvidence("spare", 1, 5, "observed", applicable=False),
)
observed: FactorSummary = SummarizeFactors(sensors, policy="observed")
supplied = SummarizeFactors(sensors, policy="supplied")
estimate: FactorContribution = supplied.contributions[2]
assert observed.coverage == supplied.coverage == Fraction(1, 3), "Only flow is measured"
assert observed.value == Fraction(3, 4) and supplied.value == Fraction(1, 2), "Each policy uses its own denominator"
assert estimate.contribution == Fraction(1, 8), "Divide the weighted grade by the selected weight"
assert SummarizeFactors(sensors, policy="abstain").value is None, "A gap prevents full coverage"
```

::: fuzzyroutines.factor_evidence
    options:
      members:
        - FactorContribution
        - FactorEvidence
        - FactorSummary
        - SummarizeFactors
