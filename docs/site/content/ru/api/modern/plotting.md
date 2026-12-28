<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Экспорт графиков {#plot-export-api}

Импортируйте функцию из `fuzzyroutines.plotting`. Дополнительная библиотека
визуализации загружается при построении графика. [Руководство по экспорту](../../guides/plot-export.md)
описывает установку, диапазон отображения и параметры форматов.

::: fuzzyroutines.plotting
    options:
      members:
        - ExportMembershipPlot
        - PlotSamplingError

## Ошибки вычисления отсчётов {#plot-sampling-error}

Если вычисление отображаемого отсчёта завершается ошибкой, функция
возбуждает `fuzzyroutines.plotting.PlotSamplingError`. В сообщении указаны
ряд данных и координата, а `__cause__` хранит исходное исключение. Файл
записывается только после успешного вычисления отсчётов и построения графика.

## Диаграммы вкладов правил {#rule-contributions}

::: fuzzyroutines.rule_plots
    options:
      members:
        - ExportRulePlot

::: fuzzyroutines.response_plots
    options:
      members:
        - ExportResponsePlot
