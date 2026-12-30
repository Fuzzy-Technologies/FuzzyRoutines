<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Близкие выходы при разной активации правил

`FindSimilarOutputs` ищет в [отчёте аудита](rule-audits.md) пары с близкими
скалярными выходами и разными [трассами вывода](rule-evidence.md).
Уже на одной паре видно, какую информацию теряет скалярная свёртка.

## Две формы с общим центроидом

От входа $x$ зависит выбор крайних или центрального треугольника.
Модель срезает каждый выходной треугольник на уровне активации правила,
затем объединяет результаты по максимуму. В таблице приведены степени
активации с учётом весов в порядке объявления правил.

| ID | x   | Слева | Справа | В центре | Площадь | Центроид |
| -- | --: | ----: | -----: | -------: | ------: | -------: |
| A  | 0   | 1/2   | 1/2    | 0        | 3/2     | 1        |
| G  | 2   | 0     | 0      | 0        | 0       | —        |
| B  | 4   | 0     | 0      | 1        | 1       | 1        |

[![У A два плато высотой 0,5 в окрестностях −2 и 4. У B один пик высотой 1 в точке 1. Обе пунктирные линии центроида проходят через 1.](../../../en/assets/figures/similar-outputs.svg)](../../../en/assets/figures/similar-outputs.svg)

Площадь треугольника с основанием длиной два после среза на высоте $h$
равна $2h-h^2$. В A каждая из двух площадей равна $3/4$, поэтому центроид
$C=(-2\cdot3/4+4\cdot3/4)/(3/2)=1$. В B треугольник симметричен относительно
$1$. Именно в этой точке степень принадлежности агрегированному множеству
равна нулю в A и единице в B. По центроиду нельзя восстановить ни форму агрегированного множества,
ни его суммарную площадь. Носители не пересекаются, поэтому площадь между
графиками равна $3/2+1=5/2$. Здесь сетка с шагом в половину единицы
проходит через все изломы. На другой сетке можно пропустить детали.

Пример формирует показанный SVG в памяти по записанным отсчётам.
На обоих графиках в одном масштабе показаны выходная координата $y$
и степень принадлежности $\mu$.

