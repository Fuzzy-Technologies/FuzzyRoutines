<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Конфигурация JSON {#json-configuration}

Для загрузки и сохранения самостоятельных JSON-моделей версии 1 установите
`fuzzyroutines[config]`. Функция `LoadModel` читает байты UTF-8 и возвращает
неизменяемые определения шкал или моделей Мамдани и Сугено. `AssembleModel`
связывает готовые объекты с явно заданными идентификаторами, а `DumpModel`
возвращает каноническое байтовое представление. Файлы открывает и вычисления
запускает вызывающий код. Для [документов проектов](yaml.md) действует
отдельный контракт.

Ошибка `ConfigurationError` содержит категорию и указатель JSON по RFC 6901.
Экспорт отклоняет пользовательские вычислители и числа, запись которых привела
бы к потере точности. Валидатор загружается по требованию, поэтому скалярные
вычисления не требуют установки дополнения.

## Функции принадлежности по точкам {#point-defined-memberships}

Для `discrete_table` задайте `parameters.points`, а для `piecewise_linear`
задайте `parameters.knots` и `parameters.boundary`. Оба массива содержат
числовые пары `[координата, степень]` в порядке строгого возрастания координат.
Для кривой нужны как минимум два узла и явная политика `error`, `zero` или
`clamp`. Для терма с таблицей требуется дискретное универсальное множество
с теми же координатами.

`AssembleModel` принимает готовые неизменяемые функции по точкам. Для экспорта
координаты и степени принадлежности должны точно представляться конечными
числами binary64. При загрузке они становятся числами `float` в Python, даже
если исходные значения были целыми числами или дробями. Для встроенных моделей
проектов JSON и YAML действуют те же поля. См. [функции по точкам](point-membership.md).

## Пример модели вывода {#inference-model-example}

В примере модели Мамдани и Сугено используют общую шкалу. Степень активации
правила Мамдани равна 0,5. Центроид равен 0,5, а наименьшая координата
максимума при выборе метода `som` равна 0,25. Для модели Мамдани оба блока,
`centroid` и `defuzzification`, необязательны. Вместе их задавать нельзя. Методы из блока
`defuzzification` требуют поддерживаемой кусочно-линейной геометрии,
активизации заключений минимумом или произведением и их объединения по максимуму. Калькулятор
применяет сохранённый метод. Чтобы применить эти методы в Python, выполните
скалярный вывод и передайте агрегированное нечёткое множество в `Defuzzify`.

В ветке Сугено также загружается проект с экспортированным текстом правила
и правилом, привязанным к модели по тексту. При одинаковых степенях активации
правил результат равен точно `0.5`. Синтаксис приведён в разделе [о текстовых правилах](rule-grammar.md).

```python
import json

from fuzzyroutines import (
    CentroidPolicy, ContinuousUniverse, IntegrationDomain, LinguisticScale,
    LinguisticTerm, NegationPolicy, ScalarFuzzySet, SNormPolicy, TNormPolicy, Triangle,
)
from fuzzyroutines.configuration import (
    AssembleModel, ConfigurationError, DumpModel, LoadModel, MamdaniBinding,
    MamdaniCentroid, MamdaniDefuzzification, ScaleDefinition, ScaleRepresentatives, SugenoBinding,
)
from fuzzyroutines.defuzzification import Defuzzify
from fuzzyroutines.inference import (
    ConstantConsequent, FuzzyVariable, InferencePolicy, MamdaniModel,
    MamdaniRule, SugenoModel, SugenoRule, TermCondition,
)
from fuzzyroutines.project_configuration import DumpProject, LoadProject
from fuzzyroutines.rule_grammar import BindRule, FormatConfiguredRule, ParseRule

universe = ContinuousUniverse(0, 1, True, True)
membership = Triangle(0, 0.5, 1)
term = LinguisticTerm("Middle", ScalarFuzzySet(universe, membership))
window = IntegrationDomain(0, 1)
centroidPolicy = CentroidPolicy()
scale = ScaleDefinition(
    LinguisticScale((term,)), "unit", ("middle",), ("triangle",),
    representatives=ScaleRepresentatives((window,), centroidPolicy),
)
variable = FuzzyVariable("Risk", (term,))
output = FuzzyVariable("Response", (term,))
condition = TermCondition("Risk", "Middle")
policy = InferencePolicy(TNormPolicy("logic"), SNormPolicy("logic"), NegationPolicy("standard"))
mamdani = MamdaniModel(
    (variable,), output, (MamdaniRule("Respond", condition, "Middle"),),
    policy, TNormPolicy("logic"), SNormPolicy("logic"),
)
sugeno = SugenoModel(
    (variable,), (SugenoRule("Respond", condition, ConstantConsequent(0.25)),), policy, universe,
)
inputs = (("risk", "scale"),)
rules = ("respond",)
bindings = (
    MamdaniBinding(mamdani, inputs, rules, "response", "scale", MamdaniCentroid(window, centroidPolicy)),
    MamdaniBinding(
        mamdani, inputs, rules, "response", "scale",
        defuzzification=MamdaniDefuzzification(domain=window, method="som"),
    ),
    SugenoBinding(sugeno, inputs, rules, "unit"),
)

for binding in bindings:
    model = AssembleModel({"unit": universe}, {"triangle": membership}, {"scale": scale}, inference=binding)
    encoded = DumpModel(model)
    loaded = LoadModel(encoded)
    assert DumpModel(loaded) == encoded
    inference = loaded.inference

    if isinstance(inference, MamdaniBinding) and inference.centroid is not None:
        result = inference.model.Evaluate({"Risk": 0.25}, inference.centroid.domain, inference.centroid.policy)
        assert result.value is not None and abs(result.value - 0.5) < 1e-12

    elif isinstance(inference, MamdaniBinding):
        choice = inference.defuzzification
        assert choice is not None and choice == MamdaniDefuzzification(domain=window, method="som")
        result = inference.model.Evaluate({"Risk": 0.25})
        assert Defuzzify(result.outputSet, choice.method, choice.domain) == 0.25

    else:
        assert isinstance(inference, SugenoBinding)
        result = inference.model.Evaluate({"Risk": 0.25})
        assert result.value == 0.25

        draft = ParseRule(b'RULE adjust "Adjust" IF "Risk" IS "Middle" THEN CONSTANT 0.75 WEIGHT 1')
        added = BindRule(draft, loaded)
        inlineModel = json.loads(encoded)
        inlineModel["inference"]["rules"] = [FormatConfiguredRule(loaded, "respond").decode(), added.ToWire()]
        authored = json.dumps({"kind": "project", "schemaVersion": 1, "models": {"risk": inlineModel}}).encode()
        snapshot = LoadProject(authored, readableRules=True)
        configured = snapshot.SelectModel("risk").inference
        assert isinstance(configured, SugenoBinding) and configured.model.rules[1] == added.rule
        assert configured.model.Evaluate({"Risk": 0.25}).value == 0.5
        structured = DumpProject(snapshot)
        assert DumpProject(LoadProject(structured)) == structured

    assert result.rules[0].firingStrength == 0.5

try:
    LoadModel(b'{"kind":"model","kind":"model"}')
except ConfigurationError as error:
    assert (error.category, error.pointer) == ("malformed-document", "/kind")
else:
    raise AssertionError("Expected duplicate JSON keys to fail.")
```

::: fuzzyroutines.configuration
    options:
      members:
        - LoadModel
        - DumpModel
        - AssembleModel
        - ModelConfiguration
        - ScaleDefinition
        - ScaleRepresentatives
        - MamdaniBinding
        - MamdaniCentroid
        - MamdaniDefuzzification
        - SugenoBinding
        - ConfigurationError
