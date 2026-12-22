<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Экспорт научных графиков {#scientific-plot-export}

Используйте дополнение `plot` с проверенным wheel FuzzyRoutines 2.2,
в котором есть модуль `fuzzyroutines.plotting`. Задайте абсолютный путь к
wheel в `FUZZYROUTINES_WHEEL`. Для обычных скалярных вычислений достаточно
базовой установки.

```bash
: "${FUZZYROUTINES_WHEEL:?Set the absolute path to the reviewed wheel}"
python -m pip install "${FUZZYROUTINES_WHEEL}[plot]"
```

Сохраните шкалу в SVG и явно обозначьте безразмерную ось. Временный каталог
позволяет запускать пример повторно. Второй вызов показывает, как узнать
причину ошибки вычисления в отдельной точке.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import CreateUniversalFuzzyScale, DiscreteUniverse, ScalarFuzzySet
from fuzzyroutines.plotting import ExportMembershipPlot, PlotSamplingError

def UnavailableGrade(coordinate):
    """Report an unavailable observation at the requested coordinate."""

    raise ValueError(f"No observation at {coordinate}")

scale = CreateUniversalFuzzyScale()
with TemporaryDirectory() as temporaryDirectory:
    folder = Path(temporaryDirectory)
    figure = ExportMembershipPlot(
        scale, folder / "membership.svg", coordinateLabel="Normalized coordinate x",
    )
    assert figure.read_bytes().startswith(b"<?xml")

    incomplete = ScalarFuzzySet(DiscreteUniverse((0, 1)), UnavailableGrade)
    failedFigure = folder / "missing.svg"
    try:
        ExportMembershipPlot(incomplete, failedFigure)
    except PlotSamplingError as error:
        sampleFailure = error
    else:
        raise AssertionError("An unavailable scalar sample must fail the export.")

    assert isinstance(sampleFailure.__cause__, ValueError) and not failedFigure.exists()
```

- Для неограниченного универсума задайте конечный диапазон
  `displayWindow=(left, right)`. Он определяет видимую часть графика.
  Носитель и границы интегрирования сохраняют свой математический смысл.
- `sampleCount` задаёт базовую сетку на каждом видимом непрерывном участке.
  Экспорт учитывает известные узлы. На дискретном универсуме и для функций
  с неизвестной непрерывностью точки остаются отдельными маркерами.
  Конечная сетка определяет разрешение графика.
- `PiecewiseLinearMembership` сохраняет все видимые узлы и учитывает заданное
  поведение за пределами узлов. При продолжении нулём линия разрывается в
  ненулевом крайнем узле, если видны обе стороны.
- Для прозрачного фона выберите `.png` или `.svg` и `transparent=True`.
  Для JPEG задайте непрозрачный `background`, например `"#121829"`.
  Текст SVG по умолчанию редактируется. Параметр `svgTextAsPaths=True`
  сохраняет контуры символов.
- Родительский каталог должен существовать. Чтобы заменить файл после
  успешного рендеринга, задайте `overwrite=True`. Расширение имени файла
  и явно заданный `formatName` должны совпадать.
- `termColors` принимает непрозрачные цвета `#RRGGBB` по точным именам термов.
  Термы без переопределений сохраняют свои позиции в палитре.

Контракт ошибок скалярного вычисления описан в [справочнике API](../api/modern/plotting.md).

## Графики вкладов правил {#rule-contributions}

`ExportRulePlot` выполняет скалярный вывод Мамдани или Сугено для одного
наблюдения. Функция использует то же дополнение `plot` и те же параметры PNG,
JPEG и SVG. Указывайте точные имена входных переменных. Параметр `ruleIds`
сохраняет идентификаторы проекта рядом с именами правил.

При активации минимумом на каждой панели показаны исходный консеквент Мамдани
и его отсечённая форма. При активации произведением исходная форма
масштабируется. На последней панели показан результат агрегации, а при запросе
центроида — также сам центроид и интервал интегрирования. Консеквенты с
неизвестной непрерывностью и результаты применения разрывных операторов
показаны отдельными точками. Для Сугено показаны силы срабатывания, их
нормированные значения, выходы правил и знаковые взвешенные вклады в порядке
объявления правил.

При нагрузке 0,25 сила срабатывания активного правила равна 0,5, а
отключённого — нулю. Центроид отсечённого симметричного треугольника равен 0,5.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import (
    ContinuousUniverse, IntegrationDomain, LinguisticTerm, NegationPolicy,
    ScalarFuzzySet, SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.inference import FuzzyVariable, InferencePolicy, MamdaniModel, MamdaniRule, TermCondition
from fuzzyroutines.rule_plots import ExportRulePlot

universe = ContinuousUniverse(0, 1, True, True)
middle = LinguisticTerm("Middle", ScalarFuzzySet(universe, Triangle(0, 0.5, 1)))
conjunction, disjunction = TNormPolicy("logic"), SNormPolicy("logic")
policy = InferencePolicy(conjunction, disjunction, NegationPolicy("standard"))
condition = TermCondition("load", "Middle")
model = MamdaniModel(
    (FuzzyVariable("load", (middle,)),),
    FuzzyVariable("response", (middle,)),
    (MamdaniRule("Adjust", condition, "Middle"), MamdaniRule("Reserve", condition, "Middle", weight=0)),
    policy, conjunction, disjunction,
)
domain = IntegrationDomain(0, 1)
inputs = {"load": 0.25}
result = model.Evaluate(inputs, domain)
assert tuple(rule.firingStrength for rule in result.rules) == (0.5, 0)
assert result.value is not None and abs(result.value - 0.5) < 1e-12

with TemporaryDirectory() as temporaryDirectory:
    figure = ExportRulePlot(
        model, inputs, Path(temporaryDirectory) / "rules.svg",
        integrationDomain=domain, ruleIds=("adjust", "reserve"),
    )
    svg = figure.read_text(encoding="utf-8")
    assert "adjust (Adjust)" in svg and "reserve (Reserve)" in svg and 'id="centroid"' in svg
```

Без `integrationDomain` на графике Мамдани выводится результат агрегации.
Параметр `displayWindow` задаёт видимые координаты. Когда ни одно правило не
срабатывает, диагностическая фигура показывает нулевую силу для каждого
правила. При численной ошибке или выходе за область определения на фигуре
выводится сообщение об ошибке. Ошибки вычисления отсчётов или записи
передаются вызывающему коду, а существующие файлы сохраняются.
