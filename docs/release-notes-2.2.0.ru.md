<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# FuzzyRoutines 2.2.339

[English](release-notes-2.2.0.md) · [Итоговая приёмка](https://github.com/Fuzzy-Technologies/FuzzyRoutines/issues/434)

Установите [выпуск 2.2.339](https://pypi.org/project/fuzzyroutines/2.2.339/)
на CPython 3.13 или 3.14. [Поддержка 3.15 остаётся экспериментальной](adr/0032-python-support-matrix.md).
Существующие скалярные вызовы менять не требуется.

```bash
python -m pip install "fuzzyroutines[config,yaml,plot,numpy]==2.2.339"
python -I -m fuzzyroutines --version
```

При сравнении областей учитывается точное значение координат. Если
использовать одноточечные области как ключи словаря, `numpy.float64(2**53)`
и целое число `2**53 + 1` дадут разные ключи. Для целого числа `2**53`
ключ совпадёт с первым. Это верно для непрерывных и дискретных областей.

## Запуск проекта

Скачайте [исходники по тегу](https://github.com/Fuzzy-Technologies/FuzzyRoutines/tree/v2.2.339).
Перейдите в корень проекта и запустите модель вентилятора из установленного пакета.

```bash
python -I -m fuzzyroutines infer --project examples/workflows.yaml --evaluation fan
python -I -m fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation fan --output fan.svg
```

Проверьте долю мощности вентилятора `37/96` с допуском `1e-10` и новый файл
SVG. Среди [десяти сценариев](recipes/workflow-scenario-map.ru.md) есть
повторный расчёт с ограничением и диагностика по выборке.
Для пакетного вывода Сугено используйте [NumPy](site/content/ru/guides/sugeno-batches.md).
Для [обучения шкалы внутри каждого разбиения](recipes/fuzzy-pipeline.ru.md)
добавьте `sklearn`. Несколько именованных выходов показаны
[в отдельном примере с JSON](recipes/named-outputs.ru.md).

## Отдельная проверка локального wheel

Откройте копию репозитория на проверенном коммите. Файл
[проекта для примера](../examples/workflows.yaml) есть в репозитории.
В wheel и исходный дистрибутив пакета примеры не входят. Создайте чистое
окружение и поместите в каталог `dist` в корне репозитория только wheel
для проверенного коммита. Перед запуском команд сверьте имя файла и его
SHA-256 с отчётом по сборке.

```sh
python -c "from pathlib import Path; import subprocess, sys; wheel, = Path('dist').glob('*.whl'); subprocess.check_call([sys.executable, '-m', 'pip', 'install', wheel.as_posix() + '[config,yaml,plot,numpy]'])"
python -I -m fuzzyroutines --version
python -I -m fuzzyroutines infer --project examples/workflows.yaml --evaluation fan
python -I -m fuzzyroutines plot --project examples/workflows.yaml --rules --evaluation fan --output fan.svg
```

Сверьте установленную версию с именем проверенного wheel. Локальные
сборки и сборки для pull request имеют версию `2.2.dev0`, сборки ветки
`develop` — `2.2.devN`, а ветки `master` — `2.2.N`. Здесь `N` — значение
`github.run_number` для соответствующего запуска релизного процесса.

## Как проверить решение

После импорта вызовите `help(fuzzyroutines)`. Через `importlib.resources.files("fuzzyroutines")`
откройте `offline/quick-start.ru.md`, `offline/api-cheatsheet.ru.md` и
`offline/api-index.json` из установленного пакета. Скалярное ядро работает
без дополнений. [Сравните методы](site/content/ru/guides/which-method.md)
и выберите метку, результат вывода по правилам или взвешенную оценку.

Если [победивший терм выражен слабо](site/content/ru/guides/scale-design.md#weak-winner),
изучите все степени. Политика `FuzzificationPolicy(tiePolicy="last", minimumConfidence=0.1)`
сохраняет исторический порядок выбора при равенстве и снимает выбор при
максимуме не выше порога. Проверяйте `isMatch` перед обращением к
`selectedTerms`. Степень показывает соответствие терму. Для оценки
вероятности события нужна отдельная калибровка.

[Аудит правил](site/content/ru/api/modern/rule-audits.md) показывает
контрпримеры на выборке. Отсутствие нарушений на сетке не доказывает
глобальную монотонность. [Границы при пропуске входа](adr/0035-multifactor-scoring.md)
следуют из допущений модели. Обучаемый вывод Сугено, нечёткость второго
типа, статистические интервалы, адаптация и повторное использование
вычислений для разных параметров остаются темами исследований.
