<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Как записать текстовый FIS типа 1

`DumpFis` возвращает байты UTF-8 с разделителями строк LF. `WriteFis`
проверяет всю систему до создания временного файла в целевом каталоге.
Обе функции используют [ограниченный профиль чтения](fis.md). В примере
мы читаем результат средствами Python. Проверка в MATLAB ещё предстоит.

## Проверка значения после экспорта

При нагрузке 3 обе треугольные функции дают степень 1/2. После умножения
на веса правил получаем степени срабатывания 3/8 и 1/8. Постоянное
заключение даёт 1, а аффинное даёт 5. Их нормированное взвешенное
среднее равно 2. В файле линейный коэффициент стоит перед свободным членом.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fuzzyroutines import (
    ContinuousUniverse,
    LinguisticTerm,
    NegationPolicy,
    ScalarFuzzySet,
    SNormPolicy,
    TNormPolicy,
    Triangle,
)
from fuzzyroutines.fis import LoadSugenoFis
from fuzzyroutines.fis_writer import DumpFis, WriteFis
from fuzzyroutines.inference import (
    AffineConsequent,
    ConstantConsequent,
    FuzzyVariable,
    InferencePolicy,
    SugenoModel,
    SugenoRule,
    TermCondition,
)

domain = ContinuousUniverse(0, 6, True, True)
terms = (
    LinguisticTerm("low", ScalarFuzzySet(domain, Triangle(0, 2, 4))),
    LinguisticTerm("high", ScalarFuzzySet(domain, Triangle(2, 4, 6))),
)
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
rules = (
    SugenoRule("base", TermCondition("load", "low"), ConstantConsequent(1), 0.75),
    SugenoRule("rise", TermCondition("load", "high"), AffineConsequent(-1, (("load", 2),)), 0.25),
)
model = SugenoModel((FuzzyVariable("load", terms),), rules, policy, ContinuousUniverse(-2, 12, True, True))
data = DumpFis(model, name="controller", outputName="power", discardMetadata=True)
restored = LoadSugenoFis(data, noFiring="raise")
assert isinstance(restored.model, SugenoModel)
assert restored.document.outputs[0].memberships[1].parameters == (2, -1)
assert restored.model.Evaluate({"load": 3}).value == model.Evaluate({"load": 3}).value == 2

with TemporaryDirectory() as directory:
    path = WriteFis(Path(directory) / "controller.fis", restored.document, discardMetadata=True)
    assert path.read_bytes() == data
```

## Проверка представимости

- Для нативных моделей задайте имя системы `name`. Каждой переменной
  нужен конечный замкнутый диапазон. Скалярной модели Сугено требуется
  `outputName`. Пропущенные коэффициенты при входах в полном векторе
  аффинного заключения равны нулю.
- Перечисляйте условия одной связки AND или OR в порядке объявления
  входов. В FIS этот порядок фиксирован. При умножении очень малых чисел
  перестановка множителей может изменить сам факт срабатывания правила.
  Если коэффициенты аффинного заключения нужно переставить, сумма модулей
  слагаемых на заданных диапазонах входов должна иметь конечную верхнюю
  оценку в binary64. Это исключает промежуточное переполнение.
- Для скалярной модели Мамдани передайте `integrationDomain`, совпадающий
  с полным диапазоном выхода. В композиции у каждого выхода Мамдани
  сохраняются свои термы, а интервал вычисления центроида должен
  в точности совпадать с полным диапазоном этого выхода.
- Для [композиции с именованными выходами](composition.md) выберите одно
  семейство моделей, остановку при первой ошибке, одинаковые привязки
  входов в одном порядке, термы и операторы. Укажите полный `ruleOrder`.
  Правила каждого выхода следуют общему порядку с возможными пропусками.
  В общих строках должны совпадать условия, логическая связка и вес.
- Чтобы сохранить исходные отображаемые имена и неиспользуемые термы
  Сугено, передайте документ из `ParseFis` без переопределения полей.
  Функции отклоняют кавычки внутри имён, управляющие символы, функции
  обратного вызова, плечи с повторяющимися крайними узлами и параметры,
  которые нельзя точно представить в binary64. Поле с ошибкой указывает
  `FisError.path`.

Сохраните [нативный проект](configuration.md) с идентификаторами правил
и привязок, единицами измерения и оформлением. Параметр
`discardMetadata=True` подтверждает согласие на исключение этих метаданных,
комментариев и исходного форматирования. Если результат не определён,
профиль не предусматривает подстановку числа.

Укажите существующий каталог и расширение `.fis`. По умолчанию для записи
используется жёсткая ссылка. Если имя занято или жёсткие ссылки недоступны,
операция завершится ошибкой. Для атомарной замены требуется `overwrite=True`.

::: fuzzyroutines.fis_writer
    options:
      members:
        - DumpFis
        - WriteFis
