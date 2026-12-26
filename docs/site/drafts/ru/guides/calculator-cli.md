<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Нечёткий калькулятор {#standalone-json-calculator}

Установленная команда `fuzzyroutines` проверяет модели и проекты v1,
вычисляет степень принадлежности, классифицирует координату и выполняет
скалярный вывод Мамдани или Сугено. Используйте файлы `.json`, `.yaml` или `.yml`.

Если установлено несколько окружений Python, команда `python -m fuzzyroutines`
с теми же аргументами запустит калькулятор в текущем интерпретаторе.

Команда `fuzzyroutines infer --help` подскажет, как задать входные данные.
Метка обозначает терм. Для модели Сугено нужны ещё и правила с постоянными
или аффинными заключениями. Измеренное значение передайте через `--input ID=NUMBER`.
Чтобы получить координату терма, укажите его точный идентификатор в
`--term-input ID=TERM` вместе с `--encoding representative-centroid`.
Для этого во входной шкале задайте окна для расчёта представителей
и способ вычисления центроида.

## Установка команды {#install}

В новом окружении CPython 3.13 или 3.14 задайте в `FUZZYROUTINES_WHEEL`
абсолютный путь к проверенному wheel с этой командой. Дополнение `config`
устанавливает валидатор схемы. Справка и версия работают и с базовым wheel,
выводят обычный текст в stdout. Версия берётся из метаданных пакета. Для файлов YAML установите `[config,yaml]`.

```bash
: "${FUZZYROUTINES_WHEEL:?Set the absolute path to the reviewed CLI wheel}"
python -m pip install "${FUZZYROUTINES_WHEEL}[config]"
fuzzyroutines --help
fuzzyroutines --version
```

## Четыре команды для POSIX-оболочки и PowerShell {#console-recipes}

Установите соответствующий wheel версии 2.2 с дополнениями `[config,yaml,plot]`.
Скачайте только [workflows.yaml](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/examples/workflows.yaml)
и выполните каждую строку из каталога с файлом. Для первых трёх команд
дополнение для графиков не требуется.

```sh
fuzzyroutines fuzzify --project workflows.yaml --model measure --scale room --x 24
fuzzyroutines infer --project workflows.yaml --evaluation fan
fuzzyroutines infer --project workflows.yaml --evaluation score
fuzzyroutines plot --project workflows.yaml --rules --evaluation fan --output fan.svg
```

1. Классифицируем 24 °C. Выбран `comfort` со степенью `2/3`, у `warm` степень `1/8`.
2. Вычисляем долю мощности вентилятора по Мамдани. Ожидается `37/96` с допуском 1e-10.
3. Проверяем оценку Сугено. Сумма двух вкладов равна `0.37` с допуском 1e-12.
4. Сохраняем диаграмму правил вентилятора в новом файле `fan.svg` формата SVG.

Попробуйте `fuzzyroutines infer --project workflows.yaml --model fan --input demand=oops`.
Разбор аргументов завершится с кодом 2 и диагностикой `usage` в stderr.
Замените `oops` на число JSON `0.25`, чтобы повторить второй расчёт.

## Файл модели {#model}

Сохраните модель Сугено в POSIX-оболочке. Кавычки защищают имя файла с
Unicode-символами и пробелом. Относительные пути отсчитываются от текущего
каталога.

```bash
cat > 'модель α.json' <<'JSON'
{
  "kind": "model",
  "schemaVersion": 1,
  "universes": {"unit": {"kind": "continuous", "left": 0, "right": 1, "leftClosed": true, "rightClosed": true}},
  "memberships": {"triangle": {"family": "triangle", "parameters": {"left": 0, "peak": 0.5, "right": 1}}},
  "scales": {
    "risk": {
      "universe": "unit",
      "terms": [{"id": "middle", "name": "Middle", "membership": "triangle"}],
      "representatives": {
        "windows": {"middle": {"left": 0, "right": 1}},
        "policy": {"absoluteTolerance": 1e-12, "relativeTolerance": 1e-10, "maximumDepth": 20}
      }
    }
  },
  "inference": {
    "kind": "sugeno",
    "inputs": [{"id": "risk", "name": "Risk", "scale": "risk"}],
    "policy": {"conjunction": "logic", "disjunction": "logic", "negation": {"family": "standard"}},
    "rules": [{
      "id": "balanced",
      "name": "Balanced",
      "antecedent": {"kind": "term", "input": "risk", "term": "middle"},
      "consequent": {"kind": "constant", "value": 0.25},
      "weight": 1
    }],
    "outputUniverse": "unit"
  }
}
JSON
```

Вершина треугольной функции находится в точке 0.5. В точке 0.25 степень
принадлежности равна 0.5. Если единственное правило срабатывает, модель
возвращает 0.25.

## Вычисления из командной строки {#evaluate}

Даже для отдельной модели путь передаётся через `--project`. Укажите
идентификаторы `risk` и `middle` с учётом регистра. `Middle` служит
подписью терма. Параметры `--model` и `--evaluation` для отдельной модели
не применяются.

```bash
fuzzyroutines validate --project 'модель α.json'
fuzzyroutines membership --project 'модель α.json' --scale risk --term middle --x 0.25
fuzzyroutines fuzzify --project 'модель α.json' --scale risk --x 0.25
fuzzyroutines infer --project 'модель α.json' --input 'risk=0.5'
```

Ниже по одной строке stdout на каждую команду. Ключи JSON упорядочены,
каждая строка заканчивается LF. Элементы массивов идут в порядке модели.

```json
{"command":"validate","result":{"kind":"model","schemaVersion":1},"resultVersion":1}
{"command":"membership","result":{"coordinate":0.25,"grade":0.5,"scale":"risk","term":"middle"},"resultVersion":1}
{"command":"fuzzify","result":{"confidence":0.5,"coordinate":0.25,"match":true,"memberships":[{"grade":0.5,"term":"middle"}],"scale":"risk","selectedTerms":["middle"],"tiedTerms":["middle"]},"resultVersion":1}
{"command":"infer","result":{"kind":"sugeno","method":"normalized-weighted-average","value":0.25},"resultVersion":1}
```

## Выбор модели или сценария проекта {#project-selection}

В проекте v1 параметр `--model` выбирает модель по идентификатору с учётом
регистра. Явный `--evaluation` выбирает модель сценария. Если вы указали оба
параметра, они должны ссылаться на одну модель. Без этих параметров команда
использует `defaults.model`, если он задан. В проекте из одной модели выбор
тоже обязателен.

В примере YAML-проект `проект β.yaml` содержит сохранённый сценарий `quarter`.
Явно указанный вход заменяет значение с тем же идентификатором в сценарии.
Если сценарий не указан, явные входы образуют полный набор. При вызове без
сценария и явных входов используется сценарий по умолчанию, если он относится
к выбранной модели. Параметр `--explain` включает трассировку. Сохранённый
сценарий тоже может включать её.

```bash
fuzzyroutines validate --project 'проект β.yaml'
fuzzyroutines infer --project 'проект β.yaml' --evaluation quarter
fuzzyroutines infer --project 'проект β.yaml' --evaluation quarter --input 'risk=0.8' --explain
```

## Явное кодирование терма {#representatives}

Через `--term-input` укажите идентификатор терма на шкале входа и явно
задайте `--encoding representative-centroid`. Для симметричного
треугольника на заданном окне `[0, 1]` центр тяжести равен 0.5. Полученная
координата проходит те же проверки области определения, что и числовой
вход. Каждый вход можно задать один раз: числом или термом. Флаг `--explain`
добавляет степени принадлежности и сведения о срабатывании правил.

```bash
fuzzyroutines infer --project 'модель α.json' --term-input 'risk=middle' --encoding representative-centroid --explain
```

```json
{"command":"infer","result":{"kind":"sugeno","method":"normalized-weighted-average","trace":{"inputGrades":[{"grade":1.0,"input":"risk","term":"middle"}],"rules":[{"antecedentGrade":1.0,"consequentValue":0.25,"contribution":0.25,"firingStrength":1.0,"normalizedStrength":1.0,"rule":"balanced","weight":1.0}]},"value":0.25},"resultVersion":1}
```

## Пакетное вычисление {#batch}

Передайте файл через `--input PATH` или прочитайте stdin через `--input -`.
Для обоих источников укажите `--format json` или `--format csv`. Форматы
принимают данные в UTF-8 объёмом до 1 048 576 байт и 4 096 строк.
Перечислите каждый ID входа ровно один раз с учётом регистра. В первом
столбце `$id` можно передать строковые идентификаторы, в том числе
повторяющиеся.

```bash
printf '%s\n' '$id,risk' 'quarter,0.25' 'outside,1.1' |
  fuzzyroutines infer-batch --project 'модель α.json' --input - --format csv --on-error row
```

Те же данные в формате JSON записываются так
`{"columns":["$id","risk"],"rows":[["quarter",0.25],["outside",1.1]]}`.
Значение `null` в JSON и пустая ячейка CSV считаются пропущенными
значениями. Правила проверки конечных чисел и области определения те же,
что у `infer`. Каждая строка задаёт полный набор входов. Значения из
сохранённого сценария не подставляются.

Пример завершается с кодом `0` и пишет две записи JSON Lines в stdout.
Запись с индексом `0` и ID `quarter` содержит значение `0.25`. Запись с
индексом `1` и ID `outside` содержит ошибку вычисления
`outside-domain`. Обрабатывайте поле `result` или `error` в каждой
записи. В режиме по умолчанию `--on-error fail-fast` те же данные дают
код `4`, пустой stdout и диагностику с идентификатором строки в
stderr. Ошибка формата, неверные столбцы и превышение лимита завершают
команду целиком в обоих режимах.

Движок по умолчанию `--backend scalar` поддерживает Мамдани и Сугено.
Чтобы вычислить подходящую модель Сугено через публичный пакетный API
NumPy, установите дополнения `config` и `numpy` и укажите
`--backend numpy`. Пакетный вывод не включает трассировку.

## Экспорт графиков функций принадлежности {#plot}

Для графиков из JSON установите `[config,plot]`, для YAML установите
`[config,yaml,plot]`. Для экспорта графическая сессия не нужна.

Выполните команды из корня репозитория на примере [проекта шкалы температуры](../../../../adr/evidence/0025/plot-project.json).
Создайте каталог для графиков. Пути с пробелами заключайте в кавычки.

```bash
mkdir -p 'plot output'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --output 'plot output/temperature.png'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --plot temperature --output 'plot output/temperature.jpg' --background '#101820'
fuzzyroutines plot --project docs/adr/evidence/0025/plot-project.json --model weather --scale temperature --output 'plot output/temperature.svg'
```

Пресет задаёт модель, шкалу, заголовок, подпись оси и цвета термов.
Единицы измерения из проекта добавляются к подписи оси выбранного универсума.
Если `--plot` и `--scale` опущены, команда использует график по умолчанию,
когда он относится к выбранной модели. Укажите `--scale` для самостоятельной
модели или для шкалы проекта без пресета. Шкала с одним термом даёт одну
кривую принадлежности. Для непрерывных графиков нужен ограниченный универсум.

Формат определяется расширением файла. Для `.jpg` и `.jpeg` укажите
непрозрачный цвет `--background '#RRGGBB'`. Флаг `--overwrite` позволяет
атомарно заменить существующий график. Команда сохраняет график по указанному
пути и возвращает одну запись JSON. Для команды экспорта SVG выше результат
выглядит так.

```json
{"command":"plot","result":{"format":"svg","output":"plot output/temperature.svg"},"resultVersion":1}
```

## Диагностика правил вывода {#diagnostics}

Команда `diagnose` работает с проверенной скалярной моделью или с выбранной
моделью проекта. Без выборки она сообщает о структурных особенностях, в том
числе о нулевом весе, дубликатах и потенциально конфликтующих следствиях.
Загрузчик v1 отклоняет неразрешимые ссылки до диагностики. Для включительной
сетки задайте `--axis ID=LEFT:RIGHT:COUNT`, для наблюдений — `--dataset PATH`.
Каждый вход вне сетки или таблицы требует общего `--input ID=NUMBER`.
`--direction ID=nondecreasing` задаёт неубывание, `ID=nonincreasing` —
невозрастание, `ID=unchecked` — отсутствие проверки направления. Пропущенные
направления остаются без проверки. По умолчанию абсолютный и относительный
допуски равны нулю.

Набор данных использует формат JSON-таблицы или CSV из `infer-batch`.
По умолчанию читается JSON. `--dataset-format csv` выбирает CSV, а
`--dataset -` читает стандартный ввод. Первый столбец `$id` даёт строковые
уникальные идентификаторы. Без него индексы строк отсчитываются от нуля.
В таблице каждый изменяемый вход должен появиться один раз. Предел таблицы
составляет 1 048 576 байт и 4 096 строк. Сетка ограничена 10 000 точек.
`--max-evaluations` позволяет уменьшить предел размера выборки.

```bash
fuzzyroutines diagnose --project examples/rule_audit_project.json --model minimum \
  --axis x=0:1:9 --axis y=0:1:9 --direction x=nonincreasing --direction y=nonincreasing \
  --format text
fuzzyroutines diagnose --project examples/rule_audit_project.json --model product \
  --axis x=0:1:9 --axis y=0:1:9 --direction x=nonincreasing --direction y=nonincreasing
```

Модели в примере отличаются только конъюнкцией. Минимум даёт шесть нарушений
на 72 соседних парах по `x`. Произведение даёт ноль нарушений на той же сетке.
По `y` оба отчёта дают ноль. Код завершения сформированного отчёта равен `0`,
в том числе при наличии замечаний или отдельных наблюдений без скалярного
выхода. Для собственных критериев используйте `result.structural` и
`result.sampled.inputSensitivity`. По умолчанию выдаётся одна запись JSON
калькулятора версии 1. В неё входят идентификаторы входов и правил, план
выборки, настройки операторов, исходы наблюдений, покрытие и контрпримеры.
`ruleOrder` задаёт порядок векторов срабатывания. Точные разности и допуски
представлены строками вида `n` или `n/d`. Координаты и скалярные выходы
кодируются числами JSON. `--format text` выводит сводку. Проверяемое направление
без допустимых пар имеет статус `insufficient`.

Разберите контрпример существующими командами построения графиков.
Для `plot --response` передайте фиксированные входы и изменяемую ось. Для
`plot --rules` укажите все координаты одного конца пары. Например, у модели с
минимумом при `y=3/4` выход растёт с `11/32` до `29/80` при переходе `x` от 0
к `1/8`.

```bash
fuzzyroutines plot --project examples/rule_audit_project.json --model minimum \
  --response --axis x=0:1:9 --input y=0.75 --output response.svg
fuzzyroutines plot --project examples/rule_audit_project.json --model minimum \
  --rules --input x=0.125 --input y=0.75 --output contributions.svg
```

Для графиков требуется дополнительный пакет `plot` и явные пути вывода.
Диагностика по выборке выводит отчёт и не изменяет модель. Отсутствие нарушений
характеризует только проверенные пары.

## Скомпоновать именованные выходы {#compose}

Команда `compose` вычисляет несколько независимых скалярных моделей по одному
именованному наблюдению. Формат композиции имеет отдельную версию JSON. В
[примере вентилятора и тревоги](../../../../recipes/named-outputs.ru.md) показаны
отчёт, экспорт и повторная загрузка, а также диаграммы с подписями компонентов.

## Обработка ошибок в скриптах {#errors}

Код завершения `0` означает успех. При ошибке stdout пуст, а в stderr
записывается один объект JSON. Для обработки используйте код завершения
и поле `error.category`. Текст сообщения может меняться.

- `2` (`usage`) — неверный параметр, число или привязка входа.
- `3` (`configuration`) — недопустимая или неподдерживаемая конфигурация.
  Кодек также возвращает `detailCategory` и указатель `pointer` по RFC 6901.
- `4` (`evaluation`) — выход за область определения, неопределённый
  представитель терма или отсутствие сработавших правил.
- `5` (`io`) — ошибка доступа к файлу.
- `6` (`capability`) — отсутствует необходимое дополнение.

В точке 0 степень принадлежности единственного терма равна нулю, поэтому
вывод завершается с кодом `4`.

```bash
fuzzyroutines infer --project 'модель α.json' --input 'risk=0'
```

```json
{"error":{"category":"evaluation","message":"inference is undefined because no rule fires"},"resultVersion":1}
```

В окружении с базовым wheel без `[config]` проверка корректной модели
завершается с кодом `6` и выдаёт такую диагностику.

```json
{"error":{"category":"capability","message":"Install fuzzyroutines[config] to validate model configuration."},"resultVersion":1}
```

После установки `[config]` повтор ключа `kind` в документе приводит к
коду `3`. Указатель показывает, в каком поле найден повтор.

```bash
printf '{"kind":"model","kind":"model"}\n' > 'ошибка α.json'
fuzzyroutines validate --project 'ошибка α.json'
```

```json
{"error":{"category":"configuration","detailCategory":"malformed-document","message":"Duplicate JSON object key.","pointer":"/kind"},"resultVersion":1}
```

Загрузка и сохранение моделей из Python описаны в
[справочнике API конфигурации](../../../content/ru/api/modern/configuration.md).
