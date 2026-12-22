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
  ненулевом крайнем узле, если видны обе стороны. Если базовая сетка не
  помещается на узком участке, линия строится по доступным концам участка и
  точным видимым узлам.
  Для очень узкого окна экспортёр меняет масштаб по горизонтали и подписывает
  границы в исходных единицах. Если после пересчёта разные точки линии всё
  ещё совпадают по горизонтали, экспорт завершается ошибкой до записи файла.
- `DiscreteMembershipTable` со своим дискретным универсумом показывает по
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
