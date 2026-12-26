<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Переносимая конфигурация нечёткого проекта

Функции `LoadProject` и `DumpProject` загружают и сохраняют снимок
проекта по схеме v1. В снимок входят именованные модели, настройки по
умолчанию, подписи единиц измерения, параметры графиков и сценарии
вычислений. Для отдельной модели используйте
[`LoadModel` и `DumpModel`](configuration.md).

[Десять воспроизводимых сценариев](../../guides/which-method.md#ten-workflows).

## Преобразование документов с сохранением записи чисел

Для преобразования проектных документов установите `fuzzyroutines[config,yaml]`.
Опция `[yaml]` подключает парсер, а `[config]` добавляет проверку по локальной
схеме v1. Обе функции принимают и возвращают байты UTF-8 с ограничением размера.
Файлы открывает и сохраняет вызывающий код. При преобразовании проверяется
схема и разрешаются ссылки внутри проекта. Вывод и сценарии не запускаются.

YAML допускает один документ данных со строковыми ключами. Повторяющиеся
ключи, явные теги, якоря, псевдонимы и ключи слияния вызывают
[`ConfigurationError`](configuration.md).
Неизвестная версия или поле `include` не проходят проверку. Ошибка содержит
категорию и указатель JSON Pointer. Числовая запись и порядок элементов массивов
сохраняются, ключи сортируются, исходный документ остаётся прежним.

Пример преобразует проект с треугольной шкалой в обе стороны. Знак нуля и
экспоненциальная запись числа сохраняются.

```python
from fuzzyroutines.yaml_configuration import ConvertProjectJsonToYaml, ConvertProjectYamlToJson

projectJson = b'''{
  "kind": "project", "schemaVersion": 1,
  "models": {"score": {
    "kind": "model", "schemaVersion": 1,
    "universes": {"unit": {"kind": "continuous", "left": -0, "right": 1, "leftClosed": true, "rightClosed": true}},
    "memberships": {"middle": {"family": "triangle", "parameters": {"left": 0, "peak": 5e-1, "right": 1}}},
    "scales": {"score": {"universe": "unit", "terms": [{"id": "middle", "name": "Middle", "membership": "middle"}]}}
  }}
}'''
projectYaml = ConvertProjectJsonToYaml(projectJson)
canonicalJson = ConvertProjectYamlToJson(projectYaml)

assert b'"left":-0' in canonicalJson
assert b'"peak":5e-1' in canonicalJson
assert ConvertProjectJsonToYaml(canonicalJson) == projectYaml
```

::: fuzzyroutines.yaml_configuration
    options:
      members:
        - ConvertProjectJsonToYaml
        - ConvertProjectYamlToJson

## Загрузка и сохранение снимка проекта

Для JSON установите `fuzzyroutines[config]`, для работы с YAML —
`fuzzyroutines[config,yaml]`. Чтобы прочитать или получить байты YAML,
передайте `formatName="yaml"`. По умолчанию используется JSON. При
загрузке и сохранении действует одна и та же встроенная схема v1.
Настройки отображения хранятся отдельно от параметров моделей. При
загрузке проверяются ссылки во всём проекте, а вычисление вывода и
построение графиков выполняются отдельными вызовами. Обе функции
работают с байтами. Пути выбирает и файлы открывает вызывающий код.
В документе v1 отсутствуют директивы включения, внешние ссылки и
пути к выходным файлам.

Идентификаторы моделей чувствительны к регистру. Вызов
`SelectModel("score")` выбирает модель с этим идентификатором.
`SelectModel()` использует явно заданную модель по умолчанию. Если
она не задана, возникает `KeyError`, даже когда в проекте одна модель.

В примере диапазон от 200 до 1000 баллов привязан к универсуму шкалы
риска. Наблюдение в 400 баллов преобразуется в координату `0.25` перед
созданием сценария v1. Физические границы и единицы измерения задаёт
приложение. В поле `presentation.units` хранится подпись для отображения.
После экспорта и загрузки YAML правило Сугено вычисляет результат по
сохранённой координате и возвращает `0.75`.

```python
import json

from fuzzyroutines.configuration import SugenoBinding
from fuzzyroutines.domain import ContinuousUniverse
from fuzzyroutines.input_mapping import AffineInputMapping
from fuzzyroutines.project_configuration import DumpProject, LoadProject

projectJson = b'''{
  "kind": "project", "schemaVersion": 1,
  "models": {"score": {
    "kind": "model", "schemaVersion": 1,
    "universes": {"unit": {
      "kind": "continuous", "left": 0, "right": 1,
      "leftClosed": true, "rightClosed": true
    }},
    "memberships": {
      "middle": {"family": "triangle", "parameters": {"left": 0, "peak": 0.5, "right": 1}},
      "high": {"family": "s_shoulder", "parameters": {"left": 0, "right": 1}}
    },
    "scales": {"risk": {"universe": "unit", "terms": [
      {"id": "middle", "name": "Middle", "membership": "middle"},
      {"id": "high", "name": "High", "membership": "high"}
    ]}},
    "inference": {
      "kind": "sugeno", "outputUniverse": "unit",
      "inputs": [{"id": "risk", "name": "Risk", "scale": "risk"}],
      "policy": {"conjunction": "logic", "disjunction": "logic", "negation": {"family": "standard"}},
      "rules": [{
        "id": "respond", "name": "Respond", "weight": 1,
        "antecedent": {"kind": "term", "input": "risk", "term": "high"},
        "consequent": {"kind": "constant", "value": 0.75}
      }]
    }
  }},
  "defaults": {"model": "score", "plot": "curve"},
  "presentation": {
    "units": {"score": {"unit": "ratio"}},
    "plots": {"curve": {"model": "score", "scale": "risk", "termColors": {"high": "#8E44AD"}}}
  }
}'''
model = LoadProject(projectJson).SelectModel()
universe = model.universes[model.scales["risk"].universeId]
assert isinstance(universe, ContinuousUniverse)
risk = AffineInputMapping(200, 1000, universe, "points", "1")
coordinate = risk.Forward(400, unit="points")

document = json.loads(projectJson)
document["evaluations"] = {"quarter": {"model": "score", "inputs": {"risk": coordinate}, "trace": True}}
document["defaults"]["evaluation"] = "quarter"
snapshot = LoadProject(json.dumps(document).encode("utf-8"))
yamlBytes = DumpProject(snapshot, formatName="yaml")
restored = LoadProject(yamlBytes, formatName="yaml")

assert DumpProject(restored, formatName="yaml") == yamlBytes
assert DumpProject(restored) == DumpProject(snapshot)

defaults = restored.defaults
assert defaults is not None
assert (defaults.modelId, defaults.plotId, defaults.evaluationId) == ("score", "curve", "quarter")
model = restored.SelectModel()
assert model.scales["risk"].termIds == ("middle", "high")
assert restored.units["score"]["unit"] == "ratio"
assert restored.plots["curve"].termColors["high"] == "#8E44AD"

scenario = restored.evaluations["quarter"]
assert scenario.inputs["risk"] == 0.25 and scenario.trace
assert risk.Inverse(scenario.inputs["risk"], unit="1") == 400
binding = model.inference
assert isinstance(binding, SugenoBinding)
result = binding.model.Evaluate({"Risk": scenario.inputs["risk"]})
assert result.value == 0.75
```

::: fuzzyroutines.project_configuration
    options:
      members:
        - LoadProject
        - DumpProject
        - ProjectSnapshot
        - ProjectDefaults
        - ProjectPlot
        - ProjectEvaluation
