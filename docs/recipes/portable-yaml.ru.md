<!--
SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
SPDX-License-Identifier: Apache-2.0
-->

# Как изменить переносимый проект YAML

[English](portable-yaml.md)

Установите соответствующий wheel версии 2.2 с дополнениями `[config,yaml]`.
Сохраните [calculator.yaml](../../examples/calculator.yaml) в текущем
каталоге в кодировке UTF-8. У каждой из трёх моделей свои определения.
Историческая шкала сохраняет пять исходных функций и выбор последнего
терма при равных максимумах. Выполните команды в POSIX-оболочке или PowerShell.

```sh
fuzzyroutines validate --project calculator.yaml
fuzzyroutines membership --project calculator.yaml --model historical --scale universal --term med --x 0.5
fuzzyroutines fuzzify --project calculator.yaml --model historical --scale universal --x 0.5
fuzzyroutines infer --project calculator.yaml --evaluation fan
fuzzyroutines infer --project calculator.yaml --evaluation score
```

Проверка распознаёт проект v1. При 0,5 степень принадлежности среднему
терму равна единице и выбран идентификатор `med`. Центроид для модели
Мамдани равен `37/96` с допуском 1e-10. Вклады правил Сугено равны 0,12 и
0,25. Ожидается 0,37 с допуском 1e-12.

В копии файла измените только `evaluations.fan.inputs.demand` с 0.25 на
0.5 и сохраните как `edited.yaml`. Повторите проверку, затем выполните
`fuzzyroutines infer --project edited.yaml --evaluation fan`. Оба правила
сработают с силой 0,5. Из симметрии получим 0,5. Исходный файл сохраняется.
При работе из Python можно загрузить проект, изменить его представление v1,
проверить результат и записать новый файл YAML.

```python
import json
from pathlib import Path
from fuzzyroutines.project_configuration import DumpProject, LoadProject

project = LoadProject(Path("calculator.yaml").read_bytes(), formatName="yaml")
data = json.loads(DumpProject(project))
data["evaluations"]["fan"]["inputs"]["demand"] = 0.5
edited = LoadProject(json.dumps(data).encode("utf-8"))
with Path("edited.yaml").open("xb") as target:
    target.write(DumpProject(edited, formatName="yaml"))
```

При `schemaVersion`, равном 99, проверка копии завершается с кодом 3.
Параметр `--x 2` для исторической шкалы приводит к ошибке вычисления с
кодом 4. Диагностика выводится в stderr. В обоих случаях результата нет.
См. [снимки проекта](../site/content/ru/api/modern/yaml.md).
