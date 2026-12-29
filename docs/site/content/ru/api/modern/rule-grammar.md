<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Запись правил в текстовом виде {#author-readable-rules}

Правило в UTF-8 содержит идентификатор v1, отображаемое имя в кавычках,
условие (антецедент), заключение (консеквент) и обязательный вес в диапазоне `[0, 1]`. Имена входов
и термов записываются строками JSON и сравниваются с учётом регистра.
Приоритет операций убывает в порядке `NOT`, `AND`, `OR`. Скобки сохраняют
явно сгруппированные поддеревья и порядок операндов.

```text
RULE alarm "Alarm" IF "Risk" IS "High" THEN TERM "Urgent" WEIGHT 1
RULE hold "Hold" IF "Sensor" IS "Level \"A\"" THEN CONSTANT 0.25 WEIGHT 0.5
RULE adjust "Adjust" IF NOT "Risk" IS "Low" AND ("Sensor" IS "Stable" OR "Load" IS "High") THEN AFFINE(0.25, "Load": -0.5, "Risk": 0.75) WEIGHT 0.8
```

`TERM` задаёт выходной терм Мамдани. `CONSTANT` и `AFFINE` применяются в
моделях Сугено. В `AFFINE` сначала записывается свободный член, затем
коэффициенты входов в заданном порядке. Пропущенный вход даёт нулевой вклад.
Повтор входа считается ошибкой, а явно указанный коэффициент `-0` сохраняется.
Константа должна принадлежать выходному универсальному множеству модели.

`ParseRule` возвращает черновик `RuleDraft` без вычислений. `FormatRule`
возвращает канонический текст в кодировке UTF-8 с завершающим символом LF.
`BindRule` связывает черновик с загруженной или собранной конфигурацией
`ModelConfiguration`. Результат `BoundRule` содержит типизированное правило
`rule`, а метод `ToWire()` возвращает независимую копию структурированного
правила v1. `FormatConfiguredRule(configuration, ruleId)` экспортирует
правило модели по точному идентификатору.

```python
from fuzzyroutines.rule_grammar import FormatRule, ParseRule, RuleTextError

source = b'RULE adjust "Adjust" IF "Risk" IS "High" THEN AFFINE(0.25,"Risk":-0) WEIGHT 1'
draft = ParseRule(source)
canonical = FormatRule(draft)
assert draft.identifier == "adjust" and draft.name == "Adjust"
idStart, idEnd = draft.identifierSpan
nameStart, nameEnd = draft.nameSpan
assert source[idStart:idEnd] == b"adjust" and source[nameStart:nameEnd] == b'"Adjust"'
assert canonical == source.replace(b',"Risk":-0', b', "Risk": -0') + b"\n"
assert FormatRule(ParseRule(canonical)) == canonical

bad = source.replace(b' THEN', b' XOR THEN')
try:
    ParseRule(bad)
except RuleTextError as error:
    assert (error.category, error.offset) == ("malformed-input", bad.index(b"XOR"))
else:
    raise AssertionError("Expected an unsupported operator to fail.")
```

## Загрузка проекта {#load-a-project}

Поместите полные текстовые правила рядом со структурированными объектами
в массив `inference.rules` встроенной модели, соблюдая порядок объявления.
Для JSON вызовите `LoadProject(encoded, readableRules=True)`. Для строгого
YAML добавьте `formatName="yaml"`. Установите `fuzzyroutines[config]` для JSON
или `fuzzyroutines[config,yaml]` для YAML. Переменные, шкалы, настройки
операторов и выходное универсальное множество задаются моделью. Идентификаторы и имена правил внутри одной
модели должны быть уникальны. `DumpProject` записывает структурированные
правила v1, которые загружаются в режиме по умолчанию.

Действуют пределы в 65 536 байт UTF-8, 4 096 токенов, 64 уровня вложенности
и 64 узла на любом пути в дереве условия. Те же пределы действуют для канонического
текста. Диагностика различает ошибки синтаксиса, превышение предела, неизвестную
ссылку и недопустимую семантику правила. При ошибке в текстовом правиле проекта
`ConfigurationError.pointer` указывает на элемент массива, а `offset` задаёт
смещение от начала декодированной строки в байтах UTF-8 с отсчётом от нуля. При экспорте из
модели исходной строки нет и `offset` равен `None`.

Примеры ошибок включают `XOR`, `VERY`, `"Low" + "Min"`, имя `"HIGH"` при
объявленном `"High"` и `WEIGHT 1e-999`. При загрузке и связывании система
не выполняет вывод, преобразование единиц или поиск внешних ресурсов.

::: fuzzyroutines.rule_grammar
    options:
      members:
        - ParseRule
        - RuleDraft
        - FormatRule
        - BindRule
        - BoundRule
        - FormatConfiguredRule
        - RuleTextError
