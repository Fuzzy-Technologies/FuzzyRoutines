<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Экспорт научных графиков {#scientific-plot-export}

Чтобы использовать `fuzzyroutines.plotting`, установите FuzzyRoutines 2.2.339
из PyPI с дополнением `plot`. Для обычных скалярных вычислений достаточно
базовой установки.

```bash
python -m pip install 'fuzzyroutines[plot]==2.2.339'
```

Сохраните график шкалы в SVG с подписью безразмерной оси. Временный каталог
позволяет запускать пример повторно. `CreateUniversalFuzzyScale()` возвращает
встроенную историческую шкалу. Второй вызов показывает, как узнать причину
ошибки вычисления в отдельной точке.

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

[![Пять кривых исторической шкалы на нормированной оси от 0 до 1. Ось степени принадлежности также идёт от 0 до 1.](../../en/assets/figures/plot-export-scale.svg)](../../en/assets/figures/plot-export-scale.svg)

Экспорт шкалы сохраняет `membership.svg`. При пропуске исходного значения
вызов завершается `PlotSamplingError` с исходным `ValueError`. Файл
`missing.svg` при этом отсутствует. Результат этого вызова — сообщение об ошибке.

- Для неограниченного универсального множества задайте конечный диапазон
  `displayWindow=(left, right)`. Он определяет видимую часть графика.
  Изменение `displayWindow` не влияет ни на носитель нечёткого множества,
  ни на область интегрирования.
- `sampleCount` задаёт базовую сетку на каждом видимом непрерывном участке.
  Экспорт учитывает известные узлы. На дискретном универсальном множестве и для функций
  с неизвестной непрерывностью точки остаются отдельными маркерами.
  Конечная сетка определяет разрешение графика.
- `PiecewiseLinearMembership` сохраняет все видимые узлы и учитывает заданное
  поведение за пределами узлов. При продолжении нулём линия разрывается в
  ненулевом крайнем узле, если видны обе стороны. Если на узком участке невозможно разместить базовую сетку, линия
  строится по доступным концам участка и точным видимым узлам.
  Для очень узкого окна экспортёр меняет масштаб по горизонтали и подписывает
  границы в исходных единицах. Если после пересчёта разные точки линии всё
  ещё совпадают по горизонтали, экспорт завершается ошибкой до записи файла.
- `DiscreteMembershipTable` со своим дискретным универсальным множеством показывает по
  маркеру на каждую видимую заданную точку, включая точки с нулевой степенью.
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

## Отметить наблюдение и порог альфа-среза {#observation-and-alpha}

Параметр `observation` добавляет вертикальную отметку, точные скалярные
степени принадлежности и по одному столбцу на терм в порядке объявления.
Координата должна входить в видимый диапазон и универсальные множества всех термов.
Параметр `observationPolicy` задаёт политику выбора. Столбцы и отметки на
кривых используют те же цвета термов, включая заданные вручную.

Параметр `alpha` отмечает уровень нестрогого альфа-среза и выделяет точки
со степенью принадлежности не ниже этого уровня.
Дискретные отметки точны в пределах видимого диапазона, включая степени,
равные `alpha`. Для непрерывных термов показаны отсчёты. Подпись указывает
область анализа после ограничения видимым диапазоном и фактическое число
вычисленных координат для каждого терма. По этим отсчётам и линии порога
нельзя определить точные границы среза.

В примере обе степени принадлежности равны `0.5`. При `minimumConfidence=0.5`
терм не выбирается, поскольку максимум должен строго превышать порог.
При `alpha=0.5` эта же точка входит в оба альфа-среза.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import ContinuousUniverse, FuzzificationPolicy, LinguisticScale, LinguisticTerm, ScalarFuzzySet, Triangle
from fuzzyroutines.plotting import ExportMembershipPlot

universe = ContinuousUniverse(0.0, 40.0, True, True)
scale = LinguisticScale((
    LinguisticTerm("Cool", ScalarFuzzySet(universe, Triangle(0, 10, 30))),
    LinguisticTerm("Warm", ScalarFuzzySet(universe, Triangle(10, 30, 40))),
))
policy = FuzzificationPolicy(tiePolicy="all", minimumConfidence=0.5)
with TemporaryDirectory() as temporaryDirectory:
    path = ExportMembershipPlot(
        scale, Path(temporaryDirectory) / "observation.svg", observation=20, observationPolicy=policy,
        alpha=0.5, sampleCount=5, coordinateLabel="Temperature (°C)",
    )
    svg = path.read_text(encoding="utf-8")
    assert "No match" in svg and "Cool: sampled [0.0, 40.0], 5 samples" in svg
```

[![При 20 °C обе кривые и оба столбца показывают степень 0,5. Точки входят в альфа-срез, а подпись No match означает, что терм не выбран.](../../en/assets/figures/plot-export-observation.svg)](../../en/assets/figures/plot-export-observation.svg)

Вертикальная линия показывает наблюдение при 20 °C, горизонтальная — порог
на оси принадлежности. Боковая панель показывает обе точные степени, хотя
политика выбора терма воздерживается от решения.

## Графики вкладов правил {#rule-contributions}

`ExportRulePlot` выполняет скалярный вывод Мамдани или Сугено для одного
наблюдения. Функция использует то же дополнение `plot` и те же параметры PNG,
JPEG и SVG. Указывайте точные имена входных переменных. Параметр `ruleIds`
сохраняет идентификаторы проекта рядом с именами правил.

При активизации минимумом каждая панель Мамдани показывает исходную функцию
принадлежности заключения и её отсечённый вариант. При активизации произведением
высота функции масштабируется. На последней панели видно итоговое нечёткое
множество. При численной дефаззификации на ней также отмечены результат и
область интегрирования. Для функций заключений с неизвестной непрерывностью
и результатов разрывных операторов отсчёты показаны отдельными точками.
Для Сугено график показывает степени активации, их нормированные значения,
численные заключения и взвешенные вклады с учётом знака. Порядок соответствует
объявлению правил.

При нагрузке 0,25 степень активации первого правила равна 0,5, а у
правила с нулевым весом она равна нулю. Центроид отсечённого симметричного треугольника равен 0,5.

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
    mobileFigure = ExportRulePlot(
        model, inputs, Path(temporaryDirectory) / "rules-mobile.svg",
        integrationDomain=domain, ruleIds=("adjust", "reserve"), mobile=True,
    )
    assert 'id="centroid"' in mobileFigure.read_text(encoding="utf-8")
```

[![На широком графике заключение Adjust отсечено на 0,5, Reserve даёт ноль, центроид результата равен 0,5.](../../en/assets/figures/plot-export-rules.svg)](../../en/assets/figures/plot-export-rules.svg)

[![На узком графике панели расположены друг под другом. Идентификаторы правил, степени активации и центроид 0,5 сохранены.](../../en/assets/figures/plot-export-rules-mobile.svg)](../../en/assets/figures/plot-export-rules-mobile.svg)

`mobile=True` сужает график и переносит строки в заголовках. В обоих
вариантах сохраняются степени, координаты отклика, идентификаторы правил и
центроид. По ссылкам можно открыть SVG в исходном размере с редактируемыми
подписями.

Без `integrationDomain` график Мамдани показывает итоговое нечёткое множество.
Видимые координаты задаёт `displayWindow`. Если ни одно правило не срабатывает,
график показывает нулевые степени активации. Если вывод завершается численной
ошибкой или координата выходит за область определения, график содержит сообщение
об ошибке. Ошибки при вычислении отсчётов для графика или сохранении файла передаются
вызывающему коду. Существующий файл при этом сохраняется.

## Графики отклика нечёткого вывода {#inference-response-plots}

Одна ось задаёт кривую при фиксированных остальных входах, две оси —
тепловую карту. Кортеж оси содержит включённые границы и число отсчётов.
Порядок осей задаёт горизонтальное и вертикальное направления. Для обоих
графиков используется то же дополнение `plot`.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import ContinuousUniverse, LinguisticTerm, NegationPolicy, ScalarFuzzySet, SNormPolicy, SShoulder, TNormPolicy
from fuzzyroutines.inference import AffineConsequent, FuzzyVariable, InferencePolicy, SugenoModel, SugenoRule, TermCondition
from fuzzyroutines.response_plots import ExportResponsePlot

unit = ContinuousUniverse(0, 1, True, True)
active = LinguisticTerm("Active", ScalarFuzzySet(unit, SShoulder(0, 1)))
inputs = (FuzzyVariable("Signal", (active,)), FuzzyVariable("Load", (active,)))
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
consequent = AffineConsequent(0, (("Signal", 0.75), ("Load", 0.25)))
rule = SugenoRule("Respond", TermCondition("Signal", "Active"), consequent)
model = SugenoModel(inputs, (rule,), policy, unit)

with TemporaryDirectory() as temporaryDirectory:
    folder = Path(temporaryDirectory)
    curve = ExportResponsePlot(
        model, folder / "curve.svg", axes={"Signal": (0, 1, 21)}, fixedInputs={"Load": 0.25},
        inputUnits={"Signal": "mV", "Load": "N"}, outputUnit="mA",
    )
    heatmap = ExportResponsePlot(
        model, folder / "heatmap.png", axes={"Signal": (0, 1, 21), "Load": (0, 1, 11)},
        inputUnits={"Signal": "mV", "Load": "N"}, outputUnit="mA", maxEvaluations=250,
    )
    assert curve.read_bytes().startswith(b"<?xml")
    assert heatmap.read_bytes().startswith(b"\x89PNG")
```

[![Кривая отклика при фиксированной нагрузке 0,25 Н. По горизонтали сигнал в мВ, при нулевом сигнале показан пропуск.](../../en/assets/figures/plot-export-curve.svg)](../../en/assets/figures/plot-export-curve.svg)

[![Тепловая карта отклика: по горизонтали сигнал в мВ, по вертикали нагрузка в Н. Столбец нулевого сигнала замаскирован. Самая яркая ячейка соответствует сигналу 1 и нагрузке 1.](../../en/assets/figures/plot-export-heatmap.png)](../../en/assets/figures/plot-export-heatmap.png)

SVG-кривая использует 21 координату. В допустимой точке 0,5 мВ отклик равен
0,4375 мА. Тепловая карта PNG вычисляется для 21 значения сигнала и 11
значений нагрузки. Цветовая шкала показывает отклик в мА, в правом верхнем
углу он равен 1 мА. При нулевом сигнале ни одно правило не срабатывает ни
при какой нагрузке, поэтому первый столбец карты замаскирован.

Для графика отклика Мамдани укажите `integrationDomain`. По умолчанию
вычисляется центроид. На графике указаны сетка, фиксированные входы и число
точек без результата. Разрывы кривой и цветовые обозначения показывают
недопустимые точки, неопределённые результаты и численные ошибки. Если ни в одной
точке вычисление не даёт результата, график показывает только состояния отсчётов. Лимит составляет 10 000 вызовов модели. Его можно
уменьшить через `maxEvaluations`. Отсчёты не доказывают монотонность или
глобальное покрытие.

## Сохранить результат на диске {#keep-an-exported-file}

Установите `fuzzyroutines[config,plot]` для работы с проектом JSON и
экспортёрами Matplotlib и Pillow. Запускайте из корневого каталога репозитория.
Команда вычисляет модель `centroid` при `risk=0.25` и сохраняет узкий SVG.
По горизонтали показана нормированная выходная координата из проекта, по
вертикали — степень принадлежности. Настройки берутся из
[примера проекта в репозитории](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/5328762e335aab3ba32a47aa2922223a2a9731f7/docs/schemas/config-v1/fixtures/valid-project.json).

```bash
python -m pip install 'fuzzyroutines[config,plot]==2.2.339'
mkdir -p plot-output
python -m fuzzyroutines plot --project docs/schemas/config-v1/fixtures/valid-project.json \
  --model centroid --rules --input risk=0.25 --mobile --output plot-output/mamdani-trace.svg
```

Файл `plot-output/mamdani-trace.svg` сохраняется после завершения команды.
Повторный запуск по умолчанию откажется заменять существующий файл. Чтобы
заменить его после успешного экспорта, добавьте `--overwrite`.