```python
from fractions import Fraction
from html import escape

from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    SNormPolicy, ScalarFuzzySet, TNormPolicy, Triangle,
)
from fuzzyroutines.inference import (
    FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, TermCondition,
)
from fuzzyroutines.rule_audits import AuditRules
from fuzzyroutines.similar_outputs import FindSimilarOutputs, SimilarOutputReport


def Variable(name, low, high, radius, peaks):
    """Build unit-height triangular terms on a closed interval."""

    universe = ContinuousUniverse(low, high, True, True)

    return FuzzyVariable(name, tuple(
        LinguisticTerm(label, ScalarFuzzySet(universe, Triangle(x - radius, x, x + radius)))
        for label, x in peaks
    ))


source = Variable("x", -2, 6, 2, (("outer", 0), ("inner", 4)))
target = Variable("y", -3, 5, 1, (("L", -2), ("C", 1), ("R", 4)))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
outer = TermCondition("x", "outer")
model = MamdaniModel((source,), target, (
    MamdaniRule("left", outer, "L", Fraction(1, 2)),
    MamdaniRule("right", outer, "R", Fraction(1, 2)),
    MamdaniRule("center", TermCondition("x", "inner"), "C"),
), policy, policy.conjunction, policy.disjunction)

rows = (("A", {"x": 0}), ("G", {"x": 2}), ("B", {"x": 4}))
audit = AuditRules(model, dataset=rows, integrationDomain=IntegrationDomain(-3, 5), absoluteTolerance=1e-12)
report: SimilarOutputReport = FindSimilarOutputs(model, audit, modelId="peaks/v1", sampleCount=17)
assert report.comparedPairs == 1 and not report.scanTruncated
assert report.unavailable[0].sampleId == "G"
pair, = report.matches
assert (pair.left.sampleId, pair.right.sampleId) == ("A", "B")
assert pair.outputDistance <= 1e-12
assert pair.sampledAggregateL1 == Fraction(5, 2)
assert pair.maximumSampledGradeDifference == 1


def Panel(trace, shift, color):
    """Project the recorded nodes onto the same axes in both panels."""

    points = " ".join(
        f"{54 + 40 * (y + 3):.0f},{184 - 120 * grade:.0f}"
        for y, grade in zip(trace.samplePoints, trace.aggregateGrades, strict=True)
    )
    ticks = "".join(f'<text x="{54 + 40 * (y + 3)}" y="209">{y}</text>' for y in (-3, -2, 1, 4, 5))

    return f"""<g transform="translate({shift} 0)">
<text x="214" y="32" font-weight="bold" fill="{color}">{escape(str(trace.sampleId))} · x = {trace.inputs[0][1]} · C = {trace.output:g}</text>
<path d="M54 64H374 M54 124H374" stroke="#9eacbd" stroke-dasharray="3 4"/>
<path d="M54 52V184H386" fill="none" stroke="#243754" stroke-width="2"/>
<polygon points="{points}" fill="{color}" fill-opacity=".16"/>
<polyline points="{points}" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"/>
<path d="M214 48V184" stroke="#582397" stroke-width="2" stroke-dasharray="6 4"/>
<text x="28" y="44">μ</text><text x="28" y="70">1</text>
<text x="28" y="130">0.5</text><text x="28" y="190">0</text>
{ticks}<text x="400" y="190">y</text></g>"""


svg = f"""<!-- SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0 -->
<svg xmlns="http://www.w3.org/2000/svg" width="840" height="226" viewBox="0 0 840 226"
 role="img" aria-labelledby="title description">
<title id="title">A, B · C = 1</title>
<desc id="description">A: μ(-2) = μ(4) = 0.5, μ(1) = 0. B: μ(-2) = μ(4) = 0, μ(1) = 1.</desc>
<rect width="840" height="226" fill="white"/>
<g fill="#243754" font-family="sans-serif" font-size="17" text-anchor="middle">
{Panel(pair.left, 0, "#005580")}
{Panel(pair.right, 420, "#984020")}
</g></svg>
"""
```

## Как читать ограничения поиска

Передайте исходную детерминированную модель. Аудит сохраняет настройки и
идентификаторы правил, но по ним нельзя удостовериться в идентичности модели.
Для близких пар поиск сверяет повторно полученные выходы и степени активации.
Строки без выхода сохраняются в `unavailable` и не участвуют в парах.
A и B можно сопоставить через пропуск G, поскольку поиск ничего не утверждает
о поведении функции между ними.

Из аудита берутся абсолютный допуск в единицах выхода и безразмерный
относительный допуск. Условие для каждой пары имеет вид
$|a-b|\leq\max(t_\mathrm{abs}, t_\mathrm{rel}\max(|a|,|b|))$.
При абсолютном допуске один и относительном ноль пары $(0,1)$ и
$(1,2)$ проходят проверку расстояния, а $(0,2)$ уже нет. Группы не строятся.

Пары перебираются в лексикографическом порядке исходных позиций без
сортировки по расстоянию. Порядок обхода начинается с $(0,1)$, $(0,2)$ и далее с пропуском недоступных строк.
Проверяйте `scanTruncated` даже при пустом списке совпадений. Значение
`True` означает, что поиск остановлен по лимиту сравнений и в оставшейся части
могут быть совпадения. Признак `matchesTruncated` означает, что часть уже
найденных совпадений не поместилась в список. Помимо сохранённых трасс,
поиску нужна память для ссылок на строки и рациональных представлений выходов.
Её объём растёт линейно с числом строк. Полный список пар не создаётся.

::: fuzzyroutines.similar_outputs
    options:
      members:
        - FindSimilarOutputs
        - SimilarOutputReport
