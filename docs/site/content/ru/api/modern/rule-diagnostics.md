<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Проверка черновика базы правил {#inspect-a-draft-rule-base}

Перед созданием модели Мамдани вызовите
`InspectRules(inputs, rules, output=output)`. Для модели Сугено опустите
аргумент `output`. Функция проверяет выражения правил и их связи с
переменными и термами без вычисления степеней принадлежности.

`InspectRules` возвращает кортеж диагностических записей. Запись с
`severity="error"` указывает на повторяющееся имя правила или неизвестную
ссылку. Проверяются входные переменные, входные и выходные термы, а также
имена входов в списке коэффициентов аффинного заключения. Проверка ссылок
распространяется и на правила с нулевым весом.

Предупреждения указывают на правила с нулевым весом, дубликаты и возможные
конфликты. На дублирование и конфликты проверяются правила с ненулевым весом
и корректными ссылками. У дубликатов совпадают дерево условия с учётом
порядка операндов, запись заключения и вес. Возможный конфликт возникает
при совпадении деревьев условий с учётом порядка операндов и различии
выходных термов Мамдани или аффинных функций Сугено. Константа Сугено при
проверке конфликта эквивалентна аффинной функции с тем же свободным членом
и нулевыми коэффициентами. Порядок коэффициентов и явно заданные нули
не меняют аффинную функцию. Выходы могут различаться, если модель намеренно
сочетает разные заключения. Покрытие и частичное перекрытие правил требуют
отдельного анализа.

[Пример проверки расхождений правил](https://github.com/Fuzzy-Technologies/FuzzyRoutines/blob/develop/docs/recipes/rule-conflict.ru.md)
показывает, в каких точках потенциальному конфликту соответствуют разные значения заключений.

У каждой записи есть стабильный код `code`, уровень `severity`
(ошибка или предупреждение), пояснение `message` и индекс `ruleIndex`
с отсчётом от нуля. Для парной
диагностики в `relatedRuleIndex` указан индекс первого подходящего
предшествующего правила.

```python
from fuzzyroutines import ContinuousUniverse, LinguisticTerm, ScalarFuzzySet, Triangle
from fuzzyroutines.inference import FuzzyVariable, MamdaniRule, TermCondition
from fuzzyroutines.rule_diagnostics import InspectRules

universe = ContinuousUniverse(0, 1, leftClosed=True, rightClosed=True)
terms = (
    LinguisticTerm("low", ScalarFuzzySet(universe, Triangle(0, 0.25, 1))),
    LinguisticTerm("high", ScalarFuzzySet(universe, Triangle(0, 0.75, 1))),
)
risk = FuzzyVariable("risk", terms)
action = FuzzyVariable("action", terms)
highRisk = TermCondition("risk", "high")
rules = (
    MamdaniRule("review", highRisk, "high"),
    MamdaniRule("hold", highRisk, "low"),
    MamdaniRule("draft", TermCondition("risk", "medium"), "high", weight=0),
)
findings = InspectRules((risk,), rules, output=action)

assert [(item.code, item.severity, item.ruleIndex, item.relatedRuleIndex) for item in findings] == [
    ("potential_conflict", "warning", 1, 0),
    ("unknown_input_term", "error", 2, None),
    ("zero_weight", "warning", 2, None),
]
```

::: fuzzyroutines.rule_diagnostics
    options:
      members:
        - InspectRules
        - RuleDiagnostic
